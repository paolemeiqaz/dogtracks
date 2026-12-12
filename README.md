# 小狗撒尿 DogTracks

> 用跑步圈地、用尿意值撒尿、用胜率决斗的狗狗社交 App。
> 纯 Python + Kivy 编写，界面全部由代码绘制；自带**真人联机服务器**（零第三方依赖），
> 已为打包 Android APK 做好准备。

版本：`v0.0.1-TEST-AL-SCR`

![首页](docs/images/home.png)

## 它是什么

你在现实里遛狗/跑步，App 把路线变成一个"领地"；每 7 天（周日 00:00 结算）你会获得
10 点"尿意值"，可以随时撒一泡尿标记一个小地盘；附近的狗狗会来找你决斗，三回合比
尿意值、犬龄、等级，胜率高的一方赢走 1 枚硬币。

所有界面都用 Kivy 的 Canvas 指令绘制：狗狗头像是用椭圆、三角形、贝塞尔曲线拼出来的
随机形象，地图是 Web 墨卡托投影 + 确定性哈希生成的矢量街区图，风格偏"夜里的狗公园"。

## 快速开始

```bash
# 1. 安装依赖（Windows / macOS / Linux 均可）
python -m pip install -r requirements.txt

# 2. 启动
python run.py
```

要求 Python 3.10+（开发环境为 3.12.4）。桌面端没有真实 GPS 时，会自动使用
**模拟定位** 沿着一条环形路线"遛狗"，可以直接体验跑步圈地：

1. 地图页 → **开始跑步** → 沿路线跑回起点（误差 10m 内自动闭合）
2. 闭合成功会弹出 `<#标记点1>` 的成功反馈，并把圈住的面积记成你的领地
3. 首页点狗狗头像或"发起决斗"按钮进入决斗

## 联机：让附近变成真人玩家

默认是单机（附近是本地模拟的狗）。想和朋友一起玩，先启动服务器：

```bash
python server/app.py --host 0.0.0.0 --port 8765
# 或 Windows 双击 server\start.bat
```

然后每个人的 App →「我的」→「联机服务器」→ 填 `http://<服务器IP>:8765` → 连接。
也可以启动时用环境变量直接连：`set DOGTRACKS_SERVER=http://192.168.1.10:8765`（Windows）。
连接成功后：

* 首页附近显示真人玩家（同一台服务器、10 分钟内有定位的人）；
* 被挑战时首页出现「我被冒犯啦！」；点「应战」立刻由服务器结算；
* 发起决斗后显示"等待对方应战"，对方打开 App 应战后自动进入决斗动画；
* 圈地/撒尿/硬币全部以服务器为准。

服务器用 Python 标准库（HTTP + SQLite）写成，接口与部署见
[server/README.md](server/README.md) 与 [联机与服务器](docs/联机与服务器.md)。

| 真人首页 | 被真人挑战 | 等待应战 | 真人决斗结算 |
| --- | --- | --- | --- |
| ![真人首页](docs/images/home_online.png) | ![被真人挑战](docs/images/home_real_challenge.png) | ![等待应战](docs/images/waiting.png) | ![真人决斗](docs/images/duel_online.png) |

## 功能对照

| 需求 | 实现 |
| --- | --- |
| 圈地：路线闭合（误差 ≤10m），回到起点有反馈 | `RunSession` 实时判定，成功卡片 + 提示条（标记点 1） |
| 撒尿：每 7 天（以周日 00:00 为基准）积攒 10 尿意值 | `UrineLedger` 按"周批次"发放，周日 00:00 结算 |
| 尿意值生成 7 天后过期删除，且只删该删的 | 每批独立 `expires_at`，过期只删该批，奖励批次保留 |
| 每次撒尿消耗 1 点 | `service.pee()` 先扣账再生成 18m 半径的尿点领地 |
| 决斗三回合：尿意值 +20%、犬龄 +30%、等级 +30% | `duel.make_plan()`，逐回合揭示，胜率高者赢 1 硬币 |
| 决斗第 4 条：打开软件后每移动 1 米 +0.1% 胜率 | `service.set_fix` 累计移动距离，决斗时结算加成 |
| 胜率 >100% 时，每多 10% 末尾显示一个大的 "!" | `duel.rate_text()`，只影响显示不影响计算 |
| 北斗 API 定位 + 地图绘制 | 安卓 GNSS（含北斗星座）/ 可配置北斗 HTTP 服务 + 手绘矢量地图 |
| 首页：附近用户、发起决斗、被冒犯横幅（仅被挑战时） | 联机时显示真人；单机时显示本地模拟狗 |
| 地图：我的位置、领地轮廓、周围狗狗 | `MapView` 全部绘制，颜色来自各自设置 |
| 我的：尿意值、犬龄、等级、硬币、颜色（三原色/三间色） | `MineScreen`，6 色可改，未设置时随机 |
| 图标要大、要有留白、正好占满一屏 | `MosaicLayout` 按列分配高度，边距 18dp、间距 10dp 精确铺满 |

更多规则细节见 [玩法与规则](docs/玩法与规则.md)，实现说明见 [架构说明](docs/架构说明.md)。

## 截图

| 首页（被挑战时） | 地图 | 我的 |
| --- | --- | --- |
| ![首页-被挑战](docs/images/home_challenge.png) | ![地图](docs/images/map.png) | ![我的](docs/images/mine.png) |

| 决斗 | 跑步圈地 | 闭合成功 |
| --- | --- | --- |
| ![决斗](docs/images/duel.png) | ![跑步](docs/images/run.png) | ![闭合成功](docs/images/run_success.png) |

