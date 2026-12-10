"""扫码登录：创建二维码 → 轮询状态 → 换取 Cookie → 存到已绑定的 UID。"""

from __future__ import annotations

import asyncio
from typing import Literal
from collections.abc import Mapping, Callable, Awaitable

from core_mihoyo.api import GsUser, mys_api
from gsuid_core.logger import logger

from ..utils.const import PREFIX, GAME_NAME

POLL_INTERVAL = 2.0
POLL_TIMEOUT = 300.0
MAX_POLL_ERRORS = 3
PLANET_BBS_GAME_ID = 10

LoginStatus = Literal["waiting", "scanned", "confirmed", "expired", "error"]


class QrSession:
    """一次扫码登录的会话。ticket 确认后即被消费，tokens 必须当场留下。"""

    def __init__(self, ticket: str, url: str, device_id: str) -> None:
        self.ticket = ticket
        self.url = url
        self.device_id = device_id
        self.confirmed: Mapping[str, object] | None = None

    async def poll(self) -> LoginStatus:
        data = await mys_api.check_hyp_qrcode(self.ticket, self.device_id)
        if isinstance(data, int):
            logger.warning(f"[{GAME_NAME}] [扫码登录] 状态查询失败 retcode={data}")
            return "error"

        status = data["status"] if "status" in data else None
        if status == "Created":
            return "waiting"
        if status == "Scanned":
            return "scanned"
        if status == "Confirmed":
            self.confirmed = data
            return "confirmed"

        logger.warning(f"[{GAME_NAME}] [扫码登录] 二维码已失效或状态异常 status={status}")
        return "expired"


async def create_session() -> QrSession | None:
    data = await mys_api.create_hyp_qrcode_url()
    if isinstance(data, int):
        logger.warning(f"[{GAME_NAME}] [扫码登录] 二维码创建失败 retcode={data}")
        return None
    if "ticket" not in data or "url" not in data or "device_id" not in data:
        logger.warning(f"[{GAME_NAME}] [扫码登录] 二维码响应字段缺失")
        return None
    return QrSession(
        ticket=str(data["ticket"]),
        url=str(data["url"]),
        device_id=str(data["device_id"]),
    )


async def wait_confirm(
    session: QrSession,
    on_scanned: Callable[[], Awaitable[None]] | None = None,
) -> tuple[LoginStatus, Mapping[str, object] | None]:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + POLL_TIMEOUT
    errors = 0
    notified = False

    while loop.time() < deadline:
        await asyncio.sleep(POLL_INTERVAL)
        status = await session.poll()

        if status == "error":
            errors += 1
            if errors >= MAX_POLL_ERRORS:
                logger.warning(f"[{GAME_NAME}] [扫码登录] 连续 {errors} 次查询失败，判定二维码失效")
                return "expired", None
            continue

        errors = 0

        if status == "expired":
            return "expired", None

        if status == "scanned" and not notified:
            notified = True
            if on_scanned is not None:
                await on_scanned()

        if status == "confirmed":
            if session.confirmed is None:
                return "expired", None
            return "confirmed", session.confirmed

    return "expired", None


def _pick_token(login_data: Mapping[str, object]) -> tuple[str, str, str] | None:
    """从登录返回里取 account_id / stoken / mid。"""
    tokens = login_data["tokens"] if "tokens" in login_data else None
    user_info = login_data["user_info"] if "user_info" in login_data else None
    if not isinstance(tokens, list) or not isinstance(user_info, dict):
        return None

    raw_aid = user_info["aid"] if "aid" in user_info else user_info["uid"] if "uid" in user_info else ""
    account_id = str(raw_aid) if raw_aid else ""
    if not account_id or "mid" not in user_info:
        return None
    mid = str(user_info["mid"])

    stoken = ""
    for token in tokens:
        if not isinstance(token, dict) or "token" not in token:
            continue
        # 米游社返回的是 token_type（1 = stoken），没有 name 字段
        if "name" in token:
            if token["name"] not in {"stoken", "stoken_v2"}:
                continue
        elif token["token_type"] != 1:
            continue
        stoken = str(token["token"])
        break
    if not stoken and tokens:
        first = tokens[0]
        if isinstance(first, dict) and "token" in first:
            stoken = str(first["token"])
    if not stoken:
        return None

    return account_id, stoken, mid


