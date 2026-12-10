from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from core_mihoyo.api import GsBind
from gsuid_core.models import Event

from ..utils.bind import UID_LENGTH, select_default_uid
from ..utils.const import GAME_KEY, GAME_NAME
from ..utils.message import send_diff_msg

sv_planet_user = SV("pp用户信息", priority=5)


@sv_planet_user.on_command(("绑定uid", "绑定UID", "绑定"), block=True)
async def bind_uid(bot: Bot, ev: Event) -> None:
    uid = ev.text.strip()
    if not uid:
        await bot.send(f"[{GAME_NAME}] 你需要在命令后面加入你{GAME_NAME}的UID！")
        return

    data = await GsBind.insert_uid(
        ev.user_id,
        ev.bot_id,
        uid,
        ev.group_id,
        UID_LENGTH,
        game_name=GAME_KEY,
    )
    if data == 0:
        await GsBind.switch_uid_by_game(ev.user_id, ev.bot_id, uid, GAME_KEY)

    await send_diff_msg(
        bot,
        data,
        {
            0: f"✅[{GAME_NAME}]绑定uid[{uid}]成功，已设为当前使用!",
            -1: f"❎[{GAME_NAME}]uid[{uid}]的位数不正确!",
            -2: f"❎[{GAME_NAME}]uid[{uid}]已经绑定过了!",
            -3: f"❎[{GAME_NAME}]你输入了错误的格式!",
        },
    )


@sv_planet_user.on_command(("切换uid", "切换UID", "切换"), block=True)
async def switch_uid(bot: Bot, ev: Event) -> None:
    uid = ev.text.strip()
    if uid and not uid.isdigit():
        await bot.send(f"[{GAME_NAME}] 你需要在切换命令后面加入你{GAME_NAME}的UID或者直接输入切换命令！")
        return

    data = await GsBind.switch_uid_by_game(ev.user_id, ev.bot_id, uid, GAME_KEY)
    if data == 0:
        now_uid = await select_default_uid(ev.user_id, ev.bot_id) or uid
        await bot.send(f"✅[{GAME_NAME}]切换uid{now_uid}成功!")
        return

    await send_diff_msg(
        bot,
        data,
        {
            -1: f"❎[{GAME_NAME}]不存在绑定记录!",
            -2: f"❎[{GAME_NAME}]该uid[{uid}]不在已绑定列表中!",
            -3: f"❎[{GAME_NAME}]请绑定两个以上UID再进行切换!",
        },
    )


@sv_planet_user.on_fullmatch(("查看", "查看uid", "查看UID", "我的uid"), block=True)
async def show_uid(bot: Bot, ev: Event) -> None:
    uids = await GsBind.get_uid_list_by_game(ev.user_id, ev.bot_id, GAME_KEY)
    if not uids:
        await bot.send(f"❌你还没有绑定{GAME_NAME}UID\n发送「pp绑定uid<你的UID>」完成绑定")
        return

    current = await select_default_uid(ev.user_id, ev.bot_id)

    lines = [f"📋 [{GAME_NAME}] 已绑定 {len(uids)} 个UID"]
    if len(uids) == 1:
        lines.append(f"当前使用：{uids[0]}")
    else:
        for uid in uids:
            mark = "▶" if uid == current else "　"
            lines.append(f"{mark} {uid}")
        lines.append("▶ 为当前使用，发送「pp切换uid<UID>」可切换")

    await bot.send("\n".join(lines))


@sv_planet_user.on_command(("删除uid", "解绑uid", "删除UID", "解绑", "删除"), block=True)
async def delete_uid(bot: Bot, ev: Event) -> None:
    uid = ev.text.strip()
    if not uid:
        await bot.send(f"[{GAME_NAME}] 你需要在解绑命令后面加入你{GAME_NAME}的UID！")
        return

    data = await GsBind.delete_uid(ev.user_id, ev.bot_id, uid, GAME_KEY)
    await send_diff_msg(
        bot,
        data,
        {
            0: f"✅[{GAME_NAME}]删除uid[{uid}]成功!",
            -1: f"❎[{GAME_NAME}]该uid[{uid}]不在已绑定列表中!",
        },
    )
