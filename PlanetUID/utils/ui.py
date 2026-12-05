import math
from pathlib import Path
from functools import lru_cache

from PIL import Image, ImageDraw, ImageChops

from gsuid_core.utils.fonts.fonts import core_font

from ..version import PlanetUID_version

ROOT = Path(__file__).parent.parent
ICON = ROOT.parent / "ICON.png"
ICON_PATH = ROOT / "planet_help" / "icon_path"
TEXTURE = ROOT / "planet_help" / "texture2d"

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
BOTTOM_PAD = 26

# 右上角logo
BRAND_ICON = 44
BRAND_FONT = 34
BRAND_GAP = 10
BRAND_TOP = 30

TITLE = "PlanetUID"

INK = (78, 60, 44)
INK_SOFT = (148, 124, 98)
GOLD_TEXT = (104, 72, 34)
PAPER_FALLBACK = (247, 243, 232)


@lru_cache(maxsize=None)
def read_rgba(path: Path) -> Image.Image:
    with Image.open(path) as img:
        return img.convert("RGBA")


@lru_cache(maxsize=None)
def texture(name: str) -> Image.Image:
    return read_rgba(TEXTURE / name)


def cover(img: Image.Image, width: int, height: int) -> Image.Image:
    scale = max(width / img.width, height / img.height)
    size = (round(img.width * scale), round(img.height * scale))
    resized = img.resize(size, Image.Resampling.LANCZOS)
    left = (size[0] - width) // 2
    top = (size[1] - height) // 2
    return resized.crop((left, top, left + width, top + height))


def fit(img: Image.Image, width: int, height: int) -> Image.Image:
    return img.resize((width, height), Image.Resampling.LANCZOS)


@lru_cache(maxsize=None)
def bar_image() -> Image.Image:
    return fit(texture("cag.png"), W - 2 * PAD, BAR_H)


@lru_cache(maxsize=None)
def card_image() -> Image.Image:
    return fit(texture("item_card.png"), CARD_W, CARD_H)


@lru_cache(maxsize=None)
def footer_image() -> Image.Image:
    source = texture("footer.png")
    width = round(W * FOOTER_STRETCH)
    height = round(source.height * width / source.width * FOOTER_SQUASH)
    return fit(source, width, height).crop((0, 0, W, FOOTER_H))


@lru_cache(maxsize=None)
def banner_cover() -> Image.Image:
    source = texture("banner.png")
    return cover(source, W, round(W * source.height / source.width))


@lru_cache(maxsize=None)
def brand_icon() -> Image.Image:
    return fit(read_rgba(ICON), BRAND_ICON, BRAND_ICON)


@lru_cache(maxsize=None)
def star(size: int, alpha: int) -> Image.Image:
    shaped = fit(texture("star.png"), size, size)
    mask = Image.new("L", shaped.size, max(0, min(255, alpha)))
    shaped.putalpha(ImageChops.multiply(shaped.getchannel("A"), mask))
    return shaped


@lru_cache(maxsize=None)
def soft_star(size: int, alpha: int) -> Image.Image:
    source = texture("star4.png")
    shaped = fit(source, size, round(size * source.height / source.width))
    mask = Image.new("L", shaped.size, max(0, min(255, alpha)))
    shaped.putalpha(ImageChops.multiply(shaped.getchannel("A"), mask))
    return shaped


def clip(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> str:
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


def rows(count: int, columns: int) -> int:
    return max(1, math.ceil(count / columns))


def section_height(count: int, columns: int = COLUMNS) -> int:
    """分组条 + 卡片区，不含分组之间的间距。"""
    count_rows = rows(count, columns)
    return BAR_H + BAR_GAP + count_rows * CARD_H + (count_rows - 1) * GAP_Y


def draw_pill(draw: ImageDraw.ImageDraw, right: int, y: int, text: str) -> None:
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


def draw_card_base(img: Image.Image, draw: ImageDraw.ImageDraw, x: int, y: int) -> None:
    draw.rounded_rectangle((x + 4, y + 6, x + CARD_W - 4, y + CARD_H + 2), 14, fill=(203, 184, 150))
    img.alpha_composite(card_image(), (x, y))


def draw_section_bar(img: Image.Image, draw: ImageDraw.ImageDraw, title: str, desc: str, y: int) -> None:
    img.alpha_composite(bar_image(), (PAD, y))
    draw.text((PAD + 30, y + BAR_H / 2 + 1), title, GOLD_TEXT, core_font(26, 640), "lm")
    if desc:
        draw.text((W - PAD - 30, y + BAR_H / 2 + 1), desc, (126, 96, 52), core_font(15, 480), "rm")


def draw_banner(img: Image.Image) -> None:
    banner = banner_cover().crop((0, BANNER_TOP_CROP, W, BANNER_TOP_CROP + BANNER_H))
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


def draw_banner_deco(img: Image.Image, top: int) -> None:
    if top + 116 > BANNER_H:
        return
    img.alpha_composite(soft_star(116, 190), (556, top))
    img.alpha_composite(soft_star(84, 160), (884, top + 36))
    img.alpha_composite(star(18, 130), (952, top - 12))
    img.alpha_composite(star(14, 115), (714, top + 72))
    img.alpha_composite(star(12, 105), (400, top + 36))


def draw_brand(img: Image.Image, draw: ImageDraw.ImageDraw) -> None:
    font = core_font(BRAND_FONT, 620)
    right = W - PAD
    text_x = right - draw.textlength(TITLE, font=font)
    draw.text((text_x, BRAND_TOP + BRAND_ICON // 2), TITLE, INK, font, "lm")
    img.alpha_composite(brand_icon(), (round(text_x - BRAND_ICON - BRAND_GAP), BRAND_TOP))
    draw_pill(draw, right, BRAND_TOP + BRAND_ICON + 4, f"v{PlanetUID_version}")


def draw_footer(img: Image.Image, draw: ImageDraw.ImageDraw, top: int) -> None:
    img.alpha_composite(footer_image(), (0, top))
    img.alpha_composite(star(26, 120), (212, top + 106))
    img.alpha_composite(star(16, 90), (766, top + 132))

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
