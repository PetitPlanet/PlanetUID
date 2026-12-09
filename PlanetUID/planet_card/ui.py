import math
from pathlib import Path
from functools import lru_cache

from PIL import Image, ImageDraw, ImageChops

from gsuid_core.utils.fonts.fonts import core_font

from ..version import PlanetUID_version

HERE = Path(__file__).parent
ICON = HERE.parent.parent / "ICON.png"
TEXTURE = HERE / "texture2d"

W = 1000
PAD = 34
DESIGN = 750
SCALE = W / DESIGN

FOOTER_H = 150
FOOTER_TEXT_DROP = 8
PAGE_TOP_H = 800
PAGE_TILE_H = 929
BOTTOM_PAD = 16
TOP_GAP = 75

# 右上角 logo
BRAND_ICON = 44
BRAND_FONT = 34
BRAND_GAP = 10
BRAND_TOP = 10

TITLE = "PlanetUID"

INK = (90, 70, 50)
INK_SOFT = (144, 132, 111)
GOLD = (210, 164, 54)
CREAM = (248, 245, 226)
TRACK = (243, 234, 199)
VEIL = (255, 255, 255, 78)
VEIL_STRONG = (255, 255, 255, 175)


def px(value: float) -> int:
    return round(value * SCALE)


@lru_cache(maxsize=None)
def read_rgba(path: Path) -> Image.Image:
    with Image.open(path) as img:
        return img.convert("RGBA")


@lru_cache(maxsize=None)
def texture(name: str) -> Image.Image:
    return read_rgba(TEXTURE / name)


def fit(img: Image.Image, width: int, height: int) -> Image.Image:
    return img.resize((width, height), Image.Resampling.LANCZOS)


@lru_cache(maxsize=None)
def sized(name: str, width: int, height: int) -> Image.Image:
    return fit(texture(name), width, height)


def optional_texture(name: str) -> Image.Image | None:
    path = TEXTURE / name
    if not path.exists():
        return None
    return read_rgba(path)


def cover(img: Image.Image, width: int, height: int) -> Image.Image:
    scale = max(width / img.width, height / img.height)
    size = (round(img.width * scale), round(img.height * scale))
    resized = img.resize(size, Image.Resampling.LANCZOS)
    left = (size[0] - width) // 2
    top = (size[1] - height) // 2
    return resized.crop((left, top, left + width, top + height))


def fade_bottom(img: Image.Image, keep: float = 0.62) -> Image.Image:
    mask = Image.new("L", (img.width, img.height), 255)
    draw = ImageDraw.Draw(mask)
    start = round(img.height * keep)
    span = max(1, img.height - start)
    for y in range(start, img.height):
        draw.line((0, y, img.width, y), fill=round(255 * (1 - (y - start) / span)))
    faded = img.copy()
    faded.putalpha(ImageChops.multiply(img.getchannel("A"), mask))
    return faded


def page_background(height: int, top_bg: Image.Image | None = None, width: int = W) -> Image.Image:
    """官方名片页底"""
    canvas = Image.new("RGBA", (width, height), (224, 209, 158, 255))
    tile = sized("page_repeat.png", width, round(PAGE_TILE_H * width / W))
    y = 0
    while y < height:
        slice_h = min(tile.height, height - y)
        canvas.alpha_composite(tile.crop((0, 0, width, slice_h)), (0, y))
        y += slice_h
    top_h = round(PAGE_TOP_H * width / W)
    top = fit(top_bg, width, top_h) if top_bg is not None else sized("page_top.png", width, top_h)
    canvas.alpha_composite(fade_bottom(top), (0, 0))
    return canvas


@lru_cache(maxsize=None)
def footer_image() -> Image.Image:
    source = texture("footer.png")
    height = round(source.height * W / source.width)
    if height < FOOTER_H:
        width = round(source.width * FOOTER_H / source.height)
        left = (width - W) // 2
        return fit(source, width, FOOTER_H).crop((left, 0, left + W, FOOTER_H))
    return fit(source, W, height).crop((0, 0, W, FOOTER_H))


@lru_cache(maxsize=None)
def brand_icon() -> Image.Image:
    return fit(read_rgba(ICON), BRAND_ICON, BRAND_ICON)


@lru_cache(maxsize=None)
def star(size: int, alpha: int) -> Image.Image:
    shaped = fit(texture("star.png"), size, size)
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


