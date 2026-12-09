from __future__ import annotations

from pathlib import Path
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter

from gsuid_core.utils.fonts.fonts import core_font

TEXTURE = Path(__file__).parent / "texture2d"

BASE_W = 176
ICON_BASE = 104
ICON_TOP = 22
CNT_Y = 148
DAY_Y = 206
DOT_SIZE = 34

AMOUNT_DEFAULT = (138, 126, 108)
AMOUNT_ACTIVE = (128, 92, 34)
AMOUNT_RECEIVED = (246, 242, 228)
DATE_DEFAULT = (118, 108, 94)
DATE_ACTIVE = (82, 58, 28)
DATE_RECEIVED = (242, 238, 224)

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


def draw_claim_badge(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    r: float,
) -> None:
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 251, 236))
    draw.ellipse((cx - r + 3, cy - r + 3, cx + r - 3, cy + r - 3), fill=(124, 179, 66))
    pts = [(cx - r * 0.44, cy + r * 0.02), (cx - r * 0.08, cy + r * 0.36), (cx + r * 0.46, cy - r * 0.36)]
    draw.line(pts, fill=(255, 253, 242), width=max(3, round(r * 0.30)), joint="curve")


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
    card_tex = texture("card_active.png" if active else "card_default.png")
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

    cnt_color = AMOUNT_RECEIVED if received else (AMOUNT_ACTIVE if active else AMOUNT_DEFAULT)
    cnt_font = core_font(round(22 * ratio), 640 if active else 580)
    draw.text((x + width / 2, y + round(CNT_Y * ratio)), f"×{cnt}", cnt_color, cnt_font, "mm")

    day_color = DATE_RECEIVED if received else (DATE_ACTIVE if active else DATE_DEFAULT)
    day_font = core_font(round(23 * ratio), 620 if active else 540)
    draw.text((x + width / 2, y + round(DAY_Y * ratio)), f"第{day}天", day_color, day_font, "mm")

    if show_dot:
        dot = round(DOT_SIZE * ratio)
        img.alpha_composite(
            fit(texture("red_dot.png"), dot, dot),
            (x + width - dot + round(8 * ratio), y - round(8 * ratio)),
        )

    if claimed:
        badge_r = round(17 * ratio)
        draw_claim_badge(
            draw,
            x + width - round(12 * ratio),
            y + round(12 * ratio),
            badge_r,
        )
