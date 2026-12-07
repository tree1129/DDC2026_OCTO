# A03 迁移到地瓜 RDK S100(arm64)说明

## 能不能迁:能,而且比在 24.04 笔记本上简单

板子是 aarch64 + Ubuntu 22.04(jammy),正好是官方 deb 要求的平台:
- 官方 deb 的 Depends 是 ros-humble-*,jammy 上有原生 arm64 包
- 官方还发布了 arm64 变体,`qingyu-api-ros2-A03_0.0.6_arm64.deb` 就在本目录
- 不需要 docker、不需要 micromamba、不需要解包 194 个 deb

先确认两件事:

    uname -m                    # 期望 aarch64
    cat /etc/os-release         # 期望 VERSION_CODENAME=jammy

## 装

    sudo bash install_on_board.sh              # 基础版(无 rviz)
    sudo bash install_on_board.sh --with-rviz  # 需要 3D 可视化再装 rviz2

脚本做:装 python3-serial/eigen/tk/中文字体 → 如无 ros2 则加清华 ROS2 镜像并装
ros-humble-ros-base + xacro + robot_state_publisher → 装 A03 arm64 deb →
写 udev 规则(STM32 VCP 0483:5740 权限 0666)→ 加 dialout → 往 .bashrc 写 source。

## 跑

    ./start_a03.sh
    # 等价于 ros2 launch qingyu_api qingyu_api_bringup.launch.py use_rviz:=false serial_device:=/dev/ttyACM0

官方示例:

    /opt/qinyu_mechanical_arm_api/install/qingyu_api/share/qingyu_api   # 跑马灯式的资源目录
    # 客户端 SDK(可选,提供 C++ 头/库/示例)另见厂家给的
    #   qingyu_api_sdk_a02_a03_ros2-arm64_client.zip

直连驱动(完全不依赖 ROS,最省事):

    /usr/bin/python3 probe.py     # 只读反馈,先跑这个
    /usr/bin/python3 demo.py      # 归零 → 前弯 45° → 正弦摆动 → 归零

## 注意事项

- 串口名一般是 /dev/ttyACM0;如果板子有多个 CDC 设备,用 ls /dev/serial/by-id 确认。
- 机械臂要单独接 12V DC(Jammy 板子不给臂供电),USB 只走数据。
- 板子第一次跑 GUI(滑块)时,若中文是方块,装 fonts-noto-cjk 即可(Tk 用 Xft)。
- S100 的 GPU/驱动跑 rviz2 未必顺畅,所以默认 use_rviz:=false;要 3D 可以试装 rviz2。
- 反馈模式铁律:设备刚上电是 0x38 帧(直连驱动和 PCC 位姿都靠它);
  跑官方 02_read_feedback 会切成 0xCD(0x31/0x35),之后直连驱动解析不了,只能断电恢复。
