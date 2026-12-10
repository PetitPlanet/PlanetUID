from __future__ import annotations

import io
import asyncio

import httpx
from PIL import Image, ImageDraw

from gsuid_core.logger import logger
from gsuid_core.utils.fonts.fonts import core_font
from gsuid_core.utils.image.convert import convert_img

from .award import SignCard
from .prize_card import soft_shape, draw_four_star, draw_prize_card
from ..utils.const import GAME_NAME
from ..planet_card.ui import (
    INK,
    GOLD,
    INK_SOFT,
    px,
    clip,
    sized,
    veil_rect,
    draw_brand,
    page_background,
)

W = px(540)

TITLE_Y = px(108)
UID_Y = px(152)

CARD_W = px(285)
CARD_H = round(CARD_W * 95 / 70)
CARD_TOP = px(190)
CARD_X = (W - CARD_W) // 2

NAME_GAP = px(26)
NAME_H = px(58)
NAME_TOP = CARD_TOP + CARD_H + NAME_GAP
NAME_CY = NAME_TOP + NAME_H // 2

NOTE_GAP = px(28)
NOTE_Y = NAME_TOP + NAME_H + NOTE_GAP
TOTAL_H = NOTE_Y + px(44)

BORDER = (226, 211, 178)
PILL_FILL = (255, 251, 238, 236)
SHADOW = (96, 68, 34)


def _draw_title(img: Image.Image, draw: ImageDraw.ImageDraw, title: str) -> None:
    font = core_font(px(46), 640)
    width = draw.textlength(title, font=font)
    star = sized("title_star.png", px(26), px(26))
    gap = px(18)
    draw.text((W / 2, TITLE_Y), title, INK, font, "mm")
    img.alpha_composite(star, (round(W / 2 - width / 2 - gap - star.width), round(TITLE_Y - star.height / 2)))
    img.alpha_composite(star, (round(W / 2 + width / 2 + gap), round(TITLE_Y - star.height / 2)))


def _draw_card_glow(img: Image.Image) -> None:
    soft_shape(
        img,
        (CARD_X - px(60), CARD_TOP - px(26), CARD_X + CARD_W + px(60), CARD_TOP + CARD_H + px(26)),
        0,
        (255, 251, 236, 84),
        px(52),
        ellipse=True,
    )
    soft_shape(
        img,
        (CARD_X + px(8), CARD_TOP + px(16), CARD_X + CARD_W - px(8), CARD_TOP + CARD_H + px(22)),
        px(30),
        (*SHADOW, 52),
        px(22),
    )


def _draw_name(img: Image.Image, draw: ImageDraw.ImageDraw, name: str) -> None:
    font = core_font(px(34), 640)
    name = clip(draw, name, font, px(380))
    width = int(draw.textlength(name, font=font)) + px(72)
    x0 = round((W - width) / 2)
    x1 = x0 + width
    shadow = (x0 + px(4), NAME_TOP + px(8), x1 + px(4), NAME_TOP + NAME_H + px(8))
    soft_shape(img, shadow, NAME_H // 2, (*SHADOW, 46), px(12))
    veil_rect(img, (x0, NAME_TOP, x1, NAME_TOP + NAME_H), NAME_H // 2, PILL_FILL)
    draw.rounded_rectangle(
        (x0, NAME_TOP, x1 - 1, NAME_TOP + NAME_H - 1),
        NAME_H // 2,
        outline=BORDER,
        width=px(2),
    )
    draw.text((W / 2, NAME_CY), name, INK, font, "mm")

    star = sized("title_star.png", px(20), px(20))
    img.alpha_composite(star, (x0 - px(16) - star.width, NAME_CY - star.height // 2))
    img.alpha_composite(star, (x1 + px(16), NAME_CY - star.height // 2))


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


def _draw_decor(draw: ImageDraw.ImageDraw) -> None:
    draw_four_star(draw, CARD_X - px(30), CARD_TOP + px(66), px(9), (255, 250, 228, 195))
    draw_four_star(draw, CARD_X - px(18), CARD_TOP + px(22), px(5), (255, 250, 228, 150))
    draw_four_star(draw, CARD_X + CARD_W + px(30), CARD_TOP + px(126), px(7), (255, 250, 228, 170))
    draw_four_star(draw, CARD_X + CARD_W + px(16), CARD_TOP + px(78), px(5), (255, 250, 228, 140))


def _build(card: SignCard, icon: Image.Image | None) -> Image.Image:
    canvas = page_background(TOTAL_H, width=W)
    draw = ImageDraw.Draw(canvas)

    draw_brand(canvas, draw, width=W)
    _draw_title(canvas, draw, "今日已签到" if card.already else "签到成功")
    draw.text(
        (W / 2, UID_Y),
        f"UID {card.uid}",
        INK_SOFT,
        core_font(px(22), 520),
        "mm",
    )

    _draw_card_glow(canvas)
    draw_prize_card(
        canvas,
        draw,
        CARD_X,
        CARD_TOP,
        CARD_W,
        CARD_H,
        icon=icon,
        cnt=card.award.cnt,
        day=card.signed_days,
        active=True,
        claimed=card.already,
    )
    _draw_decor(draw)

    _draw_name(canvas, draw, card.award.name)
    _draw_note(draw, card.signed_days, card.missed)
    return canvas.convert("RGB")


async def _fetch_award_icon(url: str) -> Image.Image | None:
    if not url:
        return None
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            with Image.open(io.BytesIO(resp.content)) as img:
                return img.convert("RGBA")
    except (httpx.HTTPError, OSError) as exc:
        logger.debug(f"[{GAME_NAME}] [签到] 奖励图标下载失败: {exc}")
        return None


async def draw_sign_card(card: SignCard) -> bytes:
    icon = await _fetch_award_icon(card.award.icon)
    image = await asyncio.to_thread(_build, card, icon)
    return await convert_img(image)
