# 打包 iOS / IPA

## 先回答：可以，但不是在 Windows 上直接出包

Kivy 应用可以通过 **kivy-ios** 生成 Xcode 工程，再在 Xcode 里 Archive 导出 IPA。
你需要：

| 条件 | 说明 |
| --- | --- |
| **一台 Mac**（或云 Mac / macOS CI） | Xcode 只能在 macOS 上运行 |
| **Xcode**（App Store 免费下载） | 版本要能匹配 kivy-ios 支持的最低 iOS |
| **Apple ID** | 免费账号可以装到自己手机（7 天有效）；99 美元/年的开发者账号才能 TestFlight / App Store |
| 网络 | 首次构建要下载 kivy-ios 的 Python/Kivy 源码与依赖，耗时较长 |

没有 Mac 也可以：租云 Mac（MacStadium、MacinCloud 等），或用 GitHub Actions 的
`macos-14` runner（需要自己配置签名证书与描述文件）。

**不能**用 Buildozer 出 IPA；Buildozer 只负责 Android。IPA 构建走 kivy-ios。

> 没有 Mac、也不想买 99 美元开发者账号？
> 走 [免费签名方案](打包iOS-免费签名.md)：GitHub Actions 的 macOS 机器构建未签名 IPA，
> 再在 Windows 上用 Sideloadly + 免费 Apple ID 重签名，7 天有效。
> 本仓库已经带好 `.github/workflows/ios.yml`。
> 想自动续签就用 [AltStore 方案](打包iOS-AltStore自动续签.md)（电脑常开即可）。

## 代码侧已经准备好的东西

* `main.py`：kivy-ios 要求的入口，等价于桌面端的 `run.py`；
* `dogtracks/config.py`：iOS 沙盒数据目录 `~/Documents/dogtracks`；
* `dogtracks/location.py`：`IosGpsProvider`，通过 plyer 调 CoreLocation，
  没有桥接/没权限时自动退回模拟定位（其它功能不受影响）；
* 中文字体随包（`assets/fonts/`），不依赖系统字体；
* 服务端联机用标准库 `urllib`，iOS 上同样可用。

## 构建步骤（在 Mac 上）

### 1. 准备环境

```bash
xcode-select --install
python3 -m venv ~/venv-dogtracks
source ~/venv-dogtracks/bin/activate
pip install --upgrade pip
pip install kivy-ios
```

### 2. 构建 Python 3 + Kivy 工具链

```bash
toolchain build python3 kivy
# 需要 iOS 定位时再装 plyer
toolchain pip install plyer
```

> 这步会编译 Python、SDL2、Kivy，第一次通常 30–90 分钟。
> 失败时优先升级 kivy-ios 到最新版本；Kivy 2.3.1 与 kivy-ios 的版本要匹配。

### 3. 只复制运行需要的文件

kivy-ios 会把项目目录整个拷进 App，建议先做一个干净目录（别把 server/tests 打进去）：

```bash
mkdir -p ~/DogTracksApp
cp -R /path/to/xgsn/main.py \
      /path/to/xgsn/dogtracks \
      /path/to/xgsn/assets \
      ~/DogTracksApp/
```

### 4. 生成 Xcode 工程

```bash
toolchain create DogTracks ~/DogTracksApp
# 生成 ~/DogTracksApp-ios/（工程名、目录名会带 -ios）
open ~/DogTracksApp-ios/DogTracks.xcodeproj
```

### 5. 改 Info.plist（必须）

在 Xcode 里给 `DogTracks-Info.plist` 加：

```xml
<key>CFBundleDisplayName</key>
<string>小狗撒尿</string>

<key>NSLocationWhenInUseUsageDescription</key>
<string>用于记录跑步圈地路线、显示附近玩家和撒尿标记位置。</string>
<key>NSLocationAlwaysAndWhenInUseUsageDescription</key>
<string>用于在跑步过程中持续记录路线（可选）。</string>

<!-- 如果联机服务器是 http:// 而不是 https://，需要放宽 ATS -->
<key>NSAppTransportSecurity</key>
<dict>
    <key>NSAllowsArbitraryLoads</key>
    <true/>
</dict>
```

正式上线建议把服务器换成 HTTPS，然后删掉 ATS 例外。

### 6. 签名并装到手机

1. Xcode → 选中工程 target → **Signing & Capabilities**；
2. Team 选你的 Apple ID；
3. Bundle Identifier 改成唯一的，例如 `com.yourname.dogtracks`；
4. 手机连 Mac，选择设备 → Run（第一次会要求信任开发者证书）；
5. 免费账号的 App 7 天后失效，重新 Run 一次即可。

### 7. 导出 IPA

* **开发/Ad Hoc**：Xcode → Product → Archive → Distribute App → Ad Hoc / Development →
  Export → 得到 `.ipa`；
* **TestFlight / App Store**：需要 99 美元开发者账号，Distribute App → App Store Connect →
  Upload，然后在 App Store Connect 里提交审核。

## iOS 上的定位

`IosGpsProvider` 使用 plyer 的 gps 接口（底层是 CoreLocation）。
如果 `toolchain pip install plyer` 后仍然拿不到定位（不同 kivy-ios 版本桥接方式有差异），
有两个选择：

1. **先用模拟定位体验其余功能**：App 检测到定位启动失败会自动退回模拟路线；
2. **补一个原生桥接**：在 Xcode 工程里加一个很小的 Objective-C/Swift 类封装
   `CLLocationManager`，通过 pyobjus 暴露给 Python；或者换成你自己的蓝牙/GNSS 硬件接口。

目前 iPhone 的真机 GNSS（含北斗）没有在真机上验证过，这一点在交付说明里如实标注。

## 服务器地址与 ATS

* iOS 默认禁止明文 HTTP；连接局域网服务器 `http://192.168.x.x:8765` 需要上面的 ATS 例外；
* 最好给服务器配 HTTPS（Caddy/Nginx + 域名），App 里填 `https://...` 就不需要放宽 ATS；
* 手机与服务器要在同一网络，或服务器有公网地址。

## 常见问题

| 现象 | 处理 |
| --- | --- |
| `toolchain build` 编译失败 | 升级 kivy-ios；清理 `~/.kivy-ios` 后重试；确认 Xcode 命令行工具已选 |
| App 启动黑屏 | 看 Xcode 控制台 Python 报错；确认 `main.py` 在工程根目录且被打包 |
| 中文变方框 | 确认 `assets/fonts/` 被拷进工程（kivy-ios 会打包 `assets`） |
| 定位不弹权限 | 检查 Info.plist 的两个定位说明键，且设备定位已打开 |
| 无法连服务器 | ATS 例外或改用 HTTPS；确认手机能访问该 IP |
| 安装后 7 天失效 | 免费账号限制，重新签名安装 |

## 和 Android 的差异

| | Android | iOS |
| --- | --- | --- |
| 构建工具 | buildozer（Linux/WSL） | kivy-ios + Xcode（macOS） |
| 产物 | APK/AAB | IPA / Xcode Archive |
| 签名 | keystore | Apple 证书 + provisioning profile |
| 定位 | pyjnius → GNSS（含北斗） | plyer/CoreLocation（需真机验证） |
| 分发 | 直接安装 APK | TestFlight / App Store（或 7 天自签） |
