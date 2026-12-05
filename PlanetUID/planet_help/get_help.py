import json
import asyncio
from pathlib import Path
from functools import lru_cache
from dataclasses import dataclass
from collections.abc import Mapping

from PIL import Image, ImageDraw

from gsuid_core.logger import logger
from gsuid_core.utils.fonts.fonts import core_font
from gsuid_core.utils.image.convert import convert_img

from ..utils.parse import text_field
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
    GOLD_TEXT,
    SECTION_GAP,
    FOOTER_H,
    BANNER_H,
    TOP_GAP,
    BOTTOM_PAD,
    ICON,
    ICON_PATH,
    clip,
    cover,
    fit,
    rows,
    texture,
    read_rgba,
    section_height,
    draw_brand,
    draw_banner,
    draw_footer,
    draw_card_base,
    draw_section_bar,
    draw_banner_deco,
)

ROOT = Path(__file__).parent
HELP_DATA = ROOT / "help.json"

CARD_ICON = 62
CARD_TEXT_X = 100
CARD_TEXT_RIGHT = 12

# 首屏分组
FEATURE_LEFT = 430
FEATURE_TOP = 132
TAG_BAR_H = 58
TAG_FONT = 23
TAG_SOURCE = (494, 194)
TAG_SOLID = (46, 53, 450, 146)
TAG_SCALE = TAG_BAR_H / (TAG_SOLID[3] - TAG_SOLID[1])
ITEM_W = 172
ITEM_H = 100
ITEM_COLS = 3
ITEM_GAP_X = 10
ITEM_GAP_Y = 14
ITEM_ICON = 44
ITEM_TEXT_X = 50
ITEM_TEXT_RIGHT = 4
ITEM_NAME_FONT = 22
ITEM_HINT_FONT = 13


@dataclass(slots=True)
class HelpEntry:
    name: str
    desc: str
    eg: str


@dataclass(slots=True)
class HelpSection:
    title: str
    desc: str
    entries: list[HelpEntry]


