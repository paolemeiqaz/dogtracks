# AltStore 自动续签（免费 Apple ID，Windows）

目标：**不买开发者账号**，用 AltStore 让“小狗撒尿”每 7 天自动续签，
平时不用每次插线重装。

```
Windows：AltServer 常驻  ⇄ 同一 Wi-Fi ⇄  iPhone：AltStore 自动刷新 → 小狗撒尿
```

## 0. 先知道这几条

- 免费 Apple ID 的签名**始终是 7 天**，AltStore 只是把“手动重签”变成“自动重签”，
  不能延长有效期；
- 电脑要**常开、不休眠**，AltServer 在运行，手机和电脑在同一 Wi-Fi；
- 免费账号限制：每设备最多 3 个自签 App（AltStore 自己占 1 个）、每 7 天最多 10 个 App ID；
- 电脑关机/断网超过 7 天，App 会失效，重新打开 AltServer 续签即可；
- 数据通常保留（同 bundle id 覆盖安装），重要数据仍建议备份。

## 1. 电脑准备（Windows 10/11）

1. 从 **Apple 官网**安装 **iTunes**（不要用 Microsoft Store 版）；
2. 建议同时安装 **iCloud for Windows**（Apple 官网），AltServer 依赖里面的
   Apple Mobile Device 支持；
3. 打开 iTunes，手机插线，确认电脑能识别 iPhone（手机上点“信任此电脑”）；
4. 去 [altstore.io](https://altstore.io/) 下载 **AltServer for Windows**，解压后运行；
5. 如果 Windows 防火墙弹窗，允许 AltServer 通过（专用网络即可）。

> 注意：Microsoft Store 版 iTunes 经常导致 AltServer 找不到设备，务必用官网 exe 版。

## 2. 第一次安装 AltStore 到手机

1. iPhone 用数据线连电脑，解锁并保持亮屏；
2. 屏幕右下角系统托盘 → AltServer 图标 → **Install AltStore** → 选择你的 iPhone；
3. 输入 Apple ID 和密码（有 2FA 会弹验证码）；
4. 手机上：设置 → 通用 → **VPN 与设备管理** → 信任你的开发者证书；
5. iOS 16 及以上：设置 → 隐私与安全性 → **开发者模式** → 打开 → 重启手机；
6. 桌面上出现 AltStore。

## 3. 把 IPA 装进 AltStore

IPA 来源：GitHub Actions 构建的未签名包（见 [免费签名方案](打包iOS-免费签名.md)），
或用 Sideloadly 签好的包。

1. 把 `.ipa` 传到 iPhone（iCloud Drive / 文件 App / 微信文件传输都行）；
2. 在“文件”里点 IPA → 分享 → **用 AltStore 打开**；
   （或者在 AltStore → My Apps → 左上角 **+** → 选 IPA）
3. AltStore 会用你的 Apple ID 自动签名并安装；
4. 首次安装后同样要去“VPN 与设备管理”信任证书。

装好后桌面出现“小狗撒尿”。

## 4. 开启自动续签

1. iPhone：设置 → 通用 → **后台 App 刷新** → 打开（AltStore 需要）；
2. 打开 AltStore → 右下角 **Settings** → 确认已登录同一个 Apple ID；
3. 保持：
   - 电脑不关机、不休眠（电源计划里把“睡眠”设为“从不”）；
   - AltServer 在托盘运行；
   - 手机和电脑连**同一个 Wi-Fi**（不要开手机热点/VPN 隔离）；
4. AltStore 会在后台自动刷新已安装的 App，一般每 7 天内至少续一次。

想更保险：每隔几天打开一次 AltStore，点 **My Apps → Refresh All**。

## 5. 电脑/手机不在同一网络怎么办

- 短期：把手机和电脑连到同一个 Wi-Fi，打开 AltStore 点 Refresh All；
- 家里路由器开了“AP 隔离/访客网络”会导致互相发现不了，关掉隔离；
- Windows 的 AltServer 允许“Wi-Fi 刷新”，一般不需要额外设置；
- 实在不行就插 USB 线，用 AltServer 菜单里的 **Install AltStore** 重装（IPA 需要重新
  选一次，或用 Sideloadly 覆盖安装）。

## 6. 常见问题

| 现象 | 处理 |
| --- | --- |
| AltServer 找不到手机 | 换官网 iTunes；重插 USB；手机上信任电脑；重启 Apple Mobile Device 服务 |
| 安装时报“无法验证 App” | 设置里信任开发者证书；确认开发者模式已开 |
| “已达到 App 数量上限” | 免费账号每设备最多 3 个，先删掉不用的自签 App |
| “已达到 App ID 上限” | 每 7 天最多 10 个，等几天或删掉旧 App 释放 |
| 7 天后打不开 | AltServer 在线时打开 AltStore → Refresh All；或电脑上重装一次 |
| AltStore 自己也过期了 | 用 AltServer 菜单 **Install AltStore** 重新装一次（它会占用 1 个 App 名额） |
| 手机连不上联机服务器 | 服务器是 `http://` 时，IPA 的 Info.plist 需要 ATS 例外（工作流已加）；或改 HTTPS |
| 定位不动 | iOS 的 CoreLocation 桥接需要真机验证；失败会退回模拟定位 |

## 7. 它到底省了什么

| | 手动 Sideloadly | AltStore 自动续签 |
| --- | --- | --- |
| 花钱 | 0 | 0 |
| 有效期 | 7 天 | 7 天（自动续） |
| 每 7 天操作 | 插线/点一次签名 | 电脑常开即可，基本不用管 |
| 复杂度 | 低 | 中（要装 AltServer、保持在线） |

如果哪天不想让电脑常开，或者要发给别人/上架，再考虑 99 美元/年的开发者账号。
