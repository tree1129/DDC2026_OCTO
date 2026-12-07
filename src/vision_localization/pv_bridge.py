#!/usr/bin/env python3
"""从 PhotonVision(NT4, 5810) 读末端 AprilTag 位姿,打印并可选推给 A03 Web 后端。

用法:
    /usr/bin/python3 pv_bridge.py                 # 只打印
    /usr/bin/python3 pv_bridge.py --post          # 同时 POST 到 http://192.168.77.1:8000/api/tag
    pv_bridge.py --host 192.168.77.1 --camera "Camera"

依赖: pyntcore(笔记本 x86 可 pip 装;aarch64 无 wheel,板子上需 Java 桥或改用本机
      直接 OpenCV 检测,见 README_PV.md 第 4 节)

输出约定:A03 基础坐标系下的 tag 位置(mm),姿态用四元数原样给出。
"""
import argparse
import json
import time
import urllib.request

import ntcore

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="192.168.77.1")
    ap.add_argument("--port", type=int, default=5810)
    ap.add_argument("--camera", default=None, help="相机昵称;不给就自动找第一个")
    ap.add_argument("--post", action="store_true")
    ap.add_argument("--api", default="http://192.168.77.1:8000/api/tag")
    args = ap.parse_args()

    inst = ntcore.NetworkTableInstance.getDefault()
    inst.setServer(args.host, args.port)
    inst.startClient4("a03_pv_bridge")
    root = inst.getTable("photonvision")

    cam = args.camera
    t0 = time.time()
    while cam is None and time.time() - t0 < 10:
        subs = [s for s in root.getSubTables()]
        if subs:
            cam = subs[0]
            print(f"[pv] 相机: {cam}", flush=True)
        time.sleep(0.5)
    if cam is None:
        print("[pv] 没找到相机表,确认 PhotonVision 里已添加摄像头并启用 pipeline", flush=True)
        return

    tab = root.getSubTable(cam)
    sub_pose = tab.getDoubleArrayTopic("targetPose").subscribe([])
    sub_has = tab.getBooleanTopic("hasTarget").subscribe(False)
    sub_lat = tab.getDoubleTopic("latencyMillis").subscribe(0.0)
    sub_yaw = tab.getDoubleTopic("targetYaw").subscribe(0.0)
    sub_area = tab.getDoubleTopic("targetArea").subscribe(0.0)

    last = None
    while True:
        time.sleep(1.0 / 30)
        if not sub_has.get():
            if last is not False:
                print("[pv] 无目标", flush=True)
                last = False
            continue
        pose = list(sub_pose.get())
        if len(pose) < 7:
            continue
        x, y, z, qw, qx, qy, qz = pose[:7]
        rec = {
            "camera": cam,
            "tag_in_cam_mm": [round(x * 1000, 1), round(y * 1000, 1), round(z * 1000, 1)],
            "quat_wxyz": [round(qw, 4), round(qx, 4), round(qy, 4), round(qz, 4)],
            "yaw_deg": round(sub_yaw.get(), 2),
            "area_pct": round(sub_area.get(), 2),
            "latency_ms": round(sub_lat.get(), 1),
        }
        print(json.dumps(rec, ensure_ascii=False), flush=True)
        last = True
        if args.post:
            try:
                req = urllib.request.Request(
                    args.api, data=json.dumps(rec).encode(),
                    headers={"Content-Type": "application/json"}, method="POST")
                urllib.request.urlopen(req, timeout=1)
            except Exception as e:
                print(f"[pv] POST 失败: {e}", flush=True)


if __name__ == "__main__":
    main()
