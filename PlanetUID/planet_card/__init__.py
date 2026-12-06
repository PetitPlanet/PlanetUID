from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.logger import logger
from gsuid_core.models import Event
from gsuid_core.utils.error_reply import CK_HINT, get_error
from gsuid_core.utils.database.models import GsUser

from .draw_card import draw_role_card
from ..utils.bind import select_default_uid
from ..utils.const import GAME_KEY, BIND_HINT, GAME_NAME
from ..utils.planet_api import planet_api

sv_planet_card = SV("pp卡片", priority=5)


@sv_planet_card.on_fullmatch("卡片", block=True)
async def send_role_card(bot: Bot, ev: Event) -> None:
    uid = await select_default_uid(ev.user_id, ev.bot_id)
    if not uid:
        await bot.send(BIND_HINT)
        return

    cookie = await GsUser.get_user_cookie_by_uid(uid, GAME_KEY)
    if not cookie:
        await bot.send(CK_HINT)
        return

    logger.info(f"[{GAME_NAME}] [卡片] 用户: {ev.user_id} UID: {uid}")

    role = await planet_api.get_role_info(uid, cookie)
    if not isinstance(role, dict):
        await bot.send(get_error(role))
        return

    index = await planet_api.get_index(uid, cookie)
    if not isinstance(index, dict):
        await bot.send(get_error(index))
        return

    await bot.send(await draw_role_card(ev, uid, role, index))
