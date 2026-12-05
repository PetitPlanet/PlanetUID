import asyncio
from typing import List, Tuple, Union
from collections.abc import Callable, Mapping

from PIL import Image, ImageChops, ImageDraw

from gsuid_core.models import Event
from gsuid_core.utils.fonts.fonts import core_font
from gsuid_core.utils.image.convert import convert_img
from gsuid_core.utils.image.image_tools import (
    get_pic,
    get_qq_avatar,
    draw_pic_with_ring,
    get_avatar_with_ring,
)

from ..utils.parse import text_field, number_field
from ..utils.ui import (
    W,
    PAD,
    INK,
    INK_SOFT,
    COLUMNS,
    CARD_W,
    CARD_H,
    GAP_X,
    GAP_Y,
    BAR_H,
    BAR_GAP,
    TOP_GAP,
    BANNER_H,
    FOOTER_H,
    BOTTOM_PAD,
    SECTION_GAP,
    clip,
    cover,
    texture,
    section_height,
    draw_pill,
    draw_brand,
    draw_banner,
    draw_footer,
    draw_card_base,
    draw_section_bar,
    draw_banner_deco,
)

AVATAR = 128
AVATAR_X = 440
AVATAR_Y = 104
NPC_ICON = 76
CARD_PAD = 28
BAR_TRACK = (228, 217, 196)
BAR_FILL = (222, 176, 88)


def _draw_pills(draw: ImageDraw.ImageDraw, x: int, y: int, texts: List[str]) -> None:
    font = core_font(13, 540)
    for text in texts:
        if not text:
            continue
        width = int(draw.textlength(text, font=font)) + 26
        draw_pill(draw, x + width, y, text)
        x += width + 10


def _draw_header(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    uid: str,
    role: Mapping[str, object],
    avatar: Image.Image,
) -> None:
    img.alpha_composite(avatar, (AVATAR_X, AVATAR_Y))

    x = AVATAR_X + AVATAR + 28
    max_w = W - PAD - x
    name_font = core_font(42, 660)
    draw.text(
        (x, AVATAR_Y + 34),
        clip(draw, text_field(role, "nickname") or "未知", name_font, max_w),
        INK,
        name_font,
        "lm",
    )
    draw.text((x, AVATAR_Y + 82), f"UID {uid}", INK_SOFT, core_font(19, 480), "lm")

    status = "在线" if role.get("is_online") else "离线"
    _draw_pills(
        draw,
        x,
        AVATAR_Y + 104,
        [status, f"星球树 Lv.{number_field(role, 'planet_tree_level')}"],
    )


def _draw_stat_card(img: Image.Image, draw: ImageDraw.ImageDraw, x: int, y: int, label: str, value: str) -> None:
    draw_card_base(img, draw, x, y)
    max_w = CARD_W - CARD_PAD * 2
    label_font = core_font(15, 460)
    value_font = core_font(30, 640)
    draw.text((x + CARD_PAD, y + 36), clip(draw, label, label_font, max_w), INK_SOFT, label_font, "lm")
    draw.text((x + CARD_PAD, y + 74), clip(draw, value, value_font, max_w), INK, value_font, "lm")


