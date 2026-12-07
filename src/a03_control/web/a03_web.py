#!/usr/bin/env python3
"""A03 柔性机械臂 Web 控制器(单文件,stdlib + pyserial,可选 rclpy)

用法(在 S100 上):
    python3 a03_web.py                     # 自动选后端(先试直连串口)
    python3 a03_web.py --backend direct    # 直接占用串口
    python3 a03_web.py --backend ros       # 走 ROS 话题(需先起 qingyu_api_node)
浏览器打开 http://192.168.77.1:8000

两种控制模式:
  joint —— 关节空间(0x01):theta/phi 六个角,对应厂商文档的"正运动学解算"
  cart  —— 笛卡尔空间(0x10):x/y/z(米)+ roll/pitch/yaw(度),把逆解交给固件,
           对应文档的"逆运动学解算"
反馈仍是 0x38 的关节角;笛卡尔模式下用 PCC 正解把实测关节角换算成末端位姿显示。
"""
import argparse
import json
import math
import os
import subprocess
import sys
import threading
import time
from collections import Counter, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# 关节限位(度),来自手册 8.4.8
LIMITS = {
    "theta1": (0.0, 60.0),
    "theta2": (0.0, 135.0),
    "theta3": (0.0, 135.0),
    "phi1": (-180.0, 180.0),
    "phi2": (-180.0, 180.0),
    "phi3": (-180.0, 180.0),
}

# 末端位姿的软件限位(米 / 度),只用于挡住明显越界的输入,真正的工作空间由固件判定
POSE_LIMITS = {
    "x": (-0.70, 0.70),
    "y": (-0.70, 0.70),
    "z": (0.05, 0.75),
    "roll": (-180.0, 180.0),
    "pitch": (-180.0, 180.0),
    "yaw": (-180.0, 180.0),
}

# 重启后恢复上次关节目标:改代码/重启服务时臂不会被拽回竖直位
TARGET_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "last_target.json")
PUB_HZ = 50.0
FEED_CFG_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "feed_cfg.json")
CALIB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "vision_calib.json")
SLEW_DEG_S = 60.0       # 关节角最大变化速率(度/秒),防止目标突变造成甩动
KP_TRACK = 0.30         # 关节模式:用实测角做比例修正(开环有稳态误差)
CART_GAIN = 0.6         # 笛卡尔模式:解算速率控制的增益
CART_STEP_MAX = 5.0     # 每步最多调整 5°
PHI_GAIN = 0.70         # 实测:命令 phi ≈ 0.7 × 目标方位角(固件映射非线性)
# IK 内部搜索上限(硬件限位 60/135/135);真实跟随会打折扣,靠闭环伺服补
THETA_CAP = (30.0, 30.0, 30.0)   # 实测:单段超过 ~30° 后基本不再跟随,逆解就限制在这块
SEG_LEN = 0.16          # PCC 每段长度(m)
BASE_Z = 0.1675         # 底座高度(m)


def clamp(name, v, table=LIMITS):
    lo, hi = table[name]
    try:
        v = float(v)
    except (TypeError, ValueError):
        v = 0.0
    return max(lo, min(hi, v))


# --------------------------------------------------------------------------- PCC 正解
def _mul(a, b):
    out = [0.0] * 16
    for r in range(4):
        for c in range(4):
            out[r * 4 + c] = sum(a[r * 4 + k] * b[k * 4 + c] for k in range(4))
    return out


def _T(x, y, z):
    return [1, 0, 0, x, 0, 1, 0, y, 0, 0, 1, z, 0, 0, 0, 1]


def _Ry(a):
    c, s = math.cos(a), math.sin(a)
    return [c, 0, s, 0, 0, 1, 0, 0, -s, 0, c, 0, 0, 0, 0, 1]


def _Rz(a):
    c, s = math.cos(a), math.sin(a)
    return [c, -s, 0, 0, s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]


def pcc_fk(theta_deg, phi_deg):
    """关节角(度) → (末端位置 [x,y,z] 米, [roll,pitch,yaw] 度)"""
    m = _T(0, 0, BASE_Z)
    for i in range(3):
        th = math.radians(theta_deg[i])
        ph = math.radians(phi_deg[i])
        m = _mul(m, _Rz(ph))
        m = _mul(m, _Ry(th / 2))
        m = _mul(m, _T(0, 0, SEG_LEN / 2))
        m = _mul(m, _Ry(th / 2))
        m = _mul(m, _T(0, 0, SEG_LEN / 2))
    pos = [m[3], m[7], m[11]]
    r20, r21, r22 = m[8], m[9], m[10]
    r00, r10, r02 = m[0], m[4], m[2]
    pitch = math.atan2(-r20, math.hypot(r00, r10))
    roll = math.atan2(r21, r22)
    yaw = math.atan2(r10, r00)
    rpy = [math.degrees(v) for v in (roll, pitch, yaw)]
    return pos, rpy


def pcc_ik(target_pos, init=(5.0, 10.0, 10.0)):
    """PCC 逆解(主机侧):末端位置 [x,y,z](米)→ (theta[3], phi) + 残差。

    三段共用弯曲平面 phi = atan2(y, x),在该平面内用 Levenberg-Marquardt
    解 theta1..3,目标 (r, z)。无解时返回误差最小的解,由调用方决定是否执行。
    """
    x, y, z = [float(v) for v in target_pos]
    rt, zt = math.hypot(x, y), z
    phi = math.degrees(math.atan2(y, x)) if rt > 1e-6 else 0.0

    def rz(th):
        p, _ = pcc_fk(th, [phi, phi, phi])
        return math.hypot(p[0], p[1]), p[2]

    def solve_from(start):
        th = list(start)
        lam, best = 1e-3, (float("inf"), list(th))
        for _ in range(80):
            r0, z0 = rz(th)
            er, ez = rt - r0, zt - z0
            e = math.hypot(er, ez)
            score = e + 2e-4 * sum((v / c) ** 2 for v, c in zip(th, THETA_CAP))
            if score < best[0]:
                best = (score, list(th))
            if e < 5e-4:
                break
            h = 0.5
            cols = []
            for i in range(3):
                t2 = list(th)
                t2[i] += h
                r1, z1 = rz(t2)
                cols.append(((r1 - r0) / h, (z1 - z0) / h))
            A = [[sum(cols[i][k] * cols[j][k] for k in range(2)) + (lam if i == j else 0)
                  for j in range(3)] for i in range(3)]
            g = [sum(cols[i][k] * (er, ez)[k] for k in range(2)) for i in range(3)]
            M = [A[i][:] + [g[i]] for i in range(3)]
            ok = True
            for i in range(3):
                p = max(range(i, 3), key=lambda r: abs(M[r][i]))
                if abs(M[p][i]) < 1e-12:
                    ok = False
                    break
                M[i], M[p] = M[p], M[i]
                for r in range(3):
                    if r != i:
                        f = M[r][i] / M[i][i]
                        for c in range(i, 4):
                            M[r][c] -= f * M[i][c]
            if not ok:
                break
            d = [M[i][3] / M[i][i] for i in range(3)]
            n = math.hypot(*d)
            if n > 10.0:
                d = [v * 10.0 / n for v in d]
            th = [min(lim, max(0.0, v + dd)) for v, dd, lim in zip(th, d, THETA_CAP)]
            lam = max(1e-6, lam * 0.7)
        return best

    _, th = min((solve_from(s) for s in (init, (20, 40, 40), (5, 90, 90))),
                key=lambda b: b[0])
    pos, rpy = pcc_fk(th, [phi, phi, phi])
    err = math.hypot(math.hypot(pos[0], pos[1]) - rt, pos[2] - zt)
    return {"theta": th, "phi": phi, "pos": pos, "rpy": rpy, "err_mm": err * 1000.0}


