from gsuid_core.bot import Bot

FALLBACK = "❎ 操作失败，请检查输入后重试。"


async def send_diff_msg(bot: Bot, code: int, data: dict[int, str]) -> None:
    await bot.send(data.get(code) or FALLBACK)
