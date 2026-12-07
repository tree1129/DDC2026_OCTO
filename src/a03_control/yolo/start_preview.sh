#!/bin/sh
# 启停 S100 上的 YOLO 预览。用法: start_preview.sh [conf] | stop
cd /home/sunrise/a03/yolo || exit 1
pkill -f -x "python3 preview_s100.py" 2>/dev/null
sleep 1
[ "$1" = "stop" ] && { echo stopped; exit 0; }
CONF=${1:-0.30}
DISPLAY=:0 A03_CONF=$CONF setsid python3 preview_s100.py > preview.log 2>&1 < /dev/null &
sleep 2
echo "started conf=$CONF pid=$(pgrep -f -x 'python3 preview_s100.py')"
