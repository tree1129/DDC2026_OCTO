#!/usr/bin/env bash
set -e

cd "$(dirname "$0")"

HTTP_PORT="${OCTO_HTTP_PORT:-8780}"
HTTPS_PORT="${OCTO_HTTPS_PORT:-8443}"
WS_PORT="${OCTO_WS_PORT:-8781}"

echo "=============================================================="
echo " 🐙 OCTO 小八 Agent — 地瓜 RDK 端侧一键部署启动脚本"
echo "=============================================================="

# 1. 自动生成局域网自签名证书 (解决笔记本/平板跨局域网访问 RDK 时 Chrome 摄像头与麦克风权限限制)
if [ ! -f "cert.pem" ] || [ ! -f "key.pem" ]; then
  if command -v openssl >/dev/null 2>&1; then
    echo "🔐 正在生成局域网 HTTPS 证书 (用于跨设备浏览器开启摄像头与语音)..."
    openssl req -x509 -newkey rsa:2048 -nodes \
      -keyout key.pem -out cert.pem -days 365 \
      -subj "/CN=octo-rdk.local" >/dev/null 2>&1 || true
  fi
fi

# 2. 获取地瓜开发板当前局域网 IP
LAN_IP=$(hostname -I 2>/dev/null | awk '{print $1}')
if [ -z "$LAN_IP" ]; then
  LAN_IP="127.0.0.1"
fi

echo "✅ 环境就绪（纯 Python3 标准库可零依赖运行）"
echo "--------------------------------------------------------------"
echo " 🖥️  开发板本机访问 : http://127.0.0.1:${HTTP_PORT}"
echo " 🌐  局域网电脑/平板: https://${LAN_IP}:${HTTPS_PORT}  (推荐! 支持远程摄像头&语音)"
echo "                     http://${LAN_IP}:${HTTP_PORT}"
echo " 🤖  WebSocket 桥接 : ws://${LAN_IP}:${WS_PORT}"
echo "--------------------------------------------------------------"
echo " 💡 提示: 首次打开 https://${LAN_IP}:${HTTPS_PORT} 若提示自签名证书，点击「高级 -> 继续前往」即可启用摄像头与麦克风。"
echo "=============================================================="

if [ "$1" = "--daemon" ] || [ "$1" = "-d" ]; then
  nohup python3 server.py > octo_agent.log 2>&1 &
  echo "🚀 已在后台启动 (PID: $!)，日志输出至: $(pwd)/octo_agent.log"
else
  exec python3 server.py
fi
