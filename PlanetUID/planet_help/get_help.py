import json
import math
import asyncio
from pathlib import Path
from functools import lru_cache
from dataclasses import dataclass
from collections.abc import Mapping

from PIL import Image, ImageDraw, ImageFont, ImageChops

from gsuid_core.logger import logger
from gsuid_core.utils.fonts.fonts import core_font
from gsuid_core.utils.image.convert import convert_img

from ..version import PlanetUID_version
from ..utils.const import PREFIX, PLUGIN_NAME
from ..utils.parse import bool_field, list_field, text_field

ROOT = Path(__file__).parent
ICON = Path(__file__).parent.parent.parent / "ICON.png"
HELP_DATA = ROOT / "help.json"
ICON_PATH = ROOT / "icon_path"
TEXTURE = ROOT / "texture2d"

W = 1000
PAD = 34
COLUMNS = 3
CARD_W = 300
CARD_H = 120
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
BOTTOM_PAD = 6

BRAND_ICON = 44
BRAND_FONT = 34
BRAND_GAP = 10
BRAND_TOP = 30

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
ITEM_NAME_FONT = 22
ITEM_HINT_FONT = 13

TITLE = PLUGIN_NAME

INK = (78, 60, 44)
INK_SOFT = (148, 124, 98)
GOLD_TEXT = (104, 72, 34)
PAPER_FALLBACK = (234, 226, 207)

_help_cache: tuple[int, bytes] | None = None
_help_lock = asyncio.Lock()


@dataclass(slots=True)
class HelpEntry:
    name: str
    desc: str
    eg: str
    need_admin: bool = False


@dataclass(slots=True)
class HelpSection:
    title: str
    desc: str
    entries: list[HelpEntry]


@lru_cache(maxsize=None)
def _font(size: int, weight: float) -> ImageFont.FreeTypeFont:
    return core_font(size, weight)


@lru_cache(maxsize=None)
def _texture(name: str) -> Image.Image:
    with Image.open(TEXTURE / name) as img:
        return img.convert("RGBA")


@lru_cache(maxsize=None)
def _icon(name: str, size: int) -> Image.Image:
    path = ICON_PATH / f"{name}.png"
    with Image.open(path if path.exists() else ICON) as img:
        return _fit(img.convert("RGBA"), size, size)


@lru_cache(maxsize=None)
def _brand_badge() -> Image.Image:
    with Image.open(ICON) as img:
        return _fit(img.convert("RGBA"), BRAND_ICON, BRAND_ICON)


