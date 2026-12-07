#!/usr/bin/env bash
# 启动 A03 Web 控制器
# 用法: ./web_start.sh [端口] [direct|ros]     默认 8000 direct
PORT="${1:-8000}"
BACKEND="${2:-direct}"
HERE="$(cd "$(dirname "$0")" && pwd)"

if [ "$BACKEND" = "ros" ]; then
  if ! pgrep -x qingyu_api_node >/dev/null; then
    "$HERE/start_node.sh" || exit 1
  fi
else
  # 直连模式要独占串口,先把官方节点停掉
  if pgrep -x qingyu_api_node >/dev/null; then
    echo "直连模式需要独占串口,先停官方节点"
    "$HERE/stop_node.sh"
    sleep 1
  fi
fi

if pgrep -f 'a03_web[.]py' >/dev/null; then
  pkill -f 'a03_web[.]py'
  sleep 2
  if pgrep -f 'a03_web[.]py' >/dev/null; then
    pkill -9 -f 'a03_web[.]py'
    sleep 1
  fi
fi

nohup python3 "$HERE/../web/a03_web.py" --port "$PORT" --backend "$BACKEND" \
  >>/tmp/a03_web.log 2>&1 &
sleep 3
if pgrep -f 'a03_web[.]py' >/dev/null; then
  ip=$(hostname -I 2>/dev/null | awk '{print $1}')
  echo "web 控制器已启动: http://${ip:-<本机IP>}:$PORT  [$BACKEND]"
  tail -1 /tmp/a03_web.log
else
  echo "启动失败,日志:"
  tail -20 /tmp/a03_web.log
  exit 2
fi
