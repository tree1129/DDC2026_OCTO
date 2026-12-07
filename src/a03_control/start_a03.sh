#!/usr/bin/env bash
# 一键启动(板子上用;已 apt 装好 ROS humble + A03 runtime)
set -e
source /opt/ros/humble/setup.bash
if [ -f /opt/qinyu_mechanical_arm_api/install/setup.bash ]; then
  source /opt/qinyu_mechanical_arm_api/install/setup.bash
fi
export ROS_LOG_DIR=${ROS_LOG_DIR:-/tmp/ros_logs}
exec ros2 launch qingyu_api qingyu_api_bringup.launch.py \
  use_rviz:=false \
  serial_device:=${A03_PORT:-/dev/ttyACM0} \
  "$@"
