#!/usr/bin/env python3
"""S100 上的 YOLO 实时预览: MJPEG 取图 → cv2.dnn 跑 food_v3.onnx → 屏幕显示。

不装 torch/onnxruntime,只用板子自带的 opencv(cv2.dnn 直接读 ONNX)。
画面来自 a03_web 的 /api/stream,不抢 /dev/video1。

    DISPLAY=:0 python3 preview.py            # 全屏
    DISPLAY=:0 python3 preview.py --small    # 1280x720 窗口
"""
import os
import sys
import time
import urllib.request

import cv2
import numpy as np

STREAM = os.environ.get("A03_STREAM", "http://127.0.0.1:8000/api/stream")
MODEL = os.environ.get("A03_ONNX", os.path.join(os.path.dirname(os.path.abspath(__file__)), "food_v3_512.onnx"))
SIZE = 512
CONF = float(os.environ.get("A03_CONF", "0.35"))
IOU = 0.45
SMALL = "--small" in sys.argv

net = cv2.dnn.readNetFromONNX(MODEL)
net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
try:
    cv2.setNumThreads(4)
except Exception:
    pass


def mjpeg_frames(url, timeout=5):
    """从 multipart 流里切出 JPEG 帧。"""
    while True:
        try:
            r = urllib.request.urlopen(url, timeout=timeout)
            buf = b""
            while True:
                chunk = r.read(8192)
                if not chunk:
                    raise IOError("流断开")
                buf += chunk
                a = buf.find(b"\xff\xd8")
                b = buf.find(b"\xff\xd9", a + 2)
                if a >= 0 and b > a:
                    jpg = buf[a:b + 2]
                    buf = buf[b + 2:]
                    img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
                    if img is not None:
                        yield img
        except Exception as e:
            print("视频流重连:", e, flush=True)
            time.sleep(1.0)


def letterbox(img, size=SIZE):
    h, w = img.shape[:2]
    r = min(size / w, size / h)
    nw, nh = int(round(w * r)), int(round(h * r))
    out = np.full((size, size, 3), 114, np.uint8)
    dx, dy = (size - nw) // 2, (size - nh) // 2
    out[dy:dy + nh, dx:dx + nw] = cv2.resize(img, (nw, nh))
    return out, r, dx, dy


def infer(img):
    lb, r, dx, dy = letterbox(img)
    blob = cv2.dnn.blobFromImage(lb, 1 / 255.0, (SIZE, SIZE), swapRB=True, crop=False)
    net.setInput(blob)
    out = net.forward()
    p = out[0].T if out.shape[1] < out.shape[2] else out[0]   # (N, 4+nc)
    scores = None if p.shape[1] <= 4 else p[:, 4]
    boxes, confs = [], []
    if scores is not None:
        idx = np.where(scores >= CONF)[0]
        for i in idx:
            cx, cy, bw, bh = p[i, :4]
            x1 = (cx - bw / 2 - dx) / r
            y1 = (cy - bh / 2 - dy) / r
            boxes.append([int(x1), int(y1), int(bw / r), int(bh / r)])
            confs.append(float(scores[i]))
    if not boxes:
        return [], []
    keep = cv2.dnn.NMSBoxes(boxes, confs, CONF, IOU)
    keep = [int(k) for k in np.array(keep).flatten()] if len(keep) else []
    return [boxes[k] for k in keep], [confs[k] for k in keep]


def main():
    win = "A03 YOLO preview"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    if not SMALL:
        cv2.setWindowProperty(win, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    else:
        cv2.resizeWindow(win, 1280, 720)
    fps, t0, n = 0.0, time.time(), 0
    for frame in mjpeg_frames(STREAM):
        boxes, confs = infer(frame)
        for (x, y, w, h), c in zip(boxes, confs):
            cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 220, 0), 3)
            cv2.putText(frame, f"food {c:.2f}", (x, max(22, y - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 220, 0), 2)
        n += 1
        if n % 10 == 0:
            fps = 10 / max(1e-6, time.time() - t0)
            t0 = time.time()
        cv2.putText(frame, f"food_v3.onnx  {fps:4.1f} fps  {len(boxes)} hit", (12, 32),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 255), 2)
        cv2.imshow(win, frame)
        if cv2.waitKey(1) & 0xFF == 27:      # ESC 退出
            break
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
