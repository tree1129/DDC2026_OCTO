#!/usr/bin/env python3
"""A03 演示：归零 -> 三段前弯成 C 形 -> 正弦摆动 -> 归零。"""
import math
import time

from a03 import A03

PORT = "/dev/ttyACM0"
HZ = 100.0


class Arm:
    def __init__(self):
        self.a = A03(PORT)
        if self.a.wait_feedback(3) is None:
            raise SystemExit("没有反馈帧")
        self.b = list(self.a.latest.raw)[:6]

    def hold(self, target, secs=1.0):
        t0 = time.time()
        while time.time() - t0 < secs:
            self.a.send_joint(*[v / 100 for v in target])
            time.sleep(1 / HZ)

    def goto(self, target, secs=2.5):
        start = list(self.a.latest.raw)[:6]
        n = max(int(secs * HZ), 1)
        for k in range(1, n + 1):
            al = k / n
            v = [s + (t - s) * al for s, t in zip(start, target)]
            self.a.send_joint(*[x / 100 for x in v])
            time.sleep(1 / HZ)
        self.hold(target, 0.8)

    def close(self):
        self.a.close()


def main():
    arm = Arm()
    b = arm.b
    home = [0.0, b[1], 0.0, b[3], 0.0, b[5]]
    print("当前:", [round(v / 100, 2) for v in b], flush=True)

    print("[1] 归零", flush=True)
    arm.goto(home, 2.5)

    print("[2] 三段前弯 45° (C 形)", flush=True)
    arm.goto([4500, b[1], 4500, b[3], 4500, b[5]], 3.0)
    print("    反馈:", [round(v / 100, 2) for v in list(arm.a.latest.raw)[:6]], flush=True)
    arm.hold([4500, b[1], 4500, b[3], 4500, b[5]], 1.5)

    print("[3] 正弦摆动 8s", flush=True)
    t0 = time.time()
    while time.time() - t0 < 8.0:
        t = time.time() - t0
        d = 2000 * math.sin(2 * math.pi * 0.3 * t)
        arm.a.send_joint((2500 + d) / 100, b[1] / 100,
                         (2500 - d) / 100, b[3] / 100,
                         (2500 + d) / 100, b[5] / 100)
        time.sleep(1 / HZ)

    print("[4] 归零", flush=True)
    arm.goto(home, 3.0)
    arm.hold(home, 1.0)
    print("结束反馈:", [round(v / 100, 2) for v in list(arm.a.latest.raw)[:6]], flush=True)
    arm.close()


if __name__ == "__main__":
    main()
