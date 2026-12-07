# OCTO 具身柔性超肢系统架构与核心算法白皮书

> **OCTO: An On-Device Proactive Continuum Supernumerary Robotic Limb for Seamless Human Augmentation**  
> **硬件算力底座**：地瓜机器人 RDK S100P (`aarch64`, `Linux 6.1.158-rt58 PREEMPT_RT` 实时内核)  
> **执行器本体**：仿生绳驱三段连续体柔性机械臂 (Tendon-Driven 3-Segment Continuum Manipulator)

---

## 1. 范式重构：从“刚性工业执行器”到“具身柔性超肢 (Soft SRL)”

传统协助机器人（Assistive Manipulators）长期受困于**“高刚度碰撞风险”**与**“高交互认知负荷”**的双重瓶颈：刚性连杆机构难以在无安全围栏的贴脸距离（`< 5 cm`）内与人体安全共融，而重度依赖语音唤醒或手柄遥操作的交互方式又会频繁打断人类原有的心流（Flow State）。

**OCTO** 提出了一种面向日常增强与无障碍照护的**具身柔性第三只手（Supernumerary Soft Robotic Limb, Soft-SRL）**架构，在三个核心维度实现突破：

1. **物理层顺应安全（Intrinsic Mechanical Compliance）**：以仿生绳驱连续体骨架与高顺应性末端缓冲夹爪替代刚性关节，赋予本体天然的被动柔顺度，不仅能无损包络夹持薯片、棉花糖等脆弱非刚体，更允许贴近面部与穿戴于肩头零距离作业。
2. **控制层本体力感知（Sensorless Proprioceptive Interaction）**：摒弃昂贵笨重的六维力/力矩传感器，将连续体柔性骨架本身作为高灵敏度弹性换能器，直接从高频关节曲率微扰能量中解码人机接触与**“咬合取食”**意图。
3. **计算层全端侧闭环（Zero-Cloud Edge Autonomy）**：依托 **地瓜 RDK S100P** 异构端侧算力与 `PREEMPT_RT` 实时内核，在本地完成多视角视觉感知、运动学逆解与 `50~100 Hz` 连续体张力/曲率闭环控制。

---

## 2. 核心算法与工程突破

### 2.1 三段分段常曲率（PCC）运动学建模与阻尼最小二乘实时逆解
**源码实现**：[`src/a03_control/web/a03_web.py`](../src/a03_control/web/a03_web.py)

连续体柔性臂由 3 段长度均为 $L = 0.16\text{ m}$ 的绳驱柔性段串联而成（基座高度 $z_0 = 0.1675\text{ m}$），每段由弯曲角 $\theta_i \in [0, \theta_{i,\max}]$ 与弯曲平面方位角 $\phi_i \in [-180^\circ, 180^\circ]$ 描述。基于分段常曲率（Piecewise Constant Curvature, PCC）假设，单段齐次变换矩阵由对称半角旋转与弦向平移复合而成，末端在基座系下的正运动学（Forward Kinematics）为：

$$
{}^{B}\mathbf{T}_{E}(\boldsymbol{\theta}, \boldsymbol{\phi}) = \mathbf{T}_z(z_0) \prod_{i=1}^{3} \left[ \mathbf{R}_z(\phi_i)\,\mathbf{R}_y\!\left(\frac{\theta_i}{2}\right)\mathbf{T}_z\!\left(\frac{L}{2}\right)\mathbf{R}_y\!\left(\frac{\theta_i}{2}\right)\mathbf{T}_z\!\left(\frac{L}{2}\right) \right]
$$

针对固件底层 `0x10` 逆解帧无闭环收敛能力、且三段式无独立球腕构型存在位置-姿态强耦合的工程挑战，我们在 RDK S100P 主机侧设计了**共面方位解耦 + 正则化 Levenberg-Marquardt（LM）实时逆运动学求解器**：

