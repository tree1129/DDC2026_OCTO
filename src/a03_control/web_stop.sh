#!/usr/bin/env bash
# 停止 Web 控制器(不动串口节点)
if pgrep -f 'a03_web[.]py' >/dev/null; then
  pkill -f 'a03_web[.]py'
  sleep 2
  if pgrep -f 'a03_web[.]py' >/dev/null; then      # SIGTERM 有时不生效
    pkill -9 -f 'a03_web[.]py'
    sleep 1
  fi
  echo "web stopped"
else
  echo "web 没在跑"
fi
