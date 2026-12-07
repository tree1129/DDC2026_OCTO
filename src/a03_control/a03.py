#!/usr/bin/env python3
"""FEAGINE / 擎羽 A03 柔性机械臂 —— 串口直连驱动 (无官方 SDK 版)

协议来自厂商文档《擎羽仿生柔性机械臂信息与参数说明》3.8 节 + 实测反馈帧验证：

    帧:   0xFF 0xFE | mode | len | data[len] | checksum | 0xFC
    checksum = (mode + len + sum(data)) & 0xFF
    串口: /dev/ttyACM0 (STM32 VCP), baudrate 115200

    mode 0x01  关节空间命令 (正运动学):  7 x int16 BE: a1 b1 a2 b2 a3 b3 enable
    mode 0x10  笛卡尔命令   (逆运动学):  7 x int16 BE: x  y  z  roll pitch yaw enable
    mode 0x38  状态反馈:                 2 byte 计数器 + 7 x int16 BE

    角度单位 0.01 deg (由反馈量程 0..13500 / ±18000 反推), 夹爪 0/1。

⚠️ enable=true 表示夹爪抓取, 发送运动指令时保持 enable=False 以免夹爪乱动。
"""
from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass

import serial

HDR = b"\xff\xfe"
TAIL = 0xFC
MODE_JOINT = 0x01
MODE_POSE = 0x10
MODE_FEEDBACK = 0x38

ANGLE_SCALE = 100.0  # 0.01 deg per count

# 官方限位 (手册 8.4.8): theta1 0-60, theta2/theta3 0-135, phi ±180
A_MIN, A_MAX = 0.0, 135.0   # 弯曲角默认上限
A1_MAX = 60.0               # 第一段弯曲角上限更小
B_MIN, B_MAX = -180.0, 180.0  # 偏转角


def _i16(v: int) -> int:
    return v - 0x10000 if v >= 0x8000 else v


@dataclass
class Feedback:
    seq: int
    raw: tuple[int, ...]      # 7 个原始 int16
    t: float

    def _deg(self, i: int) -> float:
        return self.raw[i] / ANGLE_SCALE

    @property
    def joints(self) -> dict[str, float]:
        """按 a1 b1 a2 b2 a3 b3 + 夹爪 解释 (待小幅动作验证顺序)。"""
        return {
            "a1": self._deg(0), "b1": self._deg(1),
            "a2": self._deg(2), "b2": self._deg(3),
            "a3": self._deg(4), "b3": self._deg(5),
            "grip": self.raw[6],
        }

    def __str__(self) -> str:
        j = self.joints
        return (f"a=({j['a1']:7.2f},{j['a2']:7.2f},{j['a3']:7.2f}) "
                f"b=({j['b1']:7.2f},{j['b2']:7.2f},{j['b3']:7.2f}) "
                f"grip={j['grip']:6d} seq={self.seq}")


def build_frame(mode: int, data: bytes) -> bytes:
    ln = len(data)
    ck = (mode + ln + sum(data)) & 0xFF
    return HDR + bytes([mode, ln]) + data + bytes([ck, TAIL])


def _ints16(values) -> bytes:
    out = bytearray()
    for v in values:
        v = int(round(v))
        v = max(-32768, min(32767, v))
        out += (v & 0xFFFF).to_bytes(2, "big")
    return bytes(out)


