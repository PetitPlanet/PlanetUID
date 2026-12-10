import io
import math
import asyncio
from functools import lru_cache
from collections.abc import Mapping

import httpx
from PIL import Image, ImageDraw

from gsuid_core.logger import logger
from gsuid_core.models import Event
from gsuid_core.utils.fonts.fonts import core_font
from gsuid_core.utils.image.convert import convert_img
from gsuid_core.utils.image.image_tools import (
    get_qq_avatar,
    get_event_avatar,
)

from .ui import (
    INK,
    PAD,
    GOLD,
    VEIL,
    CREAM,
    TOP_GAP,
    FOOTER_H,
    INK_SOFT,
    BOTTOM_PAD,
    VEIL_STRONG,
    W,
    px,
    fit,
    clip,
    sized,
    texture,
    veil_rect,
    draw_brand,
    ring_chart,
    draw_footer,
    circle_avatar,
    page_background,
    optional_texture,
)
from ..utils.parse import dict_field, list_field, text_field, number_field

CARD_W = W - PAD * 2
CARD_H = px(520)
CARD_PAD = px(29)
CARD_INNER = CARD_W - CARD_PAD * 2

AVATAR = px(137)
AVATAR_RING = px(4)
RING_OUTER = px(230)
RING_RADIUS = px(83.66)
RING_BAND = px(30.75)
RING_DISC = px(228)

SECTION_BAR_H = px(75)
PLANET_ROW_H = px(90)
STAT_ROW_H = px(132)
CODEX_ROW_H = px(63)

NEIGHBOR = px(115)
NEIGHBOR_GAP = px(20)
NEIGHBOR_NAME_H = px(30)
NEIGHBOR_FAVOR_H = px(24)
NEIGHBOR_ROW_GAP = px(18)
NEIGHBOR_BLOCK_H = NEIGHBOR + px(7) + NEIGHBOR_NAME_H + NEIGHBOR_FAVOR_H
NEIGHBORS_PER_ROW = 5

CATEGORY_GAP = px(14)
CATEGORY_W = (CARD_W - CATEGORY_GAP) // 2
CATEGORY_H = round(CATEGORY_W * 164 / 320)
CATEGORY_ROW_GAP = px(15)

BLOCK_GAP = px(39)
SECTION_GAP = px(28)
NEIGHBORS_TOP_GAP = px(23)
CODEX_TOP_GAP = px(24)
CODEX_BLOCK_H = SECTION_BAR_H + CODEX_TOP_GAP + RING_OUTER
SPLIT_TOP = px(50)
SPLIT_H = px(6)
SPLIT_BOTTOM = px(26)
UPDATED_TOP = px(20)
UPDATED_H = px(26)

SLOGAN = "居谷地，见繁星"
CODEX_NAMES = {1: "生物", 2: "植物", 3: "菜肴", 4: "家具", 5: "服饰", 6: "杂物"}
CODEX_TIP = "继续探索星海，解锁更多万象收藏吧~"
CODEX_TIP_DONE = "种星人太棒啦，期待星海新的奇遇~"
INK_STRONG = (110, 92, 74)

StatItem = tuple[str, str, str]
CodexItem = tuple[str, int, int, int]
NpcItem = tuple[Mapping[str, object], Image.Image | None]


def _codex_summary(index: Mapping[str, object]) -> tuple[int, int, float, int]:
    codex = dict_field(index, "codex")
    progress = dict_field(codex, "total_progress") if codex is not None else None
    if codex is None or progress is None:
        return (0, 0, 0.0, 0)

    cur = number_field(progress, "cur")
    total = number_field(progress, "total")
    raw = progress["percent"] if "percent" in progress else None
    if isinstance(raw, str):
        try:
            raw = float(raw)
        except ValueError:
            raw = None
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        percent = cur / total * 100 if total else 0.0
    else:
        percent = float(raw)
    return (cur, total, max(0.0, min(percent, 100.0)), number_field(codex, "codex_score"))


def _format_percent(value: float) -> str:
    if value >= 100:
        return "100%"
    return f"{value:.1f}".rstrip("0").rstrip(".") + "%"


def _stats(role: Mapping[str, object], index: Mapping[str, object]) -> list[StatItem]:
    days = number_field(role, "cumulative_login_days")
    level = number_field(role, "planet_tree_level")
    achievement = dict_field(index, "achievement")
    house = number_field(achievement, "most_recent_score") if achievement is not None else 0
    return [
        ("已入住", f"{days:,}" if days else "-", "天" if days else ""),
        ("露卡树", f"{level:,}" if level else "-", "级" if level else ""),
        ("房屋评分", f"{house:,}" if house else "-", ""),
    ]


