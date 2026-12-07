# S100 柔性机械臂(擎羽 FEAGINE A03)远程使用说明 —— 给 Codex / 自动化 agent

目标:在另一台电脑上 SSH 登录地瓜 RDK S100,用 ROS 2 话题控制 A03 柔性机械臂。
板上环境已经装好并实测通过,不需要 GUI,不需要再装任何东西。

---

## 1. 连接与登录

板子:Ubuntu 22.04.5 aarch64,6 核 / 21 GB 内存,用户名 `sunrise`。

### 地址

**A. 直连网口(当前状态)** —— 板子 eth0 只有 IPv6 链路本地地址:

    ssh sunrise@fe80::2c9d:1bff:fe5b:4813%<对方网口名>

本机网口插线即有 fe80::,地址末尾的 `%enp2s0` 是本机网口名,换成对方机器的即可。
scp 时 IPv6 地址必须加方括号:

    scp file sunrise@'[fe80::2c9d:1bff:fe5b:4813%enp2s0]':/home/sunrise/

**B. 静态 IPv4(推荐,后续 agent 免去 %iface 的麻烦)**

    # 板子上
    sudo ip addr add 192.168.1.20/24 dev eth0
    # 另一台电脑
    sudo ip addr add 192.168.1.10/24 dev <网口>

之后 `ssh sunrise@192.168.1.20` 即可。
板子还有:eth1 = 192.168.127.10/24,usb0 = 192.168.100.100/24。

> 板子**没有外网**,不要在上面 apt install(要找包就离线传 deb)。

### 认证

目前密码登录。建议配密钥,便于 agent 免交互:

    ssh-keygen -t ed25519 -N '' -f ~/.ssh/id_a03
    ssh-copy-id -i ~/.ssh/id_a03.pub sunrise@192.168.1.20
    ssh -i ~/.ssh/id_a03 sunrise@192.168.1.20

---

## 2. 板上环境

| 内容 | 路径 |
|---|---|
| ROS 2 Humble(系统预装) | `/opt/ros/humble` |
| 官方 A03 runtime(arm64 deb 已装) | `/opt/qinyu_mechanical_arm_api/install` |
| 启动器 | `/usr/bin/qingyu_api_a03_control` |
| 官方示例(arm64 预编译) | `~/qingyu_api_sdk_a02_a03_ros2-arm64_0.0.6/examples` |
| 配套脚本 | `~/a03/scripts`(start_node.sh / stop_node.sh / joint_cmd.py / demo_moves.py / board_probe.py) |
| 串口 | `/dev/ttyACM0`(STM32 VCP 0483:5740,115200) |

新 shell 需要 source(配套脚本已内置,单独写 python 时才要手动):

    source /opt/ros/humble/setup.bash
    source /opt/qinyu_mechanical_arm_api/install/setup.bash

---

## 3. 快速开始(实测通过)

    cd ~/a03/scripts
    ./start_node.sh                # 起串口节点(自动关 GUI/rviz),输出 "node OK"
    python3 board_probe.py 3       # 期望:~494 帧/秒,5 种帧类型各 ~99 Hz
    python3 demo_moves.py          # 归零→前弯20/15/10→侧偏→回零→前弯30/25/20→回零
    ./stop_node.sh

`start_node.sh` 正常输出:

    node OK: /dev/ttyACM0
      /qingyu_a03_gripper_visualizer
      /qingyu_a03_robot_state_publisher
      /qingyu_api_node
      /qingyu_pcc_kinematics_node
      /qingyu_pose_ik_node

同一时刻**只能有一个进程占用 /dev/ttyACM0**。

---

## 4. 控制接口

话题 `/qingyu_api`,消息 `qingyu_api/msg/QingyuCommand`。
**必须按固定频率连续发(50~100 Hz)**;发一两次机械臂不会动。

关节空间(`cmd_mode = 0x01`):

| 字段 | 含义 | 限位 |
|---|---|---|
| theta1..3 | 弯曲角(度) | theta1 0~60,theta2/3 0~135 |
| phi1..3 | 偏转/侧摆(度) | -180~180 |
| enable | true = 驱动夹爪,false = 夹爪保持 | |
| gripper_mode / gripper_angle | 夹爪模式 / 角度(弧度) | |

位姿空间(`cmd_mode = 0x10`):x/y/z(米,基座系)、roll/pitch/yaw(度,Rz·Ry·Rx)。

命令行:

    python3 joint_cmd.py 10 5 0              # theta=(10,5,0),phi=(0,0,0)
    python3 joint_cmd.py 10 5 0 0 0 0        # 再显式给 phi
    python3 joint_cmd.py 20 15 10 --secs 3   # 持续 3 秒
    python3 joint_cmd.py --zero              # 归零
    python3 joint_cmd.py 100 0 0             # 会被脚本拦下(theta1 超 60)

