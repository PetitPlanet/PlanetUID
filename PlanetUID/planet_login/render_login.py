"""扫码登录卡片渲染：官方绘本弹窗风格，暖米星纹纸面 + 手绘奶油弹窗。"""

from __future__ import annotations

import asyncio
from pathlib import Path
from functools import cache

import qrcode
from PIL import Image, ImageDraw, ImageChops, ImageFilter
from PIL.ImageFont import FreeTypeFont
from qrcode.constants import ERROR_CORRECT_M
from qrcode.image.pil import PilImage

from gsuid_core.utils.fonts.fonts import core_font
from gsuid_core.utils.image.convert import convert_img

from ..version import PlanetUID_version
from ..utils.const import SLOGAN, GAME_NAME
from ..utils.resource.RESOURCE_PATH import PLUGIN_ROOT

TEXTURE = Path(__file__).parent / "texture2d"
ICON_PATH = PLUGIN_ROOT / "ICON.png"

W = 960
H = 960
FOOTER_H = 136

PAPER_BASE = (237, 230, 211)
QR_PAPER = (255, 253, 246)
QR_BORDER = (224, 212, 186)
DASH_COLOR = (212, 198, 170)

INK = (76, 58, 40)
INK_SOFT = (126, 110, 92)
INK_MUTED = (156, 140, 120)
GOLD = (214, 158, 42)
BADGE_FILL = (244, 206, 98)
WARN_INK = (176, 92, 44)
WHITE = (255, 253, 247)

QR_FG = (92, 68, 44)
QR_BG = (255, 253, 246)

DISCLAIMER_LINES = (
    "免责声明：您将通过扫码完成获取米游社sk以及ck。",
    "我方仅提供米游社查询及相关游戏内容服务，",
    "若您的账号封禁、被盗等处罚与我方无关。",
    "害怕风险请勿扫码~",
)


@cache
def _read_rgba(path: Path) -> Image.Image:
    with Image.open(path) as img:
        return img.convert("RGBA")


def _optional(name: str) -> Image.Image | None:
    path = TEXTURE / name
    return _read_rgba(path) if path.exists() else None


def _fit(img: Image.Image, width: int, height: int) -> Image.Image:
    return img.resize((width, height), Image.Resampling.LANCZOS)


def _contain(img: Image.Image, max_w: int, max_h: int) -> Image.Image:
    scale = min(max_w / img.width, max_h / img.height)
    size = (max(1, round(img.width * scale)), max(1, round(img.height * scale)))
    return img.resize(size, Image.Resampling.LANCZOS)


def _cover(img: Image.Image, width: int, height: int) -> Image.Image:
    scale = max(width / img.width, height / img.height)
    size = (max(1, round(img.width * scale)), max(1, round(img.height * scale)))
    resized = img.resize(size, Image.Resampling.LANCZOS)
    left = (size[0] - width) // 2
    top = (size[1] - height) // 2
    return resized.crop((left, top, left + width, top + height))


def _circle_icon(pic: Image.Image, size: int, ring: int = 0, ring_fill: tuple[int, int, int] = WHITE) -> Image.Image:
    total = size + ring * 2
    canvas = Image.new("RGBA", (total, total), (0, 0, 0, 0))
    if ring > 0:
        ImageDraw.Draw(canvas).ellipse((0, 0, total - 1, total - 1), fill=ring_fill)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    avatar = _cover(pic.convert("RGBA"), size, size)
    avatar.putalpha(ImageChops.multiply(avatar.getchannel("A"), mask))
    canvas.alpha_composite(avatar, (ring, ring))
    return canvas


def _draw_centered(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    segments: tuple[tuple[str, tuple[int, int, int], FreeTypeFont], ...],
) -> None:
    widths = [draw.textlength(text, font=font) for text, _, font in segments]
    x = cx - sum(widths) / 2
    for (text, color, font), seg_w in zip(segments, widths, strict=True):
        draw.text((x, cy), text, color, font, "lm")
        x += seg_w


def _draw_left(
    draw: ImageDraw.ImageDraw,
    x: float,
    cy: float,
    segments: tuple[tuple[str, tuple[int, int, int], FreeTypeFont], ...],
) -> None:
    cur_x = x
    for text, color, font in segments:
        draw.text((cur_x, cy), text, color, font, "lm")
        cur_x += draw.textlength(text, font=font)


def _make_qr_image(url: str, size: int) -> Image.Image:
    qr = qrcode.QRCode(box_size=12, border=2, error_correction=ERROR_CORRECT_M)
    qr.add_data(url)
    qr.make(fit=True)
    raw = qr.make_image(image_factory=PilImage, fill_color=QR_FG, back_color=QR_BG)
    return raw.get_image().convert("RGBA").resize((size, size), Image.Resampling.NEAREST)


