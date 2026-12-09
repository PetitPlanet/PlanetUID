from __future__ import annotations

from pathlib import Path
from functools import lru_cache

from PIL import Image, ImageDraw, ImageChops, ImageFilter

from gsuid_core.utils.fonts.fonts import core_font

TEXTURE = Path(__file__).parent / "texture2d"

BASE_W = 176
ICON_BASE = 104
ICON_TOP = 22
CNT_Y = 148
DAY_Y = 206
DOT_SIZE = 34
CHECK_SIZE = 42

AMOUNT_DEFAULT = (138, 126, 108)
AMOUNT_ACTIVE = (128, 92, 34)
AMOUNT_RECEIVED = (246, 242, 228)
DATE_DEFAULT = (118, 108, 94)
DATE_ACTIVE = (82, 58, 28)
DATE_RECEIVED = (242, 238, 224)
CHECK_GREEN = (124, 179, 66)

STAR_FILL = (255, 248, 212, 200)


@lru_cache(maxsize=None)
def texture(name: str) -> Image.Image:
    with Image.open(TEXTURE / name) as img:
        return img.convert("RGBA")


def optional_texture(name: str) -> Image.Image | None:
    path = TEXTURE / name
    if not path.exists():
        return None
    return texture(name)


def _threshold(cut: int) -> list[int]:
    return [255 if value >= cut else 0 for value in range(256)]


@lru_cache(maxsize=None)
def check_tile() -> Image.Image | None:
    src = optional_texture("card_received.png")
    if src is None:
        return None
    _, green, blue, alpha = src.split()
    greener = ImageChops.subtract(green, blue).point(_threshold(45))
    bright = green.point(_threshold(90))
    opaque = alpha.point(_threshold(180))
    mask = ImageChops.multiply(ImageChops.multiply(greener, bright), opaque)
    box = mask.getbbox()
    if box is None:
        return None
    tile = src.crop(box)
    tile.putalpha(ImageChops.multiply(alpha.crop(box), mask.crop(box)))
    return tile


def fit(img: Image.Image, width: int, height: int) -> Image.Image:
    return img.resize((max(1, width), max(1, height)), Image.Resampling.LANCZOS)


def contain(img: Image.Image, box_size: int) -> Image.Image:
    canvas = Image.new("RGBA", (box_size, box_size), (0, 0, 0, 0))
    scale = min(box_size / max(1, img.width), box_size / max(1, img.height))
    nw = max(1, round(img.width * scale))
    nh = max(1, round(img.height * scale))
    art = img.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas.alpha_composite(art, ((box_size - nw) // 2, (box_size - nh) // 2))
    return canvas


def draw_four_star(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    r: float,
    fill: tuple[int, int, int, int] = STAR_FILL,
) -> None:
    inner = r * 0.28
    pts = [
        (cx, cy - r),
        (cx + inner, cy - inner),
        (cx + r, cy),
        (cx + inner, cy + inner),
        (cx, cy + r),
        (cx - inner, cy + inner),
        (cx - r, cy),
        (cx - inner, cy - inner),
    ]
    draw.polygon(pts, fill=fill)


def soft_shape(
    canvas: Image.Image,
    box: tuple[int, int, int, int],
    radius: int,
    fill: tuple[int, int, int, int],
    blur: float,
    ellipse: bool = False,
) -> None:
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    painter = ImageDraw.Draw(layer)
    if ellipse:
        painter.ellipse(box, fill=fill)
    else:
        painter.rounded_rectangle(box, radius, fill=fill)
    canvas.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur)))


def _corner_badge(x: int, y: int, width: int, ratio: float, size: int) -> tuple[int, int, int]:
    d = round(size * ratio)
    return x + width - d + round(8 * ratio), y - round(8 * ratio), d


def _draw_check(img: Image.Image, draw: ImageDraw.ImageDraw, left: int, top: int, d: int) -> None:
    radius = d / 2
    cx, cy = left + radius, top + radius
    draw.ellipse(
        (left, top, left + d, top + d),
        fill=(255, 253, 244, 255),
        outline=CHECK_GREEN,
        width=max(2, round(d * 0.07)),
    )
    tile = check_tile()
    if tile is None:
        draw.line(
            [
                (cx - d * 0.2, cy),
                (cx - d * 0.05, cy + d * 0.16),
                (cx + d * 0.2, cy - d * 0.15),
            ],
            fill=CHECK_GREEN,
            width=max(2, round(d * 0.1)),
            joint="curve",
        )
        return
    tw = max(1, round(d * 0.6))
    th = max(1, round(tile.height * tw / tile.width))
    art = tile.resize((tw, th), Image.Resampling.LANCZOS)
    img.alpha_composite(art, (round(cx - tw / 2), round(cy - th / 2)))


def draw_prize_card(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    width: int,
    height: int,
    *,
    icon: Image.Image | None,
    cnt: int,
    day: int,
    received: bool = False,
    active: bool = False,
    show_dot: bool = False,
    claimed: bool = False,
) -> None:
    ratio = width / BASE_W
    bright = active or claimed
    card_tex = texture("card_active.png" if bright else "card_default.png")
    img.alpha_composite(fit(card_tex, width, height), (x, y))

    if icon is not None:
        icon_size = round(ICON_BASE * ratio)
        art = contain(icon, icon_size)
        if received:
            art.putalpha(Image.eval(art.getchannel("A"), lambda v: round(v * 0.42)))
        img.alpha_composite(art, (x + (width - icon_size) // 2, y + round(ICON_TOP * ratio)))

    if received:
        recv = fit(texture("card_received.png"), width, height)
        recv.putalpha(Image.eval(recv.getchannel("A"), lambda v: round(v * 0.80)))
        img.alpha_composite(recv, (x, y))

    cnt_color = AMOUNT_RECEIVED if received else (AMOUNT_ACTIVE if bright else AMOUNT_DEFAULT)
    cnt_font = core_font(round(22 * ratio), 640 if bright else 580)
    draw.text((x + width / 2, y + round(CNT_Y * ratio)), f"×{cnt}", cnt_color, cnt_font, "mm")

    day_color = DATE_RECEIVED if received else (DATE_ACTIVE if bright else DATE_DEFAULT)
    day_font = core_font(round(23 * ratio), 620 if bright else 540)
    draw.text((x + width / 2, y + round(DAY_Y * ratio)), f"第{day}天", day_color, day_font, "mm")

    if show_dot:
        left, top, d = _corner_badge(x, y, width, ratio, DOT_SIZE)
        img.alpha_composite(fit(texture("red_dot.png"), d, d), (left, top))
    elif claimed:
        left, top, d = _corner_badge(x, y, width, ratio, CHECK_SIZE)
        _draw_check(img, draw, left, top, d)
