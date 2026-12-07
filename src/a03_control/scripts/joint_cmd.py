#!/usr/bin/env python3
"""A03 关节角命令(走官方 ROS 节点,50 Hz 连续发)

用法:
    python3 joint_cmd.py 10 5 0              # theta1..3, phi 默认 0
    python3 joint_cmd.py 10 5 0 0 0 0        # 再给 phi1..3
    python3 joint_cmd.py 0 0 0 --secs 2 --hz 100
    python3 joint_cmd.py 0 0 0 --zero        # 归零快捷方式

安全限制: theta1 0~60, theta2/3 0~135, phi -180~180 (超限会被节点拒绝或截断)
"""
import argparse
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


def main():
    ap = argparse.ArgumentParser(
        description="A03 关节命令: joint_cmd.py T1 T2 T3 [P1 P2 P3]")
    ap.add_argument("nums", nargs="*", type=float,
                    help="theta1 theta2 theta3 [phi1 phi2 phi3]")
    ap.add_argument("--secs", type=float, default=1.5)
    ap.add_argument("--hz", type=float, default=50.0)
    ap.add_argument("--grip", type=float, default=None,
                    help="夹爪角度(弧度);不给则保持不动")
    ap.add_argument("--zero", action="store_true", help="忽略输入,直接归零")
    a = ap.parse_args()

    if a.zero:
        theta, phi = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
    else:
        if len(a.nums) not in (3, 6):
            ap.error("需要 3 个 theta,或 3 个 theta + 3 个 phi")
        theta = a.nums[:3]
        phi = a.nums[3:6] if len(a.nums) == 6 else [0.0, 0.0, 0.0]
        if not (0 <= theta[0] <= 60) or not (0 <= theta[1] <= 135) or not (0 <= theta[2] <= 135):
            ap.error("theta 超限: theta1 0~60, theta2/3 0~135")

    rclpy.init()
    n = Node("joint_cmd")
    pub = n.create_publisher(QingyuCommand, "/qingyu_api", 10)
    m = QingyuCommand()
    m.cmd_mode = 0x01                     # 关节空间
    m.enable = a.grip is not None          # enable=true 会驱动夹爪
    if a.grip is not None:
        m.gripper_mode = 1
        m.gripper_angle = float(a.grip)
    m.theta1, m.theta2, m.theta3 = (float(v) for v in theta)
    m.phi1, m.phi2, m.phi3 = (float(v) for v in phi)

    n_pub = max(1, int(a.secs * a.hz))
    for _ in range(n_pub):
        pub.publish(m)
        time.sleep(1.0 / a.hz)
    print(f"sent theta={tuple(theta)} phi={tuple(phi)} {n_pub} frames @ {a.hz}Hz")
    n.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
