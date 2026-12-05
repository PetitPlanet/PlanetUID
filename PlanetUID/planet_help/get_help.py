import json
import math
import asyncio
from pathlib import Path
from functools import lru_cache
from dataclasses import dataclass
from collections.abc import Mapping

from PIL import Image, ImageDraw, ImageChops

from gsuid_core.logger import logger
from gsuid_core.utils.fonts.fonts import core_font
from gsuid_core.utils.image.convert import convert_img

from ..version import PlanetUID_version
from ..utils.parse import text_field

ROOT = Path(__file__).parent
ICON = ROOT.parent.parent / "ICON.png"
HELP_DATA = ROOT / "help.json"
ICON_PATH = ROOT / "icon_path"
TEXTURE = ROOT / "texture2d"

W = 1000
PAD = 34
COLUMNS = 3
CARD_W = 300
CARD_H = 120
CARD_ICON = 62
CARD_TEXT_X = 100
CARD_TEXT_RIGHT = 12
GAP_X = 15
GAP_Y = 14
BAR_H = 50
BAR_GAP = 20
SECTION_GAP = 30
FOOTER_H = 190
FOOTER_SQUASH = 0.55
FOOTER_STRETCH = 1.5
BANNER_H = 458
BANNER_TOP_CROP = 53
TOP_GAP = 8
BOTTOM_PAD = 26

# 右上角logo
BRAND_ICON = 44
BRAND_FONT = 34
BRAND_GAP = 10
BRAND_TOP = 30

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

TITLE = "PlanetUID"

INK = (78, 60, 44)
INK_SOFT = (148, 124, 98)
GOLD_TEXT = (104, 72, 34)
PAPER_FALLBACK = (247, 243, 232)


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
def _read_rgba(path: Path) -> Image.Image:
    with Image.open(path) as img:
        return img.convert("RGBA")


@lru_cache(maxsize=None)
def _texture(name: str) -> Image.Image:
    return _read_rgba(TEXTURE / name)


def _cover(img: Image.Image, width: int, height: int) -> Image.Image:
    scale = max(width / img.width, height / img.height)
    size = (round(img.width * scale), round(img.height * scale))
    resized = img.resize(size, Image.Resampling.LANCZOS)
    left = (size[0] - width) // 2
    top = (size[1] - height) // 2
    return resized.crop((left, top, left + width, top + height))


def _fit(img: Image.Image, width: int, height: int) -> Image.Image:
    return img.resize((width, height), Image.Resampling.LANCZOS)


@lru_cache(maxsize=None)
def _bar_image() -> Image.Image:
    return _fit(_texture("cag.png"), W - 2 * PAD, BAR_H)


@lru_cache(maxsize=None)
def _card_image() -> Image.Image:
    return _fit(_texture("item_card.png"), CARD_W, CARD_H)


@lru_cache(maxsize=None)
def _tag_image() -> Image.Image:
    return _fit(
        _texture("tag.png"),
        round(TAG_SOURCE[0] * TAG_SCALE),
        round(TAG_SOURCE[1] * TAG_SCALE),
    )


@lru_cache(maxsize=None)
def _footer_image() -> Image.Image:
    source = _texture("footer.png")
    width = round(W * FOOTER_STRETCH)
    height = round(source.height * width / source.width * FOOTER_SQUASH)
    return _fit(source, width, height).crop((0, 0, W, FOOTER_H))


@lru_cache(maxsize=None)
def _banner_cover() -> Image.Image:
    source = _texture("banner.png")
    return _cover(source, W, round(W * source.height / source.width))


@lru_cache(maxsize=None)
def _brand_icon() -> Image.Image:
    return _fit(_read_rgba(ICON), BRAND_ICON, BRAND_ICON)


@lru_cache(maxsize=None)
def _icon(name: str, size: int) -> Image.Image:
    path = ICON_PATH / f"{name}.png"
    return _fit(_read_rgba(path if path.exists() else ICON), size, size)


@lru_cache(maxsize=None)
def _star(size: int, alpha: int) -> Image.Image:
    star = _fit(_texture("star.png"), size, size)
    mask = Image.new("L", star.size, max(0, min(255, alpha)))
    star.putalpha(ImageChops.multiply(star.getchannel("A"), mask))
    return star


