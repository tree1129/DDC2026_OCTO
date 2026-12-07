#!/usr/bin/env python3
"""读 /qingyu_api/raw_feedback,统计各帧类型(不依赖官方示例)

用法: python3 board_probe.py [秒数]
说明: 节点把每个反馈帧发布成一条 ByteMultiArray: 第 1 个字节是命令/帧类型,
      后面是载荷。0xCD 模式下会看到 0x31/0x32/0x33/0x35/0x36;
      刚上电的默认 0x38(状态+六关节角)只在设备复位后出现。
"""
import os
import shlex
import sys
import time
from collections import Counter

try:
    import rclpy
    from rclpy.node import Node
    from std_msgs.msg import ByteMultiArray
except ImportError:                      # 没 source ROS 环境时,自动重进一次
    if os.environ.get("A03_ENV_READY") != "1":
        cmd = ("source /opt/ros/humble/setup.bash && "
               "source /opt/qinyu_mechanical_arm_api/install/setup.bash && "
               "A03_ENV_READY=1 exec python3 "
               + shlex.quote(os.path.abspath(__file__)) + " "
               + " ".join(shlex.quote(x) for x in sys.argv[1:]))
        os.execvp("bash", ["bash", "-c", cmd])
    raise

DUR = float(sys.argv[1]) if len(sys.argv) > 1 else 3.0
frames = Counter()
sample = {}


def to_bytes(data):
    """rclpy 的 ByteMultiArray.data 可能是 list[int] 或 list[bytes]"""
    if isinstance(data, (bytes, bytearray)):
        return bytes(data)
    out = bytearray()
    for x in data:
        if isinstance(x, int):
            out.append(x)
        else:
            out += bytes(x)
    return bytes(out)


def on_msg(msg):
    raw = to_bytes(msg.data)
    if not raw:
        return
    cmd = raw[0]
    frames[cmd] += 1
    sample.setdefault(cmd, raw[1:].hex(" "))


rclpy.init()
node = Node("board_probe")
node.create_subscription(ByteMultiArray, "/qingyu_api/raw_feedback", on_msg, 50)
t0 = time.time()
while time.time() - t0 < DUR and rclpy.ok():
    rclpy.spin_once(node, timeout_sec=0.1)
total = sum(frames.values())
print(f"{DUR:.0f}s 内 {total} 帧, 约 {total / DUR:.0f} 帧/秒")
for cmd, cnt in sorted(frames.items()):
    print(f"  cmd 0x{cmd:02X}: {cnt:5d} 帧   载荷样本: {sample[cmd][:64]}")
node.destroy_node()
rclpy.shutdown()
