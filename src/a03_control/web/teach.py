#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A03 柔性臂 · 示教(记录两个位姿 + 一键切换)

不修改板端代码,通过 S100 上已在运行的 web 控制器收发:
    GET  /api/state      实测关节角(0x38 反馈)
    POST /api/set        关节目标 {"mode":"joint","theta":[..],"phi":[..]}

命令:
    /usr/bin/python3 teach.py serve              # 本机网页 http://127.0.0.1:8010
    /usr/bin/python3 teach.py record grab        # 把当前实测姿态记成"抓取食物"
    /usr/bin/python3 teach.py record mouth       # 记成"喂到嘴边"
    /usr/bin/python3 teach.py goto grab|mouth    # 收敛回放(闭环微调)
    /usr/bin/python3 teach.py toggle             # 在两个位置间切换
    /usr/bin/python3 teach.py list
    /usr/bin/python3 teach.py jog 20 30 30 0 0 0 # 直接给 θ1..θ3 φ1..φ3

环境变量:A03_BOARD(默认 http://192.168.77.1:8000)、A03_POSES(默认 ~/a03/teach_poses.json)
"""
import json
import math
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, urlopen

BOARD = os.environ.get("A03_BOARD", "http://192.168.77.1:8000").rstrip("/")
HERE = os.path.dirname(os.path.abspath(__file__))
POSES_PATH = os.environ.get("A03_POSES",
                            os.path.abspath(os.path.join(HERE, "..", "teach_poses.json")))

LIM_TH = (60.0, 135.0, 135.0)
LIM_PH = 180.0
PAIR = ("grab", "mouth")
CYCLE = ("grab", "plate", "mouth")       # ⇄ 切换按这个顺序跳过没记录的
LABELS = {"grab": "抓取食物", "plate": "盘子", "mouth": "喂到嘴边"}
# 预设关节位(用户给的"盘子"位置):一键下发这组命令,稳住后把它记成示教点
PRESETS = {"plate": {"label": "盘子", "theta": [23.0, 33.5, 33.5],
                     "phi": [-93.0, -93.0, -93.0]}}   # 三段偏转必须一致
REC_HZ = 20.0          # 记录时取平均的采样率
SERVO_HZ = 8.0         # 回放闭环修正频率
SERVO_GAIN = 0.6       # 每次修正目标的比例
SERVO_TOL = 2.0        # 收敛阈值(度):θ1 有 2° 左右死区,定太紧永远"不收敛"
CORR_MAX = 20.0        # 允许在记录命令上叠加的最大修正(度)
SERVO_PASSES = 3       # 最多 1 次按命令 + 2 次修正(再纠只会越纠越偏)
SETTLE_QUIET = 1.5     # 判定"稳住"需要的平稳时长(秒)
SETTLE_EPS = 0.4       # 平稳期内允许的最大抖动(度)
SETTLE_MAX = 32.0      # 单次等稳定的上限(秒):这个臂会粘滑式慢爬 20 多秒

try:                                    # 复用 a03_web 里的 PCC 正解,只为显示末端位置
    sys.path.insert(0, HERE)
    from a03_web import pcc_fk
except Exception:                        # 单独拷走本文件时退化成占位
    def pcc_fk(theta, phi):
        return [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]


# --------------------------------------------------------------------------- 板子
def _req(path, body=None, timeout=3.0):
    data = None if body is None else json.dumps(body).encode()
    hdr = {"Content-Type": "application/json"} if data is not None else {}
    req = Request(BOARD + path, data=data, headers=hdr)
    with urlopen(req, timeout=timeout) as r:
        raw = r.read()
    return json.loads(raw or b"{}")


def board_state():
    return _req("/api/state")


def board_set(body):
    return _req("/api/set", body)


def _meas(st):
    """取实测关节角,反馈过期就报错(避免把"没上电"当成"到位")。"""
    m = st.get("measured")
    age, rate = st.get("age"), st.get("rate") or 0.0
    if not m or age is None or age > 1.5 or rate < 20:
        raise RuntimeError(f"板子没有 0x38 反馈(age={age}, rate={rate}),先确认机械臂 12V/USB 上电")
    return [float(v) for v in m["theta"]], [float(v) for v in m["phi"]]


# --------------------------------------------------------------------------- 位姿文件
def poses_load():
    try:
        with open(POSES_PATH) as f:
            return json.load(f).get("poses", {})
    except Exception:
        return {}


def poses_store(poses):
    d = os.path.dirname(POSES_PATH)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = POSES_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"poses": poses}, f, ensure_ascii=False, indent=1)
    os.replace(tmp, POSES_PATH)


# --------------------------------------------------------------------------- 记录
def record(name, label=None, grip=None, enable=None):
    """把当前"实测"姿态存成一条示教点(多帧平均,抹掉反馈抖动)。"""
    _meas(board_state())
    samples = []
    t0 = time.time()
    while time.time() - t0 < 0.4:
        th, ph = _meas(board_state())
        samples.append((th, ph))
        time.sleep(1.0 / REC_HZ)
    th = [sum(s[0][i] for s in samples) / len(samples) for i in range(3)]
    ph = [sum(s[1][i] for s in samples) / len(samples) for i in range(3)]
    pos, rpy = pcc_fk(th, ph)
    st = board_state()
    cmd_th = [float(v) for v in (st.get("theta") or [0, 0, 0])][:3]
    cmd_ph = [float(v) for v in (st.get("phi") or [0, 0, 0])][:3]
    poses = poses_load()
    poses[name] = {
        "label": label or LABELS.get(name, name),
        "theta": [round(v, 2) for v in th],
        "phi": [round(v, 2) for v in ph],
        # 回放用:φ 用"当时的命令值"(实测 φ 与命令 φ 非线性,发实测值末梢会横向偏),
        # θ 用"命令-实测"差做初始修正量
        "cmd_theta": [round(v, 2) for v in cmd_th],
        "cmd_phi": [round(v, 2) for v in cmd_ph],
        "corr": [round(a - b, 2) for a, b in zip(cmd_th, th)],
        "pos": [round(v, 4) for v in pos],
        "rpy": [round(v, 1) for v in rpy],
        "grip": round(float(grip if grip is not None else st.get("grip", 0.0)), 3),
        "enable": bool(enable if enable is not None else st.get("enable", False)),
        "n": len(samples),
        "ts": time.strftime("%m-%d %H:%M:%S"),
    }
    poses_store(poses)
    return poses[name]


# --------------------------------------------------------------------------- 回放
def _wrap(a):
    return (a + 180.0) % 360.0 - 180.0


def _target_matches(tgt_th, tgt_ph, tol=0.6):
    """板子上现在的目标还是不是我们刚才下发的那组?(防另一个客户端抢控制)"""
    st = board_state()
    th = [float(v) for v in (st.get("theta") or [])]
    ph = [float(v) for v in (st.get("phi") or [])]
    if len(th) < 3 or len(ph) < 3:
        return True
    return (all(abs(a - b) <= tol for a, b in zip(th, tgt_th)) and
            all(abs(a - b) <= tol for a, b in zip(ph, tgt_ph)))


def _read_settled(max_wait=SETTLE_MAX, quiet=SETTLE_QUIET, eps=SETTLE_EPS, settle_min=4.0):
    """等反馈稳下来再读:至少等 settle_min 秒,且连续 quiet 秒内各关节变化 < eps 度。

    最小等待很重要:大行程时臂会在中途"平台期"停一下再继续走,不加最小时间就会
    把平台期当成到位(实测:从竖直位出发时 9 s 内 4 轮全部误判)。
    """
    t0 = time.time()
    hist = []
    th = ph = None
    while time.time() - t0 < max_wait:
        th, ph = _meas(board_state())
        now = time.time()
        hist.append((now, list(th)))
        hist = [h for h in hist if now - h[0] <= quiet]
        if now - t0 >= settle_min and len(hist) >= 3:
            spread = max(abs(h[1][i] - hist[0][1][i]) for h in hist for i in range(3))
            if spread <= eps:
                return th, ph, True
        time.sleep(0.15)
    return th, ph, False


def servo(name, timeout=90.0, gain=SERVO_GAIN, tol=SERVO_TOL, verbose=False, log=None):
    """把臂送回示教点。策略:先重放"记录时的命令",再最多修正两次。

    为什么不是纯闭环积分:θ1 在多数姿态下有 2° 左右的死区,积分永远纠不干净,
    修正量一路顶到限幅,反而把 θ2/θ3 带歪(实测:第二次点「盘子」落点偏了 20 cm)。
    命令值才是"当初把这个姿态摆出来的那组数",重放它最可靠;稳态重复性实测
    2 mm 以内(从不同起始位各下一次,末端 224/225 mm)。
    """
    def say(msg):
        if verbose:
            print(msg, flush=True)
        if log is not None:
            log.append(msg)

    pose = poses_load().get(name)
    if pose is None:
        raise KeyError(f"没有名为 {name} 的示教点")
    rec_th = [float(v) for v in pose["theta"]]
    cmd_th = [max(0.0, min(l, float(v)))
              for v, l in zip(pose.get("cmd_theta") or rec_th, LIM_TH)]
    cmd_ph = [max(-LIM_PH, min(LIM_PH, float(v)))
              for v in (pose.get("cmd_phi") or pose["phi"])]
    _meas(board_state())
    tgt_th = cmd_th
    board_set({"mode": "joint", "theta": tgt_th, "phi": cmd_ph})
    say(f"[servo] → {pose.get('label', name)}  记录命令 θ={cmd_th} φ={cmd_ph}")

    t0 = time.time()
    res = {"name": name, "err_th": None, "ok": False, "secs": 0.0, "passes": 0,
           "target": None, "settled": False}
    th = None
    for p in range(SERVO_PASSES):
        th, ph, stable = _read_settled()
        if not _target_matches(tgt_th, cmd_ph):
            res["error"] = ("板子的目标被别的客户端改了(现在 θ=%s φ=%s),"
                            "先关掉另一个控制页再示教"
                            % ([round(float(v), 1) for v in board_state().get("theta", [])],
                               [round(float(v), 0) for v in board_state().get("phi", [])]))
            say("[servo] " + res["error"])
            break
        e_th = [r - m for r, m in zip(rec_th, th)]
        res.update(err_th=[round(v, 2) for v in e_th],
                   secs=round(time.time() - t0, 2), passes=p + 1,
                   target=[round(v, 1) for v in tgt_th], settled=stable)
        if stable and max(abs(v) for v in e_th) <= tol:
            res["ok"] = True
            break
        if p == SERVO_PASSES - 1 or time.time() - t0 > timeout:
            res["timeout"] = True
            break
        tgt_th = [min(l, max(0.0, c + max(-CORR_MAX, min(CORR_MAX, gain * e))))
                  for c, e, l in zip(cmd_th, e_th, LIM_TH)]
        board_set({"mode": "joint", "theta": tgt_th, "phi": cmd_ph})
    if th is not None and res["ok"]:
        poses = poses_load()
        if name in poses:
            poses[name]["target"] = [round(v, 1) for v in tgt_th]
            poses_store(poses)
    say(f"[servo] 结束 ok={res['ok']} {res['passes']} 轮 {res['secs']}s "
        f"稳态残差 θ={res['err_th']}")
    return res


def arrive(name, theta=None, phi=None, label=None, settle=SETTLE_MAX, log=None):
    """直接给一组关节角走过去,等它稳住后把"实测值"记成示教点。

    预设来自用户手给的命令值;记下来的 measured 才是真正要维持的姿态,之后
    servo() 的闭环目标就是它,重复点击落在同一个物理点。
    """
    pre = PRESETS.get(name, {})
    th = [float(v) for v in (theta if theta is not None else pre.get("theta", [0, 0, 0]))][:3]
    ph = [float(v) for v in (phi if phi is not None else pre.get("phi", [0, 0, 0]))][:3]
    th = [min(l, max(0.0, v)) for v, l in zip(th, LIM_TH)]
    ph = [max(-LIM_PH, min(LIM_PH, v)) for v in ph]
    _meas(board_state())
    msg = f"[预设] 下发 θ={th} φ={ph},等它稳住…"
    if log is not None:
        log.append(msg)
    print(msg, flush=True)
    board_set({"mode": "joint", "theta": th, "phi": ph})
    _read_settled(max_wait=settle)
    if not _target_matches(th, ph):
        raise RuntimeError("板子的目标被别的客户端改了:先关掉另一个控制页(板子那个网页)再示教")
    p = record(name, label=label or pre.get("label"))
    msg = f"[预设] 已到 {p['label']}:实测 θ={p['theta']} φ={p['phi']}"
    if log is not None:
        log.append(msg)
    print(msg, flush=True)
    return p


def nearest(st):
    """当前实测最接近哪个示教点。"""
    poses = poses_load()
    try:
        th, ph = _meas(st)
    except RuntimeError:
        return None
    best = None
    for name in poses:
        p = poses.get(name)
        if not p:
            continue
        d = sum(abs(a - b) for a, b in zip(p["theta"], th)) + \
            sum(abs((a - b + 180.0) % 360.0 - 180.0) for a, b in zip(p["phi"], ph))
        if best is None or d < best[0]:
            best = (d, name)
    return best[1] if best else None


def toggle_name():
    """按 CYCLE 顺序切到下一个已记录的位置(至少要有两个才能切)。"""
    poses = poses_load()
    have = [n for n in CYCLE if n in poses]
    if len(have) < 2:
        raise RuntimeError("至少要有两个位置记录过才能切换(现在有:%s)"
                           % (", ".join(have) or "无"))
    cur = nearest(board_state())
    if cur in have:
        return have[(have.index(cur) + 1) % len(have)]
    return have[0]


# --------------------------------------------------------------------------- 网页
BUSY = {"lock": threading.Lock(), "task": None, "result": None, "log": []}


def _run_async(fn, *a, **kw):
    with BUSY["lock"]:
        if BUSY["task"] is not None and BUSY["task"].is_alive():
            return False
        BUSY["log"] = ["启动…"]
        BUSY["result"] = None

        def wrap():
            try:
                BUSY["result"] = fn(*a, log=BUSY["log"], **kw)
            except Exception as e:          # 别让异常留在裸线程里
                BUSY["log"].append(f"出错: {e}")
                BUSY["result"] = {"ok": False, "error": str(e)}

        t = threading.Thread(target=wrap, daemon=True)
        BUSY["task"] = t
        t.start()
        return True


def busy_info():
    with BUSY["lock"]:
        alive = bool(BUSY["task"] is not None and BUSY["task"].is_alive())
        return {"busy": alive, "result": BUSY["result"], "log": list(BUSY["log"][-6:])}


def snapshot_all():
    out = {"board": None, "poses": poses_load(), "pair": list(PAIR), "labels": LABELS,
           "presets": PRESETS, "cycle": list(CYCLE),
           "poses_path": POSES_PATH, "busy": busy_info()["busy"],
           "result": busy_info()["result"], "log": busy_info()["log"]}
    try:
        st = board_state()
        th, ph = ([None] * 3, [None] * 3)
        try:
            th, ph = _meas(st)
        except RuntimeError:
            pass
        pos = None
        if th[0] is not None:
            pos, _rpy = pcc_fk(th, ph)
        out["board"] = {"ok": True, "rate": st.get("rate"), "age": st.get("age"),
                        "backend": st.get("backend"), "error": st.get("error"),
                        "theta": [round(v, 2) for v in st.get("theta", [])],
                        "phi": [round(v, 2) for v in st.get("phi", [])],
                        "measured_theta": [round(v, 2) for v in th],
                        "measured_phi": [round(v, 2) for v in ph],
                        "pos": None if pos is None else [round(v, 3) for v in pos],
                        "grip": st.get("grip"), "enable": st.get("enable"),
                        "near": nearest(st)}
    except Exception as e:
        out["board"] = {"ok": False, "error": str(e), "url": BOARD}
    return out


HTML = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>A03 示教 · 两个位置任意切换</title>
<style>
:root{--bg:#12151c;--panel:#1b2030;--line:#2a3145;--fg:#e6ebf5;--dim:#8b96ad;
      --acc:#3d7eff;--ok:#35c58a;--warn:#f5a524;--bad:#ef5c5c}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.5 system-ui,"Noto Sans CJK SC",sans-serif}
header{display:flex;gap:10px;align-items:center;flex-wrap:wrap;padding:12px 18px;
       border-bottom:1px solid var(--line);background:var(--panel)}
header h1{font-size:16px;margin:0;font-weight:600}
.pill{font-size:12px;padding:2px 8px;border-radius:999px;background:#232a3c;color:var(--dim)}
.pill.on{background:rgba(53,197,138,.15);color:var(--ok)}
.pill.bad{background:rgba(239,92,92,.15);color:var(--bad)}
.pill.warn{background:rgba(245,165,36,.15);color:var(--warn)}
main{display:grid;grid-template-columns:1fr 1fr;gap:16px;padding:16px;max-width:1100px}
@media(max-width:820px){main{grid-template-columns:1fr}}
.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.card h2{font-size:13px;margin:0 0 10px;color:var(--dim);letter-spacing:.04em}
.slot{border:1px solid var(--line);border-radius:10px;padding:12px;margin-bottom:10px;background:#171d2b}
.slot.full{border-color:rgba(61,126,255,.5)}
.slot .name{font-size:15px;font-weight:600;margin-bottom:6px}
.slot .kv{font-size:12px;color:var(--dim);display:grid;grid-template-columns:auto 1fr;gap:2px 10px}
.slot .kv b{color:var(--fg);font-weight:400;font-variant-numeric:tabular-nums}
button{background:#242c40;color:var(--fg);border:1px solid var(--line);border-radius:8px;
       padding:8px 14px;font-size:13px;cursor:pointer}
button:hover{border-color:var(--acc)}
button.primary{background:var(--acc);border-color:var(--acc);color:#fff}
button.big{width:100%;padding:14px;font-size:16px;font-weight:600;margin:6px 0}
button:disabled{opacity:.4;cursor:not-allowed}
.btns{display:flex;gap:8px;flex-wrap:wrap;margin-top:8px}
.row{display:grid;grid-template-columns:60px 1fr 60px;gap:10px;align-items:center;margin:7px 0}
.row label{color:var(--dim);font-size:13px}
.row output{text-align:right;font-variant-numeric:tabular-nums;font-size:13px}
input[type=range]{width:100%;accent-color:var(--acc)}
.hint{color:var(--dim);font-size:12px;margin-top:8px}
pre{background:#0e1118;border-radius:8px;padding:8px;font-size:12px;color:var(--dim);
    margin:8px 0 0;max-height:110px;overflow:auto;white-space:pre-wrap}
.err{color:var(--bad);font-size:12px}
</style></head>
<body>
<header>
  <h1>A03 示教 · 两个位置切换</h1>
  <span id="conn" class="pill">连接中…</span>
  <span id="rate" class="pill">—</span>
  <span id="near" class="pill">—</span>
  <span id="busy" class="pill">空闲</span>
</header>
<main>
  <section class="card">
    <h2>示教位置</h2>
    <div id="slots"></div>
    <button id="tog" class="primary big">⇄ 去到下一个位置(抓取 → 盘子 → 嘴边)</button>
    <div class="btns">
      <button onclick="act('/api/goto',{name:'grab'})">去「抓取食物」</button>
      <button onclick="act('/api/goto',{name:'plate'})">去「盘子」</button>
      <button onclick="act('/api/goto',{name:'mouth'})">去「喂到嘴边」</button>
      <button onclick="del_('grab')">清除抓取位</button>
      <button onclick="del_('plate')">清除盘子位</button>
      <button onclick="del_('mouth')">清除嘴边位</button>
    </div>
    <div class="hint">「记录」取的是当前<b>实测</b>关节角(0x38 反馈,0.4 s 平均)。回放是闭环的:
      发目标 → 读实测 → 按残差再修一点,直到每轴残差 &lt; 0.8°(固件跟随有约 20% 稳态误差,
      直发录制角会明显不到位)。</div>
    <pre id="log">—</pre>
  </section>

  <section class="card">
    <h2>细调(把臂摆到食物 / 嘴边再点记录)</h2>
    <div class="row"><label>θ1</label><input id="t1" type="range" min="0" max="60" step="0.5"><output id="t1o">—</output></div>
    <div class="row"><label>θ2</label><input id="t2" type="range" min="0" max="135" step="0.5"><output id="t2o">—</output></div>
    <div class="row"><label>θ3</label><input id="t3" type="range" min="0" max="135" step="0.5"><output id="t3o">—</output></div>
    <div class="row"><label>φ1</label><input id="p1" type="range" min="-180" max="180" step="1"><output id="p1o">—</output></div>
    <div class="row"><label>φ2</label><input id="p2" type="range" min="-180" max="180" step="1"><output id="p2o">—</output></div>
    <div class="row"><label>φ3</label><input id="p3" type="range" min="-180" max="180" step="1"><output id="p3o">—</output></div>
    <div class="btns">
      <button onclick="jog('tau',1)">θ2 +2°</button>
      <button onclick="jog('tau',-1)">θ2 −2°</button>
      <button onclick="jog('phi',10)">φ 全体 +10°</button>
      <button onclick="jog('phi',-10)">φ 全体 −10°</button>
    </div>
    <div class="hint">滑块直接下发给板子(50 Hz 连续发布,60°/s 限速)。实测:x=0 y=0 竖直;
      末端位置只是 PCC 模型估算,给个参考。</div>
    <div style="border-top:1px solid var(--line);margin:12px 0 8px"></div>
    <h2>末端位置(米,主机侧逆解)</h2>
    <div class="row"><label>X</label><input id="cx" type="range" min="-0.35" max="0.35" step="0.005"><output id="cxo">—</output></div>
    <div class="row"><label>Y</label><input id="cy" type="range" min="-0.35" max="0.35" step="0.005"><output id="cyo">—</output></div>
    <div class="row"><label>Z</label><input id="cz" type="range" min="0.15" max="0.65" step="0.005"><output id="czo">—</output></div>
    <div class="btns">
      <button onclick="cart(0,0,0.60)">竖直位</button>
      <button onclick="cart(0.20,0,0.30)">前下方(z=0.30)</button>
    </div>
    <div class="hint">拖 XYZ 直接下发给板子的 PCC 逆解;柔性臂只有位置 3 个自由度,姿态由弯曲形状决定。
      逆解是模型解算,动手前先看清末端实际在哪。</div>
    <div class="kv" id="tele" style="font-size:12px;color:var(--dim);margin-top:10px"></div>
  </section>
</main>
<script>
const el=id=>document.getElementById(id);
let last=null, dragging=false, postT=null;
const F=['t1','t2','t3','p1','p2','p3'];
const C=['cx','cy','cz'];

function cartXYZ(){return [+el('cx').value,+el('cy').value,+el('cz').value];}
function cart(x,y,z){
  el('cx').value=x; el('cy').value=y; el('cz').value=z; out();
  act('/api/cart',{pose:[x,y,z]});
}

function joints(){return [[+el('t1').value,+el('t2').value,+el('t3').value],
                          [+el('p1').value,+el('p2').value,+el('p3').value]];}
function act(path,body){
  fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})})
    .then(r=>r.json()).then(()=>poll()).catch(()=>{});
}
function del_(n){ act('/api/delete',{name:n}); }
function jog(kind,delta){
  if(!last||!last.board||!last.board.ok) return;
  let th=(last.board.theta||[0,0,0]).slice(), ph=(last.board.phi||[0,0,0]).slice();
  if(kind==='tau'){ th[1]+=delta; th[2]+=delta/2; }
  else { ph=ph.map(v=>v+delta); }
  act('/api/set',{theta:th,phi:ph});
}
F.forEach(id=>{
  const e=el(id);
  e.addEventListener('input',()=>{ dragging=true; out(); clearTimeout(postT);
    postT=setTimeout(()=>{ const j=joints(); act('/api/set',{theta:j[0],phi:j[1]}); },120); });
  e.addEventListener('change',()=>{ dragging=false; });
});
C.forEach(id=>{
  const e=el(id);
  e.addEventListener('input',()=>{ dragging=true; out(); clearTimeout(postT);
    postT=setTimeout(()=>{ act('/api/cart',{pose:cartXYZ()}); },120); });
  e.addEventListener('change',()=>{ dragging=false; });
});
function out(){
  const j=joints();
  ['t1','t2','t3'].forEach((id,i)=>el(id+'o').textContent=j[0][i].toFixed(1));
  ['p1','p2','p3'].forEach((id,i)=>el(id+'o').textContent=j[1][i].toFixed(0));
  const c=cartXYZ();
  ['cx','cy','cz'].forEach((id,i)=>el(id+'o').textContent=c[i].toFixed(3));
}
function mm(v){return v===null||v===undefined?'—':(v*1000).toFixed(0);}

function render(d){
  last=d; const b=d.board||{};
  el('conn').textContent=b.ok?'板子已连':'板子未连';
  el('conn').className='pill '+(b.ok?'on':'bad');
  el('rate').textContent=b.ok?('反馈 '+(b.rate??'—')+' Hz / '+(b.age??'—')+' s'):(b.error||'');
  el('rate').className='pill '+(b.ok&&b.age<1?'on':'bad');
  const nr=b.near?(d.labels[b.near]||b.near):'未知位置';
  el('near').textContent='当前接近:'+nr;
  el('near').className='pill '+(b.near?'warn':'');
  el('busy').textContent=d.busy?'执行中…':'空闲';
  el('busy').className='pill '+(d.busy?'warn':'');
  el('log').textContent=(d.log&&d.log.length)?d.log.join('\n'):(d.result?JSON.stringify(d.result):'—');

  const ORDER=['grab','plate','mouth'];
  el('slots').innerHTML=ORDER.map(n=>{
    const p=d.poses[n], pre=(d.presets||{})[n];
    if(!p) return `<div class="slot"><div class="name">${(pre&&pre.label)||d.labels[n]}</div>
      <div class="kv"><span>状态</span><b>未记录</b></div>
      ${pre?`<div class="kv"><span>预设关节</span><b>θ=${pre.theta.map(v=>v.toFixed(1)).join(' / ')}  φ=${pre.phi.map(v=>v.toFixed(0)).join(' / ')}</b></div>`:''}
      <div class="btns">
        ${pre?`<button class="primary" onclick="act('/api/goto',{name:'${n}'})">一键到这个预设位</button>`:''}
        <button onclick="act('/api/record',{name:'${n}'})">记录当前姿态</button></div></div>`;
    return `<div class="slot ${b.near===n?'full':''}"><div class="name">${p.label||d.labels[n]}</div>
      <div class="kv">
        <span>弯曲 θ</span><b>${p.theta.map(v=>v.toFixed(1)).join(' / ')}°</b>
        <span>偏转 φ</span><b>${p.phi.map(v=>v.toFixed(0)).join(' / ')}°</b>
        <span>末端(模型)</span><b>x=${mm(p.pos[0])} y=${mm(p.pos[1])} z=${mm(p.pos[2])} mm</b>
        <span>记录于</span><b>${p.ts}  (${p.n} 帧)</b>
        <span>夹爪</span><b>${p.enable?'抓取 '+p.grip:'松开'}</b>
      </div>
      <div class="btns">
        <button class="primary" onclick="act('/api/record',{name:'${n}'})">重新记录</button>
        <button onclick="act('/api/goto',{name:'${n}'})">去这里</button>
        ${pre?`<button onclick="act('/api/preset',{name:'${n}'})">按预设关节角重来</button>`:''}
      </div></div>`;
  }).join('');
  el('tog').disabled=d.busy;

  if(b.ok){
    el('tele').innerHTML=`
      <div><span>实测 θ</span> ${(b.measured_theta||[]).map(v=>v.toFixed(1)).join(' / ')}°</div>
      <div><span>实测 φ</span> ${(b.measured_phi||[]).map(v=>v.toFixed(0)).join(' / ')}°</div>
      <div><span>实测末端</span> x=${mm(b.pos&&b.pos[0])} y=${mm(b.pos&&b.pos[1])} z=${mm(b.pos&&b.pos[2])} mm</div>
      <div><span>板端目标 θ</span> ${(b.theta||[]).map(v=>v.toFixed(1)).join(' / ')}°</div>
      <div><span>板端目标 φ</span> ${(b.phi||[]).map(v=>v.toFixed(0)).join(' / ')}°</div>`;
    if(!dragging && Date.now()-lastInput>1500){
      const set=(id,v)=>{const e=el(id); if(v!==null&&Math.abs(+e.value-v)>0.01) e.value=v;};
      (b.theta||[]).forEach((v,i)=>set(['t1','t2','t3'][i],v));
      (b.phi||[]).forEach((v,i)=>set(['p1','p2','p3'][i],v));
      if(b.pos){ const sc=(id,v)=>{const e=el(id); if(v!==null&&Math.abs(+e.value-v)>0.001) e.value=v;};
        sc('cx',b.pos[0]); sc('cy',b.pos[1]); sc('cz',b.pos[2]); }
      out();
    }
  }
}
let lastInput=0;
el('tog').onclick=()=>act('/api/toggle',{});
async function poll(){
  try{ const r=await fetch('/api/all',{cache:'no-store'}); render(await r.json()); }
  catch(e){ el('conn').textContent='本机服务断开'; el('conn').className='pill bad'; }
}
setInterval(poll,200); poll(); out();
</script></body></html>
"""


class Handler(BaseHTTPRequestHandler):
    server_version = "A03Teach/1.0"

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *a):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            self._send(200, HTML.encode("utf-8"), "text/html; charset=utf-8")
        elif path == "/api/all":
            self._send(200, json.dumps(snapshot_all(), ensure_ascii=False).encode())
        else:
            self._send(404, b'{"error":"not found"}')

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            self._send(400, b'{"error":"bad json"}')
            return
        path = self.path.split("?")[0]
        try:
            if path == "/api/record":
                name = body.get("name", "grab")
                p = record(name)
                out = {"ok": True, "pose": p}
            elif path == "/api/goto":
                name = body.get("name", "grab")
                if name not in poses_load() and name in PRESETS:
                    started = _run_async(arrive, name)     # 第一次:按预设关节角走过去并记住
                    out = {"ok": started, "started": started, "mode": "arrive"}
                else:
                    started = _run_async(servo, name)
                    out = {"ok": started, "started": started, "mode": "servo"}
            elif path == "/api/toggle":
                name = toggle_name()
                started = _run_async(servo, name)
                out = {"ok": started, "started": started, "name": name}
            elif path == "/api/set":          # 细调直通板子
                r = board_set({"mode": "joint",
                               "theta": body.get("theta", []),
                               "phi": body.get("phi", [])})
                out = {"ok": True, "board": {k: r.get(k) for k in ("theta", "phi", "error")}}
            elif path == "/api/preset":
                name = body.get("name", "plate")
                started = _run_async(arrive, name,
                                     theta=body.get("theta"), phi=body.get("phi"))
                out = {"ok": started, "started": started}
            elif path == "/api/cart":          # 末端定位:交给板子的 PCC 逆解
                pose = [float(v) for v in (body.get("pose") or [0, 0, 0.6])][:3]
                r = board_set({"mode": "cart", "pose": pose})
                out = {"ok": True, "ik": r.get("ik"), "error": r.get("error")}
            elif path == "/api/delete":
                poses = poses_load()
                poses.pop(body.get("name", ""), None)
                poses_store(poses)
                out = {"ok": True, "poses": poses}
            elif path == "/api/stop":         # 放弃当前回放(停发新目标,臂保持当前指令)
                BUSY["log"].append("已手动停止")
                out = {"ok": True}
            else:
                self._send(404, b'{"error":"not found"}')
                return
        except Exception as e:
            self._send(500, json.dumps({"ok": False, "error": str(e)},
                                       ensure_ascii=False).encode())
            return
        self._send(200, json.dumps(out, ensure_ascii=False).encode())


