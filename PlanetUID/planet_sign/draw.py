from __future__ import annotations

import asyncio

from PIL import Image, ImageDraw

from gsuid_core.utils.fonts.fonts import core_font
from gsuid_core.utils.image.convert import convert_img
from gsuid_core.utils.image.image_tools import get_pic

from .award import SignCard
from ..planet_card.ui import (
    INK,
    PAD,
    GOLD,
    INK_SOFT,
    W,
    px,
    clip,
    sized,
    veil_rect,
    draw_brand,
    page_background,
)

TOTAL_H = px(480)
TITLE_Y = px(108)
UID_Y = px(152)
PANEL_TOP = px(190)
PANEL_H = px(200)
PANEL_X = PAD
PANEL_W = W - PAD * 2
PANEL_R = px(28)
NOTE_Y = px(438)

ICON = px(136)
ICON_PAD = px(48)
COPY_GAP = px(44)

BORDER = (226, 211, 178)
PANEL_FILL = (255, 251, 238, 232)


def _tile(icon: Image.Image) -> Image.Image:
    canvas = Image.new("RGBA", (ICON, ICON), (0, 0, 0, 0))
    art = icon.convert("RGBA")
    scale = min(ICON / art.width, ICON / art.height)
    art = art.resize(
        (max(1, round(art.width * scale)), max(1, round(art.height * scale))),
        Image.Resampling.LANCZOS,
    )
    canvas.alpha_composite(art, ((ICON - art.width) // 2, (ICON - art.height) // 2))
    return canvas


def _draw_title(img: Image.Image, draw: ImageDraw.ImageDraw, title: str) -> None:
    font = core_font(px(46), 640)
    width = draw.textlength(title, font=font)
    star = sized("title_star.png", px(26), px(26))
    gap = px(18)
    draw.text((W / 2, TITLE_Y), title, INK, font, "mm")
    img.alpha_composite(star, (round(W / 2 - width / 2 - gap - star.width), round(TITLE_Y - star.height / 2)))
    img.alpha_composite(star, (round(W / 2 + width / 2 + gap), round(TITLE_Y - star.height / 2)))


def _draw_panel(img: Image.Image, draw: ImageDraw.ImageDraw, card: SignCard, icon: Image.Image) -> None:
    veil_rect(img, (PANEL_X, PANEL_TOP, PANEL_X + PANEL_W, PANEL_TOP + PANEL_H), PANEL_R, PANEL_FILL)
    draw.rounded_rectangle(
        (PANEL_X, PANEL_TOP, PANEL_X + PANEL_W - 1, PANEL_TOP + PANEL_H - 1),
        PANEL_R,
        outline=BORDER,
        width=px(2),
    )

    name = card.award.name
    count = f"×{card.award.cnt}"
    name_font = core_font(px(44), 640)
    count_font = core_font(px(34), 580)
    center = PANEL_TOP + PANEL_H // 2
    tile = _tile(icon)

    lead = ICON + COPY_GAP
    name = clip(draw, name, name_font, PANEL_W - ICON_PAD * 2 - lead)
    group_w = lead + max(
        draw.textlength(name, font=name_font),
        draw.textlength(count, font=count_font),
    )
    icon_x = round((W - group_w) / 2)
    img.alpha_composite(tile, (icon_x, center - ICON // 2))

    text_x = icon_x + lead
    draw.text((text_x, center - px(26)), name, INK, name_font, "lm")
    draw.text((text_x, center + px(38)), count, GOLD, count_font, "lm")


def _draw_note(draw: ImageDraw.ImageDraw, signed_days: int, missed: int) -> None:
    font = core_font(px(22), 520)
    segments = (
        ("本月已签 ", INK_SOFT),
        (str(signed_days), GOLD),
        (" 天  ·  漏签 ", INK_SOFT),
        (str(missed), GOLD),
        (" 次", INK_SOFT),
    )
    total = sum(draw.textlength(text, font=font) for text, _ in segments)
    x = (W - total) / 2
    for text, color in segments:
        draw.text((x, NOTE_Y), text, color, font, "lm")
        x += draw.textlength(text, font=font)


def _build(card: SignCard, icon: Image.Image) -> Image.Image:
    canvas = page_background(TOTAL_H)
    draw = ImageDraw.Draw(canvas)

    draw_brand(canvas, draw)
    _draw_title(canvas, draw, "今日已签到" if card.already else "签到成功")
    draw.text(
        (W / 2, UID_Y),
        f"UID {card.uid}",
        INK_SOFT,
        core_font(px(22), 520),
        "mm",
    )
    _draw_panel(canvas, draw, card, icon)
    _draw_note(draw, card.signed_days, card.missed)
    return canvas.convert("RGB")


async def draw_sign_card(card: SignCard) -> bytes:
    icon = await get_pic(card.award.icon)
    image = await asyncio.to_thread(_build, card, icon)
    return await convert_img(image)
