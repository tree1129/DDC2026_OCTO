<div align="center">

<img src="./assets/banner/octo_banner.jpg" alt="OCTO - 你身边的柔性第三只手" width="100%" />

<br />

# 🐙 OCTO — 具身主动感知连续体柔性第三只手

**Proactive On-Device Continuum Supernumerary Robotic Limb · 温暖有爱，触手可及**

[![Hackathon](https://img.shields.io/badge/DDC_2026-地瓜黑客松参赛作品-FF6B35?style=for-the-badge)](https://github.com/tree1129/DDC2026_OCTO)
[![Compute](https://img.shields.io/badge/D--Robotics-RDK_S100P_PREEMPT__RT-00A8E8?style=for-the-badge)](./docs/S100_HARDWARE_GUIDE.md)
[![Agent](https://img.shields.io/badge/Embodied_Agent-主动知饥与点头无感交互-EC4899?style=for-the-badge)](./src/octo_agent/README.md)
[![Actuation](https://img.shields.io/badge/Soft_Robotics-绳驱三段连续体臂-2EC4B6?style=for-the-badge)](./docs/SYSTEM_DESIGN.md)
[![Control](https://img.shields.io/badge/Proprioception-无力传感本体咬合感知-9B5DE5?style=for-the-badge)](./src/a03_control/web/a03_web.py)

> **“我们天生只有两只手，但总有些时刻，你希望多出一只。”**  
> **端侧主动视觉意图理解 × 分段常曲率实时逆解 × 零力传感本体顺应交互**  
> **让你玩得更尽兴，做事更从容，活得更自在。**

🎬 **[观看完整高清实机演示视频 (MP4)](./assets/video/octo_demo.mp4)** · 📄 **[阅读具身架构与算法白皮书](./docs/SYSTEM_DESIGN.md)** · 🛠️ **[RDK S100P 硬件部署手册](./docs/S100_HARDWARE_GUIDE.md)**

</div>

---

## 💡 项目概述：重新定义贴身人机共融的“第三只手”

**OCTO** 是一款基于 **地瓜机器人 RDK S100P** 端侧实时算力平台与**仿生绳驱连续体柔性臂（Feagine A03）**构建的**具身柔性超肢系统（Supernumerary Soft Robotic Limb, Soft-SRL）**。

不同于体积笨重、存在刚性碰撞风险且依赖繁琐口令的传统机械臂，OCTO 像一位**有自己想法的默契搭档**：
- **主动感知，免唤醒无感协同**：融合腕部第一视角（Eye-in-Hand）与外部空间视觉，主动理解用户手部占用状态与当下场景意图——无需反复开口指挥，便能适时伸手完成**近身投喂、焊点补光、自动排烟、单手协同拧瓶盖**等精细配合。
- **全端侧实时闭环，零心流打断**：视觉推理、连续体运动学逆解与 `50~100 Hz` 肌腱曲率流控全部在 **RDK S100P (`PREEMPT_RT` 实时内核)** 本地毫秒级闭环完成，零云端延迟、零隐私外泄。
- **天生柔顺，桌面/穿戴双栖安全**：轻量化连续体骨架支持**桌面伴侣**与**肩部可穿戴超肢**双形态切换；天然的被动机械顺应性配合自研**本体感知咬合自释放算法**，即便贴近面部与嘴唇零距离交互，依然温柔有分寸。

| 维度 | 传统刚性协作臂方案 | 🐙 OCTO 具身柔性超肢方案 |
| :--- | :--- | :--- |
| **物理安全性** | 刚性连杆惯量大，近脸交互存在磕碰隐患 | **仿生绳驱连续体 + 海绵缓冲夹爪**，天然被动柔顺，可夹薯片毫发无损 |
| **接触力感知** | 依赖昂贵笨重的末端六维力传感器 | **自研无传感本体咬合检测**，利用连续体曲率微扰能量实现“咬住即松爪” |
| **空间定位精度** | 依赖固定底座精密标定，移位即失效 | **PCC 阻尼最小二乘逆解 + AprilTag 6D 视觉伺服**，动态消除柔性臂重力下垂 |
| **交互心流体验** | 依赖唤醒词或手动摇杆，频繁打断专注事务 | **RDK S100P 全端侧本地闭环**，看懂场面主动伸手，响应于起念瞬间 |
| **部署形态** | 固定工位安装，沉重难携带 | **整机轻盈便携**，支持桌面即放即用与肩部无障碍穿戴 |

---

## 🔬 五大核心自研技术突破

### 1. 多模态主动意图感知与微姿态无感交互 Agent（Proactive Embodied Agent）
> 源码：[`src/octo_agent/server.py`](./src/octo_agent/server.py) · [`src/octo_agent/static/vision.js`](./src/octo_agent/static/vision.js) · [`src/octo_agent/static/octo_canvas.js`](./src/octo_agent/static/octo_canvas.js)

为彻底消除“每次交互都要喊唤醒词下口令”的割裂感，我们构建了拟人化的**八爪鱼具身意图决策中枢（OCTO Agent）**：
- **时空上下文主动知饥（Temporal-Contextual Anticipation）**：融合时间节律、手部忙碌度与场景状态，在用餐/能量补给窗口主动发起非侵入式投喂建议，无需用户率先开口。
- **端侧双引擎微姿态解码（Head-Nod / Shake / Mouth-Open）**：内置 MediaPipe 3D 人脸网格与零外网依赖的纯端侧亚像素块匹配光流 + 唇部空腔检测双引擎——**点点头（`Nod`）**即可确认意图或根据当前场景默契执行默认协助，**摇摇头（`Shake`）**柔顺撤回待机，**张嘴（`Mouth-Open`）**持续 `580 ms` 即刻触发无声投喂。
- **口语化语义路由与连续体数字孪生**：支持模糊口语意图直达、空间增量语音微调（如*“往左一点、抬高一点”*）以及可选 OpenAI 协议大模型长程推理，并在前端以 `60 fps` 实时渲染八爪鱼视线追踪交互与三段式连续体柔性臂数字孪生。

### 2. 无外置力传感的“本体感知咬合自释放”控制（Proprioceptive Bite-Release）
> 源码：[`src/a03_control/web/a03_web.py` (`DirectArm._feed_watch`)](./src/a03_control/web/a03_web.py)

近身喂食最大的难点在于**无需用户吐字发令即可在咬住食物瞬间自然松爪**。我们创新性地将连续体柔性骨架本身作为弹性力学换能器，在 `50 Hz` 控制环中实时提取 `200 ms` 滑动窗内 6 通道关节角的瞬态微扰能量：

$$
E_{\text{bite}}(t) = \max_{c \in \{1,\dots,6\}} \frac{1}{N - 1} \sum_{k=1}^{N - 1} \left| q_c(t_k) - q_c(t_{k-1}) \right|
$$

基于 48 Hz 实机遥测标定，静置悬停基线 `p95 = 0.15°`，而人嘴轻柔咬合食物瞬间的本体微扰中位数达 `p50 = 0.82°`（信噪比 **> 5.4×**）。在无需任何外部力传感器的前提下，以 `0.30°` 能量阈值实现了**实测零误报的“轻咬即松”丝滑投喂体验**。

### 3. 三段常曲率（PCC）建模与正则化 Levenberg-Marquardt 主机侧实时逆解
> 源码：[`src/a03_control/web/a03_web.py` (`pcc_fk` / `pcc_ik`)](./src/a03_control/web/a03_web.py) · [`src/a03_control/web/teach.py`](./src/a03_control/web/teach.py)

针对绳驱连续体机械臂固有的鲍登线摩擦迟滞（Stick-Slip Hysteresis）、方位角非线性映射以及近端段 `~2°` 静摩擦死区：
- **$\mathrm{SE}(3)$ 分段常曲率正/逆解**：构建三段串联对称半角 PCC 正运动学模型，并在 RDK S100P 端侧通过带曲率饱和惩罚项的 **Levenberg-Marquardt 阻尼最小二乘优化器**微秒级求解笛卡尔空间目标逆解。
- **粘滑蠕变多拍收敛与安全流控**：结合 `60°/s` 角速度限幅插值、最短弧方位解缠绕、比例反馈前馈补偿（`KP_TRACK = 0.30`）与多拍稳态残差修正示教器（`teach_run`），彻底攻克连续体慢爬迟滞与阶跃甩动问题。

### 4. Eye-in-Hand 端侧检测 + 6-DoF AprilTag 混合视觉伺服架构
> 源码：[`src/a03_control/yolo/preview_s100.py`](./src/a03_control/yolo/preview_s100.py) · [`src/a03_control/yolo/food_v3_512.onnx`](./src/a03_control/yolo/food_v3_512.onnx) · [`src/vision_localization/pv_bridge.py`](./src/vision_localization/pv_bridge.py)

- **零句柄冲突视频分发中枢**：通过常驻 `V4L2-MJPEG` 零拷贝内存流（`/api/stream` & `/api/snap`）解耦相机硬件与下游多消费者进程。
- **端侧自训练食物检测 + VLM 空间定位**：在 RDK S100P 上免重型深度学习依赖直接驱动自训练 `food_v3_512.onnx` 模型实时检测盘中食物，并支持多模态 VLM 俯拍归一化质心提取。
- **6-DoF AprilTag 外部视觉闭环**：结合穿戴/全局环境相机（Orbbec Gemini）与 PhotonVision（NT4 `:5810` `tag36h11` 亚像素解算），实时追踪末端在相机空间中的真实 6D 位姿（`/api/tag`），通过视觉伺服闭环直接消除绳驱臂 `40~60 mm` 的开环重力下垂误差。

### 5. RDK S100P 双模容错硬件抽象层（100Hz 原生协议栈 & ROS 2 Humble）
> 源码：[`src/a03_control/a03.py`](./src/a03_control/a03.py) · [`docs/S100_HARDWARE_GUIDE.md`](./docs/S100_HARDWARE_GUIDE.md)

完整实现 `0xFF 0xFE` 100 Hz 二进制串口直连帧引擎（`DirectArm`）与 ROS 2 Humble `/qingyu_api` 分布式中间件（`RosArm`）双后端无缝热切换，内置 USB `by-id` 断线自重连、控制线程 Watchdog 5 秒自愈守护与重启无冲击位姿保持（`last_target.json`）。

---

## 🏗️ 系统整体架构（End-to-End Edge Architecture）

```mermaid
flowchart LR
    subgraph AgentLayer["🧠 具身多模态意图 Agent (:8780)"]
        G1["主动知饥与上下文状态机"]
        G2["微姿态视觉引擎 (点头/摇头/张嘴)"]
        G3["自然语音控制 & 连续体数字孪生"]
    end

    subgraph Perception["👁️ 多视角空间与语义感知"]
        P1["Eye-in-Hand 腕部相机<br/>零拷贝 MJPEG 流 (/api/stream)"]
        P2["端侧食物检测引擎<br/>food_v3_512.onnx + VLM 质心定位"]
        P3["穿戴/环境相机 (Gemini)<br/>PhotonVision AprilTag 6-DoF 定位"]
    end

    subgraph EdgeCore["⚡ 地瓜 RDK S100P 实时控制中枢 (PREEMPT_RT)"]
        C1["场景意图执行 & 多拍收敛示教<br/>(抓取 / 盘子 / 贴脸递送 / 补光排烟)"]
        C2["3-Segment PCC 运动学引擎<br/>正则化 LM 实时逆解 + 60°/s 限速流控"]
        C3["无传感本体咬合检测器<br/>200ms 曲率微扰能量滤波 (SNR > 5.4x)"]
    end

    subgraph Actuation["🪶 仿生连续体执行与人机共融"]
        A1["双模容错总线 (50-100Hz)<br/>原生 0x38 协议栈 / ROS 2 Humble"]
        A2["Feagine A03 绳驱柔性臂<br/>桌面伴侣态 / 肩部穿戴超肢态"]
        A3["高顺应海绵缓冲夹爪<br/>无损抓取薯片 · 咬住即松安全投喂"]
    end

    G1 & G2 & G3 -- "REST / WS :8781" --> C1
    P1 --> P2
    P2 --> C1
    P3 -- "NT4 :5810 -> /api/tag" --> C2
    C1 --> C2
    C2 --> A1
    A1 --> A2
    A2 --> A3
    A2 -- "100Hz 六维曲率反馈" --> C3
    C3 -- "能量跃迁 > 0.30° 自动松爪" --> A3
```

---

## 🤖 硬件本体与黑客松现场实机验证

<table>
  <tr>
    <td width="45%" align="center">
      <img src="./assets/hardware/octo_soft_gripper_chip.jpg" alt="OCTO 柔性臂与缓冲夹爪夹取薯片" height="340" />
      <br />
      <sub><b>仿生绳驱连续体臂 + Eye-in-Hand 腕部相机 + 柔性缓冲夹爪</b><br />高顺应包络控制，轻柔夹持易碎薯片亦毫发无损</sub>
    </td>
    <td width="55%" align="center">
      <img src="./assets/hardware/octo_gaming_live.jpg" alt="OCTO 游戏场景实机运行与实时视觉画面" height="340" />
      <br />
      <sub><b>DDC 2026 黑客松现场全端侧闭环运行</b><br />双人沉浸游戏激战同时，端侧实时定位盘中食物并自主抓取投喂</sub>
    </td>
  </tr>
</table>

---

## 🎯 三大具身应用场景与实机闭环演示

<div align="center">
  <img src="./assets/banner/scenarios_overview.jpg" alt="OCTO 三大使用场景：For fun / For help / For care" width="100%" />
</div>

<br />

### 🎮 1. For fun · 第三只手（娱乐心流零打断）

> **打游戏正上头时顺手递来零食饮料，弹琴手不离键时悄悄帮你翻一页谱——不打断每一刻沉浸的热爱，让体验更尽兴。**

玩家双手紧握手柄激战《胡闹厨房》时，OCTO 通过腕部视觉锁定盘中棉花糖/薯片，柔顺抓取并递送至嘴边；玩家轻咬食物瞬间，**本体感知咬合检测器（`_feed_watch`）**自动感应曲率微扰并松开夹爪，全程手不离柄、无需一句口令。

<div align="center">
  <img src="./assets/scenes/fun_demo.gif" alt="For fun 实机演示动图" width="74%" />
</div>

| ① 双手紧握手柄激战正酣 | ② Eye-in-Hand 视觉精准定位抓取 | ③ 贴脸递送，轻咬瞬间自动松爪 |
| :---: | :---: | :---: |
| <img src="./assets/scenes/fun_1_controller.jpg" alt="双手紧握手柄" width="100%" /> | <img src="./assets/scenes/fun_2_wrist_view.jpg" alt="腕部第一视角抓取棉花糖" width="100%" /> | <img src="./assets/scenes/fun_3_feeding.jpg" alt="递送到嘴边" width="100%" /> |

---

### 🛠️ 2. For help · 贴身副手（精细作业默契搭档）

> **面向双手被占满或手部暂时受限的作业场景，TA 默契补上缺失的那半边配合——随时凑近打光、吹散焊烟、拿稳日常小物，不再手忙脚乱。**

工程师双手持烙铁与焊锡丝专注焊接开发板时，无需唤醒词，OCTO 主动理解作业阶段：先将高显色补光灯稳稳悬停至焊点正上方照亮细节；当焊锡松香白烟刚冒起时，又默契递上微型排烟风扇轻轻吹散烟雾。

<div align="center">
  <img src="./assets/scenes/help_demo.gif" alt="For help 实机演示动图" width="74%" />
</div>

| ① 双手忙于精细电路板焊接 | ② 无需开口，主动把光递到眼前 | ③ 白烟刚冒起，主动替你轻轻吹散 |
| :---: | :---: | :---: |
| <img src="./assets/scenes/help_1_soldering.jpg" alt="双手专注焊接" width="100%" /> | <img src="./assets/scenes/help_2_lighting.jpg" alt="主动递送补光灯" width="100%" /> | <img src="./assets/scenes/help_3_fume_blowing.jpg" alt="主动吹散焊锡白烟" width="100%" /> |

---

### 💛 3. For care · 温柔守护（可穿戴超肢与无障碍照护）

> **面向单手受限、帕金森手部震颤或卧床照护群体，TA 以安全温柔的近身协同，帮人拧开水瓶、稳稳吃上一口饭、喝上一口水。**

当一只手臂受伤悬吊、生活只留给你一只手面对拧不开的矿泉水瓶时，**穿戴在肩头的 OCTO** 轻柔从肩后探出，稳稳夹紧瓶盖配合单手旋拧打开，并替你拿好瓶盖辅助饮水——让那些原本“卡住”的日常小事，一下就松开了。

<div align="center">
  <img src="./assets/scenes/care_demo.gif" alt="For care 实机演示动图" width="74%" />
</div>

| ① 单手受限场景，肩部超肢穿戴态 | ② 轻柔探出稳夹瓶盖，协同单手旋开 | ③ 替持瓶盖，从容单手饮水 |
| :---: | :---: | :---: |
| <img src="./assets/scenes/care_1_one_hand.jpg" alt="单手受限与肩部穿戴形态" width="100%" /> | <img src="./assets/scenes/care_2_unscrew_cap.jpg" alt="配合单手拧开瓶盖" width="100%" /> | <img src="./assets/scenes/care_3_drinking.jpg" alt="替拿瓶盖单手喝水" width="100%" /> |

---

## ⚡ 地瓜 RDK S100P 快速部署与运行指南

### 1. 板端环境一键初始化（Ubuntu 22.04 ARM64 / RDK OS）

```bash
cd src/a03_control
sudo bash install_on_board.sh          # 自动配置 pyserial、ROS 2 Humble 依赖与 STM32 VCP udev 权限
```

### 2. 启动一体化闭环控制引擎与数字孪生面板（推荐直连低延迟模式）

```bash
cd src/a03_control/scripts
./web_start.sh 8000 direct             # 启动 50Hz 连续体流控、PCC 逆解、咬合监测与末端 MJPEG 视频中枢
# 浏览器打开 http://<S100P_IP>:8000 即可进入实时状态监控、笛卡尔/关节控制与自动投喂界面
```

### 3. 启动 S100P 端侧食物目标检测与 AprilTag 6-DoF 视觉伺服桥

```bash
# 终端 A：启动基于 OpenCV-DNN 的端侧实时食物检测 (共享 /api/stream 零冲突拉流)
cd src/a03_control/yolo
python3 preview_s100.py --small

# 终端 B：启动 PhotonVision (NT4 :5810) -> A03 (/api/tag) 6-DoF 位姿闭环桥接
cd src/vision_localization
python3 pv_bridge.py --host 127.0.0.1 --post
```

### 4. 关键交互流形示教录制与闭环回放

```bash
cd src/a03_control/web
python3 teach.py record plate          # 记录盘子上方观测/取食点
python3 teach.py record mouth          # 记录贴脸安全递送点
python3 teach.py toggle                # 粘滑迟滞自补偿闭环往返切换
```

### 5. 启动八爪鱼多模态主动意图与语音/点头交互 Agent

```bash
cd src/octo_agent
A03_BOARD_URL=http://127.0.0.1:8000 ./deploy_rdk.sh
# 本机打开 http://127.0.0.1:8780 (或跨设备打开 https://<S100P_IP>:8443 启用远程摄像头点头识别与麦克风语音控制)
```

---

## 📂 工程目录全景

```text
DDC2026_OCTO/
├── README.md                                        # 项目总览、核心技术创新与实机演示
├── src/
│   ├── octo_agent/                                  # 具身多模态主动意图感知与语音/点头交互 Agent
│   │   ├── server.py                                # 毫秒级本地多模态意图推理引擎 + HTTP/HTTPS/WS 桥接中枢
│   │   ├── rdk_hardware_driver.py                   # 原生对接 A03 闭环引擎 (:8000) 与串口硬件驱动钩子
│   │   ├── rdk_arm_client.py                        # 跨进程 WebSocket 实时控制帧订阅客户端
│   │   ├── deploy_rdk.sh                            # RDK S100P 端侧一键部署脚本 (自动签发局域网 HTTPS 证书)
│   │   └── static/                                  # 八爪鱼视线交互界面、双模点头/张嘴视觉引擎与连续体数字孪生
│   ├── a03_control/                                 # 连续体柔性臂核心控制、运动学与顺应交互栈
│   │   ├── a03.py                                   # 100Hz 原生串口帧协议驱动 (0x01 流控 / 0x38 反馈)
│   │   ├── calib_scan.py                            # 三维工作空间网格自动扫描标定引擎
│   │   ├── demo.py                                  # 连续体柔顺运动基元自检演示
│   │   ├── calib_table.json                         # 100 点空间实测标定映射表
│   │   ├── feed_cfg.json                            # 本体感知咬合释放能量阈值配置
│   │   ├── teach_poses.json                         # 关键交互点位示教参数
│   │   ├── install_on_board.sh                      # RDK S100P 端侧环境与 udev 规则一键部署
│   │   ├── scripts/                                 # 50Hz 安全关节流控、494帧/秒总线探针与服务管理脚本
│   │   ├── web/
│   │   │   ├── a03_web.py                           # 核心闭环引擎：PCC LM逆解 + 无传感咬合松爪 + 零拷贝视频流
│   │   │   ├── index.html                           # 实时遥测曲线、笛卡尔/关节控制与示教 Web 控制台
│   │   │   └── teach.py                             # 粘滑迟滞多拍稳态收敛示教器
│   │   └── yolo/
│   │       ├── preview_s100.py                      # S100P 端侧免重型框架实时食物检测管线
│   │       ├── food_v3_512.onnx                     # 自训练 512×512 食物检测 ONNX 模型权重
│   │       └── vlm_food_locator_prompt.txt          # 开放词汇多模态食物中心定位提示词
│   └── vision_localization/                         # 6-DoF 外部空间基准定位与视觉伺服模块
│       ├── pv_bridge.py                             # PhotonVision NetworkTables v4 实时 6D 位姿桥接器
│       ├── install_pv.sh                            # S100P 自包含离线 PhotonVision 服务安装脚本
│       └── README_PV.md                             # AprilTag 36h11 亚像素标定与 PBVS 视觉伺服规范
├── docs/
│   ├── SYSTEM_DESIGN.md                             # 具身柔性超肢系统架构与核心算法白皮书
│   ├── S100_HARDWARE_GUIDE.md                       # 地瓜 RDK S100P 硬件部署、协议解析与实测精度手册
│   └── BOARD_MIGRATION.md                           # ARM64 端侧迁移与反馈帧状态机说明
└── assets/                                          # 品牌海报、硬件特写、三大场景高清分镜/GIF 与完整演示视频
```

---

<div align="center">

**OCTO —— 你身边的柔性第三只手**  
*端侧具身感知 · 天生柔顺安全 · 温暖触手可及*

Crafted with ❤️ for **DDC 2026 地瓜机器人黑客松**

</div>