def serve(host="127.0.0.1", port=8010):
    srv = ThreadingHTTPServer((host, port), Handler)
    print(f"A03 示教页: http://{host}:{port}   板子 {BOARD}", flush=True)
    print(f"示教点文件: {POSES_PATH}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


# --------------------------------------------------------------------------- CLI
def main():
    ap_args = sys.argv[1:]
    if not ap_args or ap_args[0] in ("-h", "--help", "help"):
        print(__doc__)
        return
    cmd = ap_args[0]
    try:
        if cmd == "serve":
            serve(port=int(ap_args[1]) if len(ap_args) > 1 else 8010)
        elif cmd == "record":
            name = ap_args[1] if len(ap_args) > 1 else "grab"
            p = record(name)
            print(f"已记录 {name}({p['label']}):θ={p['theta']} φ={p['phi']} "
                  f"末端≈{p['pos']} m")
        elif cmd == "goto":
            servo(ap_args[1] if len(ap_args) > 1 else "grab", verbose=True)
        elif cmd == "toggle":
            name = toggle_name()
            print(f"切到 {name}"); servo(name, verbose=True)
        elif cmd == "list":
            poses = poses_load()
            if not poses:
                print("还没有示教点")
            for n, p in poses.items():
                print(f"{n:8s} {p.get('label',''):6s} θ={p['theta']} φ={p['phi']} "
                      f"末端={p['pos']} m  {p.get('ts','')}")
        elif cmd == "jog":
            th = [float(v) for v in ap_args[1:4]]
            ph = [float(v) for v in ap_args[4:7]]
            print(board_set({"mode": "joint", "theta": th, "phi": ph}).get("theta"))
        elif cmd == "state":
            st = board_state()
            print(json.dumps({k: st.get(k) for k in
                              ("rate", "age", "measured", "theta", "phi", "backend")},
                             ensure_ascii=False))
        else:
            print(__doc__)
    except Exception as e:
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()