# --------------------------------------------------------------------------- 状态
def _solve3(A, b):
    """3x3 线性方程求解(高斯消元),奇异返回 None。"""
    M = [A[i][:] + [b[i]] for i in range(3)]
    for i in range(3):
        p = max(range(i, 3), key=lambda r: abs(M[r][i]))
        if abs(M[p][i]) < 1e-12:
            return None
        M[i], M[p] = M[p], M[i]
        for r in range(3):
            if r != i:
                f = M[r][i] / M[i][i]
                for c in range(i, 4):
                    M[r][c] -= f * M[i][c]
    return [M[i][3] / M[i][i] for i in range(3)]


def cart_servo_step(target, theta, phi, gain=CART_GAIN, step_max=CART_STEP_MAX, lam=0.02):
    """解算速率控制:在实测关节角处算 FK 雅可比,求一步关节增量以减小末端误差。

    返回 (新关节目标, 当前末端误差[米])。这一步让笛卡尔定位对"绳驱跟不上"免疫 ——
    关节怎么映射不精确都无所谓,只要末端位置在往目标收敛。
    """
    th = [min(l, max(0.0, v)) for v, l in zip(theta[:3], THETA_CAP)]
    ph = [phi] * 3
    p0, _ = pcc_fk(th, ph)
    e = [float(target[i]) - p0[i] for i in range(3)]
    n = math.sqrt(sum(v * v for v in e))
    if not math.isfinite(n):
        return th, n
    if n < 0.002:                       # 小于 2mm 就不再动
        return th, n
    if n > 0.05:                        # 单步最多修 50mm,防甩
        e = [v * 0.05 / n for v in e]
    h = 1.0
    cols = []
    for i in range(3):
        t2 = list(th)
        t2[i] += h
        p1, _ = pcc_fk(t2, ph)
        cols.append([(p1[k] - p0[k]) / h for k in range(3)])
    JJt = [[sum(cols[a][i] * cols[b][i] for i in range(3)) + (lam * lam if a == b else 0.0)
            for b in range(3)] for a in range(3)]
    z = _solve3(JJt, e)
    if z is None:
        return th, n
    dq = [sum(cols[i][k] * z[k] for k in range(3)) for i in range(3)]
    dq = [gain * max(-step_max, min(step_max, v)) for v in dq]
    return [min(l, max(0.0, v + d)) for v, d, l in zip(th, dq, THETA_CAP)], n


# --------------------------------------------------------------------------- 标定表
CALIB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "calib_table.json")
CALIB = {"mtime": None, "rows": []}


def load_calib():
    """读标定表(文件改了会自动重载)。rows: {cmd:[t1,t23,t23,phi], pos:[x,y,z], ...}"""
    try:
        st = os.stat(CALIB_PATH)
        if st.st_mtime != CALIB["mtime"]:
            with open(CALIB_PATH) as f:
                CALIB["rows"] = json.load(f).get("rows", [])
            CALIB["mtime"] = st.st_mtime
            print(f"[calib] loaded {len(CALIB['rows'])} rows", flush=True)
    except Exception as e:
        if CALIB["mtime"] is None:
            print(f"[calib] 无标定表({e}),用模型逆解", flush=True)
        CALIB["rows"] = []
        CALIB["mtime"] = None
    return CALIB["rows"]


def calib_lookup(target, k=4):
    """按末端位置在标定表里找最近的 k 个点,反距离加权给命令关节角。

    返回 (theta[3], phi, 最近点距离[m]) 或 None。
    """
    rows = load_calib()
    if not rows:
        return None
    ds = []
    for r in rows:
        p = r["pos"]
        ds.append((math.dist(target, p), r))
    ds.sort(key=lambda t: t[0])
    near = ds[:k]
    w = [1.0 / max(d, 1e-4) ** 2 for d, _ in near]
    sw = sum(w)
    t1 = sum(wi * r["cmd"][0] for wi, (_, r) in zip(w, near)) / sw
    t23 = sum(wi * r["cmd"][1] for wi, (_, r) in zip(w, near)) / sw
    phi = sum(wi * r["cmd"][3] for wi, (_, r) in zip(w, near)) / sw
    th = [min(60.0, max(0.0, t1)), min(135.0, max(0.0, t23)), min(135.0, max(0.0, t23))]
    return th, max(-70.0, min(70.0, phi)), near[0][0]