`joint_cmd.py` 的 theta 超限检查在本地就报错,不会把危险值发出去。

最小 Python 例子:

    import time, rclpy
    from rclpy.node import Node
    from qingyu_api.msg import QingyuCommand

    rclpy.init(); n = Node("my_cmd")
    pub = n.create_publisher(QingyuCommand, "/qingyu_api", 10)
    m = QingyuCommand(); m.cmd_mode = 0x01; m.enable = False
    m.theta1, m.theta2, m.theta3 = 10.0, 5.0, 0.0
    m.phi1 = m.phi2 = m.phi3 = 0.0
    for _ in range(100):               # 2 s @ 50 Hz
        pub.publish(m); time.sleep(0.02)
    rclpy.shutdown()

---

## 5. 读反馈

话题 `/qingyu_api/raw_feedback`,`std_msgs/msg/ByteMultiArray`。
**节点把"一帧反馈"发成一条消息**:`data[0]` 是帧类型(cmd),`data[1:]` 是载荷(22 字节)。

实测(设备处于 0xCD 模式):

    3s 内 1482 帧, 约 494 帧/秒
      cmd 0x31: 297 帧  ← 绳长/位置
      cmd 0x32: 297 帧  ← 加速度
      cmd 0x33: 296 帧  ← 角速度
      cmd 0x35: 296 帧  ← 电机速度
      cmd 0x36: 296 帧  ← 电机扭矩

两种反馈模式:

- `0x38`:状态字 + 六关节角(18 字节载荷)—— **仅机械臂刚上电时**出现,直连驱动靠它
- `0x31/0x32/0x33/0x35/0x36`:上面这组附加帧 —— 跑一下 `02_read_feedback` 就会切过来

切换是持久的,想回到 0x38 只能**断电重上电**。

解码好的可读输出用官方示例:

    cd ~/qingyu_api_sdk_a02_a03_ros2-arm64_0.0.6
    export ROS_DISTRO=humble && source ./env.sh
    ./examples/02_read_feedback 5 4000

输出例(弯到 theta=15/10/5 时):

    [1] [绳长/位置] lengths=[3.72, -1.74, -1.84] raw=[372, -174, -184]
    [3] [电机速度] speeds=[0, 0, 0]

自己写订阅者时注意:`data` 可能是 `list[int]`,也可能是 `list[bytes]`(每个元素 1 字节),
长度取每帧 23 字节;判帧不要用 `FF FE` 头,那条头已经被节点剥掉了。

---

## 6. 安全与限制(务必遵守)

1. 上电后不要用手掰柔性段;运行时人离 0.5 m,手不要进工作空间。
2. theta1 ≤ 60°;第三段(theta3)跟随最差,大角度会明显滞后。
3. 动作过渡给 2~3 秒,别瞬间跳变;命令频率保持 50~100 Hz。
4. 夹爪默认 `enable=False`;要抓取才 true 并给 `gripper_angle`。
5. 无屏幕无 GUI:`enable_gui:=false` 已在脚本里;想看滑块界面用 `ssh -X` 转到远端 X11。
6. 板子无外网,`apt install` 会失败。

---

## 7. 故障排查

| 现象 | 处理 |
|---|---|
| `node FAILED` / 日志 `device busy` | 有进程占串口:`./stop_node.sh` 后重试 |
| `node OK` 但 `board_probe.py` 0 帧 | 机械臂没上电 / 12V 没接 / USB 没插紧 |
| `Permission denied: /dev/ttyACM0` | `sudo usermod -aG dialout $USER` 后重新登录 |
| `ros2: command not found` | 没 source `/opt/ros/humble/setup.bash` |
| 命令发了不动 | 不是连续发的;或节点没跑(`ros2 node list`) |
| 话题在但收不到 | 两边 `ROS_DOMAIN_ID` 不一致(默认都是 0,别乱设) |
| 日志里 `continuum_arm_slider_gui.py exit code 1` | 无 DISPLAY,正常现象,已用 `enable_gui:=false` 规避 |
| 直连驱动 `probe.py` 解析不到帧 | 设备在 0xCD 模式,断电重上电 |

---

## 8. Web 控制器(浏览器直接控制)

板子上 `~/a03/web/` 是个单文件 Web 服务 + 一个 HTML 页面,任何机器浏览器打开
`http://192.168.77.1:8000` 就能拖滑块控制,并看到实测关节角和姿态示意图。

网络(已配好并开机自启):

