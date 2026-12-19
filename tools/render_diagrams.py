# -*- coding: utf-8 -*-
"""
把 GDD 里的 ASCII 图渲染成正式 PNG。

用法:
    python tools/render_diagrams.py
输出:
    docs/diagrams/01..07-*.png
"""
import math
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "diagrams")
os.makedirs(OUT, exist_ok=True)

FONT_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")

INK = "#1F2328"
SUB = "#57606A"
MUTED = "#8B949E"
LINE = "#D0D7DE"
BG = "#FBFAF7"
WHITE = "#FFFFFF"

BLUE = "#1D4ED8"
BLUE_BG = "#EEF4FF"
BLUE_LINE = "#BFD3FF"
GREEN = "#047857"
GREEN_BG = "#ECFAF3"
GREEN_LINE = "#A7E3C8"
AMBER = "#B45309"
AMBER_BG = "#FFF7E6"
AMBER_LINE = "#F0CE99"
RED = "#B91C1C"
RED_BG = "#FFF1F1"
RED_LINE = "#F3C4C4"
ORANGE = "#C2410C"

_fonts = {}


def F(size, bold=False):
    key = (size, bold)
    if key not in _fonts:
        path = os.path.join(FONT_DIR, "msyhbd.ttc" if bold else "msyh.ttc")
        if not os.path.exists(path):
            path = os.path.join(FONT_DIR, "simhei.ttf")
        _fonts[key] = ImageFont.truetype(path, size, index=0)
    return _fonts[key]


def new(w, h):
    img = Image.new("RGB", (w, h), BG)
    return img, ImageDraw.Draw(img)


def box(d, x0, y0, x1, y1, fill=None, line=None, w=3, r=16):
    d.rounded_rectangle((x0, y0, x1, y1), radius=r, fill=fill,
                        outline=line, width=w if line else 0)


def t(d, x, y, s, size=24, color=INK, bold=False, anchor="lt"):
    d.text((x, y), s, font=F(size, bold), fill=color, anchor=anchor)


def tw(d, s, size=24, bold=False):
    return d.textlength(s, font=F(size, bold))


GLYPH_PATH = os.path.join(FONT_DIR, "seguisym.ttf")
_glyphs = {}


def G(size):
    """花色字形用 Segoe UI Symbol —— 雅黑没有 U+2660..2666。"""
    if size not in _glyphs:
        _glyphs[size] = ImageFont.truetype(GLYPH_PATH, size, index=0)
    return _glyphs[size]


def run(d, x, baseline, parts, anchor="ls"):
    """沿同一基线混排多个字体，避免中文与符号字体基线不一致。"""
    widths = [d.textlength(s, font=f) for s, f, _ in parts]
    total = sum(widths)
    if anchor[:1] == "m":
        x -= total / 2
    elif anchor[:1] == "r":
        x -= total
    cx = x
    for (s, f, col), w in zip(parts, widths):
        d.text((cx, baseline), s, font=f, fill=col, anchor="ls")
        cx += w


def card_run(d, x, baseline, card, size, color=INK, bold=False, anchor="ls"):
    """把 '♠K' 这类字符串拆成 花色字形 + 点数 两段混排。"""
    g, r = card[0], card[1:]
    run(d, x, baseline,
        [(g, G(int(size * 0.94)), color), (r, F(size, bold), color)], anchor)


def arrow(d, x0, y0, x1, y1, color=SUB, w=4, head=16):
    d.line((x0, y0, x1, y1), fill=color, width=w)
    ang = math.atan2(y1 - y0, x1 - x0)
    for s in (1, -1):
        a = ang + s * math.radians(26)
        d.line((x1, y1, x1 - head * math.cos(a), y1 - head * math.sin(a)),
               fill=color, width=w)