async def build_full_cookie(
    account_id: str,
    stoken: str,
    mid: str,
    device_id: str,
) -> tuple[str, str, str] | None:
    """把 HYP stoken 升级成米游社 App 作用域，再换 cookie_token 拼完整 Cookie。"""
    app_cookie = f"stuid={account_id};stoken={stoken};mid={mid}"
    upgraded = await mys_api.exchange_hyp_stoken_to_bbs_stoken(stoken, account_id, app_cookie, device_id=device_id)
    if not isinstance(upgraded, dict):
        logger.warning(f"[{GAME_NAME}] [扫码登录] stoken 升级失败 retcode={upgraded}")
        return None

    stoken = upgraded["stoken"]
    account_id = upgraded["uid"]
    mid = upgraded["mid"]
    app_cookie = upgraded["app_cookie"]

    ck = await mys_api.get_cookie_token_by_stoken(stoken, account_id, app_cookie)
    if isinstance(ck, int):
        logger.warning(f"[{GAME_NAME}] [扫码登录] 换取 cookie_token 失败 retcode={ck}")
        return None

    merged: dict[str, str] = {
        "stoken_v2": stoken,
        "stuid": account_id,
        "mid": mid,
        "cookie_token": ck["cookie_token"],
    }
    if "cookies" in ck:
        merged.update(ck["cookies"])
    cookie = ";".join(f"{k}={v}" for k, v in merged.items() if v)
    return cookie, app_cookie, account_id


async def verify_uid_ownership(account_id: str, cookie: str, target_uid: str) -> tuple[bool, str]:
    """核实扫码登录的米游社通行证名下是否确实拥有 target_uid 对应的星布谷地角色。"""
    games = await mys_api.get_mihoyo_bbs_info(account_id, cookie)
    if isinstance(games, int):
        logger.warning(f"[{GAME_NAME}] [扫码登录] 角色列表校验失败 mys_id={account_id} retcode={games}")
        return False, "账号角色信息校验失败，请稍后重试"

    matched = any(
        game["game_id"] == PLANET_BBS_GAME_ID and str(game["game_role_id"]) == target_uid and bool(game["has_role"])
        for game in games
    )
    if not matched:
        logger.warning(f"[{GAME_NAME}] [扫码登录] 角色归属不匹配 mys_id={account_id} target_uid={target_uid}")
        return (
            False,
            f"❌ 当前扫码的米游社账号（通行证 {account_id}）名下未找到星布谷地 UID：{target_uid}，已取消保存凭证。\n"
            f"请核对绑定 UID 后重试（发送「{PREFIX}绑定uid<你的UID>」修改绑定）。",
        )
    return True, ""


async def save_cookie(
    user_id: str,
    bot_id: str,
    uid: str,
    mys_id: str,
    cookie: str,
    stoken: str,
) -> None:
    """凭证统一写进 core_mihoyo 的 GsUser，严格限定当前 (user_id, bot_id) 归属。"""
    payload: dict[str, str | None] = {
        "pp_uid": uid,
        "mys_id": mys_id,
        "cookie": cookie,
        "stoken": stoken,
        "status": None,
    }
    by_mys = await GsUser.select_rows(user_id=user_id, bot_id=bot_id, mys_id=mys_id)
    if by_mys and by_mys[0].id is not None:
        await GsUser.update_data_by_data({"id": by_mys[0].id, "user_id": user_id, "bot_id": bot_id}, payload)
    else:
        by_uid = await GsUser.select_rows(user_id=user_id, bot_id=bot_id, pp_uid=uid)
        if by_uid and by_uid[0].id is not None:
            await GsUser.update_data_by_data({"id": by_uid[0].id, "user_id": user_id, "bot_id": bot_id}, payload)
        else:
            await GsUser.full_insert_data(
                user_id=user_id,
                bot_id=bot_id,
                pp_uid=uid,
                mys_id=mys_id,
                cookie=cookie,
                stoken=stoken,
                sign_switch="off",
                push_switch="off",
                bbs_switch="off",
                draw_switch="off",
                sr_push_switch="off",
                sr_sign_switch="off",
            )

    logger.info(f"[{GAME_NAME}] [扫码登录] 凭证已保存 user={user_id} uid={uid}")


async def logout(user_id: str, bot_id: str, uid: str) -> bool:
    """清掉当前用户归属该 UID 的 Cookie / Stoken，不动 UID 绑定。"""
    rows = await GsUser.select_rows(user_id=user_id, bot_id=bot_id, pp_uid=uid)
    if not rows:
        return False

    cleared = False
    for row in rows:
        if row.id is None or (not row.cookie and not row.stoken):
            continue
        await GsUser.update_data_by_xx(
            {"id": row.id, "user_id": user_id, "bot_id": bot_id},
            cookie=None,
            stoken=None,
        )
        cleared = True

    if cleared:
        logger.info(f"[{GAME_NAME}] [退出登录] user={user_id} uid={uid}")
    return cleared
