import asyncio
from typing import Any
from datetime import datetime, timezone, timedelta

from PIL import Image, ImageDraw

from gsuid_core.utils.fonts.fonts import core_font
from gsuid_core.utils.image.convert import convert_img

from .market import ROOT
from ..planet_card.ui import (
    INK,
    PAD,
    GOLD,
    CREAM,
    FOOTER_H,
    INK_SOFT,
    W,
    fit,
    clip,
    draw_brand,
    draw_footer,
    page_background,
)

LOW = (102, 129, 62)
HIGH = (190, 108, 40)
ROW = 188
CN = timezone(timedelta(hours=8))


def _quote(draw: ImageDraw.ImageDraw, x: int, y: int, quote: dict | None, color: tuple[int, int, int]) -> None:
    if not quote:
        draw.text((x, y), "暂无报价", INK_SOFT, core_font(24), "mm")
        return
    price = str(quote["price"])
    font = core_font(48, 690)
    left = x - draw.textlength(price, font=font) / 2 - 21
    draw.ellipse((left, y - 60, left + 31, y - 29), (255, 222, 122), GOLD, 3)
    draw.ellipse((left + 7, y - 53, left + 24, y - 36), outline=GOLD, width=2)
    draw.text((left + 42, y - 46), price, color, font, "lm")
    draw.text((x, y + 5), f"UID: {quote['uid']}", INK_SOFT, core_font(24, 560), "mm")
    if code := quote.get("code"):
        draw.text((x, y + 44), f"星空码  {code}", INK, core_font(23), "mm")


def _build(data: dict[str, Any]) -> Image.Image:
    crops = {item_id: crop for item_id, crop in data["crops"].items() if crop.get("min") or crop.get("max")}
    bottom = 254 + ROW * len(crops)
    image = page_background(bottom + 88 + FOOTER_H)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((PAD, 44, W - PAD, bottom), 54, CREAM)
    draw.rounded_rectangle((PAD, 44, W - PAD, 168), 54, (96, 80, 59))
    draw.rectangle((PAD, 112, W - PAD, 168), (96, 80, 59))
    draw.text((PAD + 36, 91), "好星友市集 · 菜市看板", CREAM, core_font(38), "lm")
    draw_brand(image, draw, width=W - PAD, top=72, on_dark=True)
    updated = datetime.fromtimestamp(data["updatedAt"], CN)
    refresh = datetime.fromtimestamp(data["refreshEndTime"], CN)
    draw.text(
        (PAD + 38, 138),
        f"最近采集  {updated:%H:%M}      下次刷新  {refresh:%H:%M}",
        (238, 218, 174),
        core_font(22),
        "lm",
    )
    for x, title, color in [(226, "最低价", LOW), (W // 2, "作物", INK), (W - 226, "最高价", HIGH)]:
        draw.text((x, 208), title, color, core_font(29), "mm")

    for index, (item_id, crop) in enumerate(crops.items()):
        y = 328 + index * ROW
        draw.rounded_rectangle((PAD + 18, y - 84, W - PAD - 18, y + 84), 40, (239, 235, 212))
        for x in (382, W - 382):
            for start in range(y - 62, y + 58, 15):
                draw.line((x, start, x, start + 7), (218, 208, 169), 2)
        _quote(draw, 226, y, crop.get("min"), LOW)
        _quote(draw, W - 226, y, crop.get("max"), HIGH)
        name_y = y
        if item_id.isdigit():
            try:
                with Image.open(ROOT / "icons" / f"{item_id}.png") as source:
                    icon = fit(source.convert("RGBA"), 86, 86)
                draw.ellipse((W // 2 - 49, y - 69, W // 2 + 49, y + 29), (229, 219, 179))
                image.alpha_composite(icon, (W // 2 - 43, y - 63))
                name_y += 50
            except OSError:
                pass
        font = core_font(29)
        draw.text((W // 2, name_y), clip(draw, crop["name"], font, 218), INK, font, "mm")
    draw.text((W // 2, bottom + 42), "菜价每日 12:00、20:00 刷新 · 仅展示本期已采集报价", INK, core_font(22), "mm")
    draw_footer(image, draw, bottom + 88)
    return image.convert("RGB")


async def draw_market(data: dict[str, Any]) -> bytes:
    return await convert_img(await asyncio.to_thread(_build, data))
