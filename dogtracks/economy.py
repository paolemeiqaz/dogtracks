"""尿意值经济系统。

规则（来自需求）：
* 每 7 天积攒 10 点"尿意值"，以周日 00:00:00 为周期基准；
* 每一批尿意值在"生成 7 天后"整批过期删除；
* 每撒一泡尿消耗 1 点。

实现要点：
* 用"批次（lot）"记账，每批自带生成时间与到期时间，过期只删该批，
  不会误删尚未到期的其它批次（例如活动/成就奖励的加成批次）；
* 所有函数都接受 now 参数，方便测试穿越时间。
"""

from __future__ import annotations

import math
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from . import config
from .models import UrineLot

_DAY = 86400.0


class InsufficientUrine(Exception):
    """尿意值不够。"""


def _local_dt(ts: float) -> datetime:
    return datetime.fromtimestamp(ts).astimezone()


def week_start_ts(ts: float) -> float:
    """返回 ts 所在"周"的起点：最近一个周日 00:00:00 的本地时间戳。"""
    dt = _local_dt(ts)
    days_since_sunday = (dt.weekday() + 1) % 7
    start = (dt - timedelta(days=days_since_sunday)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return start.timestamp()


def week_key(ts: float) -> str:
    return _local_dt(week_start_ts(ts)).strftime("%Y-%m-%d")


def next_week_start(ts: float) -> float:
    return week_start_ts(ts + 7 * _DAY)


def week_end_ts(ts: float) -> float:
    """本周尿意值的到期时间（生成 7 天后 = 下个周日 00:00）。"""
    return week_start_ts(ts) + 7 * _DAY


class UrineLedger:
    """尿意值账本。"""

    def __init__(self, lots: Optional[List[UrineLot]] = None) -> None:
        self.lots: List[UrineLot] = list(lots or [])

    # ------------------------------------------------------------ 序列化
    def to_dict(self) -> Dict:
        return {"lots": [lot.to_dict() for lot in self.lots]}

    @classmethod
    def from_dict(cls, data: Optional[Dict]) -> "UrineLedger":
        if not data:
            return cls()
        return cls([UrineLot.from_dict(d) for d in data.get("lots") or []])

    # ------------------------------------------------------------ 结算
    def settle(self, now: Optional[float] = None, created_at: Optional[float] = None) -> Tuple[int, int]:
        """对齐时间：补发周额度、删除过期批次。返回 (本次发放数量, 本次过期删除数量)。"""
        now = time.time() if now is None else now
        if created_at is None:
            created_at = min((lot.created_at for lot in self.lots), default=now)
        created_at = min(created_at, now)

        granted = 0
        # 1) 从注册那周开始，逐周补发；最多回溯 520 周（10 年）防御脏数据
        cursor = week_start_ts(created_at)
        current = week_start_ts(now)
        existing = {lot.week_key for lot in self.lots if lot.source == "weekly"}
        guard = 0
        while cursor <= current and guard < 520:
            key = _local_dt(cursor).strftime("%Y-%m-%d")
            if key not in existing and cursor + config.URINE_EXPIRY_DAYS * _DAY > now:
                lot = UrineLot(
                    created_at=cursor,
                    expires_at=cursor + config.URINE_EXPIRY_DAYS * _DAY,
                    amount=config.WEEKLY_URINE,
                    remaining=config.WEEKLY_URINE,
                    source="weekly",
                    week_key=key,
                )
                self.lots.append(lot)
                existing.add(key)
                granted += config.WEEKLY_URINE
            cursor += 7 * _DAY
            guard += 1

        # 2) 过期删除：只删到期批次，其它批次一律保留
        expired_amount = 0
        kept: List[UrineLot] = []
        for lot in self.lots:
            if lot.expires_at <= now:
                expired_amount += max(0, lot.remaining)
                continue
            kept.append(lot)
        self.lots = kept
        self.lots.sort(key=lambda l: (l.created_at, l.id))
        return granted, expired_amount

    # ------------------------------------------------------------ 查询
    def total(self, now: Optional[float] = None) -> int:
        now = time.time() if now is None else now
        return sum(max(0, lot.remaining) for lot in self.lots if lot.expires_at > now)

    def active_lots(self, now: Optional[float] = None) -> List[UrineLot]:
        now = time.time() if now is None else now
        return [lot for lot in self.lots if lot.expires_at > now and lot.remaining > 0]

    def next_expiry(self, now: Optional[float] = None) -> Optional[float]:
        now = time.time() if now is None else now
        times = [lot.expires_at for lot in self.lots if lot.expires_at > now and lot.remaining > 0]
        return min(times) if times else None

    def weekly_lot(self, now: Optional[float] = None) -> Optional[UrineLot]:
        now = time.time() if now is None else now
        key = week_key(now)
        for lot in self.lots:
            if lot.source == "weekly" and lot.week_key == key:
                return lot
        return None

    def weekly_usage(self, now: Optional[float] = None) -> Tuple[int, int, float]:
        """返回 (本周剩余, 本周总额度, 本周到期时间戳)。"""
        now = time.time() if now is None else now
        lot = self.weekly_lot(now)
        if lot is None:
            return 0, config.WEEKLY_URINE, week_end_ts(now)
        return max(0, lot.remaining), lot.amount, lot.expires_at

    # ------------------------------------------------------------ 修改
    def consume(self, amount: int = config.URINE_PER_PEE, now: Optional[float] = None) -> List[Tuple[UrineLot, int]]:
        """消耗尿意值（先进先出，先到期的先用）。返回 (批次, 消耗数量) 列表。"""
        now = time.time() if now is None else now
        if amount <= 0:
            return []
        if self.total(now) < amount:
            raise InsufficientUrine(f"尿意值不足：需要 {amount}，当前 {self.total(now)}")
        need = amount
        taken: List[Tuple[UrineLot, int]] = []
        for lot in sorted(self.active_lots(now), key=lambda l: (l.expires_at, l.created_at)):
            if need <= 0:
                break
            use = min(need, lot.remaining)
            lot.remaining -= use
            need -= use
            taken.append((lot, use))
        # 注意：用完的批次保留到过期为止，作为"本周已领取"的凭证，
        # 避免 settle() 再次补发同一周额度。
        return taken

    def add_bonus(self, amount: int, now: Optional[float] = None,
                  ttl_days: int = config.URINE_EXPIRY_DAYS, source: str = "bonus") -> UrineLot:
        """额外发放一批尿意值（成就/活动），同样 7 天后过期。"""
        now = time.time() if now is None else now
        lot = UrineLot(
            created_at=now,
            expires_at=now + ttl_days * _DAY,
            amount=amount,
            remaining=amount,
            source=source,
            week_key="",
        )
        self.lots.append(lot)
        return lot

    def summary(self, now: Optional[float] = None) -> Dict:
        now = time.time() if now is None else now
        expire = self.next_expiry(now)
        left, total, _ = self.weekly_usage(now)
        return {
            "total": self.total(now),
            "weekly_left": left,
            "weekly_total": total,
            "next_expiry": expire,
            "lots": [
                {
                    "id": lot.id,
                    "source": lot.source,
                    "remaining": lot.remaining,
                    "amount": lot.amount,
                    "expires_at": lot.expires_at,
                }
                for lot in self.active_lots(now)
            ],
        }


def expiry_countdown_text(ts: Optional[float], now: Optional[float] = None) -> str:
    if ts is None:
        return "暂无尿意值"
    now = time.time() if now is None else now
    left = ts - now
    if left <= 0:
        return "已过期"
    hours = int(math.ceil(left / 3600.0))
    if hours < 24:
        return f"{hours} 小时后过期"
    days = int(left // _DAY)
    return f"{days} 天后过期"