class A03:
    def __init__(self, port: str = "/dev/ttyACM0", baud: int = 115200, verbose: bool = False):
        self.ser = serial.Serial(port, baud, timeout=0.05)
        self.verbose = verbose
        self.latest: Feedback | None = None
        self.n_frames = 0                      # 收到的 0x38 帧计数(给 Web/统计用)
        self.feedback_q: queue.Queue[Feedback] = queue.Queue(maxsize=200)
        self._buf = bytearray()
        self._stop = threading.Event()
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

    # ---------------- 接收 ----------------
    def _read_loop(self):
        while not self._stop.is_set():
            try:
                chunk = self.ser.read(256)
            except Exception:
                time.sleep(0.05)
                continue
            if not chunk:
                continue
            self._buf += chunk
            self._parse()

    def _parse(self):
        buf = self._buf
        while True:
            i = buf.find(HDR)
            if i < 0:
                del buf[:-1]
                return
            if i:
                del buf[:i]
            if len(buf) < 4:
                return
            mode, ln = buf[2], buf[3]
            total = 2 + 1 + 1 + ln + 2
            if len(buf) < total:
                return
            data = bytes(buf[4:4 + ln])
            ck = buf[4 + ln]
            tail = buf[5 + ln]
            del buf[:total]
            if tail != TAIL or ck != (mode + ln + sum(data)) & 0xFF:
                if self.verbose:
                    print(f"[!!] bad frame mode={mode:#04x} len={ln} ck={ck:#04x}")
                continue
            if mode == MODE_FEEDBACK and ln >= 18:
                seq = int.from_bytes(data[0:2], "big")          # 状态字
                ctr = int.from_bytes(data[2:4], "big")          # 0.001s 计数
                vals = tuple(_i16(int.from_bytes(data[4 + 2 * k: 6 + 2 * k], "big"))
                             for k in range(7))
                fb = Feedback(seq=seq, raw=vals, t=time.time())
                self.latest = fb
                self.n_frames += 1
                try:
                    self.feedback_q.put_nowait(fb)
                except queue.Full:
                    pass

    def wait_feedback(self, timeout: float = 2.0) -> Feedback | None:
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.latest is not None:
                return self.latest
            time.sleep(0.01)
        return None

    # ---------------- 发送 ----------------
    def send_joint(self, a1: float, b1: float, a2: float, b2: float,
                   a3: float, b3: float, enable: bool = False):
        data = _ints16([a1 * ANGLE_SCALE, b1 * ANGLE_SCALE,
                        a2 * ANGLE_SCALE, b2 * ANGLE_SCALE,
                        a3 * ANGLE_SCALE, b3 * ANGLE_SCALE,
                        1 if enable else 0])
        self.ser.write(build_frame(MODE_JOINT, data))

    def send_pose(self, x: float, y: float, z: float,
                  roll: float, pitch: float, yaw: float, enable: bool = False,
                  mm: bool = True):
        pos = lambda v: v * 1000.0 if mm else v
        data = _ints16([pos(x), pos(y), pos(z),
                        roll * ANGLE_SCALE, pitch * ANGLE_SCALE, yaw * ANGLE_SCALE,
                        1 if enable else 0])
        self.ser.write(build_frame(MODE_POSE, data))

    def stream_joint(self, target, duration: float, rate_hz: float = 100.0,
                     max_step_deg: float = 0.6, enable: bool = False):
        """从当前反馈位姿线性趋近 target=(a1,b1,a2,b2,a3,b3), 限速 max_step_deg/帧。"""
        cur = self.latest.joints if self.latest else None
        if cur is None:
            raise RuntimeError("还没有收到反馈帧")
        start = [cur["a1"], cur["b1"], cur["a2"], cur["b2"], cur["a3"], cur["b3"]]
        target = [min(max(v, lo), hi) for v, lo, hi in zip(
            target, [A_MIN, B_MIN, A_MIN, B_MIN, A_MIN, B_MIN],
            [A1_MAX, B_MAX, A_MAX, B_MAX, A_MAX, B_MAX])]
        # 步数由最大误差 / 每帧步长决定, 且不少于 duration*rate
        steps_by_speed = max(abs(t - s) for t, s in zip(target, start)) / max_step_deg
        n = int(max(steps_by_speed, duration * rate_hz, 1))
        dt = 1.0 / rate_hz
        for k in range(1, n + 1):
            alpha = k / n
            cmd = [s + (t - s) * alpha for s, t in zip(start, target)]
            self.send_joint(*cmd, enable=enable)
            time.sleep(dt)
        for _ in range(int(0.5 * rate_hz)):     # 保持 0.5s
            self.send_joint(*target, enable=enable)
            time.sleep(dt)

    def close(self):
        self._stop.set()
        time.sleep(0.05)
        try:
            self.ser.close()
        except Exception:
            pass
