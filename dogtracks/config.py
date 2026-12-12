"""全局常量与可调参数。

所有"规则数字"集中在这里，方便策划调整，也方便测试直接引用。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "小狗撒尿"
APP_NAME_EN = "DogTracks"
APP_ID = "dogtracks"
VERSION = "0.0.1"
BUILD_TAG = "TEST-AL-SCR"

# ---------------------------------------------------------------- 圈地规则
#: 终点与起点的距离小于等于该值，视为"已经回到起点"（要求：误差 10m 及以内）
CLOSE_RADIUS_M = 10.0
#: 合法一圈的最小周长，避免"原地跺脚"就圈地
MIN_LOOP_DISTANCE_M = 60.0
#: 合法一圈的最小面积（平方米），太小说明几乎原路折返
MIN_LOOP_AREA_M2 = 30.0
#: 轨迹抽稀容差（米）：存储和绘制的折线点数
SIMPLIFY_TOLERANCE_M = 2.5
#: 撒尿领地的半径（米）——狗的一泡尿只罩得住这么点儿地方
PEE_RADIUS_M = 18.0
#: 撒尿领地固定面积，用于统计展示
PEE_AREA_M2 = 3.141592653589793 * PEE_RADIUS_M * PEE_RADIUS_M

# ---------------------------------------------------------------- 尿意值规则
#: 每 7 天发放的尿意值
WEEKLY_URINE = 10
#: 发放基准：周日 00:00:00（Python weekday: 周一=0 ... 周日=6）
WEEK_ANCHOR_WEEKDAY = 6
#: 尿意值有效期（天）：生成 7 天后过期删除
URINE_EXPIRY_DAYS = 7
#: 一份尿意值能换几泡尿
URINE_PER_PEE = 1

# ---------------------------------------------------------------- 等级规则
#: 每 10 块领地升一级，小数向上取整
TILES_PER_LEVEL = 10

# ---------------------------------------------------------------- 决斗规则
DUEL_WEIGHT_URINE = 0.20
DUEL_WEIGHT_AGE = 0.30
DUEL_WEIGHT_LEVEL = 0.30
DUEL_COIN_REWARD = 1
#: 规则 4：打开软件后每移动 1 米，胜率 +0.1%（百分点）
DUEL_BONUS_PER_METER = 0.1
#: 胜率超过 100% 时，最多显示几个大感叹号（避免极端数值撑爆界面；只影响显示）
MAX_RATE_BANGS = 5
#: 移动距离统计：单次位移小于该值先累积（过滤 GPS 抖动）
MOVEMENT_MIN_STEP_M = 1.0
#: 单次位移大于该值视为瞬移，不计入移动距离
MOVEMENT_MAX_JUMP_M = 500.0

# ---------------------------------------------------------------- 社交
NEARBY_DOG_COUNT = 9
#: 附近狗狗的刷新半径（米）
NEARBY_RADIUS_M = 320.0
#: 被挑战的概率（每次"刷新检查"）
INCOMING_CHALLENGE_CHANCE = 0.35
#: 两次"刷新检查"之间的最小间隔（秒）
INCOMING_CHECK_INTERVAL_S = 60
#: 被挑战状态保留时长（秒）
INCOMING_TTL_S = 900

# ---------------------------------------------------------------- 界面
WINDOW_W, WINDOW_H = 412, 892
FPS = 60

# ---------------------------------------------------------------- 路径


def project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except Exception:
        return False


def data_dir() -> Path:
    """数据目录：优先环境变量，其次项目内 data/，最后用户目录。"""
    override = os.environ.get("DOGTRACKS_DATA")
    if override:
        p = Path(override).expanduser()
        p.mkdir(parents=True, exist_ok=True)
        return p
    android_private = os.environ.get("ANDROID_PRIVATE")
    if android_private:
        p = Path(android_private) / "dogtracks"
        p.mkdir(parents=True, exist_ok=True)
        return p
    # iOS：kivy-ios 把 HOME 指向 App 沙盒，Documents 可写且会被备份
    if sys.platform == "ios" or os.environ.get("KIVY_BUILD") == "ios":
        p = Path(os.environ.get("HOME") or Path.home()) / "Documents" / "dogtracks"
        p.mkdir(parents=True, exist_ok=True)
        return p
    local = project_root() / "data"
    if _writable(local):
        return local
    appdata = Path(os.environ.get("APPDATA") or Path.home() / ".config")
    p = appdata / "DogTracks"
    p.mkdir(parents=True, exist_ok=True)
    return p


def assets_dir() -> Path:
    return project_root() / "assets"
