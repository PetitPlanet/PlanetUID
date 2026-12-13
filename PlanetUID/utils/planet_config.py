from gsuid_core.utils.plugins_config.models import (
    GSC,
    GsBoolConfig,
    GsTimeRConfig,
)
from gsuid_core.utils.plugins_config.gs_config import StringConfig

from .resource.RESOURCE_PATH import CONFIG_PATH

SIGN_TASK_NAME = "[星布谷地] 自动签到"

CONFIG_DEFAULT: dict[str, GSC] = {
    "SignTime": GsTimeRConfig(
        title="每晚签到时间",
        desc="每晚自动签到的时间（时、分），修改后需重启生效",
        data=(1, 23),
    ),
    "SchedSignin": GsBoolConfig(
        "自动签到",
        "开启后每晚按设定时间自动签到",
        True,
    ),
    "PrivateSignReport": GsBoolConfig(
        "签到私聊报告",
        "开启后给每位订阅者私聊推送签到结果",
        False,
    ),
    "BbsSign": GsBoolConfig(
        "社区签到",
        "开启后手动签到时一并完成米游社社区签到",
        False,
    ),
    "AutoBbsSign": GsBoolConfig(
        "自动签到同时签到社区",
        "开启后每晚自动签到时一并完成米游社社区签到",
        False,
    ),
    "MarketBindCk": GsBoolConfig(
        "菜市仅用绑定账号",
        "开启后菜市只使用插件内绑定 UID 对应的 Cookie；关闭则使用所有已登录账号的 Cookie",
        True,
    ),
}

PLANET_CONFIG = StringConfig("PlanetUID", CONFIG_PATH, CONFIG_DEFAULT)


def _sign_time() -> tuple[int, int]:
    data = PLANET_CONFIG.get_config("SignTime").data
    if not isinstance(data, (tuple, list)) or len(data) < 2:
        return 0, 59
    hour, minute = data[0], data[1]
    if not isinstance(hour, int) or not isinstance(minute, int):
        return 0, 59
    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
        return 0, 59
    return hour, minute


SIGN_HOUR, SIGN_MINUTE = _sign_time()
