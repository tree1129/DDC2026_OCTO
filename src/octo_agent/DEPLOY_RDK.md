# 🐙 OCTO Agent — 地瓜 RDK (X3 / X5) 部署指南

本压缩包内含完整的 **OCTO 小八多模态意图感知与语音控制 Agent**，支持在 **地瓜 RDK Ubuntu / RDK OS (ARM64)** 上**零外网依赖一键启动**。

---

## 1. 传输到地瓜开发板并解压

在你的 Mac 终端执行（将 `192.168.127.10` 替换为地瓜板实际 IP，默认用户名通常为 `sunrise` 或 `root`）：

```bash
scp octo_agent_rdk_deploy.zip sunrise@192.168.127.10:~/
```

SSH 登录到地瓜开发板后解压并启动：

```bash
unzip -o octo_agent_rdk_deploy.zip
cd octo_agent
chmod +x deploy_rdk.sh start.sh
./deploy_rdk.sh
```

> 如需后台常驻运行（断开 SSH 不退出），执行：`./deploy_rdk.sh --daemon`

---

## 2. 打开交互界面（支持局域网开启摄像头与麦克风！）

启动后终端会自动打印地瓜板的局域网地址：
- **在笔记本 / 平板 Chrome 远程访问地瓜板（强烈推荐）**：  
  打开 `https://<地瓜板IP>:8443`（首次点击浏览器「高级 -> 继续前往」即可正常授予**摄像头点头识别**与**麦克风语音控制**权限！）
- **在地瓜板外接 HDMI 屏幕本机访问**：  
  打开 `http://127.0.0.1:8780`

---

## 3. 对接真实机械臂电机 / ROS2 / 串口

你有两种极简方式把小八的意图指令接到真实连续体机械臂：

### 方式 A：直接修改 `rdk_hardware_driver.py`（同进程零延迟，推荐）
`server.py` 每次识别到语音或点头意图，都会自动调用 `rdk_hardware_driver.py` 中的 `execute_arm_command(action_id, arm_command, full_packet)`：
- **串口直连下位机**：直接通过环境变量指定串口即可自动下发 JSON 控制帧：
  ```bash
  OCTO_SERIAL_PORT=/dev/ttyUSB0 OCTO_SERIAL_BAUD=115200 ./deploy_rdk.sh
  ```
- **ROS2 / CAN / 自定义协议**：直接在 `rdk_hardware_driver.py` 的 `execute_arm_command()` 函数内填入你的控制函数即可。

### 方式 B：通过 WebSocket 跨进程/跨语言订阅
如果机械臂控制节点在另一个 Python / C++ / ROS2 进程中运行，直接连接 `ws://127.0.0.1:8781`（参考 `rdk_arm_client.py`，需安装 `pip3 install websockets`）。
