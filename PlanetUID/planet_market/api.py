"""好星友市集国服只读接口。账号 Cookie 仅用于换取活动会话。"""

import time
from typing import Any

import httpx
from sqlmodel import col, select
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession

from core_mihoyo.api import GsUser
from gsuid_core.utils.database.base_models import with_read_session

from ..utils.parse import text_field, number_field

BASE = "https://api-takumi.mihoyo.com"
PARAMS = {"game_biz": "hyg_cn", "lang": "zh-cn"}
HEADERS = {"Origin": "https://act.mihoyo.com", "Referer": "https://act.mihoyo.com/"}
_tokens: dict[str, tuple[float, str]] = {}


@with_read_session
async def pick_account(model: type[GsUser], session: AsyncSession) -> tuple[str, str] | None:
    """从同一条有效记录取 UID 和 Cookie，不按消息发送者分配查询账号。"""
    stmt = (
        select(model.pp_uid, model.cookie)
        .where(col(model.pp_uid) != "", col(model.cookie) != "", func.coalesce(col(model.status), "") == "")
        .order_by(func.random())
        .limit(1)
    )
    row = (await session.execute(stmt)).first()
    return (row[0], row[1]) if row else None


class MarketError(Exception):
    """登录失效或请求被限制时停止本轮采集。"""


async def login(client: httpx.AsyncClient, uid: str, cookie: str) -> str:
    now = time.monotonic()
    for key, (expires, _) in list(_tokens.items()):
        if expires <= now:
            del _tokens[key]
    if uid in _tokens:
        return _tokens[uid][1]

    response = await client.post(
        f"{BASE}/common/badge/v1/login/account",
        json={**PARAMS, "uid": uid, "region": "prod_gf_cn"},
        headers={
            **HEADERS,
            "Cookie": cookie,
            "x-rpc-client_type": "2",
            "x-rpc-app_version": "2.119.2",
            "x-rpc-app_id": "bll8iq97cem8",
            "User-Agent": "Mozilla/5.0 (Linux; Android 13) miHoYoBBS/2.119.2",
        },
    )
    response.raise_for_status()
    token = response.cookies.get("e_hyg_token")
    if response.json().get("retcode") != 0 or not token:
        raise MarketError
    _tokens[uid] = (now + 1800, token)
    return token


async def _get(client: httpx.AsyncClient, uid: str, path: str, **params: str | int) -> dict[str, Any]:
    response = await client.get(f"{BASE}/event/hyg_wet_market/market/{path}", params={**PARAMS, **params})
    if response.status_code in (401, 403, 429):
        _tokens.pop(uid, None)
        raise MarketError
    response.raise_for_status()
    body = response.json()
    if body.get("retcode") != 0:
        _tokens.pop(uid, None)
        raise MarketError
    if not isinstance(body.get("data"), dict):
        raise ValueError("市集响应缺少数据")
    return body["data"]


async def crop_options(client: httpx.AsyncClient, uid: str) -> dict[str, str]:
    crops = {}
    offset = 0
    while True:
        page = await _get(client, uid, "filter_options", dict_type="crop", offset=offset, limit=20)
        for item in page["items"]:
            item_id = number_field(item, "id")
            name = text_field(item, "value")
            if item_id > 0 and name:
                crops[str(item_id)] = name
        if not page.get("has_more"):
            return crops
        cursor = number_field(page, "offset")
        if cursor <= offset:
            raise ValueError("菜市筛选游标未前进")
        offset = cursor


async def crop_list(client: httpx.AsyncClient, uid: str, item_id: str) -> dict[str, Any]:
    return await _get(client, uid, "list", type="Crop", filter_item_id=item_id)
