from __future__ import annotations

import io
import math
import asyncio
from pathlib import Path
from functools import lru_cache

import httpx
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from gsuid_core.logger import logger
from gsuid_core.utils.fonts.fonts import core_font
from gsuid_core.utils.image.convert import convert_img

from .record import SignRecord
from ..version import PlanetUID_version
from ..planet_card.ui import (
    BRAND_FONT,
    BRAND_GAP,
    BRAND_ICON,
    TITLE,
    brand_icon,
    sized as card_sized,
)

TEXTURE = Path(__file__).parent / "texture2d"

# 满宽无缝布局（W = 1000，无左右硬边框，5 列网格完美适配 30/31 天月度奖励）
W = 1000
PAD_X = 32
COLS = 5
CARD_GAP_X = 14
CARD_GAP_Y = 18
# (1000 - 32*2 - 14*4) / 5 = 176
CARD_W = (W - PAD_X * 2 - CARD_GAP_X * (COLS - 1)) // COLS  # 176
CARD_H = round(CARD_W * 95 / 70)  # 239，保持官方卡片 70:95 原比例
ICON_SIZE = 104

# 色板：星海蓝顶栏 + 温润奶油星空纸面 + 烘焙木褐与蜂蜜金
CREAM = (241, 237, 217)
CREAM_PILL = (253, 250, 237)
PILL_BORDER = (218, 203, 168)
TRACK_BG = (224, 214, 186)
DIVIDER = (218, 210, 184)
FOOTER_BG = (232, 226, 200)