- 板子 eth0 固定 `192.168.77.1/24` —— `/etc/netplan/zz-a03-web.yaml`
- 板子自带 DHCP(busybox udhcpd,服务名 `a03-dhcp.service`),给直连电脑发
  `192.168.77.100~150`;**不发网关/DNS**,免得抢客户机的默认路由
- 客户机插上网线即自动拿到地址,浏览器开 `http://192.168.77.1:8000`,无需手工配 IP
- Web 服务 `a03-web.service`,开机自启,日志 `journalctl -u a03-web -f`
- 以后若把 eth0 插到有 DHCP 的路由器上,先 `sudo systemctl disable --now a03-dhcp`,
  再把 `zz-a03-web.yaml` 的 `dhcp4` 改成 `true` 并 `sudo netplan apply`

两种控制模式(串口只有一个,二选一):

| 模式 | 说明 |
|---|---|
| joint(关节) | 直接给 theta1..3 / phi1..3,对应厂商文档的"正运动学解算" |
| cart(笛卡尔) | 给末端 x/y/z(米),主机侧 PCC 逆解算关节角,再按 50 Hz 流式下发 |

**关于笛卡尔模式的实测结论(重要):**
- A03 固件**不响应原始 0x10 逆运动学帧**(试过 mm / 0.1mm 单位、第 7 字段 0/1、
  轴掩码 X/Y/Z/全 0x3F、底座相对高度、100 Hz 流式,状态字始终不变、机械臂不动),
  所以笛卡尔是主机侧解算,官方 ROS 的 `qingyu_pose_ik_node` 也是同样的思路
- 这个臂只有三段弯曲、没有独立手腕:**只能控位置,不能独立指定姿态**
  (界面上 roll/pitch/yaw 是实测结果,只读)
- 固件的 phi(偏转)映射非线性:命令 30° → 实际方位角约 43°,命令 90° → 数字回绕,
  所以方位角只保证 ±70° 范围内大致正确
- 关节反馈与真值有比例偏差(命令 10° 回报 ~14°,命令 50° 回报 ~45° 后饱和),
  笛卡尔定位用积分修正逼近,实测精度:正向 10~50 mm,偏轴目标更差(可达 60 mm)
- 需要更高精度就得做标定表(网格扫一遍记录实测末端,再查表反解)或外加相机闭环

**标定表(已做,默认不开):**

    sudo systemctl stop a03-web                    # 扫描要独占串口
    /usr/bin/python3 ~/a03/calib_scan.py /dev/serial/by-id/usb-STMicroelectronics_STM32_Virtual_ComPort_384F31613036-if00
    sudo systemctl start a03-web
    # 想用查表:在 systemd 里加 Environment=A03_USE_CALIB=1 后 restart

表在 `~/a03/calib_table.json`(t1/t23/φ 各 5/4/5 档共 100 点,含命令值与实测末端)。
实测结论:查表并没有比模型逆解更准(55~62 mm vs 43~52 mm),原因是机械臂**回报的关节角
本身有比例偏差和迟滞**,用它当"真值"做标定等于用一把不准的尺子量自己。要做到 10 mm 级,
必须引入外部基准(相机看末端标记),再把视觉测得的位姿写进同一张表 —— 格式不用改。

    cd ~/a03/scripts
    ./web_start.sh 8000 direct    # 起服务,输出 http://<本机IP>:8000
    ./web_stop.sh                 # 停服务

接口:

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/state` | 命令值、实测角度、帧率、是否暂停、后端名 |
| GET | `/api/status` | 后端细节(端口/帧计数) |
| POST | `/api/set` | `{"theta":[a,b,c],"phi":[x,y,z],"enable":false,"grip":0}` |
| POST | `/api/zero` | 全部归零 |
| POST | `/api/pause` | `{"paused":true}` 暂停/恢复 50 Hz 命令流 |

说明:滑块拖动即生效(80 ms 去抖),服务端按 50 Hz 连续发布;theta 超限在服务端 clamp。
实测 direct 后端命令 12/8/4 得到 12.7/7.8/4.0,跟随很好。
无鉴权,只在受信局域网使用。

---

## 9. 一行速查

    ssh sunrise@192.168.1.20
    cd ~/a03/scripts && ./web_start.sh 8000 direct     # 网页控制(推荐)
    cd ~/a03/scripts && ./start_node.sh && python3 board_probe.py 3
    python3 joint_cmd.py 10 5 0 && sleep 1 && python3 joint_cmd.py --zero
    python3 demo_moves.py
    cd ~/qingyu_api_sdk_a02_a03_ros2-arm64_0.0.6 && export ROS_DISTRO=humble && source ./env.sh && ./examples/02_read_feedback 5 4000
    ./stop_node.sh
