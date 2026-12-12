# 小狗撒尿 · 联机服务器

> 服务端零第三方依赖：Python 3.10+ 标准库（`http.server` + `sqlite3`）。

## 启动

```bash
# Windows
server\start.bat

# Linux / macOS / WSL
bash server/start.sh

# 或者直接
python server/app.py --host 0.0.0.0 --port 8765
```

默认数据库：`server/data/server.db`（单文件 SQLite，删掉即清空所有玩家）。

健康检查：`curl http://127.0.0.1:8765/api/health`

## 让 App 连上来

1. 手机/电脑和服务器在同一网络；
2. App →「我的」→「联机服务器」→ 填 `http://<服务器IP>:8765` → 连接；
3. 首页右上角变成「联机中 · 附近都是真人玩家」，附近列表就来自服务器。

服务器只负责同步，不托管图片；头像仍由客户端根据 `seed` 本地绘制。

## 接口

所有接口返回 JSON；除 `register`/`health` 外需要
`Authorization: Bearer <token>`。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 健康检查 |
| POST | `/api/register` | `{name?, color?}` → `{token, user_id, sync}` |
| POST | `/api/session/start` | 重置"本次打开 App 后的移动距离" |
| POST | `/api/fix` | `{lat, lon, accuracy}` → 更新位置并返回 sync |
| GET | `/api/sync` | 我的资料、尿意值、领地、附近玩家、待应战邀请 |
| GET | `/api/nearby` | 只取附近玩家 |
| POST | `/api/territory` | `{kind:"loop", points:[[lat,lon]...]}` → 服务端校验并建领地 |
| POST | `/api/pee` | `{lat, lon}` → 消耗 1 尿意值生成尿点领地 |
| PUT | `/api/me` | `{name?, color?}` |
| POST | `/api/duel/challenge` | `{target_id}` → 发起决斗 |
| POST | `/api/duel/respond` | `{duel_id, accept}` → 应战/拒绝，应战时立刻结算 |
| GET | `/api/duel/<id>` | 查询决斗状态/结果（双方） |
| POST | `/api/duel/cancel` | 发起者取消邀请 |

### 数据一致性

服务端直接复用 `dogtracks` 的几何、尿意账本和决斗公式，客户端只负责展示：

* 圈地会重新校验闭合（≤10m）、周长（≥60m）和面积（≥30㎡），不信任客户端算的面积；
* 尿意值只存在服务器，按周日 00:00 的周批次发放、7 天过期；
* 等级 = `max(1, ceil(领地数/10))`；
* 决斗在对方点"应战"时由服务器结算，胜者硬币 +1；
* 移动距离按定位点累计（<1m 不计、>500m 视为瞬移），挑战发起时/应战时各取一次快照。

## 安全与边界

* 这是给朋友间/小规模联机用的服务器：单进程 + SQLite，几十人没问题。
* 没有 TLS、限流、密码找回；公网部署请放在 Nginx/Caddy 后面并加 HTTPS。
* Token 即身份，丢失等于换号；正式产品需要账号体系。
* 附近玩家只在 10 分钟内有定位时才会出现。

## 测试

```bash
python -m unittest tests.test_server -v          # 10 个 API 测试
python -m unittest tests.test_online_client -v   # 6 个客户端↔服务器端到端测试
```