INK = (90, 70, 50)
INK_SOFT = (138, 124, 104)
GOLD = (212, 158, 42)
GREEN = (124, 179, 66)
AMOUNT_DEFAULT = (138, 126, 108)
AMOUNT_ACTIVE = (128, 92, 34)
AMOUNT_RECEIVED = (246, 242, 228)
DATE_DEFAULT = (118, 108, 94)
DATE_ACTIVE = (82, 58, 28)
DATE_RECEIVED = (242, 238, 224)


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
    """等比缩放接口道具图标至方形框内并居中"""
    canvas = Image.new("RGBA", (box_size, box_size), (0, 0, 0, 0))
    scale = min(box_size / max(1, img.width), box_size / max(1, img.height))
    nw = max(1, round(img.width * scale))
    nh = max(1, round(img.height * scale))
    art = img.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas.alpha_composite(art, ((box_size - nw) // 2, (box_size - nh) // 2))
    return canvas


def _draw_four_star(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    r: float,
    fill: tuple[int, int, int, int],
) -> None:
    """绘制矢量四角星点缀"""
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


def _sticker_outline(
    img: Image.Image,
    border: int = 4,
    border_color: tuple[int, int, int, int] = (255, 251, 236, 235),
    shadow_alpha: int = 95,
) -> Image.Image:
    """为不规则透明立绘横幅添加柔和奶油白描边与星夜投影（贴纸质感）"""
    pad = border + 14
    w, h = img.width + pad * 2, img.height + pad * 2
    alpha = img.getchannel("A")

    # 柔和阴影层
    shadow_mask = Image.new("L", (w, h), 0)
    shadow_mask.paste(alpha, (pad, pad + 5))
    shadow_mask = shadow_mask.filter(ImageFilter.GaussianBlur(7))
    shadow_mask = Image.eval(shadow_mask, lambda v: round(v * shadow_alpha / 255))
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    shadow_layer = Image.new("RGBA", (w, h), (16, 36, 68, 255))
    shadow_layer.putalpha(shadow_mask)
    out.alpha_composite(shadow_layer)

    # 奶油白轮廓描边层
    ring_mask = Image.new("L", (w, h), 0)
    ring_mask.paste(alpha, (pad, pad))
    ring_mask = ring_mask.filter(ImageFilter.MaxFilter(border * 2 + 1))
    ring_mask = Image.eval(ring_mask, lambda v: round(v * border_color[3] / 255))
    ring_layer = Image.new("RGBA", (w, h), (*border_color[:3], 255))
    ring_layer.putalpha(ring_mask)
    out.alpha_composite(ring_layer)

    out.alpha_composite(img, (pad, pad))
    return out


def _draw_brand_on_sky(overlay: Image.Image, odraw: ImageDraw.ImageDraw) -> None:
    """在星夜蓝顶栏右上角绘制与全插件统一的 PlanetUID + 图标 + 版本号胶囊"""
    font = core_font(BRAND_FONT, 620)
    right = W - 34
    top = 20
    text_w = odraw.textlength(TITLE, font=font)
    text_x = right - text_w
    center_y = top + BRAND_ICON // 2

    # 柔和文字投影提升深蓝星海上的清晰度
    odraw.text((text_x, center_y + 2), TITLE, (18, 40, 76, 130), font, "lm")
    odraw.text((text_x, center_y), TITLE, (255, 252, 240, 250), font, "lm")
    overlay.alpha_composite(brand_icon(), (round(text_x - BRAND_ICON - BRAND_GAP), top))

    badge = f"v{PlanetUID_version}"
    badge_font = core_font(12, 540)
    bw = int(odraw.textlength(badge, font=badge_font)) + 22
    btop = top + BRAND_ICON + 2
    odraw.rounded_rectangle(
        (right - bw, btop, right, btop + 22),
        11,
        fill=(255, 251, 238, 248),
        outline=(214, 194, 160, 255),
        width=2,
    )
    odraw.text((right - bw / 2, btop + 12), badge, INK_SOFT, badge_font, "mm")


def _draw_header(canvas: Image.Image, uid: str, month: int) -> int:
    """满宽星夜蓝顶栏：左侧 Logo + 签到胶囊 + UID，右上角 PlanetUID 品牌标，右下云果特写横幅"""
    raw = texture("sign_header.png")
    crop_pad = 12
    cropped = raw.crop((crop_pad, crop_pad, raw.width - crop_pad, raw.height - crop_pad))
    header_h = 264
    canvas.alpha_composite(fit(cropped, W, header_h), (0, 0))

    overlay = Image.new("RGBA", (W, header_h), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)

    # 右上角：全插件统一的 PlanetUID + 图标 + 版本号胶囊
    _draw_brand_on_sky(overlay, odraw)

    # 左侧：官方星布谷地奶油绿芽 Logo + 月度签到胶囊
    content_x = 36
    logo = optional_texture("logo.png")
    if logo is not None:
        logo_h = 72
        logo_w = round(logo.width * logo_h / logo.height)
        overlay.alpha_composite(fit(logo, logo_w, logo_h), (content_x, 42))

        tag_x = content_x + logo_w + 18
        tag_cy = 81
        tag_font = core_font(23, 620)
        tag_text = f"{month}月每日签到" if month else "每日签到记录"
        tw = int(odraw.textlength(tag_text, font=tag_font))
        pill_w = tw + 34
        pill_h = 40
        pill_y = tag_cy - pill_h // 2
        odraw.rounded_rectangle(
            (tag_x, pill_y, tag_x + pill_w, pill_y + pill_h),
            pill_h // 2,
            fill=(255, 251, 232, 50),
            outline=(255, 248, 220, 150),
            width=2,
        )
        odraw.text((tag_x + pill_w / 2, tag_cy), tag_text, (255, 252, 242, 248), tag_font, "mm")
    else:
        odraw.text((content_x, 76), "星布谷地 · 每日签到", (255, 252, 242, 250), core_font(42, 700), "lm")

    # 左下方：UID 柔蓝玻璃胶囊
    uid_font = core_font(22, 540)
    uid_text = f"UID  {uid}"
    uw = int(odraw.textlength(uid_text, font=uid_font))
    uid_w = uw + 34
    uid_h = 36
    uid_y = 136
    odraw.rounded_rectangle(
        (content_x, uid_y, content_x + uid_w, uid_y + uid_h),
        uid_h // 2,
        fill=(18, 42, 78, 88),
        outline=(216, 236, 255, 120),
        width=2,
    )
    odraw.text((content_x + uid_w / 2, uid_y + uid_h / 2), uid_text, (238, 246, 255, 245), uid_font, "mm")

    # 右下方：云果超萌特写横幅立绘（位于品牌标正下方，错落有致不重叠）
    yunguo = optional_texture("yunguo_banner.png")
    if yunguo is not None:
        yg_w = 430
        yg_h = round(yunguo.height * yg_w / yunguo.width)
        sticker = _sticker_outline(fit(yunguo, yg_w, yg_h), border=4)
        sx = W - 26 - sticker.width + 14
        sy = 88
        overlay.alpha_composite(sticker, (sx, sy))
        _draw_four_star(odraw, sx + 10, sy + 20, 10, (255, 248, 212, 215))
        _draw_four_star(odraw, sx - 12, sy + 44, 6, (255, 248, 212, 160))
    else:
        _draw_four_star(odraw, W - 168, 120, 11, (255, 248, 214, 195))
        _draw_four_star(odraw, W - 138, 148, 6, (255, 248, 214, 145))

    canvas.alpha_composite(overlay, (0, 0))
    return header_h


def _draw_cream_body(canvas: Image.Image, top_y: int, height: int) -> None:
    """满宽圆角奶油星空纸面主体（复用官方 page_repeat.png 小星星纸纹）"""
    body = Image.new("RGBA", (W, height), (*CREAM, 255))
    try:
        tile = card_sized("page_repeat.png", W, 929)
        y = 0
        while y < height:
            slice_h = min(tile.height, height - y)
            body.alpha_composite(tile.crop((0, 0, W, slice_h)), (0, y))
            y += slice_h
    except OSError:
        pass

    # 顶部圆角遮罩
    r = 38
    mask = Image.new("L", (W, height), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, W - 1, height + r), r, fill=255)
    body.putalpha(ImageChops.multiply(body.getchannel("A"), mask))
    canvas.alpha_composite(body, (0, top_y))

    # 顶部极细柔白高光弧边，区分星夜蓝与奶油星空纸面
    rim = Image.new("RGBA", (W, r + 6), (0, 0, 0, 0))
    rdraw = ImageDraw.Draw(rim)
    rdraw.arc((0, 0, r * 2, r * 2), 180, 270, fill=(255, 253, 242, 200), width=3)
    rdraw.arc((W - 1 - r * 2, 0, W - 1, r * 2), 270, 360, fill=(255, 253, 242, 200), width=3)
    rdraw.line((r, 1, W - 1 - r, 1), fill=(255, 253, 242, 200), width=3)
    canvas.alpha_composite(rim, (0, top_y))


def draw_record(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    record: SignRecord,
    icon: Image.Image | None,
    day: int,
    received: bool,
    active: bool,
) -> None:
    """绘制单日签到道具卡（适配 176×239 官方 70:95 上框 + 下底条结构）"""
    card_tex = texture("card_active.png" if active else "card_default.png")
    img.alpha_composite(fit(card_tex, CARD_W, CARD_H), (x, y))

    # 道具图标（来自接口真实 icon）：居中落于上部内框偏上区域
    if icon is not None:
        art = contain(icon, ICON_SIZE)
        if received:
            art.putalpha(Image.eval(art.getchannel("A"), lambda v: round(v * 0.42)))
        img.alpha_composite(art, (x + (CARD_W - ICON_SIZE) // 2, y + 22))

    # 已签到状态：叠加官方半透明遮罩 + 嫩绿卡通对勾，文字画在遮罩顶层确保清晰
    if received:
        recv = fit(texture("card_received.png"), CARD_W, CARD_H)
        recv.putalpha(Image.eval(recv.getchannel("A"), lambda v: round(v * 0.80)))
        img.alpha_composite(recv, (x, y))

    # 数量标签：落于图标正下方、内框底部
    cnt_color = AMOUNT_RECEIVED if received else (AMOUNT_ACTIVE if active else AMOUNT_DEFAULT)
    cnt_font = core_font(22, 640 if active else 580)
    draw.text((x + CARD_W / 2, y + 148), f"×{record.cnt}", cnt_color, cnt_font, "mm")

    # 天数标签：精准居中于卡片底部色条正中
    day_color = DATE_RECEIVED if received else (DATE_ACTIVE if active else DATE_DEFAULT)
    day_font = core_font(23, 620 if active else 540)
    draw.text((x + CARD_W / 2, y + 206), f"第{day}天", day_color, day_font, "mm")

    # 当前高亮/待签日：右上角挂原版卡通红点叹号
    if active:
        dot = 34
        img.alpha_composite(fit(texture("red_dot.png"), dot, dot), (x + CARD_W - dot + 8, y - 8))


def _draw_tail_tip_card(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    width: int,
    height: int,
    signed: int,
    total_days: int,
) -> None:
    """当尾行有 2 格及以上空位（如 31 天右下角空 4 格）时，填充一张星海签到小贴士暖卡"""
    # 柔和奶油底座 + 暖金描边
    draw.rounded_rectangle(
        (x, y, x + width, y + height),
        28,
        fill=(250, 246, 230, 238),
        outline=(219, 204, 168),
        width=3,
    )
    # 内层虚线边框感
    draw.rounded_rectangle(
        (x + 12, y + 12, x + width - 12, y + height - 12),
        20,
        outline=(232, 220, 190),
        width=2,
    )

    # 左侧：露卡之心卡通徽章
    badge = optional_texture("luka_badge.png")
    text_x = x + 38
    if badge is not None:
        bsize = 112
        bx = x + 42
        by = y + (height - bsize) // 2
        # 圆形柔白托底
        draw.ellipse((bx - 10, by - 10, bx + bsize + 10, by + bsize + 10), fill=(255, 253, 244), outline=(228, 214, 178), width=3)
        canvas.alpha_composite(contain(badge, bsize), (bx, by))
        text_x = bx + bsize + 34

    # 右侧：暖心文案 + 本月进度概览
    title_font = core_font(28, 650)
    desc_font = core_font(21, 520)
    remain = max(0, total_days - signed)
    cy = y + height // 2

    draw.text((text_x, cy - 38), "星海每日打卡小贴士", INK, title_font, "lm")
    draw.text(
        (text_x, cy + 4),
        f"本月还有 {remain} 份星海补给待领取，记得每天打卡哦~",
        INK_SOFT,
        desc_font,
        "lm",
    )

    # 底部小进度条
    bar_w = min(360, x + width - text_x - 42)
    bar_h = 14
    bar_y = cy + 42
    draw.rounded_rectangle((text_x, bar_y, text_x + bar_w, bar_y + bar_h), bar_h // 2, fill=TRACK_BG)
    pct = min(1.0, max(0.0, signed / max(1, total_days)))
    fill_w = max(bar_h, round(bar_w * pct)) if signed > 0 else 0
    if fill_w > 0:
        draw.rounded_rectangle((text_x, bar_y, text_x + fill_w, bar_y + bar_h), bar_h // 2, fill=GOLD)
    pct_font = core_font(19, 600)
    draw.text((text_x + bar_w + 14, bar_y + bar_h // 2), f"{round(pct * 100)}%", GOLD, pct_font, "lm")

    # 右上角柔和四角星装饰
    deco = Image.new("RGBA", (W, canvas.height), (0, 0, 0, 0))
    ddraw = ImageDraw.Draw(deco)
    _draw_four_star(ddraw, x + width - 44, y + 40, 12, (*GOLD, 180))
    _draw_four_star(ddraw, x + width - 70, y + 58, 7, (*GREEN, 165))
    canvas.alpha_composite(deco)


def _build(
    uid: str,
    records: list[SignRecord],
    icons: list[Image.Image | None],
    month: int,
    signed: int,
) -> Image.Image:
    rows = max(1, math.ceil(len(records) / COLS))
    grid_h = rows * CARD_H + (rows - 1) * CARD_GAP_Y

    header_h = 264
    body_top = header_h - 32
    header_bar_h = 104
    bottom_pad = 36
    footer_h = 62
    body_h = header_bar_h + grid_h + bottom_pad + footer_h
    total_h = body_top + body_h

    canvas = Image.new("RGBA", (W, total_h), (*CREAM, 255))
    _draw_header(canvas, uid, month)
    _draw_cream_body(canvas, body_top, body_h)
    draw = ImageDraw.Draw(canvas)

    # ===== 面板顶部统计栏 =====
    bar_y = body_top + 48
    cx = PAD_X
    try:
        star_icon = card_sized("title_star.png", 30, 30)
        canvas.alpha_composite(star_icon, (cx, bar_y - 15))
        cx += 40
    except OSError:
        pass

    head_font = core_font(34, 650)
    num_font = core_font(38, 700)
    month_label = f"{month}月已累计签到 " if month else "本月已累计签到 "
    for text, color, font in (
        (month_label, INK, head_font),
        (str(signed), GOLD, num_font),
        (" 天", INK, head_font),
    ):
        draw.text((cx, bar_y), text, color, font, "lm")
        cx += draw.textlength(text, font=font)

    # 右侧奶油进度胶囊（带迷你状态圆点）
    badge_font = core_font(22, 580)
    badge_text = f"本月进度  {signed} / {len(records)}"
    bw = int(draw.textlength(badge_text, font=badge_font)) + 52
    bh = 44
    bx1 = W - PAD_X
    bx0 = bx1 - bw
    by0 = bar_y - bh // 2
    draw.rounded_rectangle(
        (bx0, by0, bx1, by0 + bh),
        bh // 2,
        fill=CREAM_PILL,
        outline=PILL_BORDER,
        width=2,
    )
    draw.ellipse((bx0 + 18, bar_y - 6, bx0 + 30, bar_y + 6), fill=GREEN)
    draw.text((bx0 + 40, bar_y), badge_text, INK, badge_font, "lm")

    # 柔和虚线分隔
    sep_y = body_top + 86
    sx = PAD_X
    sx_end = W - PAD_X
    while sx < sx_end:
        draw.line((sx, sep_y, min(sx + 10, sx_end), sep_y), fill=DIVIDER, width=2)
        sx += 18

    # ===== 5 列严格居中网格 =====
    grid_y = body_top + header_bar_h
    for i, record in enumerate(records):
        col = i % COLS
        row = i // COLS
        draw_record(
            canvas,
            draw,
            PAD_X + col * (CARD_W + CARD_GAP_X),
            grid_y + row * (CARD_H + CARD_GAP_Y),
            record,
            icons[i],
            i + 1,
            received=i < signed,
            active=i == signed,
        )

    # 尾行若有 >= 3 格空位（例如 31 天右下角空 4 格），补一张星海小贴士暖卡平衡画面
    rem = len(records) % COLS
    if rem != 0 and (COLS - rem) >= 3:
        empty_cols = COLS - rem
        tip_x = PAD_X + rem * (CARD_W + CARD_GAP_X)
        tip_y = grid_y + (rows - 1) * (CARD_H + CARD_GAP_Y)
        tip_w = empty_cols * CARD_W + (empty_cols - 1) * CARD_GAP_X
        _draw_tail_tip_card(canvas, draw, tip_x, tip_y, tip_w, CARD_H, signed, len(records))

    # ===== 温润奶油底条页脚 =====
    footer_top = total_h - footer_h
    draw.rectangle((0, footer_top, W, total_h), fill=(*FOOTER_BG, 255))
    draw.line((0, footer_top, W, footer_top), fill=DIVIDER, width=2)

    footer_y = footer_top + footer_h // 2
    footer_font = core_font(21, 520)
    footer_text = "PlanetUID  ·  居谷地，见繁星"
    ft_w = draw.textlength(footer_text, font=footer_font)
    draw.text((W / 2, footer_y), footer_text, INK_SOFT, footer_font, "mm")

    footer_stars = Image.new("RGBA", (W, total_h), (0, 0, 0, 0))
    fs_draw = ImageDraw.Draw(footer_stars)
    _draw_four_star(fs_draw, W / 2 - ft_w / 2 - 22, footer_y, 7, (*GOLD, 190))
    _draw_four_star(fs_draw, W / 2 + ft_w / 2 + 22, footer_y, 7, (*GOLD, 190))
    canvas.alpha_composite(footer_stars)

    return canvas.convert("RGB")


async def _fetch_icon(client: httpx.AsyncClient, url: str) -> Image.Image | None:
    if not url:
        return None
    try:
        resp = await client.get(url)
        resp.raise_for_status()
        with Image.open(io.BytesIO(resp.content)) as img:
            return img.convert("RGBA")
    except (httpx.HTTPError, OSError) as exc:
        logger.debug(f"[星布谷地] [签到记录] 奖励图下载失败: {exc}")
        return None


async def draw_sign_records(
    uid: str,
    records: list[SignRecord],
    month: int,
    signed: int,
) -> bytes:
    unique_urls = list(dict.fromkeys(r.icon for r in records if r.icon))
    icon_map: dict[str, Image.Image | None] = {}
    if unique_urls:
        async with httpx.AsyncClient(timeout=20) as client:
            fetched = await asyncio.gather(*[_fetch_icon(client, url) for url in unique_urls])
            icon_map = dict(zip(unique_urls, fetched))
    icons = [icon_map.get(r.icon) if r.icon else None for r in records]
    image = await asyncio.to_thread(_build, uid, records, icons, month, signed)
    return await convert_img(image)
