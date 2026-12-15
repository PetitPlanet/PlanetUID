"""扫码登录辅助：解析 core_mihoyo 返回的 Cookie、校验归属并保存到 GsUser。"""

from __future__ import annotations

from core_mihoyo.api import GsUser, mys_api
from gsuid_core.logger import logger

from ..utils.const import GAME_NAME

PLANET_BBS_GAME_ID = 10

_ACCOUNT_KEYS = ("stuid", "stuid_v2", "account_id", "account_id_v2", "ltuid", "ltuid_v2")
_STOKEN_KEYS = ("stoken_v2", "stoken")
_MID_KEYS = ("mid", "account_mid_v2", "stmid_v2", "stmid", "ltmid", "ltmid_v2")


def _parse_cookie_fields(cookie: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for part in cookie.split(";"):
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        key = key.strip()
        if key:
            fields[key] = value.strip()
    return fields


def parse_login_cookie(cookie: str) -> tuple[str, str] | None:
    """从 core_mihoyo.qrcode_login 返回的 Cookie 中取出通行证 ID 与 app_cookie。"""
    if not cookie:
        return None
    fields = _parse_cookie_fields(cookie)
    account_id = next((fields[key] for key in _ACCOUNT_KEYS if fields.get(key)), "")
    stoken = next((fields[key] for key in _STOKEN_KEYS if fields.get(key)), "")
    if not account_id or not stoken:
        return None
    mid = next((fields[key] for key in _MID_KEYS if fields.get(key)), "")
    app_cookie = f"stuid={account_id};stoken={stoken}"
    if mid:
        app_cookie += f";mid={mid}"
    return account_id, app_cookie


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
            f"请核对绑定 UID 后重试（发送「pp绑定uid<你的UID>」修改绑定）。",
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