class ArmState:
    def __init__(self):
        self.lock = threading.Lock()
        self.mode = "joint"           # joint | cart
        self.theta = [0.0, 0.0, 0.0]
        self.phi = [0.0, 0.0, 0.0]
        self.pose = [0.0, 0.0, BASE_Z + 3 * SEG_LEN, 0.0, 0.0, 0.0]  # x,y,z,roll,pitch,yaw
        self.enable = False
        self.grip = 0.0
        self.paused = False
        self.measured = None          # ([t1,t2,t3], [p1,p2,p3])
        self.cmd_counts = Counter()
        self.rate = 0.0
        self.last_rx = 0.0
        self.backend = "?"
        self.error = ""
        self.ik = None                # 笛卡尔模式的逆解结果
        self.cart_engaged = False     # 切到笛卡尔后,只有真正拖 XYZ 才启动伺服(否则保持原姿态)
        self.cart_err = None          # 笛卡尔闭环的实测残差(mm)
        self.sent = ([0.0, 0.0, 0.0], [0.0, 0.0, 0.0])   # 实际流出的关节角(斜率限制后)
        self.meas_hist = deque(maxlen=40)                 # 最近实测(示教取平均用)
        self.trace = deque(maxlen=60000)                  # 高频记录 (t,a1,a2,a3,b1,b2,b3,grip),~50Hz×20min
        # 示教:busy/ok/name/err/msg 给页面看;passes 记录回放用了多少轮
        self.teach = {"busy": False, "ok": None, "name": None, "err": None,
                      "msg": "", "passes": 0}
        self.tag = None               # PhotonVision 推来的末端 tag 位姿(相机系)
        # 喂食监测:咬住食物时末端抖动(实测 0.2s 内均|Δ| 从基线 0.03° 升到 0.8-3.5°)
        self.feed = {"on": False, "armed": False, "energy": 0.0, "thr": 0.45,
                     "hold_s": 0.50, "released": 0, "last_release": None,
                     "last_energy": None, "msg": "未开启"}
        try:
            with open(FEED_CFG_PATH) as _f:
                _cfg = json.load(_f)
            self.feed["thr"] = max(0.05, min(3.0, float(_cfg.get("thr", self.feed["thr"]))))
            self.feed["hold_s"] = max(0.1, min(2.0, float(_cfg.get("hold_s", self.feed["hold_s"]))))
        except Exception:
            pass
        # 视觉抓取标定:食物像素 + offset → 夹爪目标像素(相机随动,目标点在画面里固定)
        self.calib = {"goal_u": None, "goal_v": None, "off_u": 0.0, "off_v": 0.0,
                      "last_u": None, "last_v": None}
        try:
            with open(CALIB_PATH) as _c:
                _d = json.load(_c)
            for _k in ("goal_u", "goal_v", "off_u", "off_v"):
                if _d.get(_k) is not None:
                    self.calib[_k] = float(_d[_k])
        except Exception:
            pass
        self._last_save = 0.0
        self._load_target()

    def _load_target(self):
        try:
            with open(TARGET_PATH) as f:
                d = json.load(f)
            th = d.get("theta") or []
            ph = d.get("phi") or []
            if len(th) == 3 and len(ph) == 3:
                self.theta = [min(l, max(0.0, float(v)))
                              for v, l in zip(th, (60.0, 135.0, 135.0))]
                self.phi = [float(ph[0])] * 3          # 三段偏转强制一致(旧文件可能不一致)
                print(f"[state] 恢复上次目标 θ={[round(v,1) for v in self.theta]} "
                      f"φ={[round(v,0) for v in self.phi]}", flush=True)
        except Exception:
            pass

    def _save_target(self):
        if time.time() - self._last_save < 2.0:
            return
        self._last_save = time.time()
        try:
            tmp = TARGET_PATH + ".tmp"
            with open(tmp, "w") as f:
                json.dump({"theta": [round(float(v), 2) for v in self.theta],
                           "phi": [round(float(v), 2) for v in self.phi]}, f)
            os.replace(tmp, TARGET_PATH)
        except Exception:
            pass

    # 当前真实关节角(优先实测)
    def _live_joints(self):
        src = self.measured or (self.theta, self.phi)
        return list(src[0]), list(src[1])

    def seed_pose_from_arm(self):
        """切到笛卡尔模式时,把位姿目标设成"当前实际位姿",避免第一帧大跳。"""
        th, ph = self._live_joints()
        pos, rpy = pcc_fk(th, ph)
        return [round(pos[0], 4), round(pos[1], 4), round(pos[2], 4),
                round(rpy[0], 1), round(rpy[1], 1), round(rpy[2], 1)]

    def set_target(self, data):
        with self.lock:
            # 笛卡尔(0x10/主机 IK)方案已放弃:模式恒为关节空间,收到的 mode/pose 一律忽略
            self.mode = "joint"
            self.cart_engaged = False
            if "theta" in data:
                for i in range(3):
                    self.theta[i] = clamp(f"theta{i+1}", data["theta"][i])
                self.ik = None
            if "phi" in data:
                # 三段偏转必须时刻一致:取"离当前值变化最大"的那一段(前端已联动,通常三者相同),
                # 三段一起写,避免某一段单独变化把它拆开。
                cur = self.phi[0]
                vals = [clamp("phi1", v) for v in list(data["phi"])[:3]]
                best = max(vals, key=lambda v: abs(((v - cur + 180.0) % 360.0) - 180.0))
                self.phi = [best] * 3
                self.ik = None
            if "enable" in data:
                self.enable = bool(data["enable"])
                # 重新夹住食物(enable False→True)时,自动重新武装喂食监测
                if self.enable and self.feed.get("on"):
                    self.feed["armed"] = True
                    self.feed["hit"] = 0
                    self.feed["msg"] = "监测中:咬住食物即自动松爪"
            if "grip" in data:
                self.grip = max(-3.15, min(3.15, float(data["grip"])))
            if "paused" in data:
                self.paused = bool(data["paused"])
            self._save_target()

    def _solve_ik(self):
        """按当前 pose 目标给出关节初值:默认模型逆解;置 A03_USE_CALIB=1 时优先查标定表。"""
        tgt = self.pose[:3]
        hit = calib_lookup(tgt) if os.environ.get("A03_USE_CALIB") == "1" else None
        if hit is not None:
            th, phi, dmin = hit
            pos, rpy = pcc_fk(th, [phi] * 3)
            self.ik = {"theta": th, "phi": phi, "pos": pos, "rpy": rpy,
                       "err_mm": dmin * 1000.0, "src": "calib"}
            self.theta = [min(lim, max(0.0, v)) for v, lim in zip(th, (60.0, 135.0, 135.0))]
            self.phi = [phi] * 3
            self.error = ("" if dmin < 0.05 else
                          f"目标离标定网格较远(最近点 {dmin * 1000:.0f} mm),精度会下降")
            return
        res = pcc_ik(tgt, init=tuple(min(60.0, max(0.0, v)) for v in self.theta))
        res["src"] = "ik"
        self.ik = res
        self.theta = [min(lim, max(0.0, v)) for v, lim in zip(res["theta"], (60.0, 135.0, 135.0))]
        # 实测:固件 phi 与实际方位角非线性(约 1.4 倍关系,±90° 后回绕),
        # 这里按经验系数缩放并限制在单调区间,超出的方位角精度会明显变差。
        # 变化速率由控制环的 SLEW_DEG_S 限制,目标突变不会瞬间甩臂。
        self.phi = [max(-60.0, min(60.0, res["phi"] * PHI_GAIN))] * 3
        if res["err_mm"] > 40.0:
            self.error = f"目标可能超出可达范围(模型最近点误差 {res['err_mm']:.0f} mm),仍按最近点执行"
        else:
            self.error = ""

    def snapshot(self):
        with self.lock:
            meas_pose = None
            if self.measured:
                pos, rpy = pcc_fk(self.measured[0], self.measured[1])
                meas_pose = {"pos": [round(v, 3) for v in pos],
                             "rpy": [round(v, 1) for v in rpy]}
            return {
                "mode": "joint",
                "cart_engaged": False,
                "theta": list(self.theta),
                "phi": list(self.phi),
                "pose": [round(v, 4) for v in pcc_fk(self.theta, self.phi)[0]] + [0.0, 0.0, 0.0],
                "enable": self.enable,
                "grip": self.grip,
                "paused": self.paused,
                "measured": None if self.measured is None else {
                    "theta": list(self.measured[0]), "phi": list(self.measured[1])},
                "measured_pose": meas_pose,
                "ik": None if self.ik is None else {
                    "theta": [round(v, 1) for v in self.ik["theta"]],
                    "phi": round(self.ik["phi"], 1),
                    "pos": [round(v, 3) for v in self.ik["pos"]],
                    "err_mm": round(self.ik["err_mm"], 1),
                    "src": self.ik.get("src", "ik")},
                "cart_err_mm": None if self.cart_err is None else round(self.cart_err, 1),
                "feed": {"on": self.feed["on"], "armed": self.feed["armed"],
                         "energy": self.feed["energy"], "thr": self.feed["thr"],
                         "hold_s": self.feed["hold_s"],
                         "released": self.feed.get("released", 0),
                         "last_energy": self.feed.get("last_energy"),
                         "since_release": None if not self.feed.get("last_release")
                         else round(time.time() - self.feed["last_release"], 1),
                         "msg": self.feed.get("msg", "")},
                "cam": {"on": CAM["on"],
                        "ok": CAM["jpeg"] is not None and (time.time() - CAM["t"]) < 3.0,
                        "age": None if not CAM["t"] else round(time.time() - CAM["t"], 1),
                        "err": CAM["err"]},
                "calib": dict(self.calib),
                "sent": {"theta": [round(v, 1) for v in self.sent[0]],
                         "phi": [round(v, 1) for v in self.sent[1]]},
                "rate": round(self.rate, 1),
                "cmd_counts": {f"0x{k:02X}": v for k, v in sorted(self.cmd_counts.items())},
                "age": round(time.time() - self.last_rx, 2) if self.last_rx else None,
                "limits": LIMITS,
                "pose_limits": POSE_LIMITS,
                "pub_hz": PUB_HZ,
                "backend": self.backend,
                "error": self.error,
                "teach": dict(self.teach, **{
                    "poses": teach_load(),
                    "presets": TEACH_PRESETS,
                    "labels": TEACH_LABELS,
                    "cycle": list(TEACH_CYCLE),
                }),
                "tag": None if self.tag is None else {
                    "pose": self.tag["pose"],
                    "quat": self.tag["quat"],
                    "age": round(time.time() - self.tag["t"], 2),
                },
            }


