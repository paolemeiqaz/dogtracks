# 免费签名装到 iPhone（不需要 Mac，不需要 99 美元）

思路：**用 GitHub 的 macOS 机器构建未签名 IPA，再在 Windows 上用 Sideloadly
用免费 Apple ID 重签名安装**。

```
GitHub Actions (macOS)               你的 Windows 电脑
kivy-ios 构建 → 未签名 .ipa   →   Sideloadly 用 Apple ID 签名 → iPhone
                                        ↑ 7 天后再点一次
```

限制（免费 Apple ID）：**7 天有效、最多 3 个自签 App/设备、不能 TestFlight/上架**。
详见 [打包 iOS](打包iOS.md) 和文末“费用”。

> 想少折腾、让 7 天自动续签？看 [AltStore 自动续签](打包iOS-AltStore自动续签.md)：
> 电脑装 AltServer 常开，手机同一 Wi-Fi，AltStore 会自动重签，不用每次插线。

## 一、把项目放到 GitHub

1. 新建一个仓库（Private 也可以，但 macOS runner 会消耗私有仓库额度；
   Public 仓库的 macOS 分钟数免费）；
2. 把整个 `D:\xgsn` 推上去（至少包含 `main.py`、`dogtracks/`、`assets/`、
   `.github/`、`requirements-ios.txt`）。

```bash
cd D:\xgsn
git init
git add .
git commit -m "DogTracks"
git branch -M main
git remote add origin https://github.com/<你的用户名>/dogtracks.git
git push -u origin main
```

## 二、运行构建

仓库里已经带好 [.github/workflows/ios.yml](../.github/workflows/ios.yml)。

1. GitHub 仓库 → **Actions** → 左侧 `build-ios-ipa` → **Run workflow**；
2. 等待 40–90 分钟（第一次要编译 Python、SDL2、Kivy）；
3. 完成后在运行页面底部下载 **DogTracks-unsigned** 产物（一个 zip，里面是 `.ipa`）。

> 这是模板工作流：不同版本的 kivy-ios / Xcode 可能微调命令。
> 如果失败，优先升级 `kivy-ios`，或把 runner 换成 `macos-13`（Xcode 15 以前）。
> 免费额度：Public 仓库不限 macOS 分钟；Private 仓库每月 2000 分钟，
> macOS runner 按 10 倍计费（约 200 分钟/月）。

## 三、Windows 上签名并安装

1. 安装 [Sideloadly](https://sideloadly.io/)（免费）和 iTunes（或 Apple Devices 应用，
   用于识别 iPhone）；
2. iPhone 用数据线连电脑，解锁并点“信任此电脑”；
3. 打开 Sideloadly：
   - **IPA**：选刚下载的 `DogTracks-unsigned.ipa`；
   - **Apple ID**：你的 Apple ID（建议用 App 专用密码，见下）；
   - 点 **Start**，输入 Apple ID 密码，等待签名安装；
4. 手机上：设置 → 通用 → VPN 与设备管理 → 信任你的开发者证书；
5. iOS 16 及以上还要：设置 → 隐私与安全性 → **开发者模式** → 打开并重启。

之后桌面就会出现“小狗撒尿”，可以连服务器、跑步圈地。

> 也可以改用 **AltStore**：电脑装 AltServer，手机同 Wi-Fi 安装 AltStore，
> 之后每 7 天自动续签，不用每次插线。原理相同。

### 关于 Apple ID 安全

Sideloadly 需要登录 Apple ID 来申请免费证书：

* 强烈建议在 [appleid.apple.com](https://appleid.apple.com) 生成 **App 专用密码** 给 Sideloadly 用，
  不要直接填主密码；
* 只在官方 Sideloadly/AltStore 输入，不要把 Apple ID 交给第三方“代签”网站；
* 免费账号被用于大量签名可能被 Apple 限制，别拿它给别人的设备签。

## 四、7 天到期怎么办

免费证书 7 天后失效，App 打不开（提示“开发者证书失效”）。两种做法：

| 方式 | 操作 |
| --- | --- |
| 手动 | 7 天后再用 Sideloadly 装一次同一个 IPA（不用重新构建） |
| 自动 | 用 AltStore + AltServer，电脑和手机同一 Wi-Fi，自动后台续签（见 [AltStore 自动续签](打包iOS-AltStore自动续签.md)） |

想彻底不折腾，就是 99 美元/年的开发者账号（TestFlight/上架/一年有效期）。

## 五、常见问题

| 现象 | 处理 |
| --- | --- |
| Actions 构建失败 | 看日志；多为 kivy-ios 与 Xcode 版本不匹配，换 runner 或升级 kivy-ios |
| Sideloadly 报 “Unable to install” | 手机信任电脑、开发者模式开启、换 USB 口/线 |
| “已安装的 App 数量达到上限” | 免费账号每设备最多 3 个自签 App，先删一个 |
| “此 Apple ID 不能用于开发” | 账号被限制，换账号或等一段时间 |
| 打开闪退 | Xcode 日志看不到，需要 Mac 调试；先确认 IPA 是 arm64 真机包 |
| 联机连不上服务器 | iOS ATS 默认拦 http；用 HTTPS，或在 Info.plist 加 ATS 例外（工作流里已加） |
| 定位不动 | iOS 定位桥接（plyer/CoreLocation）需要真机验证；不行会退回模拟定位 |

## 六、费用总结

| 项目 | 费用 |
| --- | --- |
| kivy-ios / Xcode / GitHub Actions（Public 仓库） | 0 |
| Sideloadly / AltStore | 0 |
| 免费 Apple ID 签名 | 0（7 天有效） |
| 99 美元开发者账号 | ≈ ¥700/年（一年有效、TestFlight、上架） |
| 云 Mac（如果不想用 GitHub） | 按小时计费，几元到几十元/小时 |

**构建和签名本身都可以不花钱**；花钱买的是“长期有效 + 分发能力”。