1. **共面方位角解析解耦**：令三段共享弯曲主平面 $\phi = \operatorname{atan2}(y_d, x_d)$，结合方位角非线性增益补偿（`PHI_GAIN = 0.70`）与最短角路径解缠绕（Shortest-Arc Unwrapping），消除 $\pm 180^\circ$ 跳变奇异。
2. **曲率饱和正则化 LM 优化**：在主平面 $(r, z)$ 内构建带曲率上限惩罚项的目标泛函：
   $$
   \min_{\boldsymbol{\theta}} \; \left\| \begin{bmatrix} r(\boldsymbol{\theta}) - \sqrt{x_d^2 + y_d^2} \\ z(\boldsymbol{\theta}) - z_d \end{bmatrix} \right\|_2 + \gamma \sum_{i=1}^{3} \left( \frac{\theta_i}{\theta_{i,\text{cap}}} \right)^2
   $$
   通过多初值并行阻尼高斯-牛顿迭代（`< 80` 步微秒级收敛），有效避免单段过度弯曲进入绳索死区（`> 30°` 非线性饱和区）。

---

### 2.2 零外置力传感的“本体感知咬合自释放”算法（Proprioceptive Bite Detection）
**源码实现**：[`src/a03_control/web/a03_web.py` (`DirectArm._feed_watch`)](../src/a03_control/web/a03_web.py)

在近身喂食（`For fun` / `For care`）场景中，如何判断用户已经用嘴稳稳咬住食物并在毫秒内松开夹爪，是决定“无感体验”的关键。OCTO 利用柔性连续体臂的被动顺应特性，将人嘴咬合瞬间施加在末端的小幅牵引力映射为 6 通道关节角（$a_1, a_2, a_3, b_1, b_2, b_3$）的高频瞬态微扰能量：

$$
E_{\text{bite}}(t) = \max_{c \in \{1,\dots,6\}} \frac{1}{N - 1} \sum_{k=1}^{N - 1} \left| q_c(t_k) - q_c(t_{k-1}) \right|
$$

- **实测信噪比特性（48 Hz 采样窗口 $0.2\text{ s}$）**：
  - 悬停静置基线噪声：`p95 = 0.15°`（均值 `~0.03°`）
  - 轻柔咬合瞬态响应：`p50 = 0.82°`（区间 `0.50° ~ 3.50°`）
  - 判决准则：设定能量阈值 `thr = 0.30°` 并配合持续驻留滤波（`hold_s` 连续帧确认），实现 **> 5.4 倍信噪比裕度**与**实测零误触发**的“咬住即松爪”顺应交互。

---

### 2.3 绳驱粘滑迟滞（Stick-Slip Hysteresis）多拍迭代收敛与安全包络流控
**源码实现**：[`src/a03_control/a03.py`](../src/a03_control/a03.py) · [`src/a03_control/web/teach.py`](../src/a03_control/web/teach.py)

针对绳驱连续体结构固有的鲍登线摩擦迟滞、粘滑蠕变（Stick-Slip Creep）以及近端 $\theta_1 \approx 2^\circ$ 静摩擦死区：
- **双层速率受限流控（50 Hz Slew-Rate Streaming）**：控制环严格限制角速度上限 `SLEW_DEG_S = 60°/s`，叠加比例跟踪前馈补偿 $q_{\text{cmd}} \leftarrow q_{\text{target}} + K_p (q_{\text{target}} - q_{\text{meas}})$（$K_p = 0.30$），杜绝近身操作中的阶跃甩动。
- **多拍稳态判定与残差迭代学习示教（Iterative Settle-and-Correct Replay）**：在 `teach_run` 中引入平稳窗口判据（最短等待 `4.0 s` 跨越粘滑平台期 + 连续 `1.5 s` 内全关节波动 $\le 0.4^\circ$），并在到位后对残差执行限幅比例迭代修正（最多 2 次闭环微调），将重复定位精度稳定收敛至死区极限（`≤ 2.0°`）。

---

### 2.4 眼在手内（Eye-in-Hand）+ 6-DoF AprilTag 混合空间视觉架构
**源码实现**：[`src/a03_control/yolo/preview_s100.py`](../src/a03_control/yolo/preview_s100.py) · [`src/vision_localization/pv_bridge.py`](../src/vision_localization/pv_bridge.py)

为同时兼顾“任意形态食物/工具的语义发现”与“克服连续体重力下垂的绝对空间定位”，系统采用双层解耦视觉架构：