def _draw_npc_card(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    npc: Mapping[str, object],
    icon: Union[Image.Image, None],
) -> None:
    draw_card_base(img, draw, x, y)
    if icon is not None:
        img.alpha_composite(icon, (x + 22, y + (CARD_H - NPC_ICON) // 2))

    text_x = x + 22 + NPC_ICON + 16
    max_w = x + CARD_W - 18 - text_x
    name_font = core_font(25, 620)
    name = text_field(npc, "name_mi18n") or "未知"
    draw.text((text_x, y + 46), clip(draw, name, name_font, max_w), INK, name_font, "lm")
    draw.text((text_x, y + 82), f"好感 Lv.{number_field(npc, 'favor_level')}", INK_SOFT, core_font(16, 460), "lm")


def _draw_codex_card(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    name: str,
    cur: int,
    total: int,
) -> None:
    draw_card_base(img, draw, x, y)
    left = x + CARD_PAD
    right = x + CARD_W - CARD_PAD

    name_font = core_font(23, 620)
    count_font = core_font(16, 480)
    draw.text((left, y + 40), clip(draw, name, name_font, right - left - 90), INK, name_font, "lm")
    draw.text((right, y + 40), f"{cur}/{total}", INK_SOFT, count_font, "rm")

    top = y + 74
    draw.rounded_rectangle((left, top, right, top + 12), 6, fill=BAR_TRACK)
    if total > 0 and cur > 0:
        width = max(12, round((right - left) * min(cur / total, 1)))
        draw.rounded_rectangle((left, top, left + width, top + 12), 6, fill=BAR_FILL)


def _stat_items(role: Mapping[str, object], index: Mapping[str, object]) -> List[Tuple[str, str]]:
    codex = index.get("codex")
    progress = codex.get("total_progress") if isinstance(codex, Mapping) else None
    percent = ""
    if isinstance(progress, Mapping):
        raw = progress.get("percent")
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            percent = f"{raw:g}%"

    achievement = index.get("achievement")
    score = number_field(achievement, "most_recent_score") if isinstance(achievement, Mapping) else 0

    return [
        ("累计登录", f"{number_field(role, 'cumulative_login_days')} 天"),
        ("主大陆", text_field(role, "main_land_name") or "-"),
        ("所在银河", text_field(role, "galaxy_name") or "-"),
        ("万象收藏", percent or "-"),
        ("收藏评分", str(number_field(codex, "codex_score")) if isinstance(codex, Mapping) else "-"),
        ("成就最高分", str(score)),
    ]


def _codex_entries(index: Mapping[str, object]) -> List[Tuple[str, int, int]]:
    codex = index.get("codex")
    entries = codex.get("list") if isinstance(codex, Mapping) else None
    if not isinstance(entries, list):
        return []
    return [
        (text_field(entry, "name") or "-", number_field(entry, "cur"), number_field(entry, "total"))
        for entry in entries
        if isinstance(entry, Mapping)
    ]


def _npc_entries(index: Mapping[str, object]) -> List[Mapping[str, object]]:
    npc_list = index.get("npc_list")
    if not isinstance(npc_list, list):
        return []
    return [npc for npc in npc_list if isinstance(npc, Mapping)]


def _codex_desc(index: Mapping[str, object]) -> str:
    codex = index.get("codex")
    if not isinstance(codex, Mapping):
        return ""
    progress = codex.get("total_progress")
    if not isinstance(progress, Mapping):
        return ""
    return f"{text_field(progress, 'cur')}/{text_field(progress, 'total')}"


def _round_icon(pic: Image.Image, size: int) -> Image.Image:
    icon = pic.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size - 1, size - 1), size // 5, fill=255)
    icon.putalpha(ImageChops.multiply(icon.getchannel("A"), mask))
    return icon


async def _fetch_avatar(ev: Event) -> Image.Image:
    if ev.bot_id == "onebot" and not ev.sender.get("avatar"):
        pic = await get_qq_avatar(ev.user_id)
        if pic is not None:
            return await draw_pic_with_ring(pic, AVATAR)
    return await get_avatar_with_ring(ev, AVATAR)


async def _fetch_npc_icon(url: str) -> Union[Image.Image, None]:
    if not url:
        return None
    try:
        return _round_icon(await get_pic(url), NPC_ICON)
    except Exception:
        return None


def _build_card(
    uid: str,
    role: Mapping[str, object],
    index: Mapping[str, object],
    avatar: Image.Image,
    npc_icons: List[Union[Image.Image, None]],
) -> Image.Image:
    stats = _stat_items(role, index)
    npcs = _npc_entries(index)
    codex = _codex_entries(index)

    sections: List[Tuple[str, str, list, Callable[..., None]]] = [
        ("角色信息", "", stats, _draw_stat_card),
        ("友邻", f"共 {len(npcs)} 位", list(zip(npcs, npc_icons)), _draw_npc_card),
        ("万象收藏", _codex_desc(index), codex, _draw_codex_card),
    ]
    sections = [section for section in sections if section[2]]
    heights = [section_height(len(items)) for _, _, items, _ in sections]

    content_top = BANNER_H + TOP_GAP
    bottom = content_top + sum(height + SECTION_GAP for height in heights) - SECTION_GAP
    total = bottom + BOTTOM_PAD + FOOTER_H

    canvas = cover(texture("bg.png"), W, total)
    draw = ImageDraw.Draw(canvas)

    draw_banner(canvas)
    draw_brand(canvas, draw)
    draw_banner_deco(canvas, 330)
    _draw_header(canvas, draw, uid, role, avatar)

    y = content_top
    for (title, desc, items, draw_item), height in zip(sections, heights):
        draw_section_bar(canvas, draw, title, desc, y)
        y += BAR_H + BAR_GAP
        for position, item in enumerate(items):
            row, col = divmod(position, COLUMNS)
            draw_item(canvas, draw, PAD + col * (CARD_W + GAP_X), y + row * (CARD_H + GAP_Y), *item)
        y += height - BAR_H - BAR_GAP + SECTION_GAP

    draw_footer(canvas, draw, total - FOOTER_H)
    return canvas.convert("RGB")


async def draw_role_card(
    ev: Event,
    uid: str,
    role: Mapping[str, object],
    index: Mapping[str, object],
) -> Union[bytes, str]:
    npcs = _npc_entries(index)
    avatar, *npc_icons = await asyncio.gather(
        _fetch_avatar(ev),
        *[_fetch_npc_icon(text_field(npc, "icon")) for npc in npcs],
    )
    image = await asyncio.to_thread(_build_card, uid, role, index, avatar, npc_icons)
    return await convert_img(image)
