from functools import partial

from gsuid_core.sv import SV
from gsuid_core.aps import scheduler
from gsuid_core.bot import Bot
from gsuid_core.logger import logger
from gsuid_core.models import Event
from gsuid_core.subscribe import gs_subscribe
from gsuid_core.utils.sign.sign import sign_in
from gsuid_core.utils.api.mys_api import mys_api
from gsuid_core.utils.error_reply import CK_HINT
from gsuid_core.utils.database.models import GsUser

from .draw import draw_sign_card
from .award import fetch_sign_card
from .record import SignRecord, fetch_sign_records
from ..utils.bind import select_default_uid
from .draw_record import draw_sign_records
from ..utils.const import GAME_KEY, BIND_HINT, GAME_NAME
from ..utils.parse import bool_field, text_field, number_field
from ..utils.planet_config import (
    SIGN_HOUR,
    SIGN_MINUTE,
    PLANET_CONFIG,
    SIGN_TASK_NAME,
)

sv_planet_sign = SV("pp签到", priority=5)
sv_planet_sign_record = SV("pp签到记录", priority=5)
sv_planet_sign_config = SV("pp签到设置", priority=5)
sv_planet_admin = SV("pp签到管理", pm=1)

SIGN_AT = partial(sign_in, game_name=GAME_KEY)


@sv_planet_sign.on_fullmatch("签到", block=True)
async def planet_sign_in(bot: Bot, ev: Event) -> None:
    uid = await select_default_uid(ev.user_id, ev.bot_id)
    if not uid:
        await bot.send(BIND_HINT)
        return

    cookie = await GsUser.get_user_cookie_by_uid(uid, GAME_KEY)
    if not cookie:
        await bot.send(CK_HINT)
        return

    logger.info(f"[{GAME_NAME}] [签到] 用户: {ev.user_id} UID: {uid}")
    text = await sign_in(uid, GAME_KEY)
    image = None
    if text.startswith("✅"):
        try:
            card = await fetch_sign_card(uid, GAME_KEY, "今日已签到" in text)
            if card is not None:
                image = await draw_sign_card(card)
        except Exception as exc:
            logger.warning(f"[{GAME_NAME}] [签到] 结果卡绘制失败: {exc}")
    await bot.send(image if image is not None else text)


@sv_planet_sign_record.on_fullmatch(("签到记录", "签到历史"), block=True)
async def planet_sign_records(bot: Bot, ev: Event) -> None:
    uid = await select_default_uid(ev.user_id, ev.bot_id)
    if not uid:
        await bot.send(BIND_HINT)
        return

    cookie = await GsUser.get_user_cookie_by_uid(uid, GAME_KEY)
    if not cookie:
        await bot.send(CK_HINT)
        return

    logger.info(f"[{GAME_NAME}] [签到记录] 用户: {ev.user_id} UID: {uid}")
    info = await mys_api.get_sign_info(uid, GAME_KEY)
    month = 0
    signed = 0
    signed_today = False
    if isinstance(info, dict):
        signed = number_field(info, "total_sign_day")
        signed_today = bool_field(info, "is_sign")
        today = text_field(info, "today")
        month = number_field({"month": today.split("-")[1]}, "month") if "-" in today else 0

    # 优先获取当月完整 30/31 天签到奖励列表（含官方真实道具图标）；失败时回退到已领记录
    records: list[SignRecord] = []
    sign_list = await mys_api.get_sign_list(uid, GAME_KEY)
    if isinstance(sign_list, dict):
        if not month:
            month = number_field(sign_list, "month")
        for item in sign_list.get("awards") or []:
            if not isinstance(item, dict):
                continue
            records.append(
                SignRecord(
                    name=text_field(item, "name") or "奖励",
                    cnt=number_field(item, "cnt") or 1,
                    icon=text_field(item, "icon"),
                    created_at="",
                )
            )
    if not records:
        records = await fetch_sign_records(uid, cookie)
    if not records:
        await bot.send(f"❌没有查到 UID{uid} 的签到记录，请先在米游社签到")
        return

    await bot.send(await draw_sign_records(uid, records, month, signed, signed_today))


@sv_planet_sign_config.on_fullmatch(("开启自动签到", "关闭自动签到"), block=True)
async def toggle_auto_sign(bot: Bot, ev: Event) -> None:
    uid = await select_default_uid(ev.user_id, ev.bot_id)
    if not uid:
        await bot.send(BIND_HINT)
        return

    subs = await gs_subscribe.get_subscribe(SIGN_TASK_NAME, ev.user_id, ev.bot_id, ev.user_type, uid=uid)

    if "关闭" in ev.command:
        if not subs:
            await bot.send(f"❌UID{uid}还没有开启自动签到!")
            return
        await gs_subscribe.delete_subscribe("single", SIGN_TASK_NAME, ev, uid=uid)
        await bot.send(f"✅[{GAME_NAME}]已为UID{uid}关闭自动签到!")
        return

    if subs:
        await bot.send(f"✅UID{uid}的自动签到已经是开启状态了!")
        return

    cookie = await GsUser.get_user_cookie_by_uid(uid, GAME_KEY)
    if not cookie:
        await bot.send(CK_HINT)
        return

    await gs_subscribe.add_subscribe("single", SIGN_TASK_NAME, ev, uid=uid)
    await bot.send(f"✅[{GAME_NAME}]已为UID{uid}开启自动签到，每天 {SIGN_HOUR:02d}:{SIGN_MINUTE:02d} 执行。")


@sv_planet_admin.on_fullmatch("全部重签", block=True)
async def recheck_all(bot: Bot, ev: Event) -> None:
    await bot.send(f"🚩 [{GAME_NAME}] [全部重签] 已开始执行!")
    await planet_sign_at_night(True)
    await bot.send(f"🚩 [{GAME_NAME}] [全部重签] 执行完成!")


@scheduler.scheduled_job("cron", hour=SIGN_HOUR, minute=SIGN_MINUTE)
async def planet_sign_at_night(force: bool = False) -> None:
    if not (PLANET_CONFIG.get_config("SchedSignin").data or force):
        return

    datas = await gs_subscribe.get_subscribe(SIGN_TASK_NAME)
    if not datas:
        logger.info(f"[{GAME_NAME}] [每日全部签到] 没有订阅, 跳过")
        return

    priv_result, group_result = await gs_subscribe.muti_task(datas, SIGN_AT, "uid")
    report = PLANET_CONFIG.get_config("PrivateSignReport").data

    for priv in priv_result.values():
        if report:
            await priv["event"].send("\n".join(priv["im"]))

    for group in group_result.values():
        im = f"✅{GAME_NAME}今日自动签到已完成！\n📝本群共签到成功{group['success']}人，共签到失败{group['fail']}人。"
        await group["event"].send(im)

    logger.info(f"[{GAME_NAME}] [每日全部签到] 群聊推送完成")