def circle_avatar(pic: Image.Image, size: int, ring: int = 0, ring_fill: tuple[int, int, int] = CREAM) -> Image.Image:
    """圆形头像"""
    total = size + ring * 2
    canvas = Image.new("RGBA", (total, total), (0, 0, 0, 0))
    if ring:
        ImageDraw.Draw(canvas).ellipse((0, 0, total - 1, total - 1), fill=ring_fill)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    avatar = cover(pic.convert("RGBA"), size, size)
    avatar.putalpha(ImageChops.multiply(avatar.getchannel("A"), mask))
    canvas.alpha_composite(avatar, (ring, ring))
    return canvas


def veil_rect(
    img: Image.Image,
    box: tuple[int, int, int, int],
    radius: int,
    fill: tuple[int, int, int, int],
) -> None:
    """半透明圆角块。"""
    x0, y0, x1, y1 = box
    width, height = x1 - x0, y1 - y0
    if width <= 0 or height <= 0:
        return
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle((0, 0, width - 1, height - 1), radius, fill=fill)
    img.alpha_composite(layer, (x0, y0))


def ring_chart(
    percent: float,
    size: int,
    thickness: int,
    radius: float,
    *,
    color: tuple[int, int, int] = GOLD,
    track: tuple[int, int, int] = TRACK,
    supersample: int = 3,
) -> Image.Image:
    """环形进度"""
    s = supersample
    side = size * s
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    band = thickness * s
    outer = (radius + thickness / 2) * s
    center = side / 2
    box = (center - outer, center - outer, center + outer, center + outer)
    draw.arc(box, 0, 359.99, fill=track, width=band)

    sweep = max(0.0, min(percent, 100.0)) / 100 * 360
    if sweep > 0:
        start = -90.0
        draw.arc(box, start, start + sweep, fill=color, width=band)
        cap = band / 2
        cap_r = radius * s
        for angle in (start, start + sweep):
            rad = math.radians(angle)
            cx = center + cap_r * math.cos(rad)
            cy = center + cap_r * math.sin(rad)
            draw.ellipse((cx - cap, cy - cap, cx + cap, cy + cap), fill=color)
    return canvas.resize((size, size), Image.Resampling.LANCZOS)


def draw_brand(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    width: int = W,
    *,
    top: int = BRAND_TOP,
    on_dark: bool = False,
) -> None:
    font = core_font(BRAND_FONT, 620)
    right = width - PAD
    text_x = right - draw.textlength(TITLE, font=font)
    center_y = top + BRAND_ICON // 2
    if on_dark:
        draw.text((text_x, center_y + 2), TITLE, (18, 40, 76, 130), font, "lm")
        draw.text((text_x, center_y), TITLE, (255, 252, 240, 250), font, "lm")
    else:
        draw.text((text_x, center_y), TITLE, INK, font, "lm")
    img.alpha_composite(brand_icon(), (round(text_x - BRAND_ICON - BRAND_GAP), top))

    badge = f"v{PlanetUID_version}"
    badge_font = core_font(12, 540)
    badge_w = int(draw.textlength(badge, font=badge_font)) + 22
    badge_top = top + BRAND_ICON + 2
    draw.rounded_rectangle(
        (right - badge_w, badge_top, right, badge_top + 22),
        11,
        fill=(255, 251, 238, 248 if on_dark else 255),
        outline=(214, 194, 160, 255),
        width=2,
    )
    draw.text((right - badge_w / 2, badge_top + 12), badge, INK_SOFT, badge_font, "mm")


def draw_footer(img: Image.Image, draw: ImageDraw.ImageDraw, top: int) -> None:
    img.alpha_composite(footer_image(), (0, top))
    center = top + FOOTER_H / 2 + FOOTER_TEXT_DROP
    img.alpha_composite(star(26, 120), (212, round(center - 24)))
    img.alpha_composite(star(16, 90), (766, round(center + 2)))

    draw.text(
        (W / 2, center - 18),
        "PlanetUID  ·  居谷地，见繁星",
        (226, 210, 186),
        core_font(24, 560),
        "mm",
    )
    draw.text(
        (W / 2, center + 18),
        "POWERED BY GSCORE & MORTALCAT",
        (168, 148, 124),
        core_font(13, 500),
        "mm",
    )