def _npc_entries(index: Mapping[str, object]) -> list[Mapping[str, object]]:
    return [npc for npc in list_field(index, "npc_list") if isinstance(npc, Mapping)]


def _codex_entries(index: Mapping[str, object]) -> list[CodexItem]:
    codex = dict_field(index, "codex")
    if codex is None:
        return []
    items: list[CodexItem] = []
    for entry in list_field(codex, "list"):
        if not isinstance(entry, Mapping):
            continue
        codex_type = number_field(entry, "codex_type")
        name = CODEX_NAMES.get(codex_type) or text_field(entry, "name") or "-"
        items.append((name, number_field(entry, "cur"), number_field(entry, "total"), codex_type))
    return items


def _background_field(index: Mapping[str, object]) -> Mapping[str, object] | None:
    background = dict_field(index, "background")
    return dict_field(background, "current") if background is not None else None


def _background_id(index: Mapping[str, object]) -> int:
    current = _background_field(index)
    return number_field(current, "id") if current is not None else 0


def _background_url(index: Mapping[str, object]) -> str:
    current = _background_field(index)
    return text_field(current, "url") if current is not None else ""


async def _download_image(client: httpx.AsyncClient, url: str, label: str) -> Image.Image | None:
    if not url:
        return None
    try:
        resp = await client.get(url)
        resp.raise_for_status()
        with Image.open(io.BytesIO(resp.content)) as img:
            return img.convert("RGBA")
    except (httpx.HTTPError, OSError) as exc:
        logger.debug(f"[PlanetUID] {label}下载失败: {exc}")
        return None


async def _fetch_card_art(client: httpx.AsyncClient, index: Mapping[str, object]) -> Image.Image | None:
    """名片背景"""
    art = await _download_image(client, _background_url(index), "名片背景")
    if art is not None:
        return art

    background_id = _background_id(index)
    if background_id:
        art = optional_texture(f"card_bg_{background_id}.png")
        if art is not None:
            return art
        logger.debug(f"[PlanetUID] 名片背景 {background_id} 暂无素材，退回通用卡底")
    return None


def _page_top_bg(index: Mapping[str, object]) -> Image.Image | None:
    """页面顶部的主题底纹。"""
    background_id = _background_id(index)
    return optional_texture(f"top_bg_{background_id}.png") if background_id else None


def _land_name(role: Mapping[str, object]) -> tuple[str, str]:
    galaxy = text_field(role, "galaxy_name")
    land = text_field(role, "main_land_name")
    return (f"{galaxy}星系" if galaxy else "", f"{land}星" if land else "")


