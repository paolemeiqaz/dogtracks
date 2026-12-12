"""决斗：三个回合比拼"尿意值 / 犬龄 / 等级"，再加上"移动距离"加成，胜率高者赢 1 枚硬币。"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import List, Optional, Sequence

from . import config
from .models import DuelRound, NearbyDog, Profile, level_from_tiles


@dataclass
class DuelPlan:
    rounds: List[DuelRound] = field(default_factory=list)
    my_points: float = 0.0
    their_points: float = 0.0
    my_base_rate: float = 50.0
    their_base_rate: float = 50.0
    their_rate: float = 50.0
    my_rate: float = 50.0
    bonus_rate: float = 0.0          # 我的移动距离带来的胜率加成（百分点）
    their_bonus_rate: float = 0.0    # 对方的移动距离加成（真人联机时）
    movement_m: float = 0.0
    their_movement_m: float = 0.0
    winner: str = "tie"              # me / them
    tiebreak: str = ""
    my_level: int = 1
    their_level: int = 1
    my_age: int = 0
    their_age: int = 0
    my_urine: int = 0
    their_urine: int = 0

    @property
    def exclamations(self) -> int:
        return exclamation_marks(self.my_rate)


def _rate(my_points: float, their_points: float) -> tuple[float, float]:
    total = my_points + their_points
    if total <= 0:
        return 50.0, 50.0
    my = my_points / total * 100.0
    return round(my, 1), round(100.0 - my, 1)


def exclamation_marks(rate: float) -> int:
    """胜率超过 100% 时，每多 10% 一个感叹号（只影响显示）。"""
    if rate <= 100.0 + 1e-9:
        return 0
    return min(config.MAX_RATE_BANGS, int((rate - 100.0) // 10.0))


def make_plan(profile: Profile, dog: NearbyDog, my_urine: int, my_tiles: int,
              now: float, rng: Optional[random.Random] = None,
              movement_m: float = 0.0, their_movement_m: float = 0.0) -> DuelPlan:
    """生成决斗方案：三回合比拼 + 双方移动距离加成 + 最终胜率。"""
    rng = rng or random.Random()
    my_level = level_from_tiles(my_tiles)
    their_level = max(1, int(dog.level))
    my_age = int(profile.age_days_at(now))
    their_age = max(0, int(dog.age_days))

    criteria: Sequence[tuple[str, str, float, float, float]] = (
        ("urine", "尿意值", config.DUEL_WEIGHT_URINE, float(my_urine), float(dog.urine)),
        ("age", "犬龄", config.DUEL_WEIGHT_AGE, float(my_age), float(their_age)),
        ("level", "等级", config.DUEL_WEIGHT_LEVEL, float(my_level), float(their_level)),
    )

    plan = DuelPlan(my_level=my_level, their_level=their_level,
                    my_age=my_age, their_age=their_age,
                    my_urine=int(my_urine), their_urine=int(dog.urine),
                    movement_m=max(0.0, float(movement_m)),
                    their_movement_m=max(0.0, float(their_movement_m)))

    for key, label, weight, mine, theirs in criteria:
        if mine > theirs:
            winner = "me"
            bm, bt = weight, 0.0
        elif theirs > mine:
            winner = "them"
            bm, bt = 0.0, weight
        else:
            winner = "tie"
            bm, bt = 0.0, 0.0
        plan.rounds.append(DuelRound(
            key=key, label=label, weight=weight, mine=mine, theirs=theirs,
            winner=winner, bonus_mine=bm, bonus_theirs=bt,
        ))
        plan.my_points += bm
        plan.their_points += bt

    plan.my_base_rate, plan.their_base_rate = _rate(plan.my_points, plan.their_points)
    plan.their_rate = plan.their_base_rate

    # 规则 4：打开软件后每移动 1 米，胜率 +0.1%（双方各自计算）
    plan.bonus_rate = round(plan.movement_m * config.DUEL_BONUS_PER_METER, 1)
    plan.their_bonus_rate = round(plan.their_movement_m * config.DUEL_BONUS_PER_METER, 1)
    plan.my_rate = round(plan.my_base_rate + plan.bonus_rate, 1)
    plan.their_rate = round(plan.their_base_rate + plan.their_bonus_rate, 1)

    if plan.my_rate > plan.their_rate + 1e-9:
        plan.winner = "me"
    elif plan.their_rate > plan.my_rate + 1e-9:
        plan.winner = "them"
    else:
        # 全部打平（含加成后），进入加时判定：
        # 依次比尿意值 → 犬龄 → 等级 → 幸运爪（随机），保证"总有赢家"。
        if my_urine != dog.urine:
            plan.winner = "me" if my_urine > dog.urine else "them"
            plan.tiebreak = "加时：尿意值"
        elif my_age != their_age:
            plan.winner = "me" if my_age > their_age else "them"
            plan.tiebreak = "加时：犬龄"
        elif my_level != their_level:
            plan.winner = "me" if my_level > their_level else "them"
            plan.tiebreak = "加时：等级"
        else:
            plan.winner = "me" if rng.random() < 0.5 else "them"
            plan.tiebreak = "加时：幸运爪"
    return plan


def round_reading(round_: DuelRound) -> str:
    """给界面用的一句话战报。"""
    if round_.winner == "tie":
        return f"{round_.label}打平，谁也不让谁"
    side = "你" if round_.winner == "me" else "对方"
    bonus = int(round(round_.weight * 100))
    return f"{side}的{round_.label}更高，胜率 +{bonus}%"


def rate_text(rate: float) -> str:
    """带大感叹号的胜率文本（Kivy markup）。"""
    bangs = exclamation_marks(rate)
    base = f"{rate:.1f}%"
    if not bangs:
        return base
    return base + "".join("[size=22][b]![/b][/size]" for _ in range(bangs))
