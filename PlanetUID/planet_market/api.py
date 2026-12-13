"""好星友市集国服只读接口。账号 Cookie 仅用于换取活动会话。"""

import time
import asyncio
from typing import Any

import httpx
from sqlmodel import col, select
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession

from core_mihoyo.api import GsBind, GsUser
from gsuid_core.utils.database.base_models import with_read_session

from ..utils.parse import text_field, number_field
from ..utils.planet_config import PLANET_CONFIG

BASE = "https://api-takumi.mihoyo.com"
PARAMS = {"game_biz": "hyg_cn", "lang": "zh-cn"}
HEADERS = {"Origin": "https://act.mihoyo.com", "Referer": "https://act.mihoyo.com/"}
PAGE_SIZE = 100
SAMPLE_PAGES = 4
_AUTH_RETCODES = {-100, -101, -111, 10001}
_tokens: dict[str, tuple[float, str]] = {}


class MarketError(Exception):
    """登录失效或请求被限制时停止本轮采集。"""


def with_account_id(cookie: str, mys_id: str) -> str:
    """badge 登录只认 ``account_id`` + ``cookie_token``，扫码登录存的 Cookie 缺这一项。"""
    if not mys_id or "account_id=" in cookie:
        return cookie
    return f"{cookie};account_id={mys_id}"


@with_read_session
async def pick_accounts(model: type[GsUser], session: AsyncSession) -> list[tuple[str, str]]:
    """默认只认插件里绑定过的 UID；配置关掉后放开到所有已登录账号。"""
    stmt = select(model.pp_uid, model.mys_id, model.cookie).where(
        col(model.pp_uid) != "",
        col(model.cookie) != "",
        func.coalesce(col(model.status), "") == "",
    )
    if PLANET_CONFIG.get_config("MarketBindCk").data:
        bound = (await session.execute(select(GsBind.pp_uid).where(col(GsBind.pp_uid) != ""))).scalars().all()
        # 核心用 `_` 分隔多个 UID，这里拆开逐个匹配。
        uids = sorted({uid for raw in bound for uid in str(raw).split("_") if uid.isdigit()})
        if not uids:
            return []
        stmt = stmt.where(col(model.pp_uid).in_(uids))
    rows = (await session.execute(stmt)).all()
    return [(row[0], with_account_id(row[2], row[1] or "")) for row in rows]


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
    body = response.json()
    token = response.cookies.get("e_hyg_token")
    if body.get("retcode") != 0 or not token:
        raise MarketError(f"登录 retcode={body.get('retcode')}")
    _tokens[uid] = (now + 1800, token)
    return token


async def _get(client: httpx.AsyncClient, uid: str, path: str, **params: str | int) -> dict[str, Any]:
    response = await client.get(f"{BASE}/event/hyg_wet_market/market/{path}", params={**PARAMS, **params})
    if response.status_code in (401, 403, 429):
        _tokens.pop(uid, None)
        raise MarketError(f"{path} HTTP {response.status_code}")
    response.raise_for_status()
    body = response.json()
    code = body.get("retcode")
    if code != 0:
        if code in _AUTH_RETCODES:
            _tokens.pop(uid, None)
            raise MarketError(f"{path} retcode={code}")
        raise ValueError(f"{path} retcode={code} {body.get('message') or ''}".strip())
    if not isinstance(body.get("data"), dict):
        raise ValueError("市集响应缺少数据")
    return body["data"]


async def crop_options(client: httpx.AsyncClient, uid: str) -> dict[str, str]:
    crops = {}
    offset = 0
    while True:
        page = await _get(client, uid, "filter_options", dict_type="crop", offset=offset, limit=20)
        for item in page.get("items") or []:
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
    """列表每页 100 条、全服几千条且不支持按价排序，只取一页会漏掉真实极值。"""
    page = await _get(client, uid, "list", type="Crop", filter_item_id=item_id)
    entries = list(page.get("entries") or [])
    if len(entries) < PAGE_SIZE:
        return page
    seen = {entry.get("publish_id") for entry in entries if isinstance(entry, dict)}
    offset = len(entries)
    for _ in range(SAMPLE_PAGES - 1):
        await asyncio.sleep(1)
        more = await _get(client, uid, "list", type="Crop", filter_item_id=item_id, offset=offset)
        batch = [entry for entry in more.get("entries") or [] if isinstance(entry, dict)]
        if not batch:
            break
        for entry in batch:
            key = entry.get("publish_id")
            if key not in seen:
                seen.add(key)
                entries.append(entry)
        offset += len(batch)
        if len(batch) < PAGE_SIZE:
            break
    return {**page, "entries": entries}
