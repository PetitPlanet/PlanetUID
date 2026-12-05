from PIL import Image

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.models import Event
from gsuid_core.help.utils import register_help

from .get_help import ICON, get_help
from ..utils.const import PREFIX, PLUGIN_NAME

sv_planet_help = SV("pp帮助", priority=5)


@sv_planet_help.on_fullmatch("帮助", block=True)
async def send_help_img(bot: Bot, ev: Event) -> None:
    await bot.send(await get_help())


register_help(PLUGIN_NAME, f"{PREFIX}帮助", Image.open(ICON).convert("RGBA"))