1. **零抢占视频总线（Shared V4L2-MJPEG Hub）**：由 `a03_web.py` 维护常驻 `ffmpeg v4l2` 硬件 MJPEG 零拷贝采集管道，对外分发 `/api/snap` 单帧抓取与 `/api/stream` 实时流，彻底解决 Linux 下多视觉进程争抢 `/dev/video*` 句柄的痛点。
2. **端侧轻量化 ONNX + VLM 协同语义定位**：
   - 高频实时通路：`preview_s100.py` 基于 S100P 多线程 OpenCV DNN 直接加载自训练 `food_v3_512.onnx`（`512×512` Letterbox + NMS），无需笨重的 PyTorch 运行时即可在端侧实时输出食物包围盒。
   - 开放词汇精细通路：结合多模态视觉提示（`vlm_food_locator_prompt.txt`）对盘中多品类零食进行归一化质心提取 $(c_x, c_y) \in [0, 1]^2$。
3. **PhotonVision (NT4) + AprilTag `tag36h11` 外部空间闭环**：
   - 外部/穿戴式环境相机（如 Orbbec Gemini）结合 ChArUco 内参标定与 `tag36h11` 靶标，通过 `pv_bridge.py` 经 NetworkTables v4（`:5810`）以 `30 Hz` 订阅末端真实三维坐标与姿态四元数 $(x, y, z, q_w, q_x, q_y, q_z)$ 并注入 `/api/tag`。
   - 直接在相机观测空间构建位置视觉伺服（PBVS），将连续体开环 `40~60 mm` 的重力形变残差压缩至毫米级抓取容差之内。

---

## 3. 双后端容错硬件抽象层与多模态意图协同（Full-Stack Architecture）

### 3.1 具身多模态意图决策层（`src/octo_agent/`）
位于控制栈顶层的 **OCTO Agent** 负责将非结构化的人类微姿态与自然语言转化为底层连续体动作原语：
- **主动时间-状态机触发**：监测用餐时段与双手占用上下文，主动挂起低打扰投喂建议（Pending Intent Proposal）。
- **双模面部微姿态状态解码**：在线支持 MediaPipe 478 点三维人脸几何比值解算，离线自动降级至基于 YCbCr 肤色分割与亚像素块匹配（SAD Optical Flow）的俯仰/偏航振荡检测器及下唇暗腔比检测器，实现**点头确认（Nod）**、**摇头撤回（Shake）**与**张嘴即喂（Mouth-Open）**的零口令交互。
- **硬件无缝直通**：通过 `rdk_hardware_driver.py` 直接联动 `a03_web.py` 的 `/api/teach/goto`、`/api/feed`（自动武装本体感知咬合检测器）与 `/api/set` 关节流控通道。

```mermaid
flowchart TB
    subgraph Apps["上层交互与感知客户端"]
        AGENT["OCTO 多模态意图 Agent (:8780 / HTTPS :8443)<br/>主动知饥 · 点头/张嘴识别 · 自然语音控制"]
        UI["Web 实时遥操作与示教台 (:8000)"]
        YOLO["S100 端侧食物检测 (food_v3_512.onnx)"]
        PV["PhotonVision NT4 AprilTag 6D 桥接 (:5810)"]
    end

    subgraph Core["RDK S100P 核心闭环控制引擎 (a03_web.py)"]
        IK["三段 PCC 正/逆运动学 (LM 阻尼最小二乘)"]
        BITE["零力传感咬合能量监测 (_feed_watch)"]
        TEACH["粘滑迟滞多拍迭代示教器 (teach_run)"]
        MJPEG["零拷贝 V4L2 MJPEG 视频分发中枢"]
    end

    subgraph HAL["双模容错硬件抽象层 + Watchdog 自愈守护"]
        DIRECT["DirectArm: 100Hz 原生串口协议栈 (0xFF 0xFE 帧引擎)"]
        ROS["RosArm: ROS 2 Humble (/qingyu_api & /raw_feedback)"]
    end

    subgraph HW["物理本体层"]
        STM["STM32 VCP 肌腱驱动控制器 (/dev/ttyACM0)"]
        CAM["Eye-in-Hand 腕部相机 & 环境深度相机"]
    end

    AGENT -- "REST (/api/teach/goto & /api/feed) / WS" --> Core
    UI <--> Core
    YOLO <-- "拉取 /api/stream" --> MJPEG
    PV -- "POST /api/tag (6-DoF Pose)" --> Core
    Core --> IK & BITE & TEACH
    IK --> DIRECT & ROS
    DIRECT & ROS <--> STM
    CAM --> MJPEG & PV
```
