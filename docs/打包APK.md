# 打包 Android APK

项目已经按 python-for-android（p4a）的要求准备好：

* `buildozer.spec`：包名、版本、权限、架构、图标、启动图；
* `assets/fonts/`：中文字体随包分发，APK 里也能正常显示中文；
* `assets/icon-512.png`、`assets/presplash.png`：图标与启动图（由 `tools/make_icon.py` 生成）；
* `dogtracks/location.py`：安卓端用 `pyjnius` 调系统 `LocationManager`（GNSS，包含北斗星座）。

## 1. 构建环境

Buildozer / python-for-android 需要 **Linux** 环境，Windows 上推荐 WSL2（Ubuntu 22.04+）。

```bash
sudo apt update
sudo apt install -y git zip unzip openjdk-17-jdk python3-pip autoconf libtool \
    pkg-config zlib1g-dev libncurses5-dev libncursesw5-dev libtinfo6 cmake \
    libffi-dev libssl-dev
pip3 install --user buildozer cython
```

> 说明：Kivy 2.3.1 支持 Python 3.10–3.12；p4a 会在构建时自行下载它需要的
> Python 解释器（`requirements = python3`），与宿主机的 Python 版本无关。
> 如果 p4a 报 Python 版本/NDK 相关错误，优先升级 `buildozer` 与 `python-for-android`
> 到最新版本，或把 `android.ndk` 调整到 p4a 当前支持的版本。

## 2. 构建

```bash
cd /path/to/D:\xgsn   # WSL 里通常是 /mnt/d/xgsn
buildozer -v android debug
```

首次构建会下载 Android SDK/NDK、python-for-android，耗时较长（20–60 分钟）。
产物：

```
bin/dogtracks-0.0.1-arm64-v8a_armeabi-v7a-debug.apk
```

安装到手机：

```bash
adb install -r bin/*.apk
```

## 3. 关键配置

`buildozer.spec` 中与本项目相关的字段：

| 字段 | 值 | 作用 |
| --- | --- | --- |
| `package.domain` / `package.name` | `org.dogtracks` / `dogtracks` | 包名，发布前可改 |
| `requirements` | `python3,kivy==2.3.1,requests,pyjnius` | 运行依赖 |
| `android.permissions` | `ACCESS_FINE_LOCATION,ACCESS_COARSE_LOCATION,INTERNET,ACCESS_NETWORK_STATE` | 定位与网络（北斗 HTTP 用） |
| `android.api` / `android.minapi` | 33 / 24 | 目标与最低 Android 版本 |
| `android.archs` | `arm64-v8a,armeabi-v7a` | 主流真机架构 |
| `android.private_storage` | `True` | 存档写入应用私有目录 |
| `icon.filename` / `presplash.filename` | `assets/icon-512.png` / `assets/presplash.png` | 图标与启动图 |

## 4. 定位与权限

* 首次进入地图页时，App 会请求 `ACCESS_FINE_LOCATION`；
  用户在系统弹窗里允许后才能拿到 GNSS 定位。
* 安卓的 GNSS 解算同时使用 GPS / 北斗 / GLONASS / Galileo，
  所以"北斗定位"不需要额外 SDK；`AndroidGnssProvider` 读取
  `Location.getExtras().getInt("satellites")` 显示卫星数。
* 如果你有企业北斗位置服务（千寻位置、北斗开放平台等），把返回
  `{"lat":…,"lng":…}` 的接口地址配好后，可在"我的 → 定位来源"切换；
  `BeidouHttpProvider` 支持 `Authorization: Bearer <token>`。
* 后台持续记录需要额外接前台服务（Foreground Service），当前版本只在前台记录。

## 5.5 联机

APK 不需要打包服务器（`buildozer.spec` 已把 `server/` 排除）。手机连 Wi-Fi 后，
在「我的 → 联机服务器」填 `http://<电脑局域网IP>:8765` 即可。
电脑上先运行 `python server/app.py --host 0.0.0.0 --port 8765`，
并允许 Windows 防火墙放行 8765 端口。

## 5. 字体与中文

`assets/fonts/NotoSansSC-Regular.otf` 与 `-Bold.otf` 会被打进 APK，
`dogtracks/ui/fonts.py` 优先加载它们，因此不依赖手机系统字体。
字体为 SIL OFL 1.1，见 `assets/fonts/NOTICE.md`。

## 6. 签名 release 包

```bash
keytool -genkey -v -keystore dogtracks.keystore -alias dogtracks \
        -keyalg RSA -keysize 2048 -validity 10000
```

在 `buildozer.spec` 里补充：

```ini
[app]
android.release_keystore = dogtracks.keystore
android.release_keyalias = dogtracks
android.release_keystore_password = ******
android.release_keyalias_password = ******
```

然后：

```bash
buildozer -v android release
```

## 7. 调试

```bash
# 查看 Python 端日志
adb logcat | grep -i python

# 只构建、不重装
buildozer -v android debug deploy run logcat
```

常见问题：

| 现象 | 处理 |
| --- | --- |
| 构建卡在 NDK/SDK 下载 | 配置代理，或手动把 SDK 放到 `~/.buildozer/android/platform/android-sdk` |
| 中文显示成方框 | 确认 `assets/fonts/` 被打包（`source.include_exts` 已含 `otf`） |
| 定位一直不动 | 检查系统权限、GPS 开关；室内先到窗边等首定位 |
| 地图空白 | 正常情况下是手绘底图；如果是纯黑，检查 `MapView` 是否拿到尺寸（窗口未完成布局时截图为黑） |

## 8. 桌面版打包（可选）

想给 Windows 做一个 exe，可以用 PyInstaller：

```bash
pip install pyinstaller
pyinstaller --noconfirm --windowed --name DogTracks ^
  --add-data "assets;assets" run.py
```

`config.project_root()` 会基于 `__file__` 定位资源，打包后需要把 `assets/`
放到可执行文件同级（或修改 `assets_dir()` 指向 `sys._MEIPASS`）。