def _draw_profile(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    top: int,
    uid: str,
    role: Mapping[str, object],
    index: Mapping[str, object],
    portrait: Image.Image | None,
    card_art: Image.Image,
) -> None:
    img.alpha_composite(fit(card_art, CARD_W, CARD_H), (PAD, top))

    x0 = PAD + CARD_PAD
    avatar_x = x0 + px(28)
    avatar_y = top + px(58)
    if portrait is not None:
        img.alpha_composite(
            circle_avatar(portrait, AVATAR, AVATAR_RING, (235, 226, 193)),
            (avatar_x - AVATAR_RING, avatar_y - AVATAR_RING),
        )

    text_x = avatar_x + AVATAR + px(26)
    text_right = PAD + CARD_W - CARD_PAD - px(16)
    name_top = avatar_y + px(16)
    draw.text((text_x, name_top + px(10)), SLOGAN, INK_SOFT, core_font(px(22), 500), "lm")

    name_font = core_font(px(36), 600)
    nickname = text_field(role, "nickname") or "未知"
    name_max = text_right - text_x - px(150)
    draw.text((text_x, name_top + px(46)), clip(draw, nickname, name_font, name_max), INK, name_font, "lm")

    uid_y = name_top + px(46) + px(24) + px(14)
    uid_font = core_font(px(20), 520)
    uid_text = f"UID {uid}"
    uid_w = draw.textlength(uid_text, font=uid_font)
    uid_box = px(16) + uid_w + px(16)
    veil_rect(img, (text_x, uid_y, int(text_x + uid_box), uid_y + px(32)), px(16), VEIL)
    draw.text((text_x + px(16), uid_y + px(17)), uid_text, INK_SOFT, uid_font, "lm")

    row_y = top + px(238)
    img.alpha_composite(sized("planet_row.png", CARD_INNER, PLANET_ROW_H), (x0, row_y))
    row_cy = row_y + PLANET_ROW_H // 2

    galaxy, land = _land_name(role)
    galaxy_font = core_font(px(22), 520)
    pill_h = px(48)
    text_w = int(draw.textlength(galaxy, font=galaxy_font)) if galaxy else 0
    pill_w = px(13) + px(24) + px(7) + text_w + px(16)
    pill_x = x0 + px(22)
    pill_y = row_cy - pill_h // 2
    veil_rect(img, (pill_x, pill_y, pill_x + pill_w, pill_y + pill_h), pill_h // 2, VEIL_STRONG)
    galaxy_icon = _galaxy_icon(number_field(role, "galaxy_type", 1))
    if galaxy_icon is not None:
        img.alpha_composite(galaxy_icon, (pill_x + px(13), row_cy - galaxy_icon.height // 2))
    if galaxy:
        draw.text((pill_x + px(13) + px(24) + px(7), row_cy + 1), galaxy, INK_STRONG, galaxy_font, "lm")
    if land:
        draw.text((pill_x + pill_w + px(24), row_cy + 1), land, INK, core_font(px(30), 600), "lm")

    stats_y = top + px(351)
    img.alpha_composite(sized("stat_row.png", CARD_INNER, STAT_ROW_H), (x0, stats_y))
    cell_w = CARD_INNER / 3
    label_font = core_font(px(19.86), 500)
    value_font = core_font(px(39.71), 560)
    unit_font = core_font(px(20), 500)
    for slot, (label, value, unit) in enumerate(_stats(role, index)):
        cx = x0 + cell_w * (slot + 0.5)
        draw.text((cx, stats_y + px(42)), label, INK_STRONG, label_font, "mm")
        value_w = draw.textlength(value, font=value_font)
        unit_w = draw.textlength(unit, font=unit_font) if unit else 0
        total_w = value_w + (px(4) + unit_w if unit else 0)
        draw.text((cx - total_w / 2, stats_y + px(82)), value, INK, value_font, "lm")
        if unit:
            draw.text(
                (cx - total_w / 2 + value_w + px(4), stats_y + px(92)),
                unit,
                INK_STRONG,
                unit_font,
                "lm",
            )
    divider = sized("stat_divider.png", px(4), px(76))
    for slot in (1, 2):
        img.alpha_composite(
            divider,
            (int(x0 + cell_w * slot), stats_y + (STAT_ROW_H - divider.height) // 2),
        )


def _draw_section_bar(img: Image.Image, draw: ImageDraw.ImageDraw, top: int, title: str, note: str) -> None:
    img.alpha_composite(sized("section_bar.png", CARD_W, SECTION_BAR_H), (PAD, top))
    cy = top + SECTION_BAR_H // 2
    mark = sized("title_star.png", px(24), px(24))
    mark_x = PAD + px(23)
    img.alpha_composite(mark, (mark_x, cy - mark.height // 2))
    draw.text((mark_x + mark.width + px(11), cy + 1), title, INK, core_font(px(32), 620), "lm")
    if note:
        draw.text((PAD + CARD_W - px(32), cy + 1), note, GOLD, core_font(px(24), 560), "rm")


def _neighbors_height(count: int) -> int:
    rows = max(1, math.ceil(count / NEIGHBORS_PER_ROW))
    return rows * NEIGHBOR_BLOCK_H + (rows - 1) * NEIGHBOR_ROW_GAP


def _draw_neighbors(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    top: int,
    npcs: list[NpcItem],
) -> None:
    _draw_section_bar(img, draw, top, "入住友邻", f"共 {len(npcs)} 位" if npcs else "")
    y = top + SECTION_BAR_H + NEIGHBORS_TOP_GAP

    step = NEIGHBOR + NEIGHBOR_GAP
    name_font = core_font(px(24), 650)
    favor_font = core_font(px(20), 500)
    for start in range(0, len(npcs), NEIGHBORS_PER_ROW):
        row = npcs[start : start + NEIGHBORS_PER_ROW]
        row_w = len(row) * NEIGHBOR + (len(row) - 1) * NEIGHBOR_GAP
        x = (W - row_w) // 2
        for npc, icon in row:
            if icon is not None:
                img.alpha_composite(circle_avatar(icon, NEIGHBOR), (x, y))
            name = text_field(npc, "name_mi18n") or "未知"
            draw.text(
                (x + NEIGHBOR / 2, y + NEIGHBOR + px(9)),
                clip(draw, name, name_font, NEIGHBOR + px(6)),
                INK,
                name_font,
                "mm",
            )
            favor = number_field(npc, "favor_level")
            draw.text(
                (x + NEIGHBOR / 2, y + NEIGHBOR + px(9) + px(28)),
                f"好感 Lv.{favor}",
                INK_SOFT,
                favor_font,
                "mm",
            )
            x += step
        y += NEIGHBOR_BLOCK_H + NEIGHBOR_ROW_GAP


def _draw_codex(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    top: int,
    index: Mapping[str, object],
) -> None:
    cur, total, percent, score = _codex_summary(index)

    _draw_section_bar(img, draw, top, "万象收藏", "")
    summary_y = top + SECTION_BAR_H + CODEX_TOP_GAP

    ring_x = PAD + px(47)
    center = (ring_x + RING_OUTER // 2, summary_y + RING_OUTER // 2)
    disc = RING_DISC // 2
    draw.ellipse(
        (center[0] - disc, center[1] - disc, center[0] + disc, center[1] + disc),
        fill=CREAM,
    )
    ring = ring_chart(percent, RING_OUTER, RING_BAND, RING_RADIUS)
    img.alpha_composite(ring, (ring_x, summary_y))
    draw.text(
        (center[0], center[1] - px(20)),
        _format_percent(percent),
        INK,
        core_font(px(31), 580),
        "mm",
    )
    draw.text((center[0], center[1] + px(19)), "收集度", INK_SOFT, core_font(px(17.37), 500), "mm")

    rows_x = ring_x + RING_OUTER + px(22)
    rows_w = W - PAD - px(32) - rows_x
    row_font = core_font(px(28), 540)
    gold_font = core_font(px(28), 560)
    row_gap = px(12)

    rows = [
        ("已收集", cur, total),
        ("万象收藏值", score, None),
    ]
    block_h = len(rows) * CODEX_ROW_H + (len(rows) - 1) * row_gap
    tip_font = core_font(px(18), 500)
    tip_h = px(26)
    content_h = block_h + px(7) + tip_h
    y = summary_y + (RING_OUTER - content_h) // 2

    for label, value, limit in rows:
        img.alpha_composite(sized("codex_row.png", rows_w, CODEX_ROW_H), (rows_x, y))
        cy = y + CODEX_ROW_H // 2
        draw.text((rows_x + px(25), cy + 1), label, INK, row_font, "lm")

        value_text = f"{value:,}"
        tail = f" / {limit:,}" if limit is not None else ""
        value_w = draw.textlength(value_text, font=gold_font)
        tail_w = draw.textlength(tail, font=row_font) if tail else 0
        right = rows_x + rows_w - px(25)
        if tail:
            draw.text((right - tail_w, cy + 1), tail, INK, row_font, "lm")
        draw.text((right - tail_w - value_w, cy + 1), value_text, GOLD, gold_font, "lm")
        y += CODEX_ROW_H + row_gap

    tip = f"*{CODEX_TIP_DONE if total and cur >= total else CODEX_TIP}"
    draw.text(
        (rows_x + px(4), y + px(7)),
        clip(draw, tip, tip_font, rows_w - px(8)),
        INK_SOFT,
        tip_font,
        "lm",
    )


@lru_cache(maxsize=None)
def _galaxy_icon(galaxy_type: int) -> Image.Image | None:
    """星系图标有 1/2 两套，按 `galaxy_type` 取，缺了就退回第一套。"""
    for name in (f"galaxy_{galaxy_type}.png", "galaxy_1.png"):
        icon = optional_texture(name)
        if icon is not None:
            return fit(icon, px(24), px(24))
    return None


@lru_cache(maxsize=None)
def _codex_icon(codex_type: int) -> Image.Image | None:
    """分类图标"""
    if not 1 <= codex_type <= 6:
        return None
    size = px(85)
    return sized(f"codex_{codex_type}.png", size, size)


def _draw_categories(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    top: int,
    items: list[CodexItem],
) -> None:
    name_font = core_font(px(30), 620)
    count_font = core_font(px(24), 520)
    for slot, (name, cur, total, codex_type) in enumerate(items):
        col = slot % 2
        row = slot // 2
        x = PAD + col * (CATEGORY_W + CATEGORY_GAP)
        y = top + row * (CATEGORY_H + CATEGORY_ROW_GAP)
        img.alpha_composite(sized("category_card.png", CATEGORY_W, CATEGORY_H), (x, y))

        left = x + px(20)
        right = x + CATEGORY_W - px(20)
        icon = _codex_icon(codex_type)
        if icon is not None:
            img.alpha_composite(icon, (left, y + px(18)))
        copy_x = left + (icon.width + px(12) if icon is not None else 0)

        draw.text((copy_x, y + px(58)), clip(draw, name, name_font, right - copy_x), INK, name_font, "lm")
        cur_text = f"{cur:,}"
        total_text = f" / {total:,}"
        cur_w = draw.textlength(cur_text, font=count_font)
        draw.text((copy_x, y + px(106)), cur_text, GOLD, count_font, "lm")
        draw.text((copy_x + cur_w, y + px(106)), total_text, INK_STRONG, count_font, "lm")

        bar_y = y + CATEGORY_H - px(28) - px(12)
        bar_w = right - left
        draw.rounded_rectangle((left, bar_y, left + bar_w, bar_y + px(12)), px(6), fill=(228, 221, 196))
        if total > 0 and cur > 0:
            width = max(px(12), round(bar_w * min(cur / total, 1)))
            draw.rounded_rectangle((left, bar_y, left + width, bar_y + px(12)), px(6), fill=GOLD)


def _build_card(
    uid: str,
    role: Mapping[str, object],
    index: Mapping[str, object],
    portrait: Image.Image | None,
    npc_icons: list[Image.Image | None],
    card_art: Image.Image | None = None,
) -> Image.Image:
    npcs = list(zip(_npc_entries(index), npc_icons))
    codex_items = _codex_entries(index)
    art = card_art if card_art is not None else texture("card_bg.png")
    category_rows = math.ceil(len(codex_items) / 2) if codex_items else 0
    categories_h = category_rows * CATEGORY_H + (category_rows - 1) * CATEGORY_ROW_GAP if category_rows else 0

    content_top = TOP_GAP
    y = content_top + CARD_H + BLOCK_GAP
    neighbors_top = y
    y += SECTION_BAR_H + NEIGHBORS_TOP_GAP + _neighbors_height(len(npcs)) + SECTION_GAP
    codex_top = y
    y += CODEX_BLOCK_H
    split_y = y + SPLIT_TOP
    y += SPLIT_TOP + SPLIT_H + SPLIT_BOTTOM
    categories_top = y
    y += categories_h
    updated_y = y + UPDATED_TOP
    total = updated_y + UPDATED_H + BOTTOM_PAD + FOOTER_H

    canvas = page_background(total, _page_top_bg(index))
    draw = ImageDraw.Draw(canvas)

    draw_brand(canvas, draw)
    _draw_profile(canvas, draw, content_top, uid, role, index, portrait, art)
    _draw_neighbors(canvas, draw, neighbors_top, npcs)
    _draw_codex(canvas, draw, codex_top, index)

    split = sized("split.png", px(648), SPLIT_H)
    canvas.alpha_composite(split, ((W - split.width) // 2, split_y))

    if codex_items:
        _draw_categories(canvas, draw, categories_top, codex_items)

    draw.text(
        (W / 2, updated_y + px(14)),
        "数据同步自米游社 · 仅供参考",
        INK_SOFT,
        core_font(px(20), 500),
        "mm",
    )

    draw_footer(canvas, draw, total - FOOTER_H)
    return canvas.convert("RGB")


def _sender_has_avatar(ev: Event) -> bool:
    avatar = ev.sender["avatar"] if "avatar" in ev.sender else None
    return isinstance(avatar, str) and bool(avatar)


async def _fetch_portrait(
    client: httpx.AsyncClient,
    ev: Event,
    role: Mapping[str, object],
) -> Image.Image | None:
    """优先用游戏内头像，取不到再退回 QQ 头像。"""
    pic = await _download_image(client, text_field(role, "avatar"), "游戏头像")
    if pic is not None:
        return pic

    if ev.bot_id == "onebot" and not _sender_has_avatar(ev):
        pic = await get_qq_avatar(ev.user_id)
        if pic is not None:
            return pic
    try:
        return await get_event_avatar(ev)
    except (httpx.HTTPError, OSError) as exc:
        logger.debug(f"[PlanetUID] 用户头像获取失败: {exc}")
        return None


async def _fetch_npc_icon(client: httpx.AsyncClient, url: str) -> Image.Image | None:
    return await _download_image(client, url, "友邻图标")


async def draw_role_card(
    ev: Event,
    uid: str,
    role: Mapping[str, object],
    index: Mapping[str, object],
) -> bytes:
    npcs = _npc_entries(index)
    async with httpx.AsyncClient(timeout=15) as client:
        portrait, card_art, npc_icons = await asyncio.gather(
            _fetch_portrait(client, ev, role),
            _fetch_card_art(client, index),
            asyncio.gather(*[_fetch_npc_icon(client, text_field(npc, "icon")) for npc in npcs]),
        )
    image = await asyncio.to_thread(_build_card, uid, role, index, portrait, list(npc_icons), card_art)
    return await convert_img(image)