def _load_sections_sync() -> list[HelpSection]:
    try:
        raw: object = json.loads(HELP_DATA.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        logger.warning(f"[{PLUGIN_NAME}] 读取帮助配置失败: {error}")
        return []
    if not isinstance(raw, Mapping):
        return []
    sections: list[HelpSection] = []
    for title, block in raw.items():
        if not isinstance(title, str) or not isinstance(block, Mapping):
            continue
        entries = [
            HelpEntry(
                name=text_field(entry, "name"),
                desc=text_field(entry, "desc"),
                eg=text_field(entry, "eg"),
                need_admin=bool_field(entry, "need_admin"),
            )
            for entry in list_field(block, "data")
            if isinstance(entry, Mapping)
        ]
        sections.append(
            HelpSection(
                title=title,
                desc=text_field(block, "desc"),
                entries=entries,
            )
        )
    return sections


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
def _slice(name: str, width: int, height: int) -> Image.Image:
    """固定尺寸的贴图切片：缩放结果按 (贴图名, 宽, 高) 缓存。"""
    return _fit(_texture(name), width, height)


def _clip(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> str:
    """超出宽度时截断并加省略号：二分找最长的可容纳前缀。"""
    if draw.textlength(text, font=font) <= max_width:
        return text
    low, high = 0, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if draw.textlength(f"{text[:middle]}…", font=font) <= max_width:
            low = middle
        else:
            high = middle - 1
    return f"{text[:low]}…" if low else "…"


def _draw_pill(draw: ImageDraw.ImageDraw, right: int, y: int, text: str) -> None:
    font = _font(13, 540)
    width = int(draw.textlength(text, font=font)) + 26
    height = 26
    x = right - width
    draw.rounded_rectangle(
        (x, y, right, y + height),
        radius=height // 2,
        fill=(255, 251, 238),
        outline=(214, 194, 160),
        width=2,
    )
    draw.text((x + width / 2, y + height / 2 + 1), text, INK_SOFT, font, "mm")


def _star(size: int, alpha: int) -> Image.Image:
    star = _slice("star.png", size, size).copy()
    mask = Image.new("L", star.size, max(0, min(255, alpha)))
    star.putalpha(ImageChops.multiply(star.getchannel("A"), mask))
    return star


def _soft_star(size: int, alpha: int) -> Image.Image:
    source = _texture("star4.png")
    star = _slice("star4.png", size, round(size * source.height / source.width)).copy()
    mask = Image.new("L", star.size, max(0, min(255, alpha)))
    star.putalpha(ImageChops.multiply(star.getchannel("A"), mask))
    return star


@lru_cache(maxsize=None)
def _banner_layer() -> Image.Image:
    banner = _cover(_texture("banner.png"), W, round(W * 1080 / 1920))
    banner = banner.crop((0, BANNER_TOP_CROP, W, BANNER_TOP_CROP + BANNER_H))
    height = banner.height

    fade_h = 110
    mask = Image.new("L", banner.size, 255)
    md = ImageDraw.Draw(mask)
    for row in range(height - fade_h, height):
        alpha = int(255 * (1 - (row - (height - fade_h)) / fade_h) ** 1.4)
        md.line([(0, row), (W, row)], fill=alpha)
    banner.putalpha(ImageChops.multiply(banner.getchannel("A"), mask))
    return banner


def _draw_banner(img: Image.Image) -> None:
    banner = _banner_layer()
    height = banner.height
    img.alpha_composite(banner, (0, 0))

    tail = 44
    page = img.getpixel((W // 2, height + 24))
    paper = page[:3] if isinstance(page, tuple) else PAPER_FALLBACK
    veil = Image.new("RGBA", (W, tail), (0, 0, 0, 0))
    vd = ImageDraw.Draw(veil)
    for row in range(tail):
        vd.line([(0, row), (W, row)], fill=(paper[0], paper[1], paper[2], int(255 * (row / tail) ** 0.8)))
    img.alpha_composite(veil, (0, height - tail))


def _draw_banner_deco(img: Image.Image, featured: HelpSection | None, featured_bottom: int) -> None:
    top = max(300, featured_bottom + 22)
    if top + 116 <= BANNER_H:
        img.alpha_composite(_soft_star(116, 190), (556, top))
        img.alpha_composite(_soft_star(84, 160), (884, top + 36))
        img.alpha_composite(_star(18, 130), (952, top - 12))
        img.alpha_composite(_star(14, 115), (714, top + 72))
        img.alpha_composite(_star(12, 105), (400, top + 36))
        return

    # 基础服务排到第 2 行且右侧留白时，将装饰星顺移到第 2 行右侧空位
    if featured is None or _rows(len(featured.entries), ITEM_COLS) != 2:
        return
    used_cols = len(featured.entries) - ITEM_COLS
    if used_cols == 1:
        row_top = FEATURE_TOP + TAG_BAR_H + 20 + ITEM_H + ITEM_GAP_Y
        img.alpha_composite(_soft_star(110, 190), (674, row_top + 4))
        img.alpha_composite(_soft_star(82, 160), (878, row_top + 32))
        img.alpha_composite(_star(18, 130), (950, row_top - 10))
        img.alpha_composite(_star(14, 115), (812, row_top + 78))
        img.alpha_composite(_star(12, 105), (620, row_top + 44))
    elif used_cols == 2:
        row_top = FEATURE_TOP + TAG_BAR_H + 20 + ITEM_H + ITEM_GAP_Y
        img.alpha_composite(_soft_star(92, 185), (846, row_top + 14))
        img.alpha_composite(_star(18, 130), (948, row_top - 6))
        img.alpha_composite(_star(14, 115), (804, row_top + 78))


def _draw_brand(img: Image.Image, draw: ImageDraw.ImageDraw) -> None:
    font = _font(BRAND_FONT, 620)
    right = W - PAD
    text_x = right - draw.textlength(TITLE, font=font)
    draw.text((text_x, BRAND_TOP + BRAND_ICON // 2), TITLE, INK, font, "lm")
    img.alpha_composite(_brand_badge(), (round(text_x - BRAND_ICON - BRAND_GAP), BRAND_TOP))
    _draw_pill(draw, right, BRAND_TOP + BRAND_ICON + 4, f"v{PlanetUID_version}")


def _draw_section(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    section: HelpSection,
    y: int,
) -> None:
    img.alpha_composite(_slice("cag.png", W - 2 * PAD, BAR_H), (PAD, y))

    draw.text((PAD + 30, y + BAR_H / 2 + 1), section.title, GOLD_TEXT, _font(26, 640), "lm")
    if section.desc:
        draw.text(
            (W - PAD - 30, y + BAR_H / 2 + 1),
            section.desc,
            (126, 96, 52),
            _font(15, 480),
            "rm",
        )


def _command_text(raw: str) -> str:
    if PREFIX and raw and not raw.startswith(PREFIX):
        return f"{PREFIX}{raw}"
    return raw


def _draw_admin_badge(draw: ImageDraw.ImageDraw, right: int, y: int) -> None:
    font = _font(11, 580)
    text = "管理员"
    width = int(draw.textlength(text, font=font)) + 14
    height = 20
    x = right - width
    draw.rounded_rectangle(
        (x, y, right, y + height),
        radius=height // 2,
        fill=(255, 244, 214),
        outline=(214, 174, 108),
        width=1,
    )
    draw.text((x + width / 2, y + height / 2), text, GOLD_TEXT, font, "mm")


def _draw_card(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    entry: HelpEntry,
    x: int,
    y: int,
) -> None:
    draw.rounded_rectangle((x + 4, y + 6, x + CARD_W - 4, y + CARD_H + 2), 14, fill=(203, 184, 150))
    img.alpha_composite(_slice("item_card.png", CARD_W, CARD_H), (x, y))
    img.alpha_composite(_icon(entry.name, 62), (x + 20, y + (CARD_H - 62) // 2 - 1))

    if entry.need_admin:
        _draw_admin_badge(draw, x + CARD_W - 14, y + 12)

    text_x = x + 100
    max_w = CARD_W - 112
    name_font = _font(25, 620)
    hint_font = _font(15, 460)
    title = _command_text(entry.name)
    draw.text((text_x, y + 46), _clip(draw, title, name_font, max_w), INK, name_font, "lm")
    hint = _command_text(entry.eg) if entry.eg else entry.desc
    draw.text((text_x, y + 82), _clip(draw, hint, hint_font, max_w), INK_SOFT, hint_font, "lm")


def _draw_tag(img: Image.Image, draw: ImageDraw.ImageDraw, x: int, top: int, text: str) -> None:
    tag = _slice("tag.png", round(TAG_SOURCE[0] * TAG_SCALE), round(TAG_SOURCE[1] * TAG_SCALE))
    img.alpha_composite(tag, (x - round(TAG_SOLID[0] * TAG_SCALE), top - round(TAG_SOLID[1] * TAG_SCALE)))
    text_x = x + (TAG_SOLID[2] - TAG_SOLID[0]) * TAG_SCALE / 2
    draw.text((text_x, top + TAG_BAR_H / 2 + 1), text, GOLD_TEXT, _font(TAG_FONT, 620), "mm")


def _draw_feature_item(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    entry: HelpEntry,
    x: int,
    y: int,
) -> None:
    img.alpha_composite(_icon(entry.name, ITEM_ICON), (x, y + (ITEM_H - ITEM_ICON) // 2))

    text_x = x + ITEM_TEXT_X
    max_w = ITEM_W - ITEM_TEXT_X - 4
    name_font = _font(ITEM_NAME_FONT, 620)
    hint_font = _font(ITEM_HINT_FONT, 460)
    title = _command_text(entry.name)
    draw.text((text_x, y + ITEM_H // 2 - 14), _clip(draw, title, name_font, max_w), INK, name_font, "lm")
    hint = _command_text(entry.eg) if entry.eg else entry.desc
    draw.text((text_x, y + ITEM_H // 2 + 14), _clip(draw, hint, hint_font, max_w), INK_SOFT, hint_font, "lm")


def _rows(count: int, columns: int) -> int:
    return max(1, math.ceil(count / columns))


def _feature_bottom(section: HelpSection) -> int:
    rows = _rows(len(section.entries), ITEM_COLS)
    return FEATURE_TOP + TAG_BAR_H + 20 + rows * ITEM_H + (rows - 1) * ITEM_GAP_Y


def _draw_featured(img: Image.Image, draw: ImageDraw.ImageDraw, section: HelpSection) -> None:
    _draw_tag(img, draw, FEATURE_LEFT, FEATURE_TOP, section.title)

    y = FEATURE_TOP + TAG_BAR_H + 20
    for row in range(_rows(len(section.entries), ITEM_COLS)):
        chunk = section.entries[row * ITEM_COLS : (row + 1) * ITEM_COLS]
        for index, entry in enumerate(chunk):
            _draw_feature_item(img, draw, entry, FEATURE_LEFT + index * (ITEM_W + ITEM_GAP_X), y)
        y += ITEM_H + ITEM_GAP_Y


def _draw_footer(img: Image.Image, draw: ImageDraw.ImageDraw, top: int) -> None:
    source = _texture("footer.png")
    width = round(W * FOOTER_STRETCH)
    height = round(source.height * width / source.width * FOOTER_SQUASH)
    img.alpha_composite(_slice("footer.png", width, height).crop((0, 0, W, FOOTER_H)), (0, top))

    img.alpha_composite(_star(26, 120), (212, top + 106))
    img.alpha_composite(_star(16, 90), (766, top + 132))

    draw.text(
        (W / 2, top + 112),
        "PlanetUID  ·  居谷地，见繁星",
        (226, 210, 186),
        _font(24, 560),
        "mm",
    )
    draw.text(
        (W / 2, top + 148),
        "POWERED BY GSCORE",
        (168, 148, 124),
        _font(13, 500),
        "mm",
    )


def _layout(rest: list[HelpSection], top: int) -> tuple[list[tuple[HelpSection, int]], int]:
    placed: list[tuple[HelpSection, int]] = []
    y = top
    for section in rest:
        placed.append((section, y))
        rows = _rows(len(section.entries), COLUMNS)
        y += BAR_H + BAR_GAP + rows * CARD_H + (rows - 1) * GAP_Y + SECTION_GAP
    return placed, (y - SECTION_GAP if placed else y)


def _build_help_image(sections: list[HelpSection]) -> Image.Image:
    featured = sections[0] if sections else None
    featured_bottom = _feature_bottom(featured) if featured is not None else 0
    content_top = max(BANNER_H + TOP_GAP, featured_bottom + 24)
    placed, content_bottom = _layout(sections[1:], content_top)

    total = content_bottom + BOTTOM_PAD + FOOTER_H
    canvas = _cover(_texture("bg.png"), W, total)
    draw = ImageDraw.Draw(canvas)

    _draw_banner(canvas)
    _draw_brand(canvas, draw)
    if featured is not None:
        _draw_featured(canvas, draw, featured)
    _draw_banner_deco(canvas, featured, featured_bottom)

    for section, y in placed:
        _draw_section(canvas, draw, section, y)
        card_top = y + BAR_H + BAR_GAP
        for index, entry in enumerate(section.entries):
            row, col = divmod(index, COLUMNS)
            _draw_card(canvas, draw, entry, PAD + col * (CARD_W + GAP_X), card_top + row * (CARD_H + GAP_Y))

    _draw_footer(canvas, draw, total - FOOTER_H)
    return canvas.convert("RGB")


def _help_signature() -> int:
    try:
        return HELP_DATA.stat().st_mtime_ns
    except OSError:
        return 0


async def get_help() -> bytes | str:
    global _help_cache
    async with _help_lock:
        signature = _help_signature()
        if _help_cache is not None and _help_cache[0] == signature:
            return _help_cache[1]
        sections = await asyncio.to_thread(_load_sections_sync)
        image = await asyncio.to_thread(_build_help_image, sections)
        payload = await convert_img(image)
        if isinstance(payload, bytes):
            _help_cache = (signature, payload)
        return payload