def _load_sections_sync() -> list[HelpSection]:
    try:
        raw: object = json.loads(HELP_DATA.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        logger.warning(f"[PlanetUID] 帮助数据读取失败: {error}")
        return []
    if not isinstance(raw, Mapping):
        return []

    sections: list[HelpSection] = []
    for title, block in raw.items():
        if not isinstance(title, str) or not isinstance(block, Mapping):
            continue
        raw_entries = block.get("data")
        entries: list[HelpEntry] = []
        if isinstance(raw_entries, list):
            for entry in raw_entries:
                if isinstance(entry, Mapping):
                    entries.append(
                        HelpEntry(
                            name=text_field(entry, "name"),
                            desc=text_field(entry, "desc"),
                            eg=text_field(entry, "eg"),
                        )
                    )
        sections.append(
            HelpSection(
                title=title,
                desc=text_field(block, "desc"),
                entries=entries,
            )
        )
    return sections


@lru_cache(maxsize=None)
def _icon(name: str, size: int) -> Image.Image:
    path = ICON_PATH / f"{name}.png"
    return fit(read_rgba(path if path.exists() else ICON), size, size)


@lru_cache(maxsize=None)
def _tag_image() -> Image.Image:
    return fit(
        texture("tag.png"),
        round(TAG_SOURCE[0] * TAG_SCALE),
        round(TAG_SOURCE[1] * TAG_SCALE),
    )


def _draw_card(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    entry: HelpEntry,
    x: int,
    y: int,
) -> None:
    draw_card_base(img, draw, x, y)
    img.alpha_composite(_icon(entry.name, CARD_ICON), (x + 20, y + (CARD_H - CARD_ICON) // 2 - 1))

    text_x = x + CARD_TEXT_X
    max_w = CARD_W - CARD_TEXT_X - CARD_TEXT_RIGHT
    name_font = core_font(25, 620)
    hint_font = core_font(15, 460)
    draw.text((text_x, y + 46), clip(draw, entry.name, name_font, max_w), INK, name_font, "lm")
    hint = entry.eg or entry.desc
    draw.text((text_x, y + 82), clip(draw, hint, hint_font, max_w), INK_SOFT, hint_font, "lm")


def _draw_tag(img: Image.Image, draw: ImageDraw.ImageDraw, x: int, top: int, text: str) -> None:
    img.alpha_composite(_tag_image(), (x - round(TAG_SOLID[0] * TAG_SCALE), top - round(TAG_SOLID[1] * TAG_SCALE)))
    text_x = x + (TAG_SOLID[2] - TAG_SOLID[0]) * TAG_SCALE / 2
    draw.text((text_x, top + TAG_BAR_H / 2 + 1), text, GOLD_TEXT, core_font(TAG_FONT, 620), "mm")


def _draw_feature_item(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    entry: HelpEntry,
    x: int,
    y: int,
) -> None:
    img.alpha_composite(_icon(entry.name, ITEM_ICON), (x, y + (ITEM_H - ITEM_ICON) // 2))

    text_x = x + ITEM_TEXT_X
    max_w = ITEM_W - ITEM_TEXT_X - ITEM_TEXT_RIGHT
    name_font = core_font(ITEM_NAME_FONT, 620)
    hint_font = core_font(ITEM_HINT_FONT, 460)
    draw.text((text_x, y + ITEM_H // 2 - 14), clip(draw, entry.name, name_font, max_w), INK, name_font, "lm")
    hint = entry.eg or entry.desc
    draw.text((text_x, y + ITEM_H // 2 + 14), clip(draw, hint, hint_font, max_w), INK_SOFT, hint_font, "lm")


def _feature_bottom(section: HelpSection) -> int:
    count_rows = rows(len(section.entries), ITEM_COLS)
    return FEATURE_TOP + TAG_BAR_H + 20 + count_rows * ITEM_H + (count_rows - 1) * ITEM_GAP_Y


def _draw_featured(img: Image.Image, draw: ImageDraw.ImageDraw, section: HelpSection) -> None:
    _draw_tag(img, draw, FEATURE_LEFT, FEATURE_TOP, section.title)

    y = FEATURE_TOP + TAG_BAR_H + 20
    for row in range(rows(len(section.entries), ITEM_COLS)):
        chunk = section.entries[row * ITEM_COLS : (row + 1) * ITEM_COLS]
        for index, entry in enumerate(chunk):
            _draw_feature_item(img, draw, entry, FEATURE_LEFT + index * (ITEM_W + ITEM_GAP_X), y)
        y += ITEM_H + ITEM_GAP_Y


def _build_help_image(sections: list[HelpSection]) -> Image.Image:
    featured = sections[0] if sections else None
    rest = sections[1:]
    featured_bottom = _feature_bottom(featured) if featured is not None else 0
    content_top = max(BANNER_H + TOP_GAP, featured_bottom + 24)

    heights = [section_height(len(section.entries)) for section in rest]
    bottom = content_top + sum(height + SECTION_GAP for height in heights)
    if rest:
        bottom -= SECTION_GAP
    total = bottom + BOTTOM_PAD + FOOTER_H

    canvas = cover(texture("bg.png"), W, total)
    draw = ImageDraw.Draw(canvas)

    draw_banner(canvas)
    draw_brand(canvas, draw)
    if featured is not None:
        _draw_featured(canvas, draw, featured)
    draw_banner_deco(canvas, max(300, featured_bottom + 22))

    y = content_top
    for section, height in zip(rest, heights):
        draw_section_bar(canvas, draw, section.title, section.desc, y)
        y += BAR_H + BAR_GAP
        for index, entry in enumerate(section.entries):
            row, col = divmod(index, COLUMNS)
            _draw_card(canvas, draw, entry, PAD + col * (CARD_W + GAP_X), y + row * (CARD_H + GAP_Y))
        y += height - BAR_H - BAR_GAP + SECTION_GAP

    draw_footer(canvas, draw, total - FOOTER_H)
    return canvas.convert("RGB")


_lock = asyncio.Lock()
# 内容没变就直接复用，避免每次命令都重画
_cache: tuple[int, bytes] | None = None


def _help_stamp() -> int:
    try:
        return HELP_DATA.stat().st_mtime_ns
    except OSError:
        return 0


async def get_help() -> bytes | str:
    global _cache

    stamp = await asyncio.to_thread(_help_stamp)
    if _cache is not None and _cache[0] == stamp:
        return _cache[1]

    async with _lock:
        if _cache is not None and _cache[0] == stamp:
            return _cache[1]
        sections = await asyncio.to_thread(_load_sections_sync)
        image = await asyncio.to_thread(_build_help_image, sections)
        result = await convert_img(image)
        if isinstance(result, bytes):
            _cache = (stamp, result)
        return result
