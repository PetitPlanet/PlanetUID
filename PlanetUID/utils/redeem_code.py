import time
import asyncio
from typing import TypedDict
from datetime import datetime
from collections.abc import Mapping

import httpx

from gsuid_core.logger import logger
from gsuid_core.models import Message
from gsuid_core.server import on_core_shutdown

from .const import PLUGIN_NAME
from .parse import text_field
from ..version import PlanetUID_version

REDEEM_API = "https://petiti-planet.holyfox.net/api/codes"
EXPIRE_FORMAT = "%Y-%m-%d %H:%M"
REDEEM_TITLE = "\n### 兑换码"
REDEEM_FOOTER_TEXT = "兑换方式：【设置】-【账号】-【兑换码】"
REDEEM_FOOTER = f"> {REDEEM_FOOTER_TEXT}"

TIMEOUT = httpx.Timeout(connect=5.0, read=8.0, write=5.0, pool=5.0)
HEADERS = {"User-Agent": f"{PLUGIN_NAME}/{PlanetUID_version}", "Accept": "application/json"}
CACHE_TTL = 300.0


class RedeemCode(TypedDict):
    code: str
    reward: str
    all_rewards: str
    expires_at: str


class RedeemFetchError(Exception):
    """拉取兑换码失败（网络异常、响应格式不对或接口报错）。"""


def normalize_expire(value: object) -> str:
    """接口可能给 `YYYY-MM-DD HH:MM`、ISO 串或时间戳，统一成本地时间的分钟精度。"""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        stamp = value / 1000 if value > 1e11 else value
        try:
            return datetime.fromtimestamp(stamp).strftime(EXPIRE_FORMAT)
        except (OSError, OverflowError, ValueError):
            return ""
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if not text:
        return ""
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        logger.debug(f"[PlanetUID] 无法解析的兑换码过期时间: {text}")
        return ""
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    if len(text) == 10:
        parsed = parsed.replace(hour=23, minute=59)
    return parsed.strftime(EXPIRE_FORMAT)


def is_expired(item: RedeemCode, now: datetime | None = None) -> bool:
    if not item["expires_at"]:
        return False
    current = (now or datetime.now()).strftime(EXPIRE_FORMAT)
    return current > item["expires_at"]


def _normalize_code(raw: object) -> RedeemCode | None:
    if not isinstance(raw, Mapping):
        return None
    code = text_field(raw, "code")
    reward = text_field(raw, "reward")
    if not code and not reward:
        return None
    return RedeemCode(
        code=code,
        reward=reward,
        all_rewards=text_field(raw, "all_rewards"),
        expires_at=normalize_expire(raw.get("expires_at")),
    )


def parse_codes(raw: object) -> list[RedeemCode]:
    if not isinstance(raw, Mapping):
        return []
    codes_raw = raw.get("codes", raw)
    if not isinstance(codes_raw, list):
        return []
    return [item for item in (_normalize_code(entry) for entry in codes_raw) if item is not None]


def active_codes(codes: list[RedeemCode], now: datetime | None = None) -> list[RedeemCode]:
    return [item for item in codes if not is_expired(item, now)]


_cache: tuple[float, list[RedeemCode]] | None = None
_cache_lock = asyncio.Lock()
_client: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=TIMEOUT, headers=HEADERS, follow_redirects=False)
    return _client


@on_core_shutdown
async def close_redeem_client() -> None:
    global _client
    client = _client
    _client = None
    if client is not None and not client.is_closed:
        try:
            await asyncio.wait_for(client.aclose(), timeout=5.0)
        except asyncio.TimeoutError:
            pass


def _cached(now: float) -> list[RedeemCode] | None:
    if _cache is None:
        return None
    stamp, codes = _cache
    return codes if now - stamp <= CACHE_TTL else None


async def _request() -> list[RedeemCode]:
    try:
        client = _get_client()
        response = await client.get(REDEEM_API)
        if response.is_redirect:
            raise RedeemFetchError("接口返回了未预期的重定向")
        response.raise_for_status()
        raw = response.json()
    except httpx.HTTPError as error:
        raise RedeemFetchError("接口暂时不可用") from error
    except ValueError as error:
        raise RedeemFetchError("接口返回的不是合法 JSON") from error
    except OSError as error:
        raise RedeemFetchError("网络连接失败") from error
    return parse_codes(raw)


async def fetch_codes() -> list[RedeemCode]:
    """带 TTL 缓存的拉取；失败时退回上一次成功结果（如果有）。"""
    global _cache
    async with _cache_lock:
        now = time.monotonic()
        hit = _cached(now)
        if hit is not None:
            return active_codes(hit)
        try:
            codes = await _request()
        except RedeemFetchError as error:
            if _cache is not None:
                logger.warning(f"[PlanetUID] 兑换码接口请求失败，使用上次结果: {error}")
                return active_codes(_cache[1])
            logger.warning(f"[PlanetUID] 兑换码接口请求失败: {error}")
            raise
        _cache = (now, codes)
        return active_codes(codes)


def _valid(codes: list[RedeemCode]) -> list[RedeemCode]:
    return [item for item in codes if item["code"]]


def build_message(codes: list[RedeemCode]) -> str:
    """QQ 官方机器人用markdown。"""
    lines = [REDEEM_TITLE, REDEEM_FOOTER, ""]
    valid = _valid(codes)
    if not valid:
        lines.append("暂无兑换码")
    for item in valid:
        lines.extend([f"```{item['reward'] or '兑换码'}", item["code"], "```"])
        if item["all_rewards"]:
            lines.append(f"> {item['all_rewards']}")
    return "\n".join(lines)


def build_forward_items(codes: list[RedeemCode]) -> list[Message]:
    """合并转发"""
    items: list[Message] = [Message(type="text", data=REDEEM_FOOTER_TEXT)]
    for item in _valid(codes):
        items.append(Message(type="text", data=item["code"]))
        if item["reward"]:
            items.append(Message(type="text", data=item["reward"]))
        if item["all_rewards"]:
            items.append(Message(type="text", data=item["all_rewards"]))
    if len(items) == 1:
        items.append(Message(type="text", data="暂无兑换码"))
    return items


def build_text(codes: list[RedeemCode]) -> str:
    """纯文本"""
    lines = ["兑换码", REDEEM_FOOTER_TEXT, ""]
    valid = _valid(codes)
    if not valid:
        lines.append("暂无兑换码")
    for item in valid:
        lines.append(f"{item['reward'] or '奖励未知'}：{item['code']}")
        if item["all_rewards"]:
            lines.append(f"　{item['all_rewards']}")
    return "\n".join(lines)
