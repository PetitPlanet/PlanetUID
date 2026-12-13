import json
import time
import asyncio
from typing import Any
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx

from core_mihoyo.api import GsUser
from gsuid_core.logger import logger

from .api import HEADERS, MarketError, login, crop_list, crop_options, pick_accounts
from ..utils.parse import text_field, number_field
from ..utils.resource.RESOURCE_PATH import MAIN_PATH

ROOT = MAIN_PATH / "market"
STORE = ROOT / "market.json"
_lock = asyncio.Lock()


def _read() -> dict[str, Any]:
    try:
        data = json.loads(STORE.read_text("utf-8"))
    except FileNotFoundError:
        return {"crops": {}}
    if not isinstance(data, dict) or not isinstance(data.get("crops"), dict):
        raise ValueError("菜市存档格式异常")
    return data


def _save(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    file = NamedTemporaryFile(dir=path.parent, delete=False)
    tmp = Path(file.name)
    try:
        with file:
            file.write(content)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


async def current_market() -> dict[str, Any] | None:
    try:
        data = await asyncio.to_thread(_read)
    except (OSError, ValueError):
        logger.warning("[星布谷地] 无法读取菜市存档")
        return None
    if data.get("refreshEndTime", 0) <= time.time():
        return None
    if not any(crop.get("min") or crop.get("max") for crop in data["crops"].values()):
        return None
    return data


async def _cache_icon(item_id: str, url: str) -> None:
    path = ROOT / "icons" / f"{item_id}.png"
    if path.exists() or not url.startswith("https://act-webstatic.mihoyo.com/darkmatter/hyg/"):
        return
    # 静态资源请求独立于活动客户端，不发送活动票据。
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(url)
        response.raise_for_status()
        if response.content.startswith(b"\x89PNG\r\n\x1a\n"):
            await asyncio.to_thread(_save, path, response.content)


def merge_crop(data: dict[str, Any], item_id: str, page: dict[str, Any]) -> str:
    """按服务端时间划分价格周期，作物目录跨期保留。"""
    end = number_field(page, "cur_refresh_end_time")
    batch = str(page.get("cur_batch_id") or "")
    entries = page.get("entries")
    if not batch or not isinstance(entries, list) or end <= time.time() or end < data.get("refreshEndTime", 0):
        return ""
    if end != data.get("refreshEndTime") or batch != data.get("batchId"):
        for crop in data["crops"].values():
            crop.update(min=None, max=None)
        data.update(batchId=batch, refreshEndTime=end)

    crop = data["crops"][item_id]
    icon = ""
    best = {side: crop.get(side) for side in ("min", "max")}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        item = entry.get("item")
        publisher = entry.get("publisher")
        if not isinstance(item, dict) or not isinstance(publisher, dict):
            continue
        uid = str(publisher.get("uid") or "")
        price = number_field(item, "price", -1)
        if entry.get("stale_period") or str(entry.get("batch_id")) != batch:
            continue
        if str(item.get("item_id")) != item_id or not uid.isdigit() or price < 0:
            continue
        icon = icon or text_field(item, "icon_url")
        code = text_field(entry, "visit_code")
        row = {"price": price, "uid": uid, **({"code": code} if code else {})}
        # 同价优先星空码，条件相同则采用新采集的记录。
        for side, sign in (("min", -1), ("max", 1)):
            old = best[side]
            if not old or (sign * price, bool(code)) >= (sign * old["price"], bool(old.get("code"))):
                best[side] = row

    crop.update(best)
    data["updatedAt"] = int(time.time())
    return icon


async def _acquire() -> tuple[str, str] | None:
    accounts = await pick_accounts(GsUser)
    if not accounts:
        logger.warning("[星布谷地] 菜市采集跳过：没有已登录的账号")
        return None
    async with httpx.AsyncClient(timeout=15) as client:
        for uid, cookie in accounts:
            try:
                return uid, await login(client, uid, cookie)
            except MarketError as exc:
                logger.warning(f"[星布谷地] 菜市账号 {uid} 换票失败: {exc}")
            except (httpx.HTTPError, ValueError) as exc:
                logger.warning(f"[星布谷地] 菜市账号 {uid} 换票异常: {type(exc).__name__}")
    return None


async def _collect(data: dict[str, Any], uid: str, token: str) -> None:
    async with httpx.AsyncClient(timeout=15) as client:
        client.headers.update({**HEADERS, "Cookie": f"e_hyg_token={token}"})
        options = await crop_options(client, uid)
        if options:
            for item_id in [key for key in data["crops"] if key not in options]:
                del data["crops"][item_id]
        for item_id, name in options.items():
            data["crops"].setdefault(item_id, {"min": None, "max": None})["name"] = name
        for index, item_id in enumerate(options):
            if index:
                await asyncio.sleep(3)
            try:
                page = await crop_list(client, uid, item_id)
                icon = merge_crop(data, item_id, page)
                if icon:
                    await _cache_icon(item_id, icon)
            except MarketError:
                logger.warning("[星布谷地] 菜市登录失效或请求受限，停止本轮采集")
                break
            except (httpx.HTTPError, ValueError, OSError, KeyError, TypeError) as exc:
                logger.warning(f"[星布谷地] 菜市作物 {item_id} 更新失败: {type(exc).__name__}: {exc}")
    await asyncio.to_thread(_save, STORE, json.dumps(data, ensure_ascii=False, indent=2).encode())


async def refresh_market(*, startup: bool = False) -> None:
    if _lock.locked():
        return
    async with _lock:
        try:
            data = await asyncio.to_thread(_read)
            if startup and data.get("refreshEndTime", 0) > time.time():
                return
            account = await _acquire()
            if account is None:
                return
            await _collect(data, *account)
        except Exception as exc:
            logger.warning(f"[星布谷地] 菜市采集失败: {type(exc).__name__}: {exc}")
