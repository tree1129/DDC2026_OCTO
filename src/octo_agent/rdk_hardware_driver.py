#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OCTO 地瓜 RDK S100P 端侧硬件执行器驱动接口 (Hardware Driver Hook)
=================================================================
每次小八 Agent 触发语音、点头确认或张嘴投喂意图时，server.py 都会同进程调用
`execute_arm_command(action_id, arm_command, full_packet)`。

原生支持三种真机对接链路：
  1. 直连 S100P 上的 A03 闭环控制中枢 (`a03_web.py` :8000 REST 接口):
       export A03_BOARD_URL=http://127.0.0.1:8000     # 同板部署
       export A03_BOARD_URL=http://192.168.127.10:8000 # 跨机有线直连
  2. 串口直连下位机 (UART: /dev/ttyACM0 / /dev/ttyUSB0):
       export OCTO_SERIAL_PORT=/dev/ttyACM0
  3. 跨进程 WebSocket 桥接 (`ws://0.0.0.0:8781`, 见 rdk_arm_client.py)
"""

import json
import os
import threading
import urllib.request

A03_BOARD_URL = os.environ.get("A03_BOARD_URL", "").strip().rstrip("/")
SERIAL_PORT = os.environ.get("OCTO_SERIAL_PORT", "").strip()
SERIAL_BAUD = int(os.environ.get("OCTO_SERIAL_BAUD", "115200"))

_ser = None
if SERIAL_PORT:
    try:
        import serial
        _ser = serial.Serial(SERIAL_PORT, SERIAL_BAUD, timeout=0.2)
        print(f"[RDK Driver] ✅ 已打开机械臂串口: {SERIAL_PORT} @ {SERIAL_BAUD}")
    except Exception as exc:
        print(f"[RDK Driver] ⚠️ 串口 {SERIAL_PORT} 打开失败 (当前为仿真模式): {exc}")


def _post_a03_api(path: str, payload: dict):
    """非阻塞调用 a03_web.py (:8000) 控制接口。"""
    if not A03_BOARD_URL:
        return

    def _worker():
        try:
            req = urllib.request.Request(
                f"{A03_BOARD_URL}{path}",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            urllib.request.urlopen(req, timeout=2.5).read()
        except Exception as exc:
            print(f"[A03 Bridge Warn] {path}: {exc}")

    threading.Thread(target=_worker, daemon=True).start()


def execute_arm_command(action_id: str, arm_command: dict, full_packet: dict):
    """将高层多模态意图映射为 Feagine A03 连续体机械臂底层动作与顺应策略。"""
    print(f"[OCTO -> A03] 动作={action_id} | 参数={json.dumps(arm_command, ensure_ascii=False)}")

    # 链路 1：原生对接 a03_web.py (:8000) 示教流形、无传感咬合松爪与关节流控
    if A03_BOARD_URL:
        if action_id == "FEED_SNACK":
            # 开启无外置力传感“咬住即松爪”监测并前往嘴边投喂点
            _post_a03_api("/api/feed", {"on": True})
            _post_a03_api("/api/teach/goto", {"name": "mouth"})
        elif action_id == "SAFE_RETRACT":
            _post_a03_api("/api/zero", {})
        elif action_id in ("ADJUST_LIGHT", "BLOW_FUME", "UNSCREW_CAP", "HELP_DRINK", "HANDOVER_ITEM", "TURN_PAGE"):
            curvs = arm_command.get("segment_curvatures_deg", [20.0, 25.0, 15.0])
            yaw = float(arm_command.get("base_yaw_deg", 0.0))
            theta = [max(0.0, min(60.0, abs(float(curvs[0])))),
                     max(0.0, min(135.0, abs(float(curvs[1])))),
                     max(0.0, min(135.0, abs(float(curvs[2]))))]
            _post_a03_api("/api/set", {
                "mode": "joint",
                "theta": theta,
                "phi": [yaw, yaw, yaw],
                "paused": False
            })

    # 链路 2：串口直连协议转发
    if _ser and _ser.is_open:
        try:
            line = json.dumps({"act": action_id, **arm_command}, ensure_ascii=False) + "\n"
            _ser.write(line.encode("utf-8"))
        except Exception as exc:
            print(f"[RDK Serial Write Error] {exc}")
