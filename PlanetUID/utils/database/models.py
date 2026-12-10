"""本插件自己的表：签到记录。

账号凭证统一存在 core_mihoyo 的表（GsUser）上，这里不重复存。
"""

from __future__ import annotations

from typing import Optional
from datetime import date

from sqlmodel import Field, col, select
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession

from gsuid_core.utils.database.base_models import (
    BaseIDModel,
    with_session,
    with_read_session,
)


def today() -> str:
    return date.today().isoformat()


class PlanetSignRecord(BaseIDModel, table=True):
    """签到成功记录：同一天同一 UID 只记一条。"""

    __table_args__ = {"extend_existing": True}

    uid: str = Field(title="星布谷地UID", index=True)
    sign_date: str = Field(default_factory=today, title="签到日期", index=True)

    @classmethod
    @with_session
    async def mark_signed(cls, session: AsyncSession, uid: str) -> None:
        day = today()
        exist = await cls._find(session, uid, day)
        if exist is None:
            session.add(cls(uid=uid, sign_date=day))

    @classmethod
    async def _find(
        cls,
        session: AsyncSession,
        uid: str,
        day: str,
    ) -> Optional["PlanetSignRecord"]:
        stmt = select(cls).where(col(cls.uid) == uid).where(col(cls.sign_date) == day)
        return (await session.execute(stmt)).scalars().first()

    @classmethod
    @with_read_session
    async def count_today(cls, session: AsyncSession) -> int:
        stmt = select(func.count(func.distinct(col(cls.uid)))).where(col(cls.sign_date) == today())
        return int((await session.execute(stmt)).scalar_one() or 0)
