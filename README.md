<div align="center">

<img src="./assets/banner/octo_banner.jpg" alt="OCTO - 你身边的柔性第三只手" width="100%" />

<br />

# 🐙 OCTO — 你身边的柔性第三只手

**Your Soft Third Hand · 温暖有爱，触手可及**

[![Event](https://img.shields.io/badge/DDC_2026-地瓜黑客松-FF6B35?style=for-the-badge)](https://github.com/tree1129/DDC2026_OCTO)
[![Edge AI](https://img.shields.io/badge/Edge_AI-端侧本地闭环-00A8E8?style=for-the-badge)](./docs/SYSTEM_DESIGN.md)
[![Soft Robotics](https://img.shields.io/badge/Soft_Robotics-连续体柔性臂-2EC4B6?style=for-the-badge)](./docs/SYSTEM_DESIGN.md)
[![Interaction](https://img.shields.io/badge/Zero_Command-主动无感交互-9B5DE5?style=for-the-badge)](./assets/video/octo_demo.mp4)

> **“我们天生只有两只手，但总有些时刻，你希望多出一只。”**  
> **让你玩得更尽兴，做事更从容，活得更自在。**

🎬 **[点击观看完整高清实机演示视频 (MP4, 含配乐)](./assets/video/octo_demo.mp4)** · 📖 **[查看系统设计说明](./docs/SYSTEM_DESIGN.md)**

</div>

---

## ✨ 项目简介

**OCTO 是你身边的柔性第三只手。**

TA 像一位有自己想法的默契搭档，具备**视觉与意图理解能力**，能够主动感知眼前场景、识别你的当下需求——**无需反复开口指挥**，便会主动伸手帮你完成递水喂食、补光排烟、拧瓶盖、接物等事项。

视觉判断与运动控制均在**端侧本地完成**、几乎没有延迟，做到了真正的**无感交互**，总能在你刚起念头的那一刻恰到好处地响应，不打断正在专注进行的事。同时，TA 本身**轻便安全**——整机轻盈便携，支持桌面与肩部穿戴多形态使用，随身携带没有负担；天生柔顺的柔性臂结构让动作平稳有分寸，哪怕贴近身体与脸部使用，也完全不用担心误触或磕碰。

---

## 🌟 核心亮点

| 👁️ 主动感知 · 默契懂你 | ⚡ 端侧闭环 · 无感交互 | 🪶 天生柔顺 · 轻便安全 |
| :--- | :--- | :--- |
| 融合场景感知与腕部第一视角（Eye-in-Hand）视觉理解，实时读懂用户手部状态与当下意图，无需唤醒词或频繁语音指令，主动伸手配合。 | 视觉推理与运动控制全流程在端侧算力平台本地闭环完成，告别云端网络延迟，在刚起念头的瞬间自然响应，绝不打断心流体验。 | 采用连续体柔性臂结构与高顺应性海绵缓冲夹爪，整机轻巧便携（可桌面放置、可肩部穿戴），近身贴脸递送依然温柔安全、有分寸。 |

---

## 🤖 硬件形态与端侧感知实拍

<table>
  <tr>
    <td width="45%" align="center">
      <img src="./assets/hardware/octo_soft_gripper_chip.jpg" alt="OCTO 柔性臂与缓冲夹爪夹取薯片" height="340" />
      <br />
      <sub><b>连续体柔性臂 + 腕部微型相机 + 柔性缓冲夹爪</b><br />动作柔顺细腻，轻柔夹持易碎薯片亦毫发无损</sub>
    </td>
    <td width="55%" align="center">
      <img src="./assets/hardware/octo_gaming_live.jpg" alt="OCTO 游戏场景实机运行与实时视觉画面" height="340" />
      <br />
      <sub><b>黑客松现场实机闭环演示</b><br />双人沉浸游戏的同时，端侧实时定位桌面零食并自主抓取递送</sub>
    </td>
  </tr>
</table>

---

## 🎯 三大核心场景与实机演示

<div align="center">
  <img src="./assets/banner/scenarios_overview.jpg" alt="OCTO 三大使用场景：For fun / For help / For care" width="100%" />
</div>

<br />

### 🎮 1. For fun · 第三只手（娱乐沉浸不中断）

> **打游戏正上头时顺手递来零食饮料，弹琴手不离键时悄悄帮你翻一页谱——不打断每一刻沉浸的热爱，让体验更尽兴。**

当玩家双手紧握手柄激战《胡闹厨房》无暇腾出手时，OCTO 主动感知游戏状态与饮食意图，通过腕部相机锁定盘中零食，轻柔夹起棉花糖直接送到嘴边。

<div align="center">
  <img src="./assets/scenes/fun_demo.gif" alt="For fun 实机演示动图" width="72%" />
</div>

| ① 双手紧握手柄激战正酣 | ② 腕部视觉精准识别抓取零食 | ③ 轻柔递送到嘴边，全程不离柄 |
| :---: | :---: | :---: |
| <img src="./assets/scenes/fun_1_controller.jpg" alt="双手紧握手柄" width="100%" /> | <img src="./assets/scenes/fun_2_wrist_view.jpg" alt="腕部第一视角抓取棉花糖" width="100%" /> | <img src="./assets/scenes/fun_3_feeding.jpg" alt="递送到嘴边" width="100%" /> |

---

### 🛠️ 2. For help · 贴身副手（专注工作默契配合）

> **面向单手人士、手部暂时受限或双手正忙的场景，TA 默契补上缺失的那半边配合——随时凑近打光、吹散焊烟、帮你拿好水杯与日常小物，不再手忙脚乱。**

当工程师双手分别持烙铁与焊锡丝专注焊接开发板时，无需开口唤醒，OCTO 看懂当前作业场面：先主动将补光灯递到焊点上方照亮细节；当焊锡白烟刚冒起时，又默契递上排烟小风扇轻轻吹散烟雾。

<div align="center">
  <img src="./assets/scenes/help_demo.gif" alt="For help 实机演示动图" width="72%" />
</div>

| ① 双手忙于精细焊接作业 | ② 不用开口，主动把光递到眼前 | ③ 白烟刚冒起，主动替你轻轻吹散 |
| :---: | :---: | :---: |
| <img src="./assets/scenes/help_1_soldering.jpg" alt="双手专注焊接" width="100%" /> | <img src="./assets/scenes/help_2_lighting.jpg" alt="主动递送补光灯" width="100%" /> | <img src="./assets/scenes/help_3_fume_blowing.jpg" alt="主动吹散焊锡白烟" width="100%" /> |

---

### 💛 3. For care · 温柔守护（无障碍与贴身照护）

> **面向单手受限、帕金森手部震颤或卧床照护群体，TA 以安全温柔的近身递送与协作，帮人拧开水瓶、稳稳吃上一口饭、喝上一口水。**

当一只手臂受伤悬吊、生活只留给你一只手面对拧不开的矿泉水瓶时，穿戴在肩头的 OCTO 轻轻从肩后探出，稳稳夹住瓶盖配合单手拧开并替你拿好瓶盖——那些原本“卡住”的小事，一下就松开了。

<div align="center">
  <img src="./assets/scenes/care_demo.gif" alt="For care 实机演示动图" width="72%" />
</div>

| ① 单手受限场景，肩部轻便穿戴 | ② 轻轻探出稳夹瓶盖，配合单手拧开 | ③ 替你稳拿瓶盖，从容单手饮水 |
| :---: | :---: | :---: |
| <img src="./assets/scenes/care_1_one_hand.jpg" alt="单手受限与肩部穿戴形态" width="100%" /> | <img src="./assets/scenes/care_2_unscrew_cap.jpg" alt="配合单手拧开瓶盖" width="100%" /> | <img src="./assets/scenes/care_3_drinking.jpg" alt="替拿瓶盖单手喝水" width="100%" /> |

---

## 🧠 端侧无感交互闭环架构

OCTO 将感知、意图理解与柔顺运动控制全部部署于端侧算力平台，形成毫秒级响应的本地闭环：

```mermaid
flowchart LR
    subgraph Perception["👁️ 多模态视觉感知"]
        A1["外部场景视角<br/>人体姿态与手部状态"]
        A2["腕部相机 (Eye-in-Hand)<br/>近距离目标精细定位"]
    end

    subgraph EdgeBrain["⚡ 端侧本地推理 (RDK)"]
        B1["场景上下文与意图识别<br/>(无需语音唤醒)"]
        B2["动作时机判断与轨迹规划"]
    end

    subgraph SoftActuation["🪶 柔性执行与安全交互"]
        C1["连续体柔性臂驱动<br/>桌面式 / 肩部穿戴式"]
        C2["柔性缓冲夹爪<br/>无损抓取与贴脸安全递送"]
    end

    A1 --> B1
    A2 --> B2
    B1 --> B2
    B2 --> C1
    C1 --> C2
    C2 -. "实时视觉伺服反馈" .-> A2
```

详细设计理念与模块说明请参阅 👉 **[docs/SYSTEM_DESIGN.md](./docs/SYSTEM_DESIGN.md)**。

---

## 📂 仓库结构

```text
DDC2026_OCTO/
├── README.md                              # 项目主页说明文档
├── docs/
│   └── SYSTEM_DESIGN.md                   # 系统设计理念与端侧架构说明
└── assets/
    ├── banner/
    │   ├── octo_banner.jpg                # OCTO 品牌主视觉海报
    │   └── scenarios_overview.jpg         # 三大核心使用场景概览图
    ├── hardware/
    │   ├── octo_soft_gripper_chip.jpg     # 连续体柔性臂、腕部相机与海绵夹爪特写
    │   └── octo_gaming_live.jpg           # 现场实机交互与端侧视觉画面实拍
    ├── scenes/
    │   ├── fun_demo.gif                   # For fun 场景实机演示动图
    │   ├── fun_1_controller.jpg           # For fun 关键帧：双手握柄游戏
    │   ├── fun_2_wrist_view.jpg           # For fun 关键帧：腕部相机视角抓取
    │   ├── fun_3_feeding.jpg              # For fun 关键帧：无感喂食到嘴边
    │   ├── help_demo.gif                  # For help 场景实机演示动图
    │   ├── help_1_soldering.jpg           # For help 关键帧：双手焊接开发板
    │   ├── help_2_lighting.jpg            # For help 关键帧：主动递送补光灯
    │   ├── help_3_fume_blowing.jpg        # For help 关键帧：主动吹散焊锡烟雾
    │   ├── care_demo.gif                  # For care 场景实机演示动图
    │   ├── care_1_one_hand.jpg            # For care 关键帧：肩部穿戴单手受限
    │   ├── care_2_unscrew_cap.jpg         # For care 关键帧：协同拧开水瓶盖
    │   └── care_3_drinking.jpg            # For care 关键帧：替拿瓶盖单手饮水
    └── video/
        └── octo_demo.mp4                  # 完整高清实机演示视频
```

---

<div align="center">

**OCTO —— 你身边的柔性第三只手**  
*温暖有爱 · 触手可及*

Built with ❤️ at **DDC 2026 地瓜黑客松**

</div>