STATE = ArmState()


# --------------------------------------------------------------------------- 直连串口
BY_ID = ("/dev/serial/by-id/"
         "usb-STMicroelectronics_STM32_Virtual_ComPort_384F31613036-if00")


def resolve_port(port):
    """优先用 by-id 稳定路径;设备重新枚举后 by-id 可能暂时缺失,退回 ttyACM*。"""
    if os.path.exists(port):
        return port
    if os.path.exists(BY_ID):
        return BY_ID
    import glob
    cands = sorted(glob.glob("/dev/ttyACM*"))
    return cands[0] if cands else BY_ID


class DirectArm:
    """50 Hz 发命令帧(0x01 关节 / 0x10 笛卡尔),解析 0x38 反馈;断线自动重连。"""

    def __init__(self, port="/dev/ttyACM0", baud=115200):
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        import a03                                  # ~/a03/a03.py
        self._a03 = a03
        self.baud = baud
        self.port = resolve_port(port)
        self.arm = None
        self._stop = threading.Event()
        self._t0 = time.time()
        self._n0 = 0
        self._rate = 0.0
        self._last_n = -1
        self._last_n_t = time.time()
        self._next_reopen = 0.0
        self._qint = [0.0, 0.0, 0.0]        # 关节积分修正量(笛卡尔模式)
        self._last_target = None
        self._feed_buf = deque(maxlen=10)   # 喂食检测:最近 0.2s 关节实测(50Hz)
        STATE.backend = f"direct {self.port}"
        self._open()
        self._loop_thread = threading.Thread(target=self._loop, daemon=True)
        self._loop_thread.start()
        threading.Thread(target=self._watchdog, daemon=True).start()

    def _watchdog(self):
        """控制线程万一异常退出,5 秒内自动拉起,不让网页停在 0 帧。"""
        while not self._stop.is_set():
            time.sleep(5)
            if not self._loop_thread.is_alive():
                print("[watchdog] 控制线程已退出,重启", flush=True)
                with STATE.lock:
                    STATE.error = "控制线程异常,已重启"
                self._loop_thread = threading.Thread(target=self._loop, daemon=True)
                self._loop_thread.start()

    def _open(self):
        try:
            self.arm = self._a03.A03(self.port, self.baud)
            with STATE.lock:
                STATE.backend = f"direct {self.port}"
                STATE.error = ""
            self._last_n, self._last_n_t = -1, time.time()
            print(f"[serial] opened {self.port}", flush=True)
        except Exception as e:
            self.arm = None
            with STATE.lock:
                STATE.error = f"串口未连接({self.port}): {e}"

    def _reopen(self):
        if time.time() < self._next_reopen:
            return
        self._next_reopen = time.time() + 3.0
        if self.arm is not None:
            try:
                self.arm.close()
            except Exception:
                pass
            self.arm = None
        self.port = resolve_port(self.port)
        self._open()

    def _loop(self):
        dt = 1.0 / PUB_HZ
        while not self._stop.is_set():
            if self.arm is None:                 # 串口没插/枚举失败:持续重试,网页照常可访问
                self._reopen()
                time.sleep(0.5)
                continue
            arm = self.arm                        # 本拍固定引用:重连把 self.arm 置空也不会崩
            with STATE.lock:
                paused, en = STATE.paused, STATE.enable
                tgt_th, tgt_ph = list(STATE.theta), list(STATE.phi)
                cur_th, cur_ph = list(STATE.sent[0]), list(STATE.sent[1])
                meas = STATE.measured
            now = time.time()
            if meas and all(abs(v) < 90.0 for v in meas[0]):
                # 开环有稳态误差,用实测角做比例修正
                tgt_th = [min(lim, max(0.0, t + KP_TRACK * (t - m)))
                          for t, m, lim in zip(tgt_th, meas[0], (60.0, 135.0, 135.0))]
            step = SLEW_DEG_S * dt
            cur_th = [min(lim, max(0.0, c + max(-step, min(step, t - c))))
                      for c, t, lim in zip(cur_th, tgt_th, (60.0, 135.0, 135.0))]
            new_ph = []
            d = (tgt_ph[0] - cur_ph[0] + 180.0) % 360.0 - 180.0      # 走最短角路径
            v = cur_ph[0] + max(-step, min(step, d))
            cur_ph = [v, v, v]                                        # 三段偏转始终一致
            with STATE.lock:
                STATE.sent = (cur_th, cur_ph)
            if not paused:
                try:
                    arm.send_joint(cur_th[0], cur_ph[0], cur_th[1], cur_ph[1],
                                   cur_th[2], cur_ph[2], enable=en)
                except Exception as e:                        # 端口被拔/写失败
                    with STATE.lock:
                        STATE.error = f"serial write: {e}"
                    self._reopen()
                    time.sleep(dt)
                    continue
            n_now = arm.n_frames
            if n_now != self._last_n:
                self._last_n, self._last_n_t = n_now, now
            elif now - self._last_n_t > 2.5:                  # 反馈停了 → 重连
                self._last_n_t = now
                self._reopen()
            if now - self._t0 >= 1.0:
                n = arm.n_frames
                self._rate = (n - self._n0) / (now - self._t0)
                self._n0, self._t0 = n, now
            fb = arm.latest
            with STATE.lock:
                if fb is not None:
                    j = fb.joints
                    STATE.measured = ([j["a1"], j["a2"], j["a3"]],
                                      [j["b1"], j["b2"], j["b3"]])
                    STATE.meas_hist.append((list(STATE.measured[0]), list(STATE.measured[1])))
                    STATE.trace.append((now, j["a1"], j["a2"], j["a3"],
                                        j["b1"], j["b2"], j["b3"], j["grip"]))
                    STATE.last_rx = fb.t
                STATE.rate = self._rate
                STATE.cmd_counts[0x38] = arm.n_frames
            if STATE.feed["on"] and fb is not None:
                self._feed_watch(fb, now)
            time.sleep(dt)

    def _feed_watch(self, fb, now):
        """咬合检测:0.2s 窗内各通道均|Δ| 的最大值(度)。基线 ~0.03,咬住 0.5-3.5。

        实测数据(48Hz 录制):基线 p95=0.15 / 咬合 p50=0.82,阈值 0.30 零误报。
        触发后松开夹爪(enable=False)并解除武装,等操作员重新点开。
        """
        j = fb.joints
        self._feed_buf.append([j["a1"], j["a2"], j["a3"], j["b1"], j["b2"], j["b3"]])
        b = self._feed_buf
        if len(b) < 5:
            return
        e = 0.0
        for c in range(6):
            e = max(e, sum(abs(b[i][c] - b[i - 1][c]) for i in range(1, len(b))) / (len(b) - 1))
        with STATE.lock:
            f = STATE.feed
            f["energy"] = round(e, 3)
            if not (f["armed"] and STATE.enable and not STATE.paused):
                return
            f["hit"] = f.get("hit", 0) + 1 if e > f["thr"] else 0
            if f["hit"] >= max(3, int(f["hold_s"] * PUB_HZ)):
                STATE.enable = False          # 松开夹爪
                STATE.grip = 0.0
                f.update(armed=False, hit=0, released=f.get("released", 0) + 1,
                         last_release=time.time(), last_energy=round(e, 3),
                         msg="检测到咬合(%.2f°),已松开夹爪" % e)
                print("[feed] 检测到咬合 energy=%.2f > %.2f,松开夹爪" % (e, f["thr"]), flush=True)

    def status(self):
        with STATE.lock:
            return {"port": self.port, "mode": STATE.mode,
                    "frames": self.arm.n_frames if self.arm else 0}

    def close(self):
        self._stop.set()
        if self.arm is not None:
            self.arm.close()


