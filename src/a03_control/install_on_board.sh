#!/usr/bin/env bash
# FEAGINE A03 —— 在 Ubuntu 22.04 arm64(地瓜 RDK S100 这类板子)上装官方运行时
# 用法:  sudo bash install_on_board.sh [--with-rviz]
set -euo pipefail

WITH_RVIZ=0
for a in "$@"; do [ "$a" = "--with-rviz" ] && WITH_RVIZ=1; done

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
DEB="$HERE/qingyu-api-ros2-A03_0.0.6_arm64.deb"
[ -f "$DEB" ] || { echo "缺少 $DEB"; exit 1; }

echo "== 环境检查"
uname -m | grep -q aarch64 || echo "警告: 不是 aarch64,当前是 $(uname -m)"
. /etc/os-release
echo "   系统: $PRETTY_NAME"
[ "$VERSION_CODENAME" = "jammy" ] || echo "警告: 官方 deb 依赖 ros-humble(jammy),当前是 $VERSION_CODENAME,可能装不上"

echo "== 基础依赖"
apt-get update
apt-get install -y python3-serial libeigen3-dev python3-tk fonts-noto-cjk curl

if ! command -v ros2 >/dev/null 2>&1; then
  echo "== 安装 ROS 2 Humble(清华镜像, jammy)"
  mkdir -p /usr/share/keyrings
  echo 'deb [arch=arm64 trusted=yes] https://mirrors.tuna.tsinghua.edu.cn/ros2/ubuntu jammy main' \
    > /etc/apt/sources.list.d/ros2-tuna.list
  apt-get update
  # 注意: deb 的 Depends 里带 ros-humble-rviz2,apt 装 deb 时无论如何都会把 rviz2 拖进来
  PKGS="ros-humble-ros-base ros-humble-xacro ros-humble-robot-state-publisher ros-humble-rviz2"
  apt-get install -y $PKGS
else
  echo "== 已有 ros2,跳过 ROS 安装: $(command -v ros2)"
fi

echo "== 安装 A03 runtime deb"
apt-get install -y "$DEB"

echo "== 串口权限"
UDEV=/etc/udev/rules.d/99-feagine-a03.rules
echo 'SUBSYSTEM=="tty", ATTRS{idVendor}=="0483", ATTRS{idProduct}=="5740", MODE="0666"' > "$UDEV"
udevadm control --reload-rules && udevadm trigger || true
usermod -aG dialout "${SUDO_USER:-$USER}" || true

echo "== 环境变量写入 ~/.bashrc"
RC="/home/${SUDO_USER:-$USER}/.bashrc"
if ! grep -q 'qingyu_mechanical_arm_api' "$RC" 2>/dev/null; then
  cat >> "$RC" <<'EOF'

# FEAGINE A03 官方运行时
source /opt/ros/humble/setup.bash
if [ -f /opt/qinyu_mechanical_arm_api/install/setup.bash ]; then
  source /opt/qinyu_mechanical_arm_api/install/setup.bash
fi
EOF
fi

echo
echo "完成。重开一个终端,然后:"
echo "  插上机械臂(Type-C),确认 ls -l /dev/ttyACM0"
echo "  ros2 launch qingyu_api qingyu_api_bringup.launch.py use_rviz:=false serial_device:=/dev/ttyACM0"
echo "直连驱动(不依赖 ROS):  /usr/bin/python3 $HERE/probe.py"