## 六种领地色
红 `#FF5A5F`、黄 `#FFC93C`、蓝 `#4D8DFF`（三原色）；
橙 `#FF9A3C`、绿 `#3FD98C`、紫 `#A96BFF`（三间色）。
第一次进入时随机一种，之后可在"我的"里随时更换，地图上的领地轮廓会同步变色。

## 项目结构

```
run.py                桌面 / Android 入口（python run.py）
main.py               kivy-ios（iOS）入口
.github/               iOS 未签名 IPA 的 GitHub Actions 工作流
dogtracks/
├─ config.py          规则常量、路径
├─ geometry.py        距离/投影/面积/抽稀/闭合判定
├─ models.py          Profile / Territory / UrineLot / DuelRecord / NearbyDog
├─ storage.py         原子写 JSON 存档 + 版本迁移
├─ economy.py         尿意值账本（周批次、过期、FIFO 消耗）
├─ tracking.py        跑步会话（轨迹、配速、闭合评估）
├─ duel.py            三回合胜率计算
├─ social.py          附近狗狗的确定性生成 + 狗狗领地（单机模式）
├─ service.py         游戏服务：把上面这些粘起来 + 成就 + 联机同步
├─ online.py          联机 HTTP 客户端 + 服务器结果转换
├─ location.py        GNSS(北斗) / 北斗 HTTP / 模拟定位
└─ ui/
   ├─ theme.py        颜色、字号、间距
   ├─ fonts.py        中文字体注册
   ├─ widgets.py      面板、按钮、图标、导航、提示条、马赛克布局
   ├─ avatar.py       矢量狗狗头像
   ├─ components.py   狗狗瓷砖、数据卡、被挑战横幅
   ├─ mapview.py      矢量地图 + 领地/狗狗/我的位置
   ├─ overlays.py     弹窗、底部选择面板
   ├─ app.py          Root 布局、页面切换、业务接线
   └─ screens/        home / map / mine / run / duel
assets/               字体、图标、启动图
server/               真人联机服务器（纯标准库，HTTP + SQLite）
docs/                 规则、架构、依赖协议、联机、APK 打包、开发工具
tests/                64 个测试（规则 / 服务器 API / 客户端联机 / 触摸回归）
tools/                截图、图标生成、演示数据、联机演示等开发工具
```

## 数据

存档默认在项目内 `data/state.json`（不可写时退到 `%APPDATA%/DogTracks` 或
`$ANDROID_PRIVATE/dogtracks`），原子写入并保留上一版 `.bak.json`；
损坏时会另存 `.broken.json` 后从空档恢复。可以用环境变量 `DOGTRACKS_DATA` 指定目录。

## 成品

可运行的项目副本与发布 zip 都放在 `成品/`：

* `成品/小狗撒尿/`：完整可运行项目（`python run.py` 即可）
* `成品/DogTracks_小狗撒尿_v0.0.1-TEST-AL-SCR.zip`：发布包

重新生成：`python tools/package.py`。

## 打包 APK

已经提供 `buildozer.spec`、图标、启动图、权限与字体。步骤见
[打包 APK](docs/打包APK.md)。

## 打包 iOS / IPA

可以，但需要在 **macOS + Xcode** 上用 kivy-ios 构建并做 Apple 签名；Windows 不能直接出 IPA。
项目已补好 `main.py`、iOS 沙盒数据目录、`IosGpsProvider`（plyer/CoreLocation，失败自动退回模拟定位）
和 Info.plist 配置说明，完整步骤与限制见 [打包 iOS](docs/打包iOS.md)。
没有 Mac 也可以：[免费签名方案](docs/打包iOS-免费签名.md)（GitHub Actions 构建未签名 IPA +
Windows 上用 Sideloadly 和免费 Apple ID 重签，7 天有效）；
想自动续签用 [AltStore 方案](docs/打包iOS-AltStore自动续签.md)（电脑常开 AltServer）。

## 测试

```bash
python -m unittest discover -s tests -t . -v
```

覆盖：几何/面积/抽稀、闭合判定、尿意值账本的周结算与过期、等级公式、决斗三回合、
移动距离加成与感叹号显示、平局加时、狗狗生成确定性、存档原子写与损坏恢复、
服务层圈地/撒尿/决斗/持久化、服务器 API、客户端↔服务器端到端联机、弹层触摸回归。

## 依赖与协议

Kivy（MIT）、SDL2 系列（zlib）、可选 requests（Apache-2.0）、安卓端 pyjnius
（Apache-2.0）、内置 Noto Sans SC 字体（SIL OFL 1.1）。
完整清单、版本、协议与开源地址见 [依赖与开源协议](docs/依赖与开源协议.md)。

## 已知边界

* 单机模式（默认）下附近狗狗是本地模拟；要真人联机需要在「我的」里连上服务器。
* 桌面端默认模拟定位；真机安卓走系统 GNSS（北斗属于 GNSS 星座之一）。
  若你有企业北斗位置服务，可在设置里切换到 HTTP 适配器（见 `location.py`）。
* 地图默认是"手绘示意底图"：离线可用、同一坐标永远长一样；没有接入真实路网瓦片。
* 联机服务器是"朋友之间开一局"的规模：单进程 SQLite、轮询同步、明文 HTTP，
  公网部署请套 HTTPS 反向代理并加限流。
* 目前只做了前台定位，后台持续记录、真实多人同步需要后续接入服务端。