# --------------------------------------------------------------------------- ROS 话题
class RosArm:
    def __init__(self):
        try:
            import rclpy
            from rclpy.node import Node
            from qingyu_api.msg import QingyuCommand
            from std_msgs.msg import ByteMultiArray
        except ImportError:                    # 没 source ROS 环境 → 重进一次
            if os.environ.get("A03_ENV_READY") != "1":
                import shlex
                cmd = ("source /opt/ros/humble/setup.bash && "
                       "source /opt/qinyu_mechanical_arm_api/install/setup.bash && "
                       "A03_ENV_READY=1 exec python3 "
                       + shlex.quote(os.path.abspath(__file__)) + " "
                       + " ".join(shlex.quote(x) for x in sys.argv[1:]))
                os.execvp("bash", ["bash", "-c", cmd])
            raise

        self.rclpy = rclpy
        rclpy.init()
        self.node = Node("a03_web")
        self.pub = self.node.create_publisher(QingyuCommand, "/qingyu_api", 10)
        self.node.create_subscription(ByteMultiArray, "/qingyu_api/raw_feedback", self._sub, 50)
        self.node.create_timer(1.0 / PUB_HZ, self._tick)
        self._QingyuCommand = QingyuCommand
        STATE.backend = "ros /qingyu_api"
        threading.Thread(target=rclpy.spin, args=(self.node,), daemon=True).start()

    def _tick(self):
        with STATE.lock:
            if STATE.paused:
                return
            m = self._QingyuCommand()
            # 固件实测不响应 0x10 原始帧,笛卡尔同样走主机侧逆解 + 0x01 关节帧
            m.cmd_mode = 0x01
            m.theta1, m.theta2, m.theta3 = STATE.theta
            m.phi1, m.phi2, m.phi3 = STATE.phi
            m.enable = STATE.enable
            if STATE.enable:
                m.gripper_mode = 1
                m.gripper_angle = STATE.grip
        self.pub.publish(m)

    def _sub(self, msg):
        data = msg.data
        raw = bytes(data) if isinstance(data, (bytes, bytearray)) else b"".join(
            x if isinstance(x, (bytes, bytearray)) else bytes([x]) for x in data)
        if not raw:
            return
        cmd = raw[0]
        with STATE.lock:
            STATE.cmd_counts[cmd] += 1
            STATE.last_rx = time.time()
            if cmd == 0x38 and len(raw) >= 1 + 18:
                p = raw[1:]
                v = [int.from_bytes(p[4 + 2 * k: 6 + 2 * k], "big", signed=True)
                     for k in range(7)]
                d = [x / 100.0 for x in v[:6]]
                STATE.measured = (d[0::2], d[1::2])
                STATE.meas_hist.append((list(d[0::2]), list(d[1::2])))

    def status(self):
        with STATE.lock:
            return {"counts": {f"0x{k:02X}": v for k, v in self.cmd_counts.items()},
                    "mode": STATE.mode}

    def close(self):
        try:
            self.node.destroy_node()
            self.rclpy.shutdown()
        except Exception:
            pass


