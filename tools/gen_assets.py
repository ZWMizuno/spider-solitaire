# -*- coding: utf-8 -*-
"""
生成 MVP 美术资源（程序化绘制，无外部素材）。

用法:
    python tools/gen_assets.py
输出:
    mvp/assets/cards/*.png        52 张卡面 + 卡背
    mvp/assets/characters/*.png  12 位具名主帅纹章（J/Q/K x 4 花）
    mvp/assets/badges/*.png       4 个家族徽记
    mvp/assets/ui/*.png           UI 图标
    mvp/assets/backgrounds/*.png  桌布
    mvp/assets/manifest.json      路径与数值映射
    mvp/assets/preview.png        全部资源预览图（不参与游戏）

风格：深色石板 + 金色描边 + 家族色点缀。所有图形只用几何体，保证同一套视觉语言。
"""
import json
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "mvp", "assets")
FONT_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")

# ------------------------------------------------------------------ 基础设定
SUITS = ["spade", "heart", "club", "diamond"]
SUIT_GLYPH = {"spade": "♠", "heart": "♥", "club": "♣", "diamond": "♦"}
RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
RANK_VALUE = {r: i + 1 for i, r in enumerate(RANKS)}

# 家族色（与设计文档一致：守序 / 狂战 / 召唤 / 诡术）
SUIT_RGB = {
    "spade": (86, 140, 210),
    "heart": (200, 78, 78),
    "club": (62, 165, 122),
    "diamond": (150, 106, 214),
}
FAMILY_CN = {"spade": "守序", "heart": "狂战", "club": "召唤", "diamond": "诡术"}

GOLD = (203, 163, 74)
GOLD_LT = (228, 190, 110)
INK = (232, 238, 246)
MUTED = (120, 138, 158)
PANEL_TOP = (30, 40, 54)
PANEL_BOT = (16, 22, 30)

_fonts = {}


def F(size, bold=True):
    key = (size, bold)
    if key not in _fonts:
        name = "msyhbd.ttc" if bold else "msyh.ttc"
        _fonts[key] = ImageFont.truetype(os.path.join(FONT_DIR, name), size, index=0)
    return _fonts[key]


def SYM(size):
    key = ("sym", size)
    if key not in _fonts:
        _fonts[key] = ImageFont.truetype(os.path.join(FONT_DIR, "seguisym.ttf"), size, index=0)
    return _fonts[key]


# ------------------------------------------------------------------ 绘图工具
def lin_gradient(size, c1, c2):
    w, h = size
    t = np.linspace(0.0, 1.0, h).reshape(h, 1, 1)
    arr = np.array(c1, float)[None, None, :] * (1 - t) + np.array(c2, float)[None, None, :] * t
    arr = np.repeat(arr, w, axis=1).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def radial_gradient(size, c_in, c_out, power=1.0):
    w, h = size
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.sqrt((xx - w / 2.0) ** 2 + (yy - h / 2.0) ** 2) / (0.5 * max(w, h))
    r = np.clip(r, 0.0, 1.0) ** power
    arr = np.array(c_in, float)[None, None, :] * (1 - r[..., None]) + np.array(c_out, float)[None, None, :] * r[..., None]
    return Image.fromarray(arr.astype(np.uint8), "RGB")


def rounded_mask(size, radius):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255)
    return m


def glyph_image(ch, px, color, font=None):
    """把字形画成紧凑的 RGBA 图，方便居中、旋转、缩放。"""
    canvas = px * 2
    img = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = font or SYM(px)
    bbox = d.textbbox((0, 0), ch, font=f)
    d.text((canvas / 2 - (bbox[2] + bbox[0]) / 2, canvas / 2 - (bbox[3] + bbox[1]) / 2),
           ch, font=f, fill=color)
    box = img.getbbox()
    return img.crop(box) if box else img


def paste_center(dst, src, cx, cy, scale=1.0, angle=0.0):
    if scale != 1.0:
        src = src.resize((max(1, int(src.width * scale)), max(1, int(src.height * scale))), Image.LANCZOS)
    if angle:
        src = src.rotate(angle, expand=True, resample=Image.BICUBIC)
    dst.alpha_composite(src, (int(cx - src.width / 2), int(cy - src.height / 2)))


def save(img, *parts):
    path = os.path.join(OUT, *parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path, "PNG", optimize=True)
    return path