def dash_rect(d, x0, y0, x1, y1, color=LINE, dash=12, gap=9, w=3):
    for y in (y0, y1):
        x = x0
        while x < x1:
            d.line((x, y, min(x + dash, x1), y), fill=color, width=w)
            x += dash + gap
    for x in (x0, x1):
        y = y0
        while y < y1:
            d.line((x, y, x, min(y + dash, y1)), fill=color, width=w)
            y += dash + gap


def bullets(d, x, y, items, size=24, color=SUB, lh=38, dot="·"):
    for i, s in enumerate(items):
        t(d, x, y + i * lh, dot, size, MUTED)
        t(d, x + 20, y + i * lh, s, size, color)


def save(img, name):
    path = os.path.join(OUT, name)
    img.save(path, "PNG", optimize=True)
    print("wrote", path)


# ---------------------------------------------------------------- 01 三层结构
def fig01():
    W, H = 1800, 1250
    img, d = new(W, H)
    t(d, 100, 62, "三层解耦：让身份、自由、养成各归各位", 44, INK, True)
    t(d, 100, 132, "同一列曾同时承担三件事 —— 这是矛盾的根源", 26, SUB)

    bands = [
        (235, AMBER, AMBER_BG, AMBER_LINE, "第 3 层", "传承", "图鉴 / 登神",
         ["完成即兑现：整列离场，收益永久留在图鉴",
          "本局给圣物；跨局解锁新面孔与新家族"]),
        (585, BLUE, BLUE_BG, BLUE_LINE, "第 2 层", "自由", "列 = 军阵（临时）",
         ["身份 = 头牌 · 强弱 = 体牌合计 · 统御上限 = 头牌等级 + 5",
          "可任意拆合，数值即时重算",
          "不承载养成，所以怎么揉都不心疼"]),
        (935, GREEN, GREEN_BG, GREEN_LINE, "第 1 层", "养成", "牌 = 永久资产",
         ["等级 / 经验 / 履历，全部跟着牌走",
          "拆列、换列、被编入他人的队列，等级一分不少",
          "重复牌可叠阶 —— 永远有用"]),
    ]

    for y, col, bg, bl, tag, big, title, items in bands:
        box(d, 100, y, 1700, y + 235, bg, bl, 3, 20)
        t(d, 140, y + 26, tag, 22, MUTED)
        t(d, 140, y + 58, big, 40, col, True)
        d.line((455, y + 26, 455, y + 209), fill=bl, width=2)
        t(d, 500, y + 28, title, 32, INK, True)
        bullets(d, 500, y + 92, items, 24, SUB, 40)

    arrow(d, 1000, 925, 1000, 835, SUB, 4, 18)
    t(d, 1024, 880, "登神（封圣）：同花连成 K..A → 整列离场", 24, AMBER, False, "lm")
    arrow(d, 1000, 575, 1000, 485, SUB, 4, 18)
    t(d, 1024, 530, "誓约（授勋）：付费 · 不可逆 → 军阵变军团", 24, BLUE, False, "lm")

    t(d, 100, 1205, "每一层只做一件事：第 1 层存养成，第 2 层给自由，第 3 层收承诺。",
      24, SUB)
    save(img, "01-三层结构.png")


