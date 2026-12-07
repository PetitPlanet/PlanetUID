from __future__ import annotations

from dataclasses import dataclass

from gsuid_core.logger import logger
from gsuid_core.utils.api.mys_api import mys_api

from ..utils.const import GAME_NAME
from ..utils.parse import text_field, number_field


@dataclass(frozen=True, slots=True)
class SignAward:
    name: str
    cnt: int
    icon: str


@dataclass(frozen=True, slots=True)
class SignCard:

    uid: str
    award: SignAward
    signed_days: int
    missed: int
    already: bool


def _missed(info: dict, signed_days: int) -> int:
    missed = number_field(info, "sign_cnt_missed")
    if missed:
        return missed
    today = text_field(info, "today")
    if not today:
        return 0
    day = number_field({"day": today.rsplit("-", 1)[-1]}, "day")
    return max(day - signed_days, 0)


async def fetch_sign_card(uid: str, game_name: str, already: bool) -> SignCard | None:
    info = await mys_api.get_sign_info(uid, game_name)
    if not isinstance(info, dict):
        logger.debug(f"[{GAME_NAME}] [签到] 取签到信息失败: {info}")
        return None

    signed_days = number_field(info, "total_sign_day")
    sign_list = await mys_api.get_sign_list(uid, game_name)
    if not isinstance(sign_list, dict):
        logger.debug(f"[{GAME_NAME}] [签到] 取奖励列表失败: {sign_list}")
        return None

    awards = sign_list.get("awards") or []
    if not awards:
        logger.debug(f"[{GAME_NAME}] [签到] 奖励列表为空，不发结果卡")
        return None

    item = awards[min(signed_days - 1, len(awards) - 1)]
    award = SignAward(
        name=str(item.get("name") or "奖励"),
        cnt=number_field(item, "cnt") or 1,
        icon=str(item.get("icon") or ""),
    )
    return SignCard(
        uid=uid,
        award=award,
        signed_days=signed_days,
        missed=_missed(info, signed_days),
        already=already,
    )