# ------------------------------------------------------------------ 家族纹章
def draw_crest(S, suit, rank):
    """J/Q/K 的纹章：圆环 + 家族色 + 位阶标志（剑 / 三尖冠 / 五尖冠）。"""
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    col = SUIT_RGB[suit]
    c = S / 2.0

    disc = radial_gradient((S, S), (34, 45, 60), (9, 13, 19))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).ellipse((S * 0.11, S * 0.11, S * 0.89, S * 0.89), fill=255)
    img.paste(disc, (0, 0), mask)

    d.ellipse((S * 0.09, S * 0.09, S * 0.91, S * 0.91), outline=col + (255,), width=max(3, S // 60))
    d.ellipse((S * 0.145, S * 0.145, S * 0.855, S * 0.855), outline=GOLD + (110,), width=max(1, S // 220))
    d.ellipse((S * 0.215, S * 0.215, S * 0.785, S * 0.785), outline=col + (55,), width=max(1, S // 260))

    # 顶部位阶标记：J=1 Q=2 K=3
    n = rank - 10
    for i in range(n):
        a = math.radians(-90 + (i - (n - 1) / 2.0) * 26)
        px = c + math.cos(a) * S * 0.40
        py = c + math.sin(a) * S * 0.40
        r = max(3, S * 0.016)
        d.ellipse((px - r, py - r, px + r, py + r), fill=GOLD_LT + (255,))

    if rank == 11:      # J · 剑（剑尖朝上，护手在下）
        tip_y = c - S * 0.29
        guard_y = c + S * 0.07
        d.polygon([(c, tip_y),
                   (c + S * 0.038, guard_y - S * 0.11),
                   (c + S * 0.024, guard_y),
                   (c - S * 0.024, guard_y),
                   (c - S * 0.038, guard_y - S * 0.11)],
                  fill=GOLD_LT + (255,))
        d.line([(c, tip_y + S * 0.02), (c, guard_y - S * 0.02)],
               fill=(150, 116, 52, 150), width=max(2, S // 120))
        d.rectangle((c - S * 0.125, guard_y, c + S * 0.125, guard_y + S * 0.038),
                    fill=GOLD + (255,))
        d.rectangle((c - S * 0.022, guard_y + S * 0.038, c + S * 0.022, guard_y + S * 0.115),
                    fill=(158, 122, 56, 255))
        d.ellipse((c - S * 0.044, guard_y + S * 0.112, c + S * 0.044, guard_y + S * 0.196),
                  fill=GOLD + (255,))
    else:               # Q/K · 冠
        peaks = 3 if rank == 12 else 5
        base_y = c + S * 0.13
        band_h = S * 0.075
        x0, x1 = c - S * 0.20, c + S * 0.20
        d.rectangle((x0, base_y - band_h, x1, base_y), fill=GOLD + (255,))
        span = (x1 - x0)
        for i in range(peaks):
            t = i / float(peaks - 1)
            px = x0 + span * t
            top = base_y - band_h - S * (0.19 if (peaks == 5 and i == 2) else 0.13)
            d.polygon([(px - span / (peaks * 2.1), base_y - band_h),
                       (px, top),
                       (px + span / (peaks * 2.1), base_y - band_h)],
                      fill=GOLD_LT + (255,))
        d.rectangle((x0, base_y - band_h, x1, base_y - band_h + max(2, S * 0.012)),
                    fill=(120, 92, 40, 255))
        if rank == 13:  # 王：冠顶十字
            cx, cy = c, base_y - band_h - S * 0.235
            d.rectangle((cx - S * 0.012, cy - S * 0.055, cx + S * 0.012, cy + S * 0.055),
                        fill=GOLD_LT + (255,))
            d.rectangle((cx - S * 0.045, cy - S * 0.012, cx + S * 0.045, cy + S * 0.012),
                        fill=GOLD_LT + (255,))

    return img


# ------------------------------------------------------------------ 卡面
CARD_W, CARD_H = 320, 448
PIPS = {
    1: [(0.50, 0.50, 0)],
    2: [(0.50, 0.22, 0), (0.50, 0.78, 1)],
    3: [(0.50, 0.22, 0), (0.50, 0.50, 0), (0.50, 0.78, 1)],
    4: [(0.29, 0.22, 0), (0.71, 0.22, 0), (0.29, 0.78, 1), (0.71, 0.78, 1)],
    5: [(0.29, 0.22, 0), (0.71, 0.22, 0), (0.50, 0.50, 0),
        (0.29, 0.78, 1), (0.71, 0.78, 1)],
    6: [(0.29, 0.22, 0), (0.71, 0.22, 0), (0.29, 0.50, 0),
        (0.71, 0.50, 0), (0.29, 0.78, 1), (0.71, 0.78, 1)],
    7: [(0.29, 0.22, 0), (0.71, 0.22, 0), (0.50, 0.35, 0), (0.29, 0.50, 0),
        (0.71, 0.50, 0), (0.29, 0.78, 1), (0.71, 0.78, 1)],
    8: [(0.29, 0.22, 0), (0.71, 0.22, 0), (0.50, 0.35, 0), (0.29, 0.50, 0),
        (0.71, 0.50, 0), (0.50, 0.65, 1), (0.29, 0.78, 1), (0.71, 0.78, 1)],
    9: [(0.29, 0.20, 0), (0.71, 0.20, 0), (0.29, 0.40, 0), (0.71, 0.40, 0),
        (0.50, 0.50, 0), (0.29, 0.60, 1), (0.71, 0.60, 1),
        (0.29, 0.80, 1), (0.71, 0.80, 1)],
    10: [(0.29, 0.20, 0), (0.71, 0.20, 0), (0.50, 0.30, 0), (0.29, 0.40, 0),
         (0.71, 0.40, 0), (0.29, 0.60, 1), (0.71, 0.60, 1), (0.50, 0.70, 1),
         (0.29, 0.80, 1), (0.71, 0.80, 1)],
}


def draw_card(suit, rank_label):
    """rank_label: A/2../10/J/Q/K"""
    rv = RANK_VALUE[rank_label]
    col = SUIT_RGB[suit]

    card = Image.new("RGBA", (CARD_W, CARD_H), (0, 0, 0, 0))
    base = lin_gradient((CARD_W, CARD_H), PANEL_TOP, PANEL_BOT).convert("RGBA")
    card.paste(base, (0, 0), rounded_mask((CARD_W, CARD_H), 26))
    d = ImageDraw.Draw(card)

    d.rounded_rectangle((4, 4, CARD_W - 5, CARD_H - 5), radius=23,
                        outline=GOLD + (120,), width=2)
    d.rounded_rectangle((11, 11, CARD_W - 12, CARD_H - 12), radius=18,
                        outline=GOLD + (38,), width=1)

    # 底部家族色窄条
    strip = Image.new("RGBA", (CARD_W - 26, 8), col + (140,))
    card.alpha_composite(strip, (13, CARD_H - 26))

    # 角标（左上 + 右下镜像）
    corner = Image.new("RGBA", (118, 148), (0, 0, 0, 0))
    cd = ImageDraw.Draw(corner)
    cd.text((8, 2), rank_label, font=F(52), fill=INK + (255,))
    g = glyph_image(SUIT_GLYPH[suit], 40, col + (255,))
    corner.alpha_composite(g, (12, 74))
    card.alpha_composite(corner, (18, 8))
    card.alpha_composite(corner.rotate(180, expand=False), (CARD_W - 118 - 18, CARD_H - 148 - 8))

    # 中央
    if rv <= 10:
        ghost = glyph_image(SUIT_GLYPH[suit], 200, col + (9,))
        paste_center(card, ghost, CARD_W / 2, CARD_H / 2)
        pip = glyph_image(SUIT_GLYPH[suit], 60, col + (255,))
        scale = 1.0 if rv <= 5 else 0.84
        for fx, fy, flip in PIPS[rv]:
            src = pip.rotate(180, expand=True) if flip else pip
            paste_center(card, src, CARD_W * fx, CARD_H * fy, scale=scale)
    else:
        crest = draw_crest(360, suit, rv)
        paste_center(card, crest, CARD_W / 2, CARD_H / 2 + 4, scale=0.62)
        lab = glyph_image(SUIT_GLYPH[suit], 30, col + (190,))
        paste_center(card, lab, CARD_W / 2 - 96, CARD_H / 2 + 4)
        paste_center(card, lab.rotate(180, expand=True), CARD_W / 2 + 96, CARD_H / 2 + 4)

    return card


def draw_card_back():
    card = Image.new("RGBA", (CARD_W, CARD_H), (0, 0, 0, 0))
    base = radial_gradient((CARD_W, CARD_H), (28, 38, 52), (12, 17, 24)).convert("RGBA")
    card.paste(base, (0, 0), rounded_mask((CARD_W, CARD_H), 26))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle((4, 4, CARD_W - 5, CARD_H - 5), radius=23, outline=GOLD + (150,), width=3)
    d.rounded_rectangle((14, 14, CARD_W - 15, CARD_H - 15), radius=18, outline=GOLD + (60,), width=1)

    lattice = Image.new("RGBA", (CARD_W, CARD_H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lattice)
    for i in range(-CARD_H, CARD_W + CARD_H, 34):
        ld.line((i, 0, i + CARD_H, CARD_H), fill=GOLD + (16,), width=1)
        ld.line((i, 0, i - CARD_H, CARD_H), fill=GOLD + (16,), width=1)
    card.alpha_composite(Image.composite(lattice, Image.new("RGBA", lattice.size, (0, 0, 0, 0)),
                                         rounded_mask((CARD_W, CARD_H), 26)))

    med = Image.new("RGBA", (150, 150), (0, 0, 0, 0))
    md = ImageDraw.Draw(med)
    md.ellipse((3, 3, 146, 146), fill=(14, 20, 28, 255), outline=GOLD + (200,), width=3)
    md.ellipse((18, 18, 131, 131), outline=GOLD + (90,), width=1)
    card.alpha_composite(med, ((CARD_W - 150) // 2, (CARD_H - 150) // 2))

    marks = ["♠", "♥", "♣", "♦"]
    for i, ch in enumerate(marks):
        a = math.radians(-90 + i * 90)
        px = CARD_W / 2 + math.cos(a) * 44
        py = CARD_H / 2 + math.sin(a) * 44
        g = glyph_image(ch, 26, GOLD_LT + (230,))
        paste_center(card, g, px, py)

    return card


# ------------------------------------------------------------------ 徽记 / 图标
def draw_badge(suit, S=256):
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    col = SUIT_RGB[suit]
    disc = radial_gradient((S, S), (32, 43, 58), (10, 14, 20))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).ellipse((S * 0.05, S * 0.05, S * 0.95, S * 0.95), fill=255)
    img.paste(disc, (0, 0), mask)
    d.ellipse((S * 0.04, S * 0.04, S * 0.96, S * 0.96), outline=col + (255,), width=max(3, S // 42))
    d.ellipse((S * 0.12, S * 0.12, S * 0.88, S * 0.88), outline=GOLD + (120,), width=2)
    g = glyph_image(SUIT_GLYPH[suit], int(S * 0.46), col + (255,))
    paste_center(img, g, S / 2, S / 2)
    return img


def draw_icon_coin(S=128):
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = S * 0.40
    d.ellipse((S / 2 - r, S / 2 - r, S / 2 + r, S / 2 + r), fill=(58, 44, 16, 255),
              outline=GOLD_LT + (255,), width=max(3, S // 30))
    d.ellipse((S / 2 - r * 0.72, S / 2 - r * 0.72, S / 2 + r * 0.72, S / 2 + r * 0.72),
              outline=GOLD + (200,), width=2)
    star = []
    for i in range(8):
        a = math.radians(i * 45 - 90)
        rr = r * (0.52 if i % 2 == 0 else 0.20)
        star.append((S / 2 + math.cos(a) * rr, S / 2 + math.sin(a) * rr))
    d.polygon(star, fill=GOLD_LT + (255,))
    return img


def draw_icon_morale(S=128):
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pts = [(S * 0.5, S * 0.10), (S * 0.86, S * 0.26), (S * 0.80, S * 0.66),
           (S * 0.5, S * 0.90), (S * 0.20, S * 0.66), (S * 0.14, S * 0.26)]
    d.polygon(pts, fill=(28, 52, 38, 255), outline=(120, 210, 150, 255))
    d.line(pts + [pts[0]], fill=(140, 225, 165, 255), width=max(3, S // 34))
    d.line([(S * 0.5, S * 0.28), (S * 0.5, S * 0.72)], fill=(140, 225, 165, 200), width=max(3, S // 40))
    d.line([(S * 0.33, S * 0.48), (S * 0.67, S * 0.48)], fill=(140, 225, 165, 200), width=max(3, S // 40))
    return img


def draw_icon_enemy(S=128):
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    spikes = []
    n = 12
    for i in range(n * 2):
        a = math.radians(i * (360.0 / (n * 2)) - 90)
        rr = S * (0.44 if i % 2 == 0 else 0.22)
        spikes.append((S / 2 + math.cos(a) * rr, S / 2 + math.sin(a) * rr))
    d.polygon(spikes, fill=(70, 22, 24, 255), outline=(225, 90, 90, 255))
    d.line(spikes + [spikes[0]], fill=(230, 96, 96, 255), width=max(3, S // 40))
    d.ellipse((S * 0.38, S * 0.38, S * 0.62, S * 0.62), fill=(235, 110, 110, 255))
    return img


def draw_icon_deck(S=128):
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    layers = [(-11, (38, 48, 62), 120), (-5, (50, 64, 82), 180), (1, (68, 88, 112), 255)]
    for off, fill, alpha in layers:
        x = S * 0.24 + off
        y = S * 0.22 + off * 0.55
        d.rounded_rectangle((x, y, x + S * 0.44, y + S * 0.62), radius=9,
                            fill=fill + (255,), outline=GOLD_LT + (alpha,), width=3)
    g = glyph_image("♠", 34, GOLD_LT + (255,))
    paste_center(img, g, S * 0.62, S * 0.50)
    return img


def draw_icon_ascend(S=128):
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    star = []
    for i in range(16):
        a = math.radians(i * 22.5 - 90)
        rr = S * (0.46 if i % 2 == 0 else 0.18)
        star.append((S / 2 + math.cos(a) * rr, S / 2 + math.sin(a) * rr))
    d.polygon(star, fill=GOLD_LT + (255,))
    d.ellipse((S * 0.40, S * 0.40, S * 0.60, S * 0.60), fill=(40, 32, 12, 255))
    return img


def draw_icon_bond(S=128):
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    w = max(5, S // 16)
    d.ellipse((S * 0.14, S * 0.28, S * 0.58, S * 0.72), outline=(224, 170, 70, 255), width=w)
    d.ellipse((S * 0.42, S * 0.28, S * 0.86, S * 0.72), outline=(224, 170, 70, 255), width=w)
    return img


# ------------------------------------------------------------------ 背景
def draw_icon_trash(S=128):
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    col = (196, 100, 100)
    d.rounded_rectangle((S * 0.25, S * 0.21, S * 0.75, S * 0.30), radius=5, fill=col + (255,))
    d.rounded_rectangle((S * 0.42, S * 0.13, S * 0.58, S * 0.21), radius=4, fill=col + (255,))
    d.polygon([(S * 0.30, S * 0.33), (S * 0.70, S * 0.33),
               (S * 0.64, S * 0.87), (S * 0.36, S * 0.87)],
              fill=(52, 30, 32, 255), outline=col + (255,))
    for x in (0.42, 0.50, 0.58):
        d.line((S * x, S * 0.43, S * x, S * 0.76), fill=col + (210,), width=max(3, S // 26))
    return img


def draw_background(W=1920, H=1080):
    bg = radial_gradient((W, H), (38, 50, 66), (9, 12, 17), power=1.15).convert("RGBA")

    # 菱形织纹
    lat = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lat)
    step = 92
    for i in range(-H, W + H, step):
        ld.line((i, 0, i + H, H), fill=(150, 176, 214, 34), width=2)
        ld.line((i, 0, i - H, H), fill=(150, 176, 214, 34), width=2)
    bg.alpha_composite(lat)

    yy, xx = np.mgrid[0:H, 0:W]
    rr = np.sqrt((xx - W / 2.0) ** 2 + (yy - H / 2.0) ** 2) / (0.5 * max(W, H))

    # 中央柔光：让牌桌中间亮一点，卡牌才有衬托
    glow_a = (np.clip(1.0 - rr / 0.85, 0, 1) ** 3 * 52).astype(np.uint8)
    glow = np.dstack([
        np.full((H, W), 128, np.uint8),
        np.full((H, W), 158, np.uint8),
        np.full((H, W), 200, np.uint8),
        glow_a,
    ])
    bg.alpha_composite(Image.fromarray(glow, "RGBA"))

    # 暗角
    vig_a = (np.clip((rr - 0.42) / 0.58, 0, 1) ** 1.5 * 165).astype(np.uint8)
    vig = np.dstack([
        np.zeros((H, W), np.uint8), np.zeros((H, W), np.uint8), np.zeros((H, W), np.uint8),
        vig_a,
    ])
    bg.alpha_composite(Image.fromarray(vig, "RGBA"))

    return bg


# ------------------------------------------------------------------ 预览图
def _open(rel):
    return Image.open(os.path.join(OUT, rel))


def build_preview(paths):
    cell_w, cell_h = 120, 168
    cols = 13
    pad = 18
    W = pad * 2 + cols * (cell_w + 8)
    H = pad * 2 + 4 * (cell_h + 26) + 320 + 200 + 40
    sheet = Image.new("RGBA", (W, H), (14, 19, 26, 255))
    d = ImageDraw.Draw(sheet)

    y = pad + 22
    d.text((pad, pad), "卡面 · 四花全部 A→K", font=F(18), fill=INK + (255,))
    for si, suit in enumerate(SUITS):
        for ri, r in enumerate(RANKS):
            im = _open(paths["cards"][f"{suit}_{r}"]).resize((cell_w, cell_h), Image.LANCZOS)
            x = pad + ri * (cell_w + 8)
            sheet.alpha_composite(im, (x, y))
        y += cell_h + 26

    y += 26
    d.text((pad, y - 24), "主帅纹章（J/Q/K × 4 家族）与卡背", font=F(18), fill=INK + (255,))
    x = pad
    for suit in SUITS:
        for r in ["J", "Q", "K"]:
            im = _open(paths["characters"][f"{suit}_{r}"]).resize((96, 96), Image.LANCZOS)
            sheet.alpha_composite(im, (x, y))
            x += 104
    back = _open(paths["cards"]["back"]).resize((cell_w, cell_h), Image.LANCZOS)
    sheet.alpha_composite(back, (x + 16, y))
    y += 112

    d.text((pad, y), "家族徽记 / UI 图标", font=F(18), fill=INK + (255,))
    y += 26
    x = pad
    for suit in SUITS:
        im = _open(paths["badges"][suit]).resize((72, 72), Image.LANCZOS)
        sheet.alpha_composite(im, (x, y))
        x += 80
    x += 24
    for k, p in paths["ui"].items():
        im = _open(p).resize((56, 56), Image.LANCZOS)
        sheet.alpha_composite(im, (x, y + 8))
        x += 68

    y += 96
    d.text((pad, y), "桌布", font=F(18), fill=INK + (255,))
    y += 26
    bg = _open(paths["backgrounds"]["table"]).resize((W - pad * 2, max(0, H - y - pad)), Image.LANCZOS)
    sheet.alpha_composite(bg, (pad, y))

    sheet.convert("RGB").save(os.path.join(OUT, "preview.png"), "PNG", optimize=True)
    return sheet


# ------------------------------------------------------------------ 主流程
def main():
    paths = {"cards": {}, "characters": {}, "badges": {}, "ui": {}, "backgrounds": {}}

    for suit in SUITS:
        for r in RANKS:
            p = save(draw_card(suit, r), "cards", f"{suit}_{r}.png")
            paths["cards"][f"{suit}_{r}"] = os.path.relpath(p, OUT).replace("\\", "/")

    p = save(draw_card_back(), "cards", "back.png")
    paths["cards"]["back"] = os.path.relpath(p, OUT).replace("\\", "/")

    for suit in SUITS:
        for r, rv in (("J", 11), ("Q", 12), ("K", 13)):
            p = save(draw_crest(512, suit, rv), "characters", f"{suit}_{r}.png")
            paths["characters"][f"{suit}_{r}"] = os.path.relpath(p, OUT).replace("\\", "/")

    for suit in SUITS:
        p = save(draw_badge(suit), "badges", f"{suit}.png")
        paths["badges"][suit] = os.path.relpath(p, OUT).replace("\\", "/")

    icons = {
        "coin": draw_icon_coin(),
        "morale": draw_icon_morale(),
        "enemy": draw_icon_enemy(),
        "deck": draw_icon_deck(),
        "ascend": draw_icon_ascend(),
        "bond": draw_icon_bond(),
        "trash": draw_icon_trash(),
    }
    for k, im in icons.items():
        p = save(im, "ui", f"{k}.png")
        paths["ui"][k] = os.path.relpath(p, OUT).replace("\\", "/")

    p = save(draw_background(), "backgrounds", "table.png")
    paths["backgrounds"]["table"] = os.path.relpath(p, OUT).replace("\\", "/")

    manifest = {
        "version": 1,
        "style": "dark slate + gold trim + family accent",
        "families": {s: {"cn": FAMILY_CN[s], "rgb": list(SUIT_RGB[s])} for s in SUITS},
        "paths": paths,
        "card_size": [CARD_W, CARD_H],
        "crest_size": [512, 512],
        "badge_size": [256, 256],
        "icon_size": [128, 128],
        "background_size": [1920, 1080],
    }
    with open(os.path.join(OUT, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)

    build_preview(paths)
    total = sum(len(v) for v in paths.values())
    print("generated %d assets -> %s" % (total, OUT))


if __name__ == "__main__":
    main()
