#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OCTO RDK X5 端侧机械臂接收端示例脚本 (WebSocket Bridge Client)
在 RDK 开发板上运行:
    python3 rdk_arm_client.py --url ws://<电脑局域网IP>:8781
即可实时接收小八 Agent 下发的连续体曲率、旋转底座与柔性夹爪指令。
"""

import argparse
import asyncio
import json
import websockets


async def listen_octo_agent(url: str):
    print(f"🐙 正在连接 OCTO Agent 意图控制中枢: {url} ...")
    async for ws in websockets.connect(url):
        try:
            print("✅ 已成功连接 OCTO Agent！等待语音/视觉意图指令...")
            async for message in ws:
                data = json.loads(message)
                if data.get("type") == "OCTO_ARM_CMD":
                    cmd = data["arm_command"]
                    print(
                        f"\n[执行意图] {data['label']} ({data['action_id']}) | "
                        f"触发源: {data['trigger_source']}"
                    )
                    print(f"  ↳ 机械臂控制帧: {json.dumps(cmd, ensure_ascii=False)}")
                    # TODO: 在此处对接串口舵机 / CAN 总线 / ROS2 Topic 发布即可驱动真机！
        except Exception as exc:
            print(f"⚠️ 连接断开，2秒后自动重连: {exc}")
            await asyncio.sleep(2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="ws://127.0.0.1:8781", help="OCTO Agent WebSocket 地址")
    args = parser.parse_args()
    asyncio.run(listen_octo_agent(args.url))
