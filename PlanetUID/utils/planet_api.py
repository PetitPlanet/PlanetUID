from typing import Dict, Union

from core_mihoyo.api import MysApi
from core_mihoyo.mys.api import ApiEndpoint

from .api import HYG_INDEX, HYG_ROLE_INFO
from .const import GAME_KEY


class PlanetApi(MysApi):
    async def _hyg_request(self, endpoint: ApiEndpoint, uid: str, ck: Union[str, None] = None) -> Union[Dict, int]:
        data = await self.endpoint_request(
            endpoint,
            uid,
            method="GET",
            params={"uid": uid, "region": self.get_server_id(uid, GAME_KEY)},
            cookie=ck,
            cookie_mode="OWNER",
            game_name=GAME_KEY,
        )
        if isinstance(data, Dict):
            return data.get("data") or {}
        return data

    async def get_role_info(self, uid: str, ck: Union[str, None] = None) -> Union[Dict, int]:
        """角色基础信息：昵称、星球树等级、累计登录天数等。"""
        return await self._hyg_request(HYG_ROLE_INFO, uid, ck)

    async def get_index(self, uid: str, ck: Union[str, None] = None) -> Union[Dict, int]:
        """战绩总览：友邻、万象收藏、成就、背景。"""
        return await self._hyg_request(HYG_INDEX, uid, ck)


planet_api = PlanetApi()
