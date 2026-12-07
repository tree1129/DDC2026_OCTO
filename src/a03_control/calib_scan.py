#!/usr/bin/env python3
"""笛卡尔标定扫描:在一组命令关节角上停留,记录机械臂回报的关节角 + PCC 正解位置,
生成查表文件 ~/a03/calib_table.json。

前提:串口空闲 —— 先 sudo systemctl stop a03-web
用法:/usr/bin/python3 calib_scan.py [port] [out.json]

安全:θ1 ≤ 40°,θ2=θ3 ≤ 30°,φ ∈ ±60°(实测超过 30° 单段不再跟随,扫了也没意义);
每点停留 2.2 s;中途出错会立即回零;结束时回零。
"""
import json
import sys
import time

sys.path.insert(0, "/home/sunrise/a03")
sys.path.insert(0, "/home/sunrise/a03/web")
from a03 import A03                    # noqa: E402
from a03_web import pcc_fk             # noqa: E402  同一套 PCC 模型

T1 = [0.0, 10.0, 20.0, 30.0, 40.0]
T23 = [0.0, 10.0, 20.0, 30.0]
PHI = [-60.0, -30.0, 0.0, 30.0, 60.0]
HOLD = 2.2
HZ = 50.0


def hold(arm, t1, t23, phi, secs=HOLD):
    n = int(secs * HZ)
    for _ in range(n):
        arm.send_joint(t1, phi, t23, phi, t23, phi, enable=False)
        time.sleep(1.0 / HZ)
    # 再停 0.6s 让反馈稳定
    for _ in range(int(0.6 * HZ)):
        arm.send_joint(t1, phi, t23, phi, t23, phi, enable=False)
        time.sleep(1.0 / HZ)
    fb = arm.latest
    if fb is None:
        return None
    j = fb.joints
    return ([j["a1"], j["a2"], j["a3"]], [j["b1"], j["b2"], j["b3"]])


def main():
    port = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyACM0"
    out = sys.argv[2] if len(sys.argv) > 2 else "/home/sunrise/a03/calib_table.json"
    arm = A03(port, 115200)
    time.sleep(0.6)
    rows = []
    try:
        total = len(T1) * len(T23) * len(PHI)
        k = 0
        for phi in PHI:
            for t1 in T1:
                for t23 in T23:
                    k += 1
                    meas = hold(arm, t1, t23, phi)
                    if meas is None:
                        print(f"[{k}/{total}] phi={phi} t1={t1} t23={t23} 无反馈,跳过", flush=True)
                        continue
                    pos, rpy = pcc_fk(meas[0], meas[1])
                    rows.append({
                        "cmd": [t1, t23, t23, phi],
                        "meas": [round(v, 2) for v in meas[0] + meas[1]],
                        "pos": [round(v, 4) for v in pos],
                        "rpy": [round(v, 1) for v in rpy],
                    })
                    print(f"[{k}/{total}] phi={phi:+.0f} t1={t1:.0f} t23={t23:.0f} "
                          f"-> meas={[round(v,1) for v in meas[0]]} "
                          f"pos={[round(v*1000) for v in pos]} mm", flush=True)
                    with open(out, "w") as f:      # 增量落盘,断了也不白跑
                        json.dump({"grid": {"t1": T1, "t23": T23, "phi": PHI},
                                   "rows": rows}, f, indent=1)
    finally:
        print("回零...", flush=True)
        for _ in range(int(2.5 * HZ)):
            arm.send_joint(0, 0, 0, 0, 0, 0, enable=False)
            time.sleep(1.0 / HZ)
        arm.close()
        print(f"完成:{len(rows)} 行 -> {out}", flush=True)


if __name__ == "__main__":
    main()