def _draw_background(canvas: Image.Image) -> None:
    bg = _optional("bg.jpg")
    if bg is not None:
        canvas.alpha_composite(_cover(bg, W, H), (0, 0))

    star4 = _optional("star4.png")
    if star4 is not None:
        for size, angle, alpha, sx, sy in (
            (84, -12, 165, 534, 40),
            (58, 16, 130, 862, 686),
            (66, -18, 120, 26, 694),
        ):
            shaped = _fit(star4, size, size).rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
            mask = Image.new("L", shaped.size, alpha)
            shaped.putalpha(ImageChops.multiply(shaped.getchannel("A"), mask))
            canvas.alpha_composite(shaped, (sx, sy))


def _draw_header(canvas: Image.Image) -> None:
    draw = ImageDraw.Draw(canvas)

    tag = _optional("title_tag.png")
    tag_x, tag_y, tag_w = 24, 14, 376
    if tag is not None:
        tag_h = round(tag.height * tag_w / tag.width)
        canvas.alpha_composite(_fit(tag, tag_w, tag_h), (tag_x, tag_y))
        title_cx = tag_x + tag_w * 0.50
        title_cy = tag_y + tag_h * 0.49
    else:
        draw.rounded_rectangle((40, 44, 344, 108), 32, fill=BADGE_FILL)
        title_cx, title_cy = 192, 76
    draw.text((title_cx, title_cy), "米游社扫码登录", INK, core_font(26, 680), "mm")

    right = W - 44
    brand_font = core_font(34, 700)
    icon_size = 42
    top_y = 34
    text_x = right - draw.textlength("PlanetUID", font=brand_font)
    draw.text((text_x, top_y + icon_size // 2), "PlanetUID", INK, brand_font, "lm")

    if ICON_PATH.exists():
        icon_img = _circle_icon(_read_rgba(ICON_PATH), icon_size - 4, ring=2, ring_fill=(232, 168, 72))
        canvas.alpha_composite(icon_img, (round(text_x - icon_size - 12), top_y))

    ver_font = core_font(15, 540)
    ver_text = f"v{PlanetUID_version}"
    ver_w = int(draw.textlength(ver_text, font=ver_font)) + 26
    ver_y = top_y + icon_size + 8
    draw.rounded_rectangle(
        (right - ver_w, ver_y, right, ver_y + 26),
        13,
        fill=(252, 248, 236),
        outline=(212, 200, 176),
        width=2,
    )
    draw.text((right - ver_w / 2, ver_y + 13), ver_text, INK_SOFT, ver_font, "mm")


def _draw_main_panel(canvas: Image.Image, url: str) -> int:
    px, py = 40, 148
    pw, ph = W - px * 2, 528

    shadow_pad = 24
    shadow_raw = Image.new("RGBA", (pw + shadow_pad * 2, ph + shadow_pad * 2), (0, 0, 0, 0))
    ImageDraw.Draw(shadow_raw).rounded_rectangle(
        (shadow_pad + 6, shadow_pad + 6, shadow_pad + pw - 6, shadow_pad + ph - 6),
        34,
        fill=(96, 78, 52, 28),
    )
    canvas.alpha_composite(
        shadow_raw.filter(ImageFilter.GaussianBlur(radius=10)),
        (px - shadow_pad, py + 8 - shadow_pad),
    )

    panel = _optional("modal_panel.png")
    if panel is not None:
        canvas.alpha_composite(_fit(panel, pw, ph), (px, py))
    else:
        ImageDraw.Draw(canvas).rounded_rectangle(
            (px, py, px + pw, py + ph),
            34,
            fill=(248, 244, 230),
            outline=(92, 84, 72),
            width=4,
        )

    draw = ImageDraw.Draw(canvas)

    split_x = px + 412
    y = py + 42
    while y < py + ph - 44:
        draw.line((split_x, y, split_x, min(y + 9, py + ph - 44)), fill=DASH_COLOR, width=2)
        y += 18

    left_cx = px + (split_x - px) / 2
    qr_size = 290
    qr_pad = 18
    frame_size = qr_size + qr_pad * 2
    frame_x = round(left_cx - frame_size / 2)
    frame_y = py + 58

    draw.rounded_rectangle(
        (frame_x, frame_y, frame_x + frame_size, frame_y + frame_size),
        24,
        fill=QR_PAPER,
        outline=QR_BORDER,
        width=2,
    )
    canvas.alpha_composite(_make_qr_image(url, qr_size), (frame_x + qr_pad, frame_y + qr_pad))

    hint_y = frame_y + frame_size + 36
    hint_regular = core_font(16, 500)
    hint_bold = core_font(16, 640)
    _draw_centered(
        draw,
        left_cx,
        hint_y,
        (
            ("有效期约 ", INK_SOFT, hint_regular),
            ("3 分钟", GOLD, hint_bold),
            ("  ·  请勿分享他人", INK_SOFT, hint_regular),
        ),
    )
    draw.text(
        (left_cx, hint_y + 30),
        f"{SLOGAN}  ·  PETIT PLANET",
        INK_MUTED,
        core_font(13, 500),
        "mm",
    )

    right_left = split_x + 34
    right_cx = split_x + (px + pw - split_x) / 2

    yunguo = _optional("yunguo.png")
    if yunguo is not None:
        yg_img = _contain(yunguo, 266, 256)
        canvas.alpha_composite(yg_img, (round(right_cx - yg_img.width / 2), py + 24))

    step_font = core_font(18, 500)
    step_strong = core_font(18, 650)
    num_font = core_font(14, 700)

    steps: tuple[tuple[str, tuple[tuple[str, tuple[int, int, int], FreeTypeFont], ...]], ...] = (
        (
            "1",
            (
                ("打开 ", INK_SOFT, step_font),
                ("米游社 App", INK, step_strong),
                (" 扫一扫二维码", INK_SOFT, step_font),
            ),
        ),
        (
            "2",
            (
                ("在手机端点击 ", INK_SOFT, step_font),
                ("确认授权登录", INK, step_strong),
            ),
        ),
        (
            "3",
            (
                ("登录后自动绑定 ", INK_SOFT, step_font),
                (GAME_NAME, INK, step_strong),
            ),
        ),
    )

    sy = py + 324
    for num, segs in steps:
        draw.ellipse((right_left, sy - 13, right_left + 26, sy + 13), fill=BADGE_FILL)
        draw.text((right_left + 13, sy), num, INK, num_font, "mm")
        _draw_left(draw, right_left + 38, sy, segs)
        sy += 52

    return py + ph


def _draw_disclaimer(canvas: Image.Image, panel_bottom: int) -> None:
    draw = ImageDraw.Draw(canvas)
    cx = W / 2
    footer_top = H - FOOTER_H
    line_step = 23
    total_h = max(0, len(DISCLAIMER_LINES) - 1) * line_step
    start_y = panel_bottom + (footer_top - panel_bottom - total_h) / 2 + 2

    disc_font = core_font(15, 480)
    disc_bold = core_font(15, 630)
    last_idx = len(DISCLAIMER_LINES) - 1

    dy = start_y
    for idx, raw_line in enumerate(DISCLAIMER_LINES):
        if idx == 0 and raw_line.startswith("免责声明："):
            _draw_centered(
                draw,
                cx,
                dy,
                (
                    ("免责声明：", INK, disc_bold),
                    (raw_line.removeprefix("免责声明："), INK_SOFT, disc_font),
                ),
            )
        elif idx == last_idx:
            draw.text((cx, dy + 2), raw_line, WARN_INK, disc_bold, "mm")
        else:
            draw.text((cx, dy), raw_line, INK_SOFT, disc_font, "mm")
        dy += line_step


def _draw_footer(canvas: Image.Image) -> None:
    draw = ImageDraw.Draw(canvas)
    footer_top = H - FOOTER_H

    footer_src = _optional("footer.png")
    if footer_src is not None:
        scaled_h = round(footer_src.height * W / footer_src.width)
        footer_img = _fit(footer_src, W, max(FOOTER_H, scaled_h)).crop((0, 0, W, FOOTER_H))
        canvas.alpha_composite(footer_img, (0, footer_top))
    else:
        draw.rectangle((0, footer_top, W, H), fill=(62, 52, 42, 255))

    center = footer_top + FOOTER_H / 2 + 12
    star_src = _optional("footer_star.png")
    if star_src is not None:
        for size, alpha, sx, sy in (
            (26, 125, 198, round(center - 20)),
            (16, 95, 742, round(center + 2)),
        ):
            shaped = _fit(star_src, size, size)
            mask = Image.new("L", shaped.size, alpha)
            shaped.putalpha(ImageChops.multiply(shaped.getchannel("A"), mask))
            canvas.alpha_composite(shaped, (sx, sy))

    draw.text(
        (W / 2, center - 16),
        f"PlanetUID  ·  {SLOGAN}",
        (226, 210, 186),
        core_font(23, 560),
        "mm",
    )
    draw.text(
        (W / 2, center + 16),
        "POWERED BY GSCORE",
        (168, 148, 124),
        core_font(12, 500),
        "mm",
    )


def _build_login_card(url: str) -> Image.Image:
    canvas = Image.new("RGBA", (W, H), (*PAPER_BASE, 255))
    _draw_background(canvas)
    _draw_header(canvas)
    panel_bottom = _draw_main_panel(canvas, url)
    _draw_disclaimer(canvas, panel_bottom)
    _draw_footer(canvas)
    return canvas.convert("RGB")


async def render_login_card(url: str) -> bytes:
    image = await asyncio.to_thread(_build_login_card, url)
    return await convert_img(image)


__all__ = ["render_login_card"]
