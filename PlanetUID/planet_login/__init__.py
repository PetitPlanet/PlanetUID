"""扫码登录 / 退出登录指令。

流程与其它插件一致：先用 pp绑定uid 绑好 UID，再发 pp扫码登录 拿 Cookie。
"""

from __future__ import annotations

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.logger import logger
from gsuid_core.models import Event

from .login import (
    logout,
    _pick_token,
    save_cookie,
    wait_confirm,
    create_session,
    build_full_cookie,
)
from ..utils.bind import select_default_uid
from ..utils.const import BIND_HINT, GAME_NAME
from .render_login import render_login_card

sv_planet_login = SV("pp扫码登录", priority=5, area="DIRECT")

LOGIN_CMD = ("扫码登录", "扫码登陆", "登录", "登陆")
LOGOUT_CMD = ("退出登录", "退出登陆", "登出")


@sv_planet_login.on_fullmatch(LOGIN_CMD, block=True)
async def send_login_qrcode(bot: Bot, ev: Event) -> None:
    if not ev.user_id:
        return

    uid = await select_default_uid(ev.user_id, ev.bot_id)
    if not uid:
        await bot.send(BIND_HINT)
        return

    session = await create_session()
    if session is None:
        await bot.send("二维码创建失败，请稍后再试")
        return

    await bot.send(await render_login_card(session.url))

    async def _on_scanned() -> None:
        await bot.send("已扫描，请在手机上确认登录")

    status, login_data = await wait_confirm(session, on_scanned=_on_scanned)
    if status == "expired" or login_data is None:
        await bot.send("二维码已失效，请重新发送「pp扫码登录」")
        return

    picked = _pick_token(login_data)
    if picked is None:
        await bot.send("登录信息解析失败，请重试")
        return
    account_id, stoken, mid = picked

    cookie = await build_full_cookie(account_id, stoken, mid, session.device_id)
    if cookie is None:
        await bot.send("Cookie 换取失败，请重试")
        return

    app_cookie = f"stuid={account_id};stoken={stoken};mid={mid}"
    await save_cookie(ev.user_id, ev.bot_id, uid, account_id, cookie, app_cookie)
    logger.info(f"[{GAME_NAME}] [扫码登录] 完成 user={ev.user_id} uid={uid}")

    await bot.send(f"✅登录成功，凭证已保存到 UID：{uid}\n发送「pp卡片」查看星球名片\n发送「pp签到」领取今日奖励")


@sv_planet_login.on_fullmatch(LOGOUT_CMD, block=True)
async def send_logout(bot: Bot, ev: Event) -> None:
    if not ev.user_id:
        return

    uid = await select_default_uid(ev.user_id, ev.bot_id)
    if not uid:
        await bot.send(BIND_HINT)
        return

    await logout(ev.user_id, ev.bot_id, uid)
    await bot.send(f"已退出登录，UID{uid} 的凭证已删除\n发送「pp扫码登录」可重新登录")
