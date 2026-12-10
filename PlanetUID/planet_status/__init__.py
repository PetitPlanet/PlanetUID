"""插件运行指标，注册进 Core「core信息」汇总卡。

登录人数取自 core_mihoyo 的 GsUser（凭证统一存在那里），
签到人数取自本插件的签到记录表。
"""

from pathlib import Path

from PIL import Image

from gsuid_core.subscribe import gs_subscribe
from gsuid_core.status.plugin_status import register_status

from .models import PlanetStat
from ..utils.const import GAME_NAME
from ..utils.planet_config import SIGN_TASK_NAME
from ..utils.database.models import PlanetSignRecord

ICON = Path(__file__).parent.parent.parent / "ICON.png"


async def get_login_num() -> int:
    """登录人数：有星布谷地 UID 且有 Cookie 的账号去重数。"""
    return await PlanetStat.get_login_num()


async def get_sign_num() -> int:
    """今日签到：今天签到成功的 UID 去重数。"""
    return await PlanetSignRecord.count_today()


async def get_auto_sign_num() -> int:
    """开启自动签到：订阅了自动签到任务的 UID 去重数。"""
    subs = await gs_subscribe.get_subscribe(SIGN_TASK_NAME)
    if not subs:
        return 0
    return len({sub.uid for sub in subs if sub.uid})


with Image.open(ICON) as _icon:
    _PLUGIN_ICON = _icon.convert("RGBA")

register_status(
    _PLUGIN_ICON,
    GAME_NAME,
    {
        "登录人数": get_login_num,
        "今日签到": get_sign_num,
        "开启自动签到": get_auto_sign_num,
    },
)
