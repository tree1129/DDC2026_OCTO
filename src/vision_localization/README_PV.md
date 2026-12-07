# PhotonVision 部署与参数(A03 末端 AprilTag 36h11 定位)

## 1. 当前状态(已在 S100 上跑通)

- 版本 v2026.3.4,jar 在 `/home/sunrise/pv/photonvision.jar`(120 MB)
- JRE 17 自带在 `/home/sunrise/pv/jre/java17`(系统 apt 是 broken 的,没碰它)
- 服务:`photonvision.service`,开机自启,`systemctl status photonvision`
- Web UI:`http://192.168.77.1:5800`(已在浏览器验证,面板正常)
- 配置库:`~/pv/photonvision_config/photon.sqlite`
- 现状:**没有摄像头**,Dashboard 提示 "Set up some cameras"

一键重装/换机:

    scp install_pv.sh sunrise@<板子>:~/ && ssh sunrise@<板子> 'sudo ~/install_pv.sh'

> 注意:v2026.x 需要 JDK 17(class file 61)。官方文档还写着 JDK 11,是过时的;
> 系统 apt 里 `qingyu-api-ros2-a03` 依赖缺失导致 apt 装不了东西,所以脚本自带 Temurin JRE。

## 2. 我们的几何与参数预设

场景:相机固定在桌面上方/斜上方,俯视盘子;36h11 tag 贴在夹爪侧平面(末端)。

| 项目 | 建议值 | 原因 |
|---|---|---|
| tag 边长 | ≥ 40 mm(黑色外框外沿实际打印尺寸) | tag 越小,远距离位姿抖动越大;0.6 m 处 40 mm ≈ 60 px |
| tag 材质 | 亚光纸/哑光板,贴平整 | 反光会让角点漂,直接毁 3D 位姿 |
| 相机分辨率 | 1280×720 @ 30 fps (MJPG) | S100 六核,720p 单 tag 可跑 25~30 fps |
| 相机安装角 | 与 tag 法向斜 15°~30° | 正对着看会有 pose ambiguity(姿态翻转) |
| 曝光 | 自动曝光关,固定 ~5~10 ms | 自动曝光会改亮度→内参漂→位姿跳 |
| 增益/白平衡 | 全部固定 | 同上 |
| 对焦 | 手动/固定焦距 | 自动对焦会改内参,标定作废 |
| Pipeline 类型 | AprilTag | 不是 ArUco |
| Target family | **tag36h11** | 你们用的就是这个 |
| Decimate | **1** | 默认 2 会牺牲探测距离,小 tag 必须 1 |
| Blur | 0 | 官方建议保持 0,性能杀手 |
| Threads | 3 | CPU 6 核,留一半给机械臂控制 |
| Refine Edges | 开 | 小 tag 靠亚像素角点,提升精度 |
| Pose Iterations | 100 | 越大越"死跟一个可能错的解" |
| Max Error Bits | 1 | 室内干净场景,宁缺毋滥(≤3 是上限) |
| Decision Margin Cutoff | 30 | 官方默认值 |
| 3D 模式 | 开 | 需要先做相机标定 |
| Tag Size | 填实际打印尺寸(m) | 3D 距离全靠它 |
| 姿态过滤 | 丢弃 ambiguity > 0.2 的帧 | 官方建议的阈值 |

## 3. 相机标定(PV 自带,别用别的方式)

1. 打印 PV 的 Charuco 板(Dashboard → Camera → Calibrate)
2. **把分辨率和曝光先定好再标定**,标定后不许再改对焦/变焦
3. 板子覆盖画面 70% 以上,拍 30~50 张,分布在不同角度/距离
4. 重投影误差目标 < 0.5 px(> 1 px 就重标)
5. 标定结果存在 sqlite 里,`/api/utils/getCalibrationJSON` 可以导出备份

## 4. 定位数据怎么用(两种接法)

PhotonVision 的实时结果走 **NetworkTables 4**(端口 5810),UI 自己就是通过它读的。

**路线 A(推荐,单机):S100 当视觉节点**
- 相机插 S100,PV 在 5810 发 NT4
- 我们的控制后端读 tag 位姿:写一个 20 行 Java 桥(用 photonlib + ntcore jar,
  release 里的 `photonlib-v2026.3.4.zip` 就带),把 `cameraToTarget` 用 UDP/JSON 发出来
- 为什么不用 pyntcore:robotpy 没有发布 aarch64 的 wheel,`pip install pyntcore`
  在这块板上装不了(已验证),只能走 Java 桥或自己实现 NT4 客户端

**路线 B(今天就能验证):笔记本当视觉节点**
- 笔记本是 x86_64,`pip install pyntcore` 有现成 wheel
- 笔记本跑 `photonvision-v2026.3.4-linuxx64.jar`,用自带摄像头,结果 POST 给 S100 的 `/api/tag`
- 适合先验证"tag 位姿能不能稳定到毫米级",再决定要不要固化到 S100

## 5. 用它做抓取(关键设计)

tag 在末端 → PV 给出 **相机→tag** 的位姿,也就是"末端真实位置",这正好补上我们
机械臂 40~60 mm 绝对误差的短板。但不要指望一次算准,用**视觉伺服**:

    loop:
      tag_pose = PV.cameraToTarget()          # 末端真实位置(mm 级)
      obj_px   = detect_marshmallow(frame)     # 棉花糖像素位置
      if |tag_pose.xy - obj_world.xy| < 8mm: 下探抓取
      else: 朝目标走 30~50 mm,重新看

可选:用 8~12 个已知关节位姿做一次 Umeyama 拟合,得到 base↔camera 变换,
就能把 tag 位姿换成机器人坐标,直接进现有 `/api/set` 的笛卡尔通道。

## 6. 还缺什么

1. USB 摄像头(接 S100,PEG/OV 均可,别用自动对焦的杂牌)
2. tag 打印:36h11,id 自己挑一个(比如 0),边长量准了填进 PV
3. 确认夹爪侧平面能不能贴平 40 mm 的 tag(不能被结构件挡视线)
