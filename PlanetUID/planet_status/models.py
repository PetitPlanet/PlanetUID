"""统计查询载体。表仅用于承载 classmethod，不写入数据。"""

from sqlmodel import col, select
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession

from core_mihoyo.api import GsUser
from gsuid_core.utils.database.base_models import BaseIDModel, with_read_session


class PlanetStat(BaseIDModel, table=True):
    __table_args__ = {"extend_existing": True}

    @classmethod
    @with_read_session
    async def get_login_num(cls, session: AsyncSession) -> int:
        """有星布谷地 UID 且有 Cookie 的账号去重数。"""
        stmt = (
            select(func.count(func.distinct(col(GsUser.pp_uid))))
            .where(col(GsUser.pp_uid).is_not(None))
            .where(col(GsUser.pp_uid) != "")
            .where(col(GsUser.cookie).is_not(None))
            .where(col(GsUser.cookie) != "")
        )
        return int((await session.execute(stmt)).scalar_one() or 0)