# --------------------------------------------------------------------------- 示教位姿
TEACH_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "teach_poses.json")
TEACH_LABELS = {"grab": "抓取食物", "plate": "盘子", "mouth": "喂到嘴边"}
TEACH_CYCLE = ("grab", "plate", "mouth")
# 预设关节角:还没记录过时,点一下先按这组命令走过去,再把实测值记成示教点
TEACH_PRESETS = {"plate": {"label": "盘子", "theta": [23.0, 33.5, 33.5],
                           "phi": [-93.0, -93.0, -93.0]}}   # 三段偏转必须一致
SETTLE_QUIET = 1.5     # 判定"稳住"需要的平稳时长(秒)
SETTLE_EPS = 0.4       # 平稳期内允许的最大抖动(度)
SETTLE_MIN = 4.0       # 最少等这么久:臂会粘滑式慢爬,中途平台期很容易骗过判定
SETTLE_MAX = 32.0      # 单次等稳定的上限(秒)
TEACH_PASSES = 3       # 1 次"按记录的命令重放" + 最多 2 次修正
TEACH_TOL = 2.0        # 到位阈值(度):θ1 有 2° 左右死区,定太紧永远"不收敛"
CORR_MAX = 20.0        # 修正量上限(度)
TEACH_GAIN = 0.6


def teach_load():
    try:
        with open(TEACH_PATH) as f:
            return json.load(f).get("poses", {})
    except Exception:
        return {}


def teach_store(poses):
    d = os.path.dirname(TEACH_PATH)
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    tmp = TEACH_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"poses": poses}, f, ensure_ascii=False, indent=1)
    os.replace(tmp, TEACH_PATH)


def _teach_msg(msg):
    with STATE.lock:
        STATE.teach["msg"] = msg
    print("[teach] " + msg, flush=True)


def teach_save(name, label=None):
    """把"当前实测姿态"记成示教点,同时记住产生它的命令值(回放就按这个来)。"""
    with STATE.lock:
        hist = list(STATE.meas_hist)[-8:]
        cmd_th = list(STATE.theta)
        cmd_ph = list(STATE.phi)
        age = time.time() - STATE.last_rx if STATE.last_rx else None
    if not hist or age is None or age > 1.5:
        raise RuntimeError("没有 0x38 反馈(检查机械臂 12V / USB),记不了")
    th = [sum(s[0][i] for s in hist) / len(hist) for i in range(3)]
    ph = [sum(s[1][i] for s in hist) / len(hist) for i in range(3)]
    pos, rpy = pcc_fk(th, ph)
    poses = teach_load()
    poses[name] = {
        "label": label or TEACH_LABELS.get(name, name),
        "theta": [round(v, 2) for v in th],
        "phi": [round(v, 2) for v in ph],
        "cmd_theta": [round(float(v), 2) for v in cmd_th],
        "cmd_phi": [round(float(v), 2) for v in cmd_ph],
        "pos": [round(v, 4) for v in pos],
        "rpy": [round(v, 1) for v in rpy],
        "n": len(hist),
        "ts": time.strftime("%m-%d %H:%M:%S"),
    }
    teach_store(poses)
    return poses[name]


def _wait_settle(max_wait=SETTLE_MAX, quiet=SETTLE_QUIET, eps=SETTLE_EPS, min_wait=SETTLE_MIN):
    """等反馈稳下来:至少 min_wait 秒,且连续 quiet 秒内各关节变化都 < eps 度。"""
    t0 = time.time()
    hist = []
    th = ph = None
    while time.time() - t0 < max_wait:
        with STATE.lock:
            m = STATE.measured
            age = (time.time() - STATE.last_rx) if STATE.last_rx else 99.0
        if m is None or age > 1.5:
            time.sleep(0.2)
            continue
        th, ph = list(m[0]), list(m[1])
        now = time.time()
        hist.append((now, th))
        hist = [h for h in hist if now - h[0] <= quiet]
        if now - t0 >= min_wait and len(hist) >= 3:
            spread = max(abs(h[1][i] - hist[0][1][i]) for h in hist for i in range(3))
            if spread <= eps:
                return th, ph, True
        time.sleep(0.15)
    return th, ph, False


def _set_target(th, ph):
    with STATE.lock:
        STATE.mode = "joint"
        STATE.theta = [min(l, max(0.0, float(v))) for v, l in zip(th, (60.0, 135.0, 135.0))]
        STATE.phi = [max(-180.0, min(180.0, float(ph[0])))] * 3   # 三段偏转一致
        STATE.paused = False
        STATE._save_target()


def teach_arrive(name, theta=None, phi=None):
    """按给定关节角走过去,稳住后记成示教点(预设首次使用走这条)。"""
    pre = TEACH_PRESETS.get(name, {})
    th = theta if theta is not None else pre.get("theta")
    ph = phi if phi is not None else pre.get("phi")
    if th is None or ph is None:
        raise RuntimeError("这个位置没有预设关节角,请先把臂摆过去再点「记录当前位置」")
    _teach_msg(f"下发预设 θ={[round(float(v), 1) for v in th]} φ={[round(float(v), 0) for v in ph]},等它稳住…")
    _set_target(th, ph)
    _wait_settle()
    p = teach_save(name, label=pre.get("label"))
    _teach_msg(f"已到「{p['label']}」:实测 θ={p['theta']} φ={p['phi']}")
    return {"name": name, "ok": True, "passes": 1, "err": [0, 0, 0], "saved": p}


