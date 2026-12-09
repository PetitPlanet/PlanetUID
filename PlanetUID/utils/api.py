from gsuid_core.utils.api.mys.api import ApiEndpoint

# 星布谷地战绩 H5（act.mihoyo.com/app/hyg-game-record）使用的接口
HYG_BASE = "https://api-takumi.mihoyo.com/event/game_record_hyg"

HYG_INDEX = ApiEndpoint(cn=f"{HYG_BASE}/api/hyg/index", name="HYG_INDEX")
HYG_ROLE_INFO = ApiEndpoint(cn=f"{HYG_BASE}/api/hyg/role/basicInfo", name="HYG_ROLE_INFO")

# 签到活动页（act.mihoyo.com/planet/community/signin）使用的接口
HYG_SIGN_AWARD = ApiEndpoint(cn="/event/luna/hyg/award", name="HYG_SIGN_AWARD")
