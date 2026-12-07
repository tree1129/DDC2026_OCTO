#!/usr/bin/env bash
# 停止官方串口节点(以及 launch 派生进程)
pkill -f qingyu_api_a03_control 2>/dev/null
pkill -f "ros2 launch qingyu_api" 2>/dev/null
pkill -f qingyu_api_node 2>/dev/null
pkill -f qingyu_pose_ik_node 2>/dev/null
pkill -f qingyu_pcc_kinematics_node 2>/dev/null
pkill -f qingyu_gripper_visualizer 2>/dev/null
sleep 1
left=$(pgrep -f "qingyu_(api|pose_ik|pcc_kinematics|gripper_visualizer)" | tr '\n' ' ')
if [ -n "$left" ]; then
  echo "还有进程残留: $left"
else
  echo "node stopped"
fi