@lru_cache(maxsize=None)
def _soft_star(size: int, alpha: int) -> Image.Image:
    source = _texture("star4.png")
    star = _fit(source, size, round(size * source.height / source.width))
    mask = Image.new("L", star.size, max(0, min(255, alpha)))
    star.putalpha(ImageChops.multiply(star.getchannel("A"), mask))
    return star


def _clip(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> str:
    if draw.textlength(text, font=font) <= max_width:
        return text
    low, high = 0, len(text)
    while low < high:
        mid = (low + high + 1) // 2
        if draw.textlength(f"{text[:mid]}…", font=font) <= max_width:
            low = mid
        else:
            high = mid - 1
    return f"{text[:low]}…" if low else "…"


def _draw_pill(draw: ImageDraw.ImageDraw, right: int, y: int, text: str) -> None:
    font = core_font(13, 540)
    width = int(draw.textlength(text, font=font)) + 26
    height = 26
    draw.rounded_rectangle(
        (right - width, y, right, y + height),
        radius=height // 2,
        fill=(255, 251, 238),
        outline=(214, 194, 160),
        width=2,
    )
    draw.text((right - width / 2, y + height / 2 + 1), text, INK_SOFT, font, "mm")


def _draw_banner(img: Image.Image) -> None:
    banner = _banner_cover().crop((0, BANNER_TOP_CROP, W, BANNER_TOP_CROP + BANNER_H))
    height = banner.height

    fade_h = 110
    mask = Image.new("L", banner.size, 255)
    md = ImageDraw.Draw(mask)
    for row in range(height - fade_h, height):
        alpha = int(255 * (1 - (row - (height - fade_h)) / fade_h) ** 1.4)
        md.line([(0, row), (W, row)], fill=alpha)
    banner.putalpha(ImageChops.multiply(banner.getchannel("A"), mask))
    img.alpha_composite(banner, (0, 0))

    tail = 44
    page = img.getpixel((W // 2, height + 24))
    paper = (page[0], page[1], page[2]) if isinstance(page, tuple) else PAPER_FALLBACK
    veil = Image.new("RGBA", (W, tail), (0, 0, 0, 0))
    vd = ImageDraw.Draw(veil)
    for row in range(tail):
        vd.line(
            [(0, row), (W, row)],
            fill=(paper[0], paper[1], paper[2], int(255 * (row / tail) ** 0.8)),
        )
    img.alpha_composite(veil, (0, height - tail))


def _draw_banner_deco(img: Image.Image, top: int) -> None:
    if top + 116 > BANNER_H:
        return
    img.alpha_composite(_soft_star(116, 190), (556, top))
    img.alpha_composite(_soft_star(84, 160), (884, top + 36))
    img.alpha_composite(_star(18, 130), (952, top - 12))
    img.alpha_composite(_star(14, 115), (714, top + 72))
    img.alpha_composite(_star(12, 105), (400, top + 36))


def _draw_brand(img: Image.Image, draw: ImageDraw.ImageDraw) -> None:
    font = core_font(BRAND_FONT, 620)
    right = W - PAD
    text_x = right - draw.textlength(TITLE, font=font)
    draw.text((text_x, BRAND_TOP + BRAND_ICON // 2), TITLE, INK, font, "lm")
    img.alpha_composite(_brand_icon(), (round(text_x - BRAND_ICON - BRAND_GAP), BRAND_TOP))
    _draw_pill(draw, right, BRAND_TOP + BRAND_ICON + 4, f"v{PlanetUID_version}")


def _draw_section(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    section: HelpSection,
    y: int,
) -> None:
    img.alpha_composite(_bar_image(), (PAD, y))
    draw.text((PAD + 30, y + BAR_H / 2 + 1), section.title, GOLD_TEXT, core_font(26, 640), "lm")
    if section.desc:
        draw.text(
            (W - PAD - 30, y + BAR_H / 2 + 1),
            section.desc,
            (126, 96, 52),
            core_font(15, 480),
            "rm",
        )


def _draw_card(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    entry: HelpEntry,
    x: int,
    y: int,
) -> None:
    draw.rounded_rectangle((x + 4, y + 6, x + CARD_W - 4, y + CARD_H + 2), 14, fill=(203, 184, 150))
    img.alpha_composite(_card_image(), (x, y))
    img.alpha_composite(_icon(entry.name, CARD_ICON), (x + 20, y + (CARD_H - CARD_ICON) // 2 - 1))

    text_x = x + CARD_TEXT_X
    max_w = CARD_W - CARD_TEXT_X - CARD_TEXT_RIGHT
    name_font = core_font(25, 620)
    hint_font = core_font(15, 460)
    draw.text((text_x, y + 46), _clip(draw, entry.name, name_font, max_w), INK, name_font, "lm")
    hint = entry.eg or entry.desc
    draw.text((text_x, y + 82), _clip(draw, hint, hint_font, max_w), INK_SOFT, hint_font, "lm")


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
    draw.text((text_x, y + ITEM_H // 2 - 14), _clip(draw, entry.name, name_font, max_w), INK, name_font, "lm")
    hint = entry.eg or entry.desc
    draw.text((text_x, y + ITEM_H // 2 + 14), _clip(draw, hint, hint_font, max_w), INK_SOFT, hint_font, "lm")


def _rows(count: int, columns: int) -> int:
    return max(1, math.ceil(count / columns))


def _feature_rows(section: HelpSection) -> int:
    return _rows(len(section.entries), ITEM_COLS)


def _card_rows(section: HelpSection) -> int:
    return _rows(len(section.entries), COLUMNS)


def _feature_bottom(section: HelpSection) -> int:
    rows = _feature_rows(section)
    return FEATURE_TOP + TAG_BAR_H + 20 + rows * ITEM_H + (rows - 1) * ITEM_GAP_Y


def _draw_featured(img: Image.Image, draw: ImageDraw.ImageDraw, section: HelpSection) -> None:
    _draw_tag(img, draw, FEATURE_LEFT, FEATURE_TOP, section.title)

    y = FEATURE_TOP + TAG_BAR_H + 20
    for row in range(_feature_rows(section)):
        chunk = section.entries[row * ITEM_COLS : (row + 1) * ITEM_COLS]
        for index, entry in enumerate(chunk):
            _draw_feature_item(img, draw, entry, FEATURE_LEFT + index * (ITEM_W + ITEM_GAP_X), y)
        y += ITEM_H + ITEM_GAP_Y


def _draw_footer(img: Image.Image, draw: ImageDraw.ImageDraw, top: int) -> None:
    img.alpha_composite(_footer_image(), (0, top))
    img.alpha_composite(_star(26, 120), (212, top + 106))
    img.alpha_composite(_star(16, 90), (766, top + 132))

    draw.text(
        (W / 2, top + 112),
        "PlanetUID  ·  居谷地，见繁星",
        (226, 210, 186),
        core_font(24, 560),
        "mm",
    )
    draw.text(
        (W / 2, top + 148),
        "POWERED BY GSCORE & MORTALCAT",
        (168, 148, 124),
        core_font(13, 500),
        "mm",
    )


def _section_height(section: HelpSection) -> int:
    """分组条 + 卡片区，不含分组之间的间距。"""
    rows = _card_rows(section)
    return BAR_H + BAR_GAP + rows * CARD_H + (rows - 1) * GAP_Y


def _build_help_image(sections: list[HelpSection]) -> Image.Image:
    featured = sections[0] if sections else None
    rest = sections[1:]
    featured_bottom = _feature_bottom(featured) if featured is not None else 0
    content_top = max(BANNER_H + TOP_GAP, featured_bottom + 24)

    bottom = content_top + sum(_section_height(section) + SECTION_GAP for section in rest)
    if rest:
        bottom -= SECTION_GAP
    total = bottom + BOTTOM_PAD + FOOTER_H

    canvas = _cover(_texture("bg.png"), W, total)
    draw = ImageDraw.Draw(canvas)

    _draw_banner(canvas)
    _draw_brand(canvas, draw)
    if featured is not None:
        _draw_featured(canvas, draw, featured)
    _draw_banner_deco(canvas, max(300, featured_bottom + 22))

    y = content_top
    for section in rest:
        _draw_section(canvas, draw, section, y)
        y += BAR_H + BAR_GAP
        for index, entry in enumerate(section.entries):
            row, col = divmod(index, COLUMNS)
            _draw_card(canvas, draw, entry, PAD + col * (CARD_W + GAP_X), y + row * (CARD_H + GAP_Y))
        rows = _card_rows(section)
        y += rows * CARD_H + (rows - 1) * GAP_Y + SECTION_GAP

    _draw_footer(canvas, draw, total - FOOTER_H)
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
