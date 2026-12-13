from gsuid_core.sv import SV
from gsuid_core.aps import scheduler
from gsuid_core.bot import Bot
from gsuid_core.models import Event
from gsuid_core.server import on_core_start

from .draw import draw_market
from .market import current_market, refresh_market

sv_planet_market = SV("pp菜市", priority=5)


@sv_planet_market.on_fullmatch("菜市", block=True)
async def send_market(bot: Bot, ev: Event) -> None:
    data = await current_market()
    if data is None:
        await bot.send("星布菜市暂无本期报价，请稍后再查。")
        return
    await bot.send(await draw_market(data))


@on_core_start
async def init_market() -> None:
    # 首次采集需要等待多个网络请求，交给调度器以免阻塞核心启动。
    scheduler.add_job(refresh_market, "date", kwargs={"startup": True}, id="pp_market_init", replace_existing=True)


@scheduler.scheduled_job(
    "cron",
    minute=0,
    second=15,
    timezone="Asia/Shanghai",
    id="pp_market_hourly",
    name="pp_market_hourly",
)
@scheduler.scheduled_job(
    "cron",
    hour="12,20",
    minute="5,10",
    second=15,
    timezone="Asia/Shanghai",
    id="pp_market_extra",
    name="pp_market_extra",
)
async def collect_market() -> None:
    await refresh_market()