# ---------------------------------------------------------------- 02 身份读取
def fig02():
    W, H = 1800, 900
    img, d = new(W, H)
    t(d, 70, 58, "身份怎么读：图案映射 vs 指针映射", 44, INK, True)

    box(d, 70, 165, 855, 790, RED_BG, RED_LINE, 3, 20)
    t(d, 100, 195, "× 图案映射", 34, RED, True)
    t(d, 100, 245, "麻将 / 扑克式 —— 必须把整列读完", 24, SUB)

    for i, r in enumerate(["7", "6", "5", "4"]):
        x = 110 + i * 140
        box(d, x, 300, x + 125, 475, WHITE, LINE, 2, 12)
        t(d, x + 62, 322, r, 46, INK, True, "mt")
        d.text((x + 62, 436), "♠", font=G(34), fill=INK, anchor="ms")

    t(d, 100, 520, "3 张勉强 · 4 张开始崩 · 5 张以上没人读得出来", 24, RED)
    t(d, 100, 562, "每加一种角色，对照表就多一行 —— 复杂度是乘法", 24, SUB)
    t(d, 100, 640, "→ 这也是「只能靠花色识别」这个直觉的由来：", 24, SUB)
    t(d, 120, 682, "中间那条路是死的，你只剩牌面两个维度可用", 24, SUB)

    box(d, 945, 165, 1730, 790, GREEN_BG, GREEN_LINE, 3, 20)
    t(d, 975, 195, "√ 指针映射", 34, GREEN, True)
    t(d, 975, 245, "只看最上面那 1 张", 24, SUB)

    box(d, 1000, 290, 1210, 560, WHITE, GREEN, 3, 14)
    card_run(d, 1030, 368, "♠K", 50, INK, True)
    t(d, 1030, 460, "石王", 34, INK, True)
    t(d, 1300, 330, "← 名字", 24, SUB)
    t(d, 1300, 400, "← 家族徽记（黑桃 · 守序）", 24, SUB)
    t(d, 1300, 470, "← 基础技（Lv 决定上限）", 24, SUB)

    t(d, 975, 610, "1 次读取 = 名字 + 家族 + 基础技", 24, GREEN)
    t(d, 975, 652, "下面的体牌只承担数值与技艺，不需要被命名", 24, SUB)
    t(d, 975, 710, "→ 可读变体 52 种，内容量只要 17 份", 24, SUB)

    d.ellipse((862, 432, 938, 508), fill=BLUE_BG, outline=BLUE, width=3)
    t(d, 900, 470, "VS", 30, BLUE, True, "mm")
    save(img, "02-身份读取.png")


