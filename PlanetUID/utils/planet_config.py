from gsuid_core.utils.plugins_config.models import (
    GSC,
    GsBoolConfig,
    GsListStrConfig,
)
from gsuid_core.utils.plugins_config.gs_config import StringConfig

from .resource.RESOURCE_PATH import CONFIG_PATH

SIGN_TASK_NAME = "[星布谷地] 自动签到"

CONFIG_DEFAULT: dict[str, GSC] = {
    "SignTime": GsListStrConfig(
        "每晚签到时间",
        "每晚自动签到的时间设置（时，分），修改后需重启生效",
        ["1", "23"],
    ),
    "SchedSignin": GsBoolConfig(
        "定时签到",
        "开启后每晚按设定时间自动签到",
        True,
    ),
    "PrivateSignReport": GsBoolConfig(
        "签到私聊报告",
        "开启后给每位订阅者私聊推送签到结果",
        False,
    ),
}

PLANET_CONFIG = StringConfig("PlanetUID", CONFIG_PATH, CONFIG_DEFAULT)


def _clock_part(value: str, fallback: int) -> int:
    return int(value) if value.isdigit() else fallback


def _sign_time() -> tuple[int, int]:
    data = PLANET_CONFIG.get_config("SignTime").data
    if not data:
        return 0, 59
    hour = _clock_part(data[0], 0)
    minute = _clock_part(data[1], 59) if len(data) > 1 else 59
    if hour > 23 or minute > 59:
        return 0, 59
    return hour, minute


SIGN_HOUR, SIGN_MINUTE = _sign_time()
