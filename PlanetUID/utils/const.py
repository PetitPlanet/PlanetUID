from gsuid_core.sv import get_plugin_available_prefix

PLUGIN_NAME = "PlanetUID"
GAME_KEY = "pp"
GAME_NAME = "星布谷地"
SLOGAN = "居谷地，见繁星"

PREFIX = get_plugin_available_prefix(PLUGIN_NAME)
BIND_HINT = f"❌还没有绑定UID哦，请发送 {PREFIX}绑定uid<你的UID>"