# ---------------------------------------------------------------- 03 身份矩阵
def fig03():
    W, H = 1900, 1000
    img, d = new(W, H)
    t(d, 100, 48, "身份矩阵：13 份角色 × 4 份家族 = 52 种可读变体", 42, INK, True)
    t(d, 100, 118, "内容量只有 17 份；每扩张一格，只加 4 张脸", 26, SUB)

    ranks = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
    suits = [("♠", "守序", INK), ("♥", "狂战", RED),
             ("♣", "召唤", INK), ("♦", "诡术", RED)]

    cw, ch, gap = 110, 110, 10
    x0, y0 = 300, 300

    for i, r in enumerate(ranks):
        cx = x0 + i * (cw + gap)
        t(d, cx + cw // 2, 258, r, 26, SUB, True, "mm")
        if i >= 10:
            box(d, cx, 300, cx + cw, 300 + 4 * (ch + gap) - gap,
                AMBER_BG, None, 0, 8)

    # 括号：可当主帅
    bx0 = x0 + 10 * (cw + gap)
    bx1 = x0 + 12 * (cw + gap) + cw
    d.line((bx0, 205, bx1, 205), fill=AMBER, width=3)
    d.line((bx0, 195, bx0, 215), fill=AMBER, width=3)
    d.line((bx1, 195, bx1, 215), fill=AMBER, width=3)
    t(d, (bx0 + bx1) // 2, 178, "可当主帅 · 12 个具名角色", 22, AMBER, True, "mb")

    for j, (g, fam, col) in enumerate(suits):
        cy = y0 + j * (ch + gap)
        run(d, 280, cy + ch // 2 + 10,
            [(g, G(28), col), ("  ", F(26, True), col), (fam, F(26, True), col)],
            "rs")
        for i, r in enumerate(ranks):
            cx = x0 + i * (cw + gap)
            hl = i >= 10
            box(d, cx, cy, cx + cw, cy + ch, WHITE,
                AMBER_LINE if hl else LINE, 2, 10)
            t(d, cx + cw // 2, cy + 20, r, 28, col if hl else INK, True, "mt")
            d.text((cx + cw // 2, cy + 94), g, font=G(28), fill=col, anchor="ms")

    notes = [
        (GREEN, "点数 = 位阶", "能否当主帅 / 体牌提供哪一类加成"),
        (BLUE, "花色 = 家族", "能否同列成型 / 流派模板 / 发牌池偏好"),
        (AMBER, "统御上限交给「头牌等级」", "否则 K 永远是唯一最优头牌，角色池会塌缩成一个"),
    ]
    for i, (col, k, v) in enumerate(notes):
        y = 810 + i * 52
        d.ellipse((100, y + 8, 116, y + 24), fill=col)
        t(d, 132, y, k, 25, INK, True)
        t(d, 132 + tw(d, k, 25, True) + 18, y, "— " + v, 24, SUB)
    save(img, "03-身份矩阵.png")


# ---------------------------------------------------------------- 04 承诺梯子
def fig04():
    W, H = 1900, 990
    img, d = new(W, H)
    t(d, 150, 52, "承诺梯子：把「不被拆」变成一个价格", 44, INK, True)
    t(d, 150, 122, "自由度与养成感不必二选一 —— 它们是同一条曲线上的两个可支付点",
      26, SUB)

    d.line((150, 300, 1760, 300), fill=SUB, width=3)
    arrow(d, 1700, 300, 1780, 300, SUB, 3, 14)
    t(d, 150, 262, "自由度", 24, GREEN, True)
    t(d, 1780, 262, "确定性 / 养成", 24, AMBER, True, "rt")

    nodes = [
        (350, GREEN, GREEN_BG, GREEN_LINE, "①", "自由拖拽",
         ["免费 / 花 1 行动", "合列 · 拆列，数值即时重算", "牌级等级一分不丢"]),
        (950, BLUE, BLUE_BG, BLUE_LINE, "②", "誓约（授勋）",
         ["金币，价格随列长递减", "整列焊死，永久不可拆", "列级倍率 + 签名技"]),
        (1550, AMBER, AMBER_BG, AMBER_LINE, "③", "登神（封圣）",
         ["达成条件（3 / 5 / 8 / 13 张）", "整列离场", "图鉴 + 圣物（永久）"]),
    ]

    for cx, col, bg, bl, num, title, rows in nodes:
        d.ellipse((cx - 34, 266, cx + 34, 334), fill=bg, outline=col, width=3)
        t(d, cx, 300, num, 30, col, True, "mm")
        t(d, cx, 352, title, 32, INK, True, "mt")
        box(d, cx - 240, 412, cx + 240, 782, bg, bl, 3, 18)
        labels = ["花费", "结果", "保留"]
        for k, (lab, val) in enumerate(zip(labels, rows)):
            y = 440 + k * 108
            t(d, cx - 214, y, lab, 21, MUTED)
            t(d, cx - 214, y + 30, val, 24, INK)
            if k < 2:
                d.line((cx - 214, y + 82, cx + 214, y + 82), fill=bl, width=2)

    box(d, 150, 822, 1780, 930, AMBER_BG, AMBER_LINE, 3, 18)
    t(d, 965, 842, "玩家「不想被拆」的诉求，用金币买断。",
      28, AMBER, True, "mt")
    t(d, 965, 886, "这是价格问题，不是规则问题。", 24, SUB, False, "mt")
    save(img, "04-承诺梯子.png")


# ---------------------------------------------------------------- 05 空列加价
def fig05():
    W, H = 1700, 870
    img, d = new(W, H)
    t(d, 180, 58, "空列加价：用经济把玩家推向「少而长」", 44, INK, True)
    t(d, 180, 128, "摇牌价 = 2 金 + 斐波那契(空列数)", 26, SUB)

    vals = [2, 3, 4, 5, 7, 10]
    tags = ["满编", "小散", "散", "很散", "快崩", "崩盘"]
    cols = [GREEN, "#059669", AMBER, ORANGE, RED, "#7F1D1D"]

    base_y, top_y = 640, 270
    scale = (base_y - top_y) / 10.0
    d.line((180, base_y, 1560, base_y), fill=SUB, width=3)

    for i, (v, tag, c) in enumerate(zip(vals, tags, cols)):
        cx = 300 + i * 215
        h = v * scale
        box(d, cx - 62, base_y - h, cx + 62, base_y, c, None, 0, 8)
        t(d, cx, base_y - h - 16, f"{v} 金", 28, c, True, "mb")
        t(d, cx, base_y + 16, f"空列 {i}", 24, INK, True, "mt")
        t(d, cx, base_y + 52, tag, 21, MUTED, False, "mt")

    t(d, 180, 760, "→ 空列 = 尚未成形的角色 = 罚金。玩家会自发把牌收拢成少数、长、有名字的阵型。",
      25, INK)
    t(d, 180, 806, "方向不靠 UI 说教，规则自己会推。", 24, SUB)
    save(img, "05-空列加价.png")


# ---------------------------------------------------------------- 06 牌桌线框
def fig06():
    W, H = 2000, 940
    img, d = new(W, H)
    t(d, 67, 30, "牌桌线框（v0.1 示意 · MVP 实跑为 8 列）", 34, INK, True)

    box(d, 60, 92, 1940, 168, WHITE, LINE, 2, 14)
    t(d, 90, 116, "金币 12     行动 2/2     波次 3/12", 28, INK)
    box(d, 1570, 108, 1745, 152, AMBER_BG, AMBER, 2, 10)
    t(d, 1657, 130, "摇牌 4 金", 24, AMBER, True, "mm")
    box(d, 1762, 108, 1922, 152, BLUE_BG, BLUE, 2, 10)
    t(d, 1842, 130, "结束回合", 24, BLUE, True, "mm")

    cols = [
        dict(head="♠K", name="石王", lv=3, cap=5, bonded=False, atk=7, hp=66,
             bodies=[("♠Q", "+1攻 +5血"), ("♠J", "+1攻 +5血")]),
        dict(head="♥Q", name="舞姬", lv=1, cap=3, bonded=True, atk=6, hp=40,
             bodies=[("♥J", "+1攻 +4血"), ("♥10", "+6血")]),
        dict(head="♣J", name="巫祝", lv=2, cap=4, bonded=False, atk=7, hp=32,
             bodies=[("♣10", "+6血")]),
        dict(head="♦J", name="刺客", lv=1, cap=3, bonded=False, atk=6, hp=28,
             bodies=[("♦8", "+6血")]),
        None, None,
    ]

    col_w, gap = 295, 19
    for i, c in enumerate(cols):
        x = 67 + i * (col_w + gap)
        if c is None:
            dash_rect(d, x, 195, x + col_w, 620, LINE, 12, 9, 3)
            t(d, x + col_w // 2, 400, "空列", 28, MUTED, True, "mm")
            t(d, x + col_w // 2, 442, "每空列抬高摇牌价", 21, MUTED, False, "mm")
            continue

        edge = AMBER if c["bonded"] else BLUE
        box(d, x, 195, x + col_w, 345, WHITE, edge, 4 if c["bonded"] else 3, 14)
        card_run(d, x + 16, 254, c["head"], 44, INK, True)
        t(d, x + 16, 270, c["name"], 30, INK, True)
        t(d, x + 16, 314, f"Lv{c['lv']}", 21, MUTED)
        if c["bonded"]:
            box(d, x + 175, 205, x + 281, 241, AMBER, None, 0, 8)
            t(d, x + 228, 223, "已誓约", 19, WHITE, True, "mm")

        y = 356
        for rank, eff in c["bodies"]:
            box(d, x, y, x + col_w, y + 64, WHITE, LINE, 2, 10)
            card_run(d, x + 14, y + 46, rank, 26, INK, True)
            t(d, x + col_w - 14, y + 21, eff, 22, SUB, False, "rt")
            y += 70

        y += 12
        t(d, x + 8, y, f"攻 {c['atk']}    血 {c['hp']}", 26, INK, True)
        y += 38
        t(d, x + 8, y, f"统御 {len(c['bodies']) + 1}/{c['cap']}", 23, MUTED)

    box(d, 67, 668, 1932, 848, BLUE_BG, BLUE_LINE, 2, 14)
    t(d, 87, 686, "待选区（本回合未用的牌 · 下次摇牌清空）", 26, BLUE, True)
    for i, r in enumerate(["♠10", "♥7", "♣4", "♠8"]):
        x = 100 + i * 130
        box(d, x, 728, x + 110, 828, WHITE, LINE, 2, 10)
        card_run(d, x + 55, 784, r, 28, INK, True, "ms")

    t(d, 67, 878,
      "读列顺序：先看最上面那张（身份），再看底部两行数字（攻 / 血 / 统御）。",
      24, SUB)
    save(img, "06-牌桌线框.png")


# ---------------------------------------------------------------- 07 主循环
def fig07():
    W, H = 1900, 900
    img, d = new(W, H)
    t(d, 72, 60, "主循环", 44, INK, True)

    names = ["金币", "摇牌", "待选区", "牌桌（≤6 列）", "战斗结算", "结算奖励"]
    centers = []
    bw, bh, by = 230, 110, 200
    for i, n in enumerate(names):
        x = 72 + i * 305
        centers.append(x + bw // 2)
        box(d, x, by, x + bw, by + bh, WHITE, BLUE_LINE, 2, 14)
        t(d, x + bw // 2, by + bh // 2, n, 25, INK, True, "mm")
        if i < len(names) - 1:
            arrow(d, x + bw + 8, by + bh // 2, x + bw + 67, by + bh // 2, SUB, 3, 12)

    sides = [
        (797, "弃牌堆", "未用牌", GREEN, GREEN_BG, GREEN_LINE),
        (1102, "军团（永久）", "誓约", AMBER, AMBER_BG, AMBER_LINE),
        (1407, "图鉴 / 圣物", "登神", AMBER, AMBER_BG, AMBER_LINE),
    ]
    for cx, label, tag, col, bg, bl in sides:
        arrow(d, cx, by + bh + 6, cx, 470 - 6, SUB, 3, 12)
        t(d, cx + 14, 388, tag, 21, MUTED, False, "lm")
        box(d, cx - 115, 470, cx + 115, 570, bg, bl, 2, 12)
        t(d, cx, 520, label, 23, col, True, "mm")

    d.line((1712, by + bh + 6, 1712, 790), fill=SUB, width=3)
    d.line((1712, 790, 187, 790), fill=SUB, width=3)
    arrow(d, 187, 790, 187, by + bh + 8, SUB, 3, 12)
    t(d, 950, 764, "下一波", 22, SUB, False, "mm")

    t(d, 72, 840, "三处「永久」出口：弃牌堆（可召回）、军团（已誓约）、图鉴（已登神）。",
      24, SUB)
    save(img, "07-主循环.png")


def make_pdf():
    """把全部 PNG 合成一份可直接翻阅的 PDF。"""
    pages = []
    for name in sorted(os.listdir(OUT)):
        if name.lower().endswith(".png"):
            pages.append(Image.open(os.path.join(OUT, name)).convert("RGB"))
    if not pages:
        return
    path = os.path.join(OUT, "图解合集.pdf")
    pages[0].save(path, "PDF", save_all=True, append_images=pages[1:])
    print("wrote", path)


if __name__ == "__main__":
    fig01()
    fig02()
    fig03()
    fig04()
    fig05()
    fig06()
    fig07()
    make_pdf()
    print("done ->", OUT)
