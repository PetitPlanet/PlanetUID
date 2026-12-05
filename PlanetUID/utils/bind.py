from gsuid_core.utils.database.models import GsBind

from .const import GAME_KEY

UID_LENGTH = 9

__all__ = ["UID_LENGTH", "select_default_uid"]


async def select_default_uid(user_id: str, bot_id: str) -> str | None:
    """核心用 `_` 分隔多个 UID，首项为当前 UID。"""
    return await GsBind.get_uid_by_game(user_id, bot_id, GAME_KEY)
