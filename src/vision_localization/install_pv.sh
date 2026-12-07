#!/usr/bin/env bash
# 一键部署 PhotonVision(AprilTag 36h11 视觉定位) 到 Debian/Ubuntu,支持 aarch64 / x86_64
#   sudo ./install_pv.sh [版本]        默认 v2026.3.4
# 已验证环境: S100 (Ubuntu 22.04 aarch64, ROS 2 Humble 预装, 无摄像头)
#
# 关键点(踩过的坑):
#   * PhotonVision 2026.x 需要 JDK 17(class file 61),官方文档写的 JDK 11 已过时
#   * 系统 apt 可能处于 broken 状态(ros 依赖),所以自带 Temurin 17 JRE,不碰 apt
#   * 服务以普通用户跑,配置落在 ~/pv/photonvision_config/photon.sqlite
set -u
VER="${1:-v2026.3.4}"
ARCH="$(uname -m)"
case "$ARCH" in
  aarch64|arm64) BIN="linuxarm64"; JARCH="aarch64" ;;
  x86_64|amd64)  BIN="linuxx64";  JARCH="x64" ;;
  *) echo "不支持的架构: $ARCH"; exit 1 ;;
esac
USER_="${SUDO_USER:-$(id -un)}"
HOME_="$(getent passwd "$USER_" | cut -d: -f6)"
PV="$HOME_/pv"
JAR="photonvision-${VER}-${BIN}.jar"

echo "==> 架构 $ARCH / 用户 $USER_ / 目录 $PV"
mkdir -p "$PV/jre" "$PV/photonvision_config"

# 1. JDK 17(自带 JRE,不依赖 apt)
if [ ! -x "$PV/jre/java17/bin/java" ]; then
  echo "==> 下载 Temurin 17 JRE"
  curl -sL --retry 3 -o /tmp/jre17.tar.gz \
    "https://api.adoptium.net/v3/binary/latest/17/ga/linux/${JARCH}/jre/hotspot/normal/eclipse?project=jdk"
  tar xzf /tmp/jre17.tar.gz -C "$PV/jre/java17" --strip-components=1 && rm -f /tmp/jre17.tar.gz
fi
"$PV/jre/java17/bin/java" -version 2>&1 | head -1

# 2. PhotonVision jar(~120 MB)
if [ ! -s "$PV/photonvision.jar" ] || [ "$(stat -c%s "$PV/photonvision.jar")" -lt 100000000 ]; then
  echo "==> 下载 $JAR"
  curl -L --retry 3 -o "$PV/photonvision.jar.part" \
    "https://github.com/PhotonVision/photonvision/releases/download/${VER}/${JAR}"
  mv "$PV/photonvision.jar.part" "$PV/photonvision.jar"
fi
ls -lh "$PV/photonvision.jar"

# 3. 摄像头体检
if ls /dev/video* >/dev/null 2>&1; then
  echo "==> 摄像头:"; ls -l /dev/v4l/by-id/ 2>/dev/null | sed 's/^/    /'
else
  echo "==> 注意: 当前没有 /dev/video*。服务能起,但 Dashboard 会提示 Set up some cameras。"
  echo "    插上 USB 摄像头后: sudo systemctl restart photonvision"
fi

# 4. systemd
cat > /etc/systemd/system/photonvision.service <<EOF
[Unit]
Description=PhotonVision (AprilTag vision)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${USER_}
WorkingDirectory=${PV}
ExecStart=${PV}/jre/java17/bin/java -Xmx768m -jar ${PV}/photonvision.jar
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable photonvision.service >/dev/null 2>&1
systemctl restart photonvision.service
sleep 8
echo "==> 服务: $(systemctl is-active photonvision.service)"
ss -ltn | grep -q ':5800' && echo "==> Web UI: http://$(hostname -I | awk '{print $1}'):5800" \
  || { echo "!! 5800 未监听,看日志:"; journalctl -u photonvision -n 30 --no-pager; }