def teach_run(name):
    """一键到达:按记录时的命令重放,再最多两次小幅修正(等稳住才判定)。"""
    poses = teach_load()
    p = poses.get(name)
    if p is None:
        return teach_arrive(name)
    rec_th = [float(v) for v in p["theta"]]
    cmd_th = [min(l, max(0.0, float(v))) for v, l in
              zip(p.get("cmd_theta") or rec_th, (60.0, 135.0, 135.0))]
    cmd_ph = [max(-180.0, min(180.0, float(v))) for v in (p.get("cmd_phi") or p["phi"])]
    tgt = list(cmd_th)
    _teach_msg(f"→「{p.get('label', name)}」重放命令 θ={[round(v,1) for v in cmd_th]}")
    _set_target(tgt, cmd_ph)
    res = {"name": name, "ok": False, "passes": 0, "err": None,
           "target": [round(v, 1) for v in tgt]}
    for i in range(TEACH_PASSES):
        th, ph, stable = _wait_settle()
        if th is None:
            res["err"] = "无反馈"
            break
        e = [r - m for r, m in zip(rec_th, th)]
        res.update(passes=i + 1, err=[round(v, 2) for v in e], settled=stable)
        with STATE.lock:
            STATE.teach["passes"] = i + 1
            STATE.teach["err"] = res["err"]
        if stable and max(abs(v) for v in e) <= TEACH_TOL:
            res["ok"] = True
            break
        if i == TEACH_PASSES - 1:
            break
        tgt = [min(l, max(0.0, c + max(-CORR_MAX, min(CORR_MAX, TEACH_GAIN * ee))))
               for c, ee, l in zip(cmd_th, e, (60.0, 135.0, 135.0))]
        res["target"] = [round(v, 1) for v in tgt]
        _set_target(tgt, cmd_ph)
    if res["ok"]:
        poses = teach_load()
        if name in poses:
            poses[name]["target"] = res["target"]
            teach_store(poses)
    return res


def teach_toggle_name():
    poses = teach_load()
    have = [n for n in TEACH_CYCLE if n in poses]
    if len(have) < 2:
        raise RuntimeError("至少要有两个位置记录过才能切换(现在有:%s)"
                           % (", ".join(have) or "无"))
    with STATE.lock:
        m = STATE.measured
        th = list(m[0]) if m else None
    cur = None
    if th is not None:
        best = None
        for n in have:
            q = poses[n]["theta"]
            d = sum(abs(a - b) for a, b in zip(q, th))
            if best is None or d < best[0]:
                best = (d, n)
        cur = best[1]
    return have[(have.index(cur) + 1) % len(have)] if cur in have else have[0]


_TEACH_LOCK = threading.Lock()
_TEACH_THREAD = {"t": None}


def teach_start(fn, *a, **kw):
    """跑示教动作(会阻塞几十秒),开线程,页面轮询 /api/state 看进度。"""
    with _TEACH_LOCK:
        t = _TEACH_THREAD["t"]
        if t is not None and t.is_alive():
            return False

        def wrap():
            with STATE.lock:
                STATE.teach.update(busy=True, ok=None, err=None, passes=0, msg="执行中…")
            try:
                r = fn(*a, **kw)
                with STATE.lock:
                    STATE.teach.update(busy=False, ok=bool(r.get("ok", True)),
                                       name=r.get("name"), err=r.get("err"), passes=r.get("passes", 0))
            except Exception as e:
                _teach_msg(f"出错: {e}")
                with STATE.lock:
                    STATE.teach.update(busy=False, ok=False, err=str(e))

        th = threading.Thread(target=wrap, daemon=True)
        _TEACH_THREAD["t"] = th
        th.start()
        return True


# --------------------------------------------------------------------------- HTTP
INDEX_HTML = b""
BACKEND = None

# ---- 末端相机:一个 ffmpeg 常驻读 MJPEG,保留最新一帧,供 /api/snap 与 /api/stream
CAM = {"jpeg": None, "t": 0.0, "err": "", "lock": threading.Lock(), "on": False}


def _cam_loop(dev, size="1280x720", fps=30):
    CAM["on"] = True
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "v4l2",
           "-input_format", "mjpeg", "-video_size", size, "-framerate", str(fps),
           "-i", dev, "-c:v", "copy", "-f", "mjpeg", "-"]
    while True:
        try:
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            buf = b""
            while True:
                chunk = p.stdout.read(8192)
                if not chunk:
                    break
                buf += chunk
                while True:
                    s = buf.find(b"\xff\xd8")
                    if s < 0:
                        buf = b""
                        break
                    e = buf.find(b"\xff\xd9", s + 2)
                    if e < 0:
                        buf = buf[s:]
                        break
                    jpg = buf[s:e + 2]
                    buf = buf[e + 2:]
                    with CAM["lock"]:
                        CAM["jpeg"] = jpg
                        CAM["t"] = time.time()
                        CAM["err"] = ""
            CAM["err"] = "ffmpeg 退出"
        except Exception as e:
            CAM["err"] = str(e)
        time.sleep(1.0)


def start_camera():
    dev = os.environ.get("A03_CAM", "/dev/video1")
    threading.Thread(target=_cam_loop, args=(dev,), daemon=True).start()
    return dev


