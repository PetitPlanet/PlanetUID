from __future__ import annotations

from dataclasses import dataclass

from gsuid_core.logger import logger
from gsuid_core.utils.api.mys_api import mys_api

from ..utils.api import HYG_SIGN_AWARD
from ..utils.const import GAME_KEY, GAME_NAME
from ..utils.parse import text_field, number_field

REGION = "prod_gf_cn"
ACT_ID = "e202611241658231"
PAGE_SIZE = 20

_HEADERS: dict[str, str] = {
    "x-rpc-signgame": "hyg",
    "Origin": "https://act.mihoyo.com",
    "Referer": "https://act.mihoyo.com/",
    "X-Requested-With": "com.mihoyo.hyperion",
}


@dataclass(frozen=True, slots=True)
class SignRecord:
    name: str
    cnt: int
    icon: str
    created_at: str


async def fetch_sign_records(uid: str, cookie: str, page: int = 1) -> list[SignRecord]:
    """按页拉签到记录，接口与活动页 `fetchAwardList` 一致。"""
    header = dict(_HEADERS)
    header["Cookie"] = cookie
    params = {
        "lang": "zh-cn",
        "act_id": ACT_ID,
        "region": REGION,
        "uid": uid,
        "current_page": page,
        "page_size": PAGE_SIZE,
    }
    data = await mys_api._mys_request(
        HYG_SIGN_AWARD.get(),
        "GET",
        header,
        params,
        base_url="https://api-takumi.mihoyo.com",
        game_name=GAME_KEY,
    )
    if isinstance(data, int):
        logger.warning(f"[{GAME_NAME}] [签到记录] 请求失败 retcode={data}")
        return []

    payload = data.get("data")
    if not isinstance(payload, dict):
        return []

    raw_list = payload.get("list")
    if not isinstance(raw_list, list):
        return []

    records: list[SignRecord] = []
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        records.append(
            SignRecord(
                name=text_field(item, "name") or "奖励",
                cnt=number_field(item, "cnt") or 1,
                icon=text_field(item, "img"),
                created_at=text_field(item, "created_at"),
            )
        )
    return records
