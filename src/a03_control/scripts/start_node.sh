#!/usr/bin/env bash
# 在 S100 上后台启动官方串口节点(不启动 GUI / rviz)
# 用法: ./start_node.sh [串口设备]   默认 /dev/ttyACM0
PORT="${1:-/dev/ttyACM0}"
LOG=/tmp/qingyu_node.log

# ROS 的 setup.bash 用了未定义变量,这里不能开 set -u
set +u
source /opt/ros/humble/setup.bash
source /opt/qinyu_mechanical_arm_api/install/setup.bash
set -u

if pgrep -f qingyu_api_node >/dev/null; then
  echo "已有节点在跑,先执行 ./stop_node.sh"
  exit 1
fi

nohup qingyu_api_a03_control serial_device:="$PORT" use_rviz:=false enable_gui:=false >"$LOG" 2>&1 &
sleep 4
if grep -q '串口已打开' "$LOG"; then
  echo "node OK: $PORT"
  ros2 node list 2>/dev/null | sed 's/^/  /'
else
  echo "node FAILED"
  tail -20 "$LOG"
  exit 2
fi
