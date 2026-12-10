from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.models import Event, Message
from gsuid_core.utils.plugins_config.gs_config import bm_config

from ..utils.redeem_code import (
    RedeemCode,
    RedeemFetchError,
    build_text,
    fetch_codes,
    build_message,
    build_forward_items,
)

sv_planet_redeem = SV("pp兑换码", priority=5)

PLATFORM_QQGROUP = "qqgroup"
PLATFORM_ONEBOT = "onebot"


def _bot_id(ev: Event) -> str:
    return str(ev.real_bot_id or ev.bot_id)


def _markdown_enabled(bot_id: str) -> bool:
    cfg = bm_config.get_config("SendMDPlatform")
    if cfg is None:
        return False
    platforms = cfg.data
    return isinstance(platforms, list) and bot_id in platforms


def build_redeem_message(bot_id: str, codes: list[RedeemCode]) -> Message:
    if bot_id == PLATFORM_QQGROUP and _markdown_enabled(bot_id):
        return Message(type="markdown", data=build_message(codes))
    if bot_id == PLATFORM_ONEBOT:
        return Message(type="node", data=build_forward_items(codes))
    return Message(type="text", data=build_text(codes))


@sv_planet_redeem.on_fullmatch("兑换码", block=True)
async def send_redeem_code(bot: Bot, ev: Event) -> None:
    try:
        codes = await fetch_codes()
    except RedeemFetchError as error:
        await bot.send(f"❌获取兑换码失败：{error}，请稍后再试", at_sender=True)
        return
    bot_id = _bot_id(ev)
    await bot.send(build_redeem_message(bot_id, codes), at_sender=bot_id != PLATFORM_ONEBOT)
