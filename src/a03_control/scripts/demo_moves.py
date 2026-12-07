#!/usr/bin/env python3
"""A03 动作演示: 归零 → 前弯 → 侧偏 → 归零 → 大一点的前弯 → 归零

用法: python3 demo_moves.py            (节点需先起: ./start_node.sh)
注意: 工作空间里别放东西,人离开 0.5 m;Ctrl+C 会立即停止发命令,机械臂保持当前姿态。
"""
import os
import shlex as shutil
import sys
import time

try:
    import rclpy
    from rclpy.node import Node
    from qingyu_api.msg import QingyuCommand
except ImportError:                      # 没 source ROS 环境时,自动重进一次
    if os.environ.get("A03_ENV_READY") != "1":
        cmd = ("source /opt/ros/humble/setup.bash && "
               "source /opt/qinyu_mechanical_arm_api/install/setup.bash && "
               "A03_ENV_READY=1 exec python3 "
               + shutil.quote(os.path.abspath(__file__)) + " "
               + " ".join(shutil.quote(x) for x in sys.argv[1:]))
        os.execvp("bash", ["bash", "-c", cmd])
    raise

HZ = 50.0


class Arm:
    def __init__(self):
        rclpy.init()
        self.n = Node("a03_demo")
        self.pub = self.n.create_publisher(QingyuCommand, "/qingyu_api", 10)
        self.m = QingyuCommand()
        self.m.cmd_mode = 0x01
        self.m.enable = False          # 不动夹爪

    def send(self, theta, phi=(0.0, 0.0, 0.0), secs=2.0):
        self.m.theta1, self.m.theta2, self.m.theta3 = map(float, theta)
        self.m.phi1, self.m.phi2, self.m.phi3 = map(float, phi)
        for _ in range(max(1, int(secs * HZ))):
            self.pub.publish(self.m)
            time.sleep(1.0 / HZ)

    def close(self):
        self.n.destroy_node()
        rclpy.shutdown()


def main():
    a = Arm()
    try:
        print("1) 归零");                 a.send((0, 0, 0), secs=2.0)
        print("2) 前弯 20/15/10");        a.send((20, 15, 10), secs=2.5)
        time.sleep(0.8)
        print("3) 侧偏 phi 15/-15/10");   a.send((20, 15, 10), (15, -15, 10), secs=2.0)
        time.sleep(0.8)
        print("4) 回零");                 a.send((0, 0, 0), secs=2.5)
        time.sleep(0.5)
        print("5) 前弯 30/25/20");        a.send((30, 25, 20), secs=3.0)
        time.sleep(0.8)
        print("6) 回零");                 a.send((0, 0, 0), secs=3.0)
        print("done")
    finally:
        a.close()


if __name__ == "__main__":
    main()