class Handler(BaseHTTPRequestHandler):
    server_version = "A03Web/1.2"

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            self._send(200, INDEX_HTML or b"<h1>index.html missing</h1>",
                       "text/html; charset=utf-8")
        elif path == "/api/state":
            self._send(200, json.dumps(STATE.snapshot()).encode())
        elif path == "/api/status":
            self._send(200, json.dumps(BACKEND.status() if BACKEND else {}).encode())
        elif path == "/api/snap":
            # 末端相机抓一帧(来自常驻采集线程的最新帧)
            with CAM["lock"]:
                jpg, t, err = CAM["jpeg"], CAM["t"], CAM["err"]
            if not jpg or time.time() - t > 3.0:
                self._send(503, json.dumps({"ok": False, "error": err or "相机没有帧(被其他程序占用?)"},
                                           ensure_ascii=False).encode())
            else:
                self._send(200, jpg, "image/jpeg")
        elif path == "/api/stream":
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                while True:
                    with CAM["lock"]:
                        jpg = CAM["jpeg"]
                    if jpg:
                        self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                         + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
                        self.wfile.flush()
                    time.sleep(0.1)
            except Exception:
                return
        elif path == "/api/trace":
            ms = 60000.0
            for kv in self.path.partition("?")[2].split("&"):
                if kv.startswith("ms="):
                    try:
                        ms = float(kv[3:])
                    except ValueError:
                        pass
            now = time.time()
            with STATE.lock:
                rows = [r for r in STATE.trace if r[0] >= now - ms / 1000.0]
            self._send(200, json.dumps({
                "fs": round(STATE.rate, 1), "n": len(rows),
                "rows": [[round(r[0], 3)] + [round(v, 3) for v in r[1:7]] + [int(r[7])]
                         for r in rows]}).encode())
        else:
            self._send(404, b'{"error":"not found"}')

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            self._send(400, b'{"error":"bad json"}')
            return
        if self.path == "/api/calib":
            with STATE.lock:
                for k in ("goal_u", "goal_v", "off_u", "off_v", "last_u", "last_v"):
                    if k in body and body[k] is not None:
                        STATE.calib[k] = round(float(body[k]), 1)
                try:
                    with open(CALIB_PATH, "w") as fp:
                        json.dump({k: STATE.calib[k] for k in ("goal_u", "goal_v", "off_u", "off_v")}, fp)
                except Exception:
                    pass
                out = dict(STATE.calib)
            self._send(200, json.dumps(out, ensure_ascii=False).encode())
            return
        if self.path == "/api/feed":
            with STATE.lock:
                f = STATE.feed
                if "thr" in body:
                    f["thr"] = round(max(0.05, min(3.0, float(body["thr"]))), 2)
                if "hold_s" in body:
                    f["hold_s"] = round(max(0.1, min(2.0, float(body["hold_s"]))), 2)
                if "thr" in body or "hold_s" in body:
                    try:
                        with open(FEED_CFG_PATH, "w") as fp:
                            json.dump({"thr": f["thr"], "hold_s": f["hold_s"]}, fp)
                    except Exception:
                        pass
                if "on" in body:
                    f["on"] = bool(body["on"])
                    f["armed"] = bool(body["on"])
                    f["hit"] = 0
                    f["msg"] = "监测中:咬住食物即自动松爪" if body["on"] else "已关闭"
                    if not body["on"]:
                        f["energy"] = 0.0
            self._send(200, json.dumps(STATE.snapshot()["feed"], ensure_ascii=False).encode())
            return
        if self.path == "/api/trace/clear":
            with STATE.lock:
                STATE.trace.clear()
            self._send(200, b'{"ok":true}')
            return
        if self.path == "/api/teach/save":
            try:
                p = teach_save(body.get("name", "grab"), label=body.get("label"))
                self._send(200, json.dumps({"ok": True, "pose": p},
                                           ensure_ascii=False).encode())
            except Exception as e:
                self._send(500, json.dumps({"ok": False, "error": str(e)},
                                           ensure_ascii=False).encode())
            return
        if self.path == "/api/teach/goto":
            started = teach_start(teach_run, body.get("name", "plate"))
            self._send(200, json.dumps({"ok": started, "started": started}).encode())
            return
        if self.path == "/api/teach/toggle":
            try:
                name = teach_toggle_name()
            except Exception as e:
                self._send(500, json.dumps({"ok": False, "error": str(e)},
                                           ensure_ascii=False).encode())
                return
            started = teach_start(teach_run, name)
            self._send(200, json.dumps({"ok": started, "started": started, "name": name}).encode())
            return
        if self.path == "/api/teach/preset":
            started = teach_start(teach_arrive, body.get("name", "plate"),
                                  body.get("theta"), body.get("phi"))
            self._send(200, json.dumps({"ok": started, "started": started}).encode())
            return
        if self.path == "/api/teach/delete":
            poses = teach_load()
            poses.pop(body.get("name", ""), None)
            teach_store(poses)
            self._send(200, json.dumps({"ok": True, "poses": poses},
                                       ensure_ascii=False).encode())
            return
        if self.path == "/api/set":
            STATE.set_target(body)
        elif self.path == "/api/mode":
            STATE.set_target({"mode": body.get("mode", "joint")})
        elif self.path == "/api/zero":
            STATE.set_target({"mode": "joint", "theta": [0, 0, 0], "phi": [0, 0, 0],
                              "paused": False})
        elif self.path == "/api/pause":
            STATE.set_target({"paused": bool(body.get("paused", True))})
        elif self.path == "/api/tag":
            # PhotonVision 桥推来的末端 tag 位姿(相机坐标系,mm)
            with STATE.lock:
                STATE.tag = {"pose": body.get("tag_in_cam_mm"),
                             "quat": body.get("quat_wxyz"),
                             "latency": body.get("latency_ms"),
                             "t": time.time()}
        else:
            self._send(404, b'{"error":"not found"}')
            return
        self._send(200, json.dumps(STATE.snapshot()).encode())


def main():
    global INDEX_HTML, BACKEND
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--backend", choices=["auto", "direct", "ros"], default="auto")
    ap.add_argument("--serial", default="/dev/ttyACM0")
    ap.add_argument("--baud", type=int, default=115200)
    args = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    idx = os.path.join(here, "index.html")
    if os.path.exists(idx):
        INDEX_HTML = open(idx, "rb").read()

    order = {"auto": ["direct", "ros"], "direct": ["direct"], "ros": ["ros"]}[args.backend]
    errs = []
    for kind in order:
        try:
            BACKEND = DirectArm(args.serial, args.baud) if kind == "direct" else RosArm()
            break
        except Exception as e:                    # 串口被占 / 没有 rclpy → 换下一个
            errs.append(f"{kind}: {e}")
    if BACKEND is None:
        STATE.error = "; ".join(errs)
        print("后端启动失败:", STATE.error, flush=True)
        sys.exit(2)
    if errs:
        STATE.error = "; ".join(errs)
    dev = start_camera()
    print(f"[cam] 末端相机 {dev} 采集中(/api/snap, /api/stream)", flush=True)
    print(f"A03 web controller [{STATE.backend}]: http://{args.host}:{args.port}  (Ctrl+C 停)",
          flush=True)

    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        BACKEND.close()


if __name__ == "__main__":
    main()