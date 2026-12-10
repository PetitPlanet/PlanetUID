"""星布谷地签到：游戏内签到走 core_mihoyo，社区签到直连米游社 App 接口。"""

from __future__ import annotations

import json
import time
import uuid
import random
import hashlib

import httpx

from core_mihoyo.api import GsUser, mys_api, sign_in
from gsuid_core.logger import logger

from ..utils.const import GAME_KEY, GAME_NAME
from ..utils.database.models import PlanetSignRecord

BBS_SIGN_URL = "https://bbs-api.miyoushe.com/apihub/app/api/signIn"

# 星布谷地社区板块 id
BBS_GID = "10"

BBS_APP_VERSION = "2.109.0"
# 米游社 App 端 DS salt（core_mihoyo 里 _S["22"]），不能用 Web 端的 salt
BBS_DS_SALT = "t0qEgfub6cvueAPgR5m9aQWWVciEer7v"

BBS_UA = (
    "Mozilla/5.0 (Linux; Android 12; Unspecified Device) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Version/4.0 Chrome/103.0.5060.129 Mobile Safari/537.36 "
    f"miHoYoBBS/{BBS_APP_VERSION}"
)

RET_OK = 0
RET_ALREADY_SIGNED = 1008
RET_NEED_VERIFY = 1034
RET_NOT_LOGIN = -100


def _make_ds(body: str) -> str:
    """按 App 端规则签名：salt 与请求体必须逐字节一致。"""
    t = str(int(time.time()))
    r = str(random.randint(100001, 200000))
    c = hashlib.md5(f"salt={BBS_DS_SALT}&t={t}&r={r}&b={body}&q=".encode()).hexdigest()
    return f"{t},{r},{c}"


def _bbs_header(cookie: str, body: str) -> dict[str, str]:
    return {
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
        "Cookie": cookie,
        "DS": _make_ds(body),
        "Origin": "https://webstatic.mihoyo.com",
        "Referer": "https://webstatic.mihoyo.com/",
        "User-Agent": BBS_UA,
        "X-Requested-With": "com.mihoyo.hyperion",
        "x-rpc-app_version": BBS_APP_VERSION,
        "x-rpc-channel": "miyousheluodi",
        "x-rpc-client_type": "2",
        "x-rpc-device_id": str(uuid.uuid3(uuid.NAMESPACE_URL, cookie)),
        "x-rpc-device_model": "Unspecified Device",
        "x-rpc-device_name": "Unspecified Device",
        "x-rpc-sys_version": "12",
    }


async def do_game_sign(uid: str) -> tuple[bool, str]:
    """游戏内签到，成功则落一条记录。"""
    text = await sign_in(uid, GAME_KEY)
    ok = text.startswith("✅")
    if ok:
        await PlanetSignRecord.mark_signed(uid)
        logger.info(f"[{GAME_NAME}] [签到] UID{uid} 成功")
    else:
        logger.warning(f"[{GAME_NAME}] [签到] UID{uid} 失败: {text.splitlines()[0]}")
    return ok, text


async def _bbs_cookie(uid: str) -> str | None:
    """拿社区作用域 Cookie：用 HYP stoken 换取米游社 App 的 cookie_token。"""
    cookie = await GsUser.get_user_cookie_by_uid(uid, GAME_KEY)
    stoken = await GsUser.get_user_attr_by_uid(uid, "stoken", GAME_KEY)

    if stoken:
        raw = await mys_api.exchange_hyp_stoken_to_bbs_stoken("", full_sk=stoken)
        if isinstance(raw, dict):
            ck = await mys_api.get_cookie_token_by_stoken(raw["stoken"], raw["uid"], raw["app_cookie"])
            if isinstance(ck, dict):
                fields: dict[str, str] = {"stuid": raw["uid"], "stoken": raw["stoken"], "mid": raw["mid"]}
                if "cookies" in ck:
                    fields.update(ck["cookies"])
                fields["account_id"] = ck["uid"]
                fields["cookie_token"] = ck["cookie_token"]
                return "; ".join(f"{k}={v}" for k, v in fields.items() if v)
            logger.warning(f"[{GAME_NAME}] [社区签到] UID{uid} cookie_token 获取失败: {ck}")

    return cookie


_bbs_client: httpx.AsyncClient | None = None


def _get_bbs_client() -> httpx.AsyncClient:
    global _bbs_client
    if _bbs_client is None or _bbs_client.is_closed:
        _bbs_client = httpx.AsyncClient(timeout=20)
    return _bbs_client


async def close_bbs_client() -> None:
    global _bbs_client
    client = _bbs_client
    _bbs_client = None
    if client is not None and not client.is_closed:
        await client.aclose()


async def do_bbs_sign(uid: str) -> tuple[bool, str]:
    """米游社社区签到（星布谷地板块）。"""
    cookie = await _bbs_cookie(uid)
    if not cookie:
        return False, "未绑定 Cookie，跳过社区签到"

    body = json.dumps({"gids": BBS_GID}, separators=(",", ":"))
    client = _get_bbs_client()
    try:
        resp = await client.post(BBS_SIGN_URL, headers=_bbs_header(cookie, body), content=body.encode())
        resp.raise_for_status()
        data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning(f"[{GAME_NAME}] [社区签到] UID{uid} 请求异常: {exc}")
        return False, "社区签到请求失败"

    if not isinstance(data, dict):
        logger.warning(f"[{GAME_NAME}] [社区签到] UID{uid} 返回格式异常")
        return False, "社区签到返回格式异常"

    retcode = data.get("retcode")
    raw_msg = data.get("message")
    message = raw_msg if isinstance(raw_msg, str) else ""

    if retcode == RET_OK:
        logger.info(f"[{GAME_NAME}] [社区签到] UID{uid} 成功")
        return True, "米游社社区签到完成"

    if retcode == RET_ALREADY_SIGNED:
        return True, "米游社社区今日已签到"

    if retcode == RET_NEED_VERIFY:
        logger.warning(f"[{GAME_NAME}] [社区签到] UID{uid} 触发验证码")
        return False, "米游社社区签到需要验证码，请手动到米游社签到一次"

    if retcode == RET_NOT_LOGIN:
        logger.warning(f"[{GAME_NAME}] [社区签到] UID{uid} Cookie 失效")
        return False, "米游社 Cookie 已失效，请重新登录"

    if "已签到" in message or "重复打卡" in message:
        return True, "米游社社区今日已签到"

    logger.warning(f"[{GAME_NAME}] [社区签到] UID{uid} 失败: {retcode} {message}")
    return False, f"米游社社区签到失败（{retcode}：{message}）"
