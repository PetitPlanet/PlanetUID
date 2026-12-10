"""扫码登录 / 退出登录指令。

流程与其它插件一致：先用 pp绑定uid 绑好 UID，再发 pp扫码登录 拿 Cookie。
"""

from __future__ import annotations

import math
import time
import asyncio
from collections.abc import Mapping

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.logger import logger
from gsuid_core.models import Event
from gsuid_core.server import on_core_shutdown

from .login import (
    LoginStatus,
    logout,
    _pick_token,
    save_cookie,
    wait_confirm,
    create_session,
    build_full_cookie,
    verify_uid_ownership,
)
from ..utils.bind import select_default_uid
from ..utils.const import PREFIX, BIND_HINT, GAME_NAME
from .render_login import render_login_card

sv_planet_login = SV("pp扫码登录", priority=5)

LOGIN_CMD = ("扫码登录", "扫码登陆", "登录", "登陆")
LOGOUT_CMD = ("退出登录", "退出登陆", "登出")

QR_COOLDOWN_SECONDS = 5.0
_MAX_COOLDOWN_ENTRIES = 512
_ACTIVE_POLLS: dict[tuple[str, str], asyncio.Task[tuple[LoginStatus, Mapping[str, object] | None]]] = {}
_LAST_QR_AT: dict[tuple[str, str], float] = {}


def _prune_cooldowns(now: float) -> None:
    if len(_LAST_QR_AT) <= _MAX_COOLDOWN_ENTRIES:
        return
    expired = [key for key, stamp in _LAST_QR_AT.items() if now - stamp >= QR_COOLDOWN_SECONDS]
    for key in expired:
        _LAST_QR_AT.pop(key, None)


@on_core_shutdown
async def _cleanup_login_sessions() -> None:
    tasks = [task for task in _ACTIVE_POLLS.values() if not task.done()]
    for task in tasks:
        task.cancel()
    if tasks:
        try:
            await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), timeout=5.0)
        except asyncio.TimeoutError:
            pass
    _ACTIVE_POLLS.clear()
    _LAST_QR_AT.clear()


@sv_planet_login.on_fullmatch(LOGIN_CMD, block=True)
async def send_login_qrcode(bot: Bot, ev: Event) -> None:
    if not ev.user_id:
        return

    uid = await select_default_uid(ev.user_id, ev.bot_id)
    if not uid:
        await bot.send(BIND_HINT)
        return

    session_key = (ev.bot_id, ev.user_id)
    now = time.monotonic()
    last_at = _LAST_QR_AT.get(session_key)
    if last_at is not None and now - last_at < QR_COOLDOWN_SECONDS:
        wait_sec = max(1, math.ceil(QR_COOLDOWN_SECONDS - (now - last_at)))
        await bot.send(f"请求过于频繁，请 {wait_sec} 秒后再发起扫码登录")
        return

    _prune_cooldowns(now)
    _LAST_QR_AT[session_key] = now

    old_task = _ACTIVE_POLLS.pop(session_key, None)
    if old_task is not None and not old_task.done():
        old_task.cancel()
        await asyncio.gather(old_task, return_exceptions=True)

    session = await create_session()
    if session is None:
        await bot.send("二维码创建失败，请稍后再试")
        return

    await bot.send(await render_login_card(session.url))

    async def _on_scanned() -> None:
        await bot.send("已扫描，请在手机上确认登录")

    poll_task = asyncio.create_task(wait_confirm(session, on_scanned=_on_scanned))
    _ACTIVE_POLLS[session_key] = poll_task
    try:
        status, login_data = await poll_task
    except asyncio.CancelledError:
        logger.info(f"[{GAME_NAME}] [扫码登录] 旧登录轮询已取消 user={ev.user_id} uid={uid}")
        return
    finally:
        if session_key in _ACTIVE_POLLS and _ACTIVE_POLLS[session_key] is poll_task:
            _ACTIVE_POLLS.pop(session_key, None)

    if status == "expired" or login_data is None:
        await bot.send(f"二维码已失效，请重新发送「{PREFIX}扫码登录」")
        return

    picked = _pick_token(login_data)
    if picked is None:
        await bot.send("登录信息解析失败，请重试")
        return
    account_id, stoken, mid = picked

    built = await build_full_cookie(account_id, stoken, mid, session.device_id)
    if built is None:
        await bot.send("Cookie 换取失败，请重试")
        return
    cookie, app_cookie, account_id = built

    owned, err_msg = await verify_uid_ownership(account_id, cookie, uid)
    if not owned:
        await bot.send(err_msg)
        return

    await save_cookie(ev.user_id, ev.bot_id, uid, account_id, cookie, app_cookie)
    logger.info(f"[{GAME_NAME}] [扫码登录] 完成 user={ev.user_id} uid={uid}")

    await bot.send(
        f"✅登录成功，凭证已保存到 UID：{uid}\n发送「{PREFIX}卡片」查看星球名片\n发送「{PREFIX}签到」领取今日奖励"
    )


@sv_planet_login.on_fullmatch(LOGOUT_CMD, block=True)
async def send_logout(bot: Bot, ev: Event) -> None:
    if not ev.user_id:
        return

    uid = await select_default_uid(ev.user_id, ev.bot_id)
    if not uid:
        await bot.send(BIND_HINT)
        return

    removed = await logout(ev.user_id, ev.bot_id, uid)
    if not removed:
        await bot.send(f"未找到当前账号下 UID{uid} 的登录凭证")
        return
    await bot.send(f"已退出登录，UID{uid} 的凭证已删除\n发送「{PREFIX}扫码登录」可重新登录")
