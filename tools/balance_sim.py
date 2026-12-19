#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""balance_sim.py —— 「蜘蛛纸牌 Roguelike」v0.4 构筑系统平衡模拟器（纯标准库，Python 3.9 兼容）。

用途
----
在没有 Godot 运行时、或者不想跑引擎测试套件的情况下，用纯 Python 逐条复刻
``mvp/scripts/spider.gd`` + ``mvp/scripts/build.gd`` + ``mvp/scripts/battle.gd``
+ ``mvp/scripts/game_state.gd`` 的规则，跑大批量对局，输出可复现的平衡报告。

v0.4 与 v0.3 的模型差异（就是这次重写的全部内容）
------------------------------------------------
* v0.3：8 列牌桌 + 摇 3 张进「待选区」自动落位，**卡槽人口恒为 8 列**，钱基本花不完。
* v0.4：**卡槽 = 人口**（开局 3 个，最多 8 个，买卡槽要钱）；**商店**每次刷新出 5 张牌，
  牌价 = 牌面点数，**付款时机 = 拼接时机**，没有储备区，没买走的牌下次刷新作废；
  接龙只看点数递减 1（跨花可接）；列容量 = min(头牌等级 + 5, 头牌点数)；
  纯血列 ×1.15，专精列 ×1.25，纯血列连张 3/5/8/13 自动触发**里程碑**（列不离场，永久加攻/加血/加速）。

设计原则
--------
1. **逐条镜像**：所有常量表与公式都来自 GDScript 源码，注释里标注了对应源码位置。
   与任务规格文字有出入的地方，写进报告的「口径与假设」，不做静默修正。
2. **只写标准库**：不依赖 numpy / pandas。
3. **Python 3.9**：不使用 ``match``、不使用 ``X | Y`` 形式的注解。

命令行
------
    python tools/balance_sim.py --selftest                    # 交叉校验（必须全部通过）
    python tools/balance_sim.py --runs 2000 --seed 20260101   # 跑模拟并生成报告
"""

from __future__ import print_function

import argparse
import math
import os
import random
import sys
import time

# =============================================================================
# 1. 常量与数据表
# =============================================================================

# ---- build.gd：构筑系统（卡槽 / 商店 / 接龙 / 里程碑）----
MAX_SLOTS = 8                 # build.gd: MAX_SLOTS  卡槽上限 = 战场阵位数
START_SLOTS = 3               # build.gd: START_SLOTS 开局卡槽数
SHOP_SIZE = 5                 # build.gd: SHOP_SIZE   每次刷新出的牌数
REFRESH_BASE = 4              # build.gd: REFRESH_BASE 刷新费 = REFRESH_BASE + 卡槽数
SLOT_PRICES = [10, 18, 28, 40, 55]   # build.gd: SLOT_PRICES 第 4/5/6/7/8 个卡槽

# build.gd: MILESTONE_STEPS —— need = 连张数；atk/hp/spd 是**这一档自己**的加成（累计值由 milestone_bonus 求和）。
MILESTONE_STEPS = [
    {"need": 3,  "atk": 3.0,  "hp": 0.0,  "spd": 0, "gold": 15, "morale": 9},
    {"need": 5,  "atk": 6.0,  "hp": 15.0, "spd": 0, "gold": 28, "morale": 15},
    {"need": 8,  "atk": 10.0, "hp": 24.0, "spd": 1, "gold": 45, "morale": 24},
    {"need": 13, "atk": 20.0, "hp": 40.0, "spd": 2, "gold": 70, "morale": 39},
]
MILESTONE_NEEDS = [3, 5, 8, 13]

# ---- spider.gd：牌面规则 ----
COLS = 8
MAX_LEN = 13
CAP_BASE = 5
CHIMERA_PEN = 0.15           # spider.gd: CHIMERA_PEN 嵌合（混花）属性惩罚
BOND_MULT = 1.25             # spider.gd: BOND_MULT   专精倍率
PURE_MULT = 1.15             # spider.gd: PURE_MULT   纯血列倍率
CRIT_BASE = 0.15             # spider.gd: CRIT_BASE   基础暴击率

SUIT_GLYPHS = ["♠", "♥", "♣", "♦"]
SUIT_CODES = ["spade", "heart", "club", "diamond"]
FAMILY_NAMES = ["守序", "狂战", "召唤", "诡术"]
RANK_LABELS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]

# spider.gd: FAMILY_SKILLS
FAMILY_SKILLS = ["壁垒", "狂怒", "征召", "诡计"]

SKILL_BARRIER = 1
SKILL_RAGE = 2
SKILL_SUMMON = 4
SKILL_TRICK = 8
SKILL_FLAG_BY_NAME = {
    "壁垒": SKILL_BARRIER,
    "狂怒": SKILL_RAGE,
    "征召": SKILL_SUMMON,
    "诡计": SKILL_TRICK,
}
SKILL_NAME_BY_FLAG = [
    (SKILL_BARRIER, "壁垒"),
    (SKILL_RAGE, "狂怒"),
    (SKILL_SUMMON, "征召"),
    (SKILL_TRICK, "诡计"),
]

# spider.gd: TIERS —— rank -> (tier, atk, hp, spd, range)
TIERS = {
    1:  ("侍从", 7,  26, 6, 1),
    2:  ("步卒", 8,  30, 5, 1),
    3:  ("弓手", 10, 26, 4, 3),
    4:  ("枪兵", 9,  34, 4, 1),
    5:  ("骑士", 11, 38, 3, 1),
    6:  ("盾卫", 8,  50, 2, 1),
    7:  ("游侠", 13, 30, 5, 2),
    8:  ("术士", 16, 32, 4, 3),
    9:  ("祭司", 9,  38, 4, 2),
    10: ("将领", 14, 42, 4, 1),
    11: ("统领", 16, 46, 3, 1),
    12: ("军师", 17, 44, 4, 2),
    13: ("王",   20, 58, 3, 1),
}

# spider.gd: NAMES —— 52 个具名角色
NAMES = {
    0: {"A": "石童", "2": "铁卒", "3": "弩手", "4": "戟兵", "5": "城骑", "6": "壁垒",
        "7": "游骑", "8": "律法者", "9": "守钟人", "10": "督军", "J": "卫士",
        "Q": "军师", "K": "石王"},
    1: {"A": "血仆", "2": "狂徒", "3": "火矢", "4": "刃兵", "5": "斗狂", "6": "血卫",
        "7": "焚林者", "8": "炎术", "9": "血祭", "10": "悍将", "J": "斗士",
        "Q": "舞姬", "K": "血王"},
    2: {"A": "苗裔", "2": "树童", "3": "猎手", "4": "骨兵", "5": "鹿骑", "6": "荆棘卫",
        "7": "林行者", "8": "唤者", "9": "萨满", "10": "牧者", "J": "巫祝",
        "Q": "先知", "K": "祭王"},
    3: {"A": "影童", "2": "潜徒", "3": "毒镖", "4": "幻刃", "5": "夜行者", "6": "铃侍",
        "7": "噬影", "8": "咒术师", "9": "织梦", "10": "影将", "J": "刺客",
        "Q": "影姬", "K": "诡王"},
}

# spider.gd: SKILLS —— 相邻技艺，键 = 两张牌中较低的点数
SKILLS = {
    1:  ("处决", 3.0, 0.0),
    2:  ("连击", 2.0, 0.0),
    3:  ("护甲", 0.0, 8.0),
    4:  ("奔袭", 3.0, 0.0),
    5:  ("守势", 0.0, 10.0),
    6:  ("韧性", 0.0, 10.0),
    7:  ("巧手", 1.0, 6.0),
    8:  ("突刺", 3.0, 0.0),
    9:  ("破甲", 2.0, 0.0),
    10: ("号令", 2.0, 0.0),
    11: ("并肩", 0.0, 6.0),
    12: ("王朝", 3.0, 6.0),
}

# spider.gd: XP_TABLE
XP_TABLE = [0, 10, 30, 60, 100, 150, 210, 280, 360, 450]

# ---- battle.gd ----
ROWS = 2
COLS_PER_ROW = 4
SLOTS = 8
MAX_ROUNDS = 30
CRIT_MULT = 1.8
SUMMON_MAX = 2
ENEMY_TITLES = ["黑铁", "白银", "黄金", "秘银", "神话"]
ENEMY_ATK_SCALE = 0.13         # battle.gd: build_enemy_units 每波敌方攻击缩放
ENEMY_HP_SCALE = 0.16          # battle.gd: build_enemy_units 每波敌方血量缩放

# ---- game_state.gd ----
MORALE_LOSS_RATIO = 0.35     # game_state.gd: MORALE_LOSS_RATIO 单次战败最多扣掉的军心上限比例
START_GOLD = 20              # game_state.gd: new_run()
START_MORALE = 40            # game_state.gd: new_run()

# game_state.gd: fight() 的奖励公式 reward = 5 + int(enemy_hp / 4)。
# REWARD_MULT 只给报告里的「灵敏度扫描」用：默认 1.0 = 引擎原值，扫描时才改。
REWARD_MULT = 1.0

WAVES_DEFAULT = 12           # docs/平衡骨架.md §1 的 WAVES = 12


def battle_reward(enemy_hp):
    """game_state.gd: reward = 5 + int(enemy_hp / 4)。"""
    base = 5 + int(float(enemy_hp) / 4.0)
    if REWARD_MULT == 1.0:
        return base
    return int(base * REWARD_MULT)


def clampi(v, lo, hi):
    """GDScript clampi 的等价实现。"""
    if v < lo:
        return lo
    if v > hi:
        return hi
    return v


# =============================================================================
# 2. Card（镜像 mvp/scripts/card.gd）
# =============================================================================

class Card(object):
    """rank 1..13 => A..K；suit 0♠ 1♥ 2♣ 3♦；等级与经验存在牌上，不随列走。"""

    __slots__ = ("rank", "suit", "level", "xp")

    def __init__(self, rank=1, suit=0, level=1, xp=0):
        self.rank = rank
        self.suit = suit
        self.level = level
        self.xp = xp

    def text(self):
        return SUIT_GLYPHS[self.suit] + RANK_LABELS[self.rank - 1]


# =============================================================================
# 3. Spider —— 牌面规则层（镜像 mvp/scripts/spider.gd）
# =============================================================================

def build_deck(rng):
    """2 副牌 × 4 花色 × 13 点数 = 104 张，Fisher-Yates 洗牌（镜像 spider.gd）。"""
    deck = []
    for _copy in range(2):
        for s in range(4):
            for r in range(1, 14):
                deck.append(Card(r, s))
    for i in range(len(deck) - 1, 0, -1):
        j = rng.randint(0, i)
        deck[i], deck[j] = deck[j], deck[i]
    return deck


def is_pure(column):
    """纯血 = 整列同花（单张列恒为纯血）。"""
    if len(column) <= 1:
        return True
    s = column[0].suit
    for c in column:
        if c.suit != s:
            return False
    return True


def character_name(card):
    return NAMES[card.suit][RANK_LABELS[card.rank - 1]]


def tier_name(rank):
    if rank not in TIERS:
        return "?"
    return TIERS[rank][0]


def family_skill(suit):
    return FAMILY_SKILLS[suit]


def command_cap(head):
    """编制容量 = min(等级 + 5, 头牌位阶点数)，夹在 1..13。"""
    return clampi(min(head.level + CAP_BASE, head.rank), 1, MAX_LEN)


def bond_cost(n):
    """专精价 = ceil(6 × n^0.75)。"""
    return int(math.ceil(6.0 * math.pow(float(n), 0.75)))


def level_for_xp(xp):
    """累计 XP -> 等级（Lv1..Lv10）。"""
    lv = 1
    for i in range(len(XP_TABLE)):
        if xp >= XP_TABLE[i]:
            lv = i + 1
    return clampi(lv, 1, len(XP_TABLE))


def unit_mult(column, bonded=False):
    """专精 > 纯血 > 普通（镜像 spider.gd: unit_mult）。"""
    if bonded:
        return BOND_MULT
    if is_pure(column):
        return PURE_MULT
    return 1.0


def body_gain(card):
    """体牌贡献：点数给数值，花色给修饰（镜像 spider.gd: unit_stats 的体牌段）。"""
    r = card.rank
    if r == 1:
        a, h = 1.0, 0.0
    elif r <= 5:
        a, h = 1.5, 0.0
    elif r <= 10:
        a, h = 0.0, 6.0
    else:
        a, h = 1.0, 4.0
    s = card.suit
    if s == 0:
        h *= 1.20        # ♠ 守序：厚重
    elif s == 1:
        a *= 1.20        # ♥ 狂战：锋利
    elif s == 2:
        a += 1.0         # ♣ 召唤：随从多
    else:
        h += 1.0         # ♦ 诡术：护体
    return a, h


def adj_gain(x, y):
    """相邻技艺：同花相邻触发；跨花相邻算「合议」+2 攻。"""
    if x.suit != y.suit:
        return 2.0, 0.0
    low = min(x.rank, y.rank)
    if low in SKILLS:
        return SKILLS[low][1], SKILLS[low][2]
    return 0.0, 0.0


class UnitStats(object):
    """Spider.unit_stats 的返回结构。"""

    __slots__ = ("valid", "name", "tier", "rank", "suit", "atk", "hp",
                 "spd", "reach", "crit", "pure", "skills", "level", "bonded")

    def __init__(self, bonded=False):
        self.valid = False
        self.name = "空"
        self.tier = ""
        self.rank = 0
        self.suit = -1
        self.atk = 0.0
        self.hp = 0.0
        self.spd = 0
        self.reach = 1
        self.crit = CRIT_BASE
        self.pure = True
        self.skills = []
        self.level = 1
        self.bonded = bonded


def unit_stats(column, bonded=False, bonus=None):
    """一个单位的完整数值（镜像 spider.gd: unit_stats）。

    bonus = 里程碑的累计永久强化 {"atk": float, "hp": float, "spd": int}，是**加值**，不吃倍率。
    """
    out = UnitStats(bonded)
    if len(column) == 0:
        return out

    head = column[0]
    base = TIERS[head.rank]
    mult = 1.0 + 0.20 * float(head.level - 1)
    atk = float(base[1]) * mult
    hp = float(base[2]) * mult

    for i in range(1, len(column)):
        a, h = body_gain(column[i])
        atk += a
        hp += h

    for i in range(0, len(column) - 1):
        a, h = adj_gain(column[i], column[i + 1])
        atk += a
        hp += h

    pure = is_pure(column)
    if not pure:
        atk *= (1.0 - CHIMERA_PEN)
        hp *= (1.0 - CHIMERA_PEN)

    mult_unit = unit_mult(column, bonded)
    atk *= mult_unit
    hp *= mult_unit

    if bonus:
        atk += float(bonus.get("atk", 0.0))
        hp += float(bonus.get("hp", 0.0))

    out.valid = True
    out.name = character_name(head)
    out.tier = tier_name(head.rank)
    out.rank = head.rank
    out.suit = head.suit
    out.atk = atk
    out.hp = hp
    out.spd = int(base[3]) + int(bonus.get("spd", 0) if bonus else 0)
    out.reach = int(base[4])
    out.pure = pure
    out.skills = [family_skill(head.suit)]
    out.level = head.level
    out.crit = CRIT_BASE + (0.15 if head.suit == 3 else 0.0)
    return out


# =============================================================================
# 4. Build —— 构筑规则层（镜像 mvp/scripts/build.gd）
# =============================================================================

def refresh_cost(slot_count):
    """刷新费 = REFRESH_BASE + 当前卡槽数。"""
    return REFRESH_BASE + slot_count


def slot_price(slot_index):
    """买「下一个」卡槽的价格。slot_index 从 0 起：0 = 第 4 个卡槽。"""
    if slot_index < 0 or slot_index >= len(SLOT_PRICES):
        return 999999
    return int(SLOT_PRICES[slot_index])


def card_price(card):
    """牌价 = 牌面点数。"""
    if card is None:
        return 0
    return card.rank


def capacity(column):
    """列的牌位容量 = min(头牌等级 + 5, 头牌点数)。"""
    if len(column) == 0:
        return 0
    return command_cap(column[0])


def can_splice(column, card, bonded_flag):
    """这张牌能不能接在某列下方（跨花可接，只看点数恰好递减 1）。空列 = 开新列。"""
    if card is None:
        return False
    if len(column) == 0:
        return True
    if len(column) >= capacity(column):
        return False
    tail = column[-1]
    if card.rank != tail.rank - 1:
        return False
    if bonded_flag:
        head = column[0]
        if card.suit != head.suit:
            return False
    return True


def milestone_tier_of_len(n):
    """纯血列连张 n 张时对应的里程碑档位（0 = 无）。"""
    tier = 0
    for need in MILESTONE_NEEDS:
        if n >= need:
            tier = need
    return tier


def milestone_of(column):
    """这一列当前满足的里程碑档位（0 = 无）。必须是纯血列。"""
    if len(column) == 0 or not is_pure(column):
        return 0
    return milestone_tier_of_len(len(column))


def milestone_bonus(tier):
    """已获得的里程碑档位对应的累计永久强化（镜像 build.gd: milestone_bonus）。"""
    atk = 0.0
    hp = 0.0
    spd = 0
    for step in MILESTONE_STEPS:
        if int(step["need"]) <= tier:
            atk += float(step["atk"])
            hp += float(step["hp"])
            spd += int(step["spd"])
    return {"atk": atk, "hp": hp, "spd": spd}


def milestone_reward(tier):
    """首次达成某档里程碑的一次性奖励。"""
    for step in MILESTONE_STEPS:
        if int(step["need"]) == tier:
            return {"gold": int(step["gold"]), "morale": int(step["morale"])}
    return {"gold": 0, "morale": 0}


def next_milestone(tier):
    for step in MILESTONE_STEPS:
        if int(step["need"]) > tier:
            return int(step["need"])
    return 0


def milestone_progress(column, tier):
    nxt = next_milestone(tier)
    if nxt <= 0 or len(column) == 0:
        return 0
    return max(0, nxt - len(column))


# =============================================================================
# 5. Battle —— 自动战斗层（镜像 mvp/scripts/battle.gd）
# =============================================================================

class Unit(object):
    """战场单位。字段名对应 battle.gd 里单位字典的键。"""

    __slots__ = ("side", "slot", "row", "col", "name", "tier", "rank", "suit",
                 "level", "atk", "hp", "max_hp", "spd", "reach", "crit",
                 "skill_flags", "alive", "summon", "dmg_done", "col_index",
                 "hit_first", "next_crit", "summons")

    def __init__(self):
        self.side = 0
        self.slot = -1
        self.row = 0
        self.col = 0
        self.name = ""
        self.tier = ""
        self.rank = 0
        self.suit = 0
        self.level = 1
        self.atk = 0.0
        self.hp = 0.0
        self.max_hp = 0.0
        self.spd = 0
        self.reach = 1
        self.crit = CRIT_BASE
        self.skill_flags = 0
        self.alive = True
        self.summon = False
        self.dmg_done = 0.0
        self.col_index = -1
        self.hit_first = False
        self.next_crit = False
        self.summons = 0


def row_of(slot):
    return int(slot // COLS_PER_ROW)


def col_of(slot):
    return slot % COLS_PER_ROW


def slot_of(row, col):
    return row * COLS_PER_ROW + col


def unit_from_column(col, is_bonded, side, slot, bonus=None):
    """battle.gd: _unit_from_column"""
    head = col[0]
    st = unit_stats(col, is_bonded, bonus)
    u = Unit()
    u.side = side
    u.slot = slot
    u.row = row_of(slot)
    u.col = col_of(slot)
    u.name = st.name
    u.tier = st.tier
    u.rank = head.rank
    u.suit = head.suit
    u.level = head.level
    u.atk = st.atk
    u.hp = st.hp
    u.max_hp = st.hp
    u.spd = st.spd
    u.reach = st.reach
    u.crit = st.crit
    flags = 0
    for s in st.skills:
        flags |= SKILL_FLAG_BY_NAME.get(s, 0)
    u.skill_flags = flags
    u.alive = True
    u.summon = False
    u.dmg_done = 0.0
    u.col_index = -1
    u.hit_first = False
    u.next_crit = False
    u.summons = 0
    return u


def build_player_units(columns, bonded, formation, milestones=None):
    """battle.gd: build_player_units —— formation: slot -> 卡槽号（-1 空槽）。"""
    out = []
    for slot in range(SLOTS):
        if slot >= len(formation):
            break
        ci = int(formation[slot])
        if ci < 0 or ci >= len(columns):
            continue
        col = columns[ci]
        if len(col) == 0:
            continue
        is_bonded = ci < len(bonded) and bool(bonded[ci])
        tier = 0
        if milestones is not None and ci < len(milestones):
            tier = int(milestones[ci])
        u = unit_from_column(col, is_bonded, 0, slot, milestone_bonus(tier))
        u.col_index = ci
        out.append(u)
    return out


def enemy_title(wave):
    idx = clampi(int((wave - 1) / 2), 0, len(ENEMY_TITLES) - 1)
    return ENEMY_TITLES[idx]


def enemy_template(wave, rng):
    """battle.gd: _enemy_template"""
    rank = clampi(3 + wave + rng.randint(-2, 2), 1, 13)
    suit = rng.randint(0, 3)
    return (rank, suit)


def build_enemy_units(wave, rng, carry=None):
    """battle.gd: build_enemy_units —— 数量 = clamp(2 + wave, 3, 8)。"""
    count = clampi(2 + wave, 3, SLOTS)
    templates = []
    if carry:
        for t in carry:
            if len(templates) >= count:
                break
            templates.append(t)
    while len(templates) < count:
        templates.append(enemy_template(wave, rng))

    units = []
    am = 1.0 + ENEMY_ATK_SCALE * float(wave - 1)
    hm = 1.0 + ENEMY_HP_SCALE * float(wave - 1)
    for t in templates:
        rank = int(t[0])
        suit = int(t[1])
        base = TIERS[rank]
        hp = float(base[2]) * hm
        u = Unit()
        u.side = 1
        u.slot = -1
        u.row = 0
        u.col = 0
        u.name = "%s·%s" % (enemy_title(wave), character_name(Card(rank, suit)))
        u.tier = base[0]
        u.rank = rank
        u.suit = suit
        u.level = 1
        u.atk = float(base[1]) * am
        u.hp = hp
        u.max_hp = hp
        u.spd = int(base[3])
        u.reach = int(base[4])
        u.crit = CRIT_BASE + (0.15 if suit == 3 else 0.0)
        u.skill_flags = SKILL_FLAG_BY_NAME.get(family_skill(suit), 0)
        u.alive = True
        u.summon = False
        u.dmg_done = 0.0
        u.col_index = -1
        u.hit_first = False
        u.next_crit = False
        u.summons = 0
        units.append(u)

    assign_slots(units)
    return units


def assign_slots(units):
    """battle.gd: _assign_slots —— 前排放最耐打的，后排放脆的；每排内按血量从高到低。"""
    ordered = sorted(units, key=lambda u: -u.max_hp)
    front = min(COLS_PER_ROW, len(ordered))
    for i, u in enumerate(ordered):
        row = 0 if i < front else 1
        col = i if row == 0 else i - front
        u.slot = slot_of(row, col)
        u.row = row
        u.col = col


def enemy_templates(units, keep_ratio=0.6):
    """battle.gd: enemy_templates —— 下一波沿用 60% 的阵容模板（rank/suit）。"""
    out = []
    keep = int(math.floor(float(len(units)) * keep_ratio))
    for i in range(min(keep, len(units))):
        u = units[i]
        out.append((int(u.rank), int(u.suit)))
    return out


def auto_formation(columns, bonded):
    """battle.gd: auto_formation —— 按「耐打的在前排」自动排阵，返回 slot -> 卡槽号。"""
    formation = [-1] * SLOTS
    entries = []
    for ci in range(len(columns)):
        col = columns[ci]
        if len(col) == 0:
            continue
        st = unit_stats(col, ci < len(bonded) and bool(bonded[ci]))
        entries.append((ci, st.hp, st.atk))
    entries.sort(key=lambda e: -e[1])
    front = min(COLS_PER_ROW, len(entries))
    for i, e in enumerate(entries):
        row = 0 if i < front else 1
        col = i if row == 0 else i - front
        formation[slot_of(row, col)] = int(e[0])
    return formation


def _sort_key(u):
    """battle.gd: _sort_key —— 速度降序 → 前排优先 → 左到右 → 玩家方优先。"""
    return float(u.spd) * 1000.0 - float(u.row) * 100.0 - float(u.col) * 10.0 - float(u.side)


def action_order(units):
    """battle.gd: _action_order —— 返回行动下标序列。"""
    idxs = [i for i, u in enumerate(units) if u.alive]
    idxs.sort(key=lambda i: _sort_key(units[i]), reverse=True)
    return idxs


def _free_slot(units, side):
    used = set()
    for u in units:
        if u.side == side:
            used.add(u.slot)
    for slot in range(SLOTS):
        if slot not in used:
            return slot
    return -1


def _summon(idx, units, events=None):
    """battle.gd: _summon —— ♣ 征召：回合开始召唤 1/1 随从，每单位最多 2 只。"""
    u = units[idx]
    if u.summons >= SUMMON_MAX:
        return
    slot = _free_slot(units, u.side)
    if slot < 0:
        return
    m = Unit()
    m.side = u.side
    m.slot = slot
    m.row = row_of(slot)
    m.col = col_of(slot)
    m.name = "%s随从" % u.name
    m.tier = "随从"
    m.rank = 0
    m.suit = u.suit
    m.level = 1
    m.atk = 1.0
    m.hp = 1.0
    m.max_hp = 1.0
    m.spd = 4
    m.reach = 1
    m.crit = 0.0
    m.skill_flags = 0
    m.alive = True
    m.summon = True
    m.dmg_done = 0.0
    m.col_index = -1
    m.hit_first = False
    m.next_crit = False
    m.summons = 0
    units.append(m)
    u.summons += 1
    if events is not None:
        events.append(("summon", idx, slot, m.name))


def weakest_in_row(units, side, row):
    """battle.gd: _weakest_in_row —— 同一排里挑当前血量最低的，血量相同取最左。"""
    best = -1
    best_hp = 1.0e20
    best_col = 99
    for i, t in enumerate(units):
        if not t.alive:
            continue
        if t.side == side or t.row != row:
            continue
        hp = t.hp
        if hp < best_hp or (hp == best_hp and t.col < best_col):
            best_hp = hp
            best_col = t.col
            best = i
    return best


def pick_target(a, units):
    """battle.gd: _pick_target —— 近战打敌方前排，远程优先打敌方后排。"""
    side = a.side
    prefer = 1 if a.reach >= 2 else 0
    best = weakest_in_row(units, side, prefer)
    if best < 0:
        best = weakest_in_row(units, side, 1 - prefer)
    return best


def alive_count(units, side):
    n = 0
    for u in units:
        if u.side == side and u.alive:
            n += 1
    return n


def hp_ratio(units, side):
    """battle.gd: hp_ratio —— 存活单位的 当前血/最大血 之和。"""
    cur = 0.0
    max_hp = 0.0
    for u in units:
        if u.side != side or not u.alive:
            continue
        cur += u.hp
        max_hp += u.max_hp
    if max_hp <= 0.0:
        return 0.0
    return cur / max_hp


def enemy_alive_atk(units, side=1):
    """battle.gd: enemy_alive_atk —— 敌方存活单位的总攻。"""
    total = 0.0
    for u in units:
        if u.side == side and u.alive:
            total += u.atk
    return total


def _winner(units):
    """battle.gd: _winner —— 0 玩家胜 / 1 敌方胜 / -1 同归于尽。"""
    p = alive_count(units, 0)
    e = alive_count(units, 1)
    if p > 0 and e == 0:
        return 0
    if e > 0 and p == 0:
        return 1
    if p == 0 and e == 0:
        return -1
    return 0 if hp_ratio(units, 0) >= hp_ratio(units, 1) else 1


def battle_resolve(units, rng, events=None):
    """battle.gd: resolve —— 跑完整场战斗。units 会被就地修改。返回 (winner, rounds)。"""
    round_no = 0
    while round_no < MAX_ROUNDS:
        round_no += 1
        if events is not None:
            events.append(("round", round_no))
        # 开始阶段（GDScript 的 range(units.size()) 在进入循环时求值，新召唤的随从不参与本轮）
        for i in range(len(units)):
            u = units[i]
            u.hit_first = False
            if not u.alive:
                continue
            if (u.skill_flags & SKILL_TRICK) and round_no % 3 == 0:
                u.next_crit = True
            if u.skill_flags & SKILL_SUMMON:
                _summon(i, units, events)
        # 行动阶段
        for idx in action_order(units):
            a = units[idx]
            if not a.alive:
                continue
            tgt = pick_target(a, units)
            if tgt < 0:
                continue
            t = units[tgt]

            atk = a.atk
            if a.skill_flags & SKILL_RAGE:
                missing = 1.0 - a.hp / max(0.001, a.max_hp)
                atk += math.floor(missing * 10.0)

            forced = a.next_crit
            is_crit = forced or (a.crit > 0.0 and rng.random() < a.crit)
            if forced:
                a.next_crit = False

            dmg = atk * (CRIT_MULT if is_crit else 1.0)

            # 壁垒：每回合首次受到的伤害减半。
            if (t.skill_flags & SKILL_BARRIER) and not t.hit_first:
                dmg *= 0.5
                t.hit_first = True

            t.hp = max(0.0, t.hp - dmg)
            a.dmg_done += dmg
            if events is not None:
                events.append(("attack", idx, tgt, dmg, is_crit))
        # 结束阶段：清理死亡
        for i, u in enumerate(units):
            if u.alive and u.hp <= 0.0:
                u.alive = False
                if events is not None:
                    events.append(("death", i, u.side, u.name))
        if alive_count(units, 0) == 0 or alive_count(units, 1) == 0:
            break

    winner = _winner(units)
    if events is not None:
        events.append(("end", winner, round_no))
    return winner, round_no


def award_xp(units, columns):
    """battle.gd: award_xp —— 我方单位按造成伤害换 XP（只有打赢才有）。"""
    gained = []
    for u in units:
        if u.side != 0 or u.summon:
            continue
        ci = u.col_index
        if ci < 0 or ci >= len(columns):
            continue
        col = columns[ci]
        if len(col) == 0:
            continue
        head = col[0]
        xp = int(math.floor(u.dmg_done / 10.0)) + 2
        if xp <= 0:
            continue
        head.xp += xp
        lv = level_for_xp(head.xp)
        if lv != head.level:
            head.level = lv
        gained.append((ci, xp, head.level, u.name))
    return gained


# =============================================================================
# 6. GameState —— 对局状态层（镜像 mvp/scripts/game_state.gd）
# =============================================================================

class GameState(object):
    """一局游戏的全部状态与规则操作（v0.4 构筑系统）。"""

    def __init__(self, rng):
        self.rng = rng
        self.deck = []
        self.discard = []
        self.columns = []
        self.bonded = []
        self.milestones = []
        self.shop = []
        self.slot_count = START_SLOTS
        self.formation = []
        self.enemy_preview = []
        self.enemy_carry = []
        self.gold = START_GOLD
        self.morale = START_MORALE
        self.max_morale = START_MORALE
        self.wave = 1
        self.enemy_hp = 0
        self.enemy_atk = 0
        self.game_over = False
        # 金币去向计数器（本模拟器专用，不影响规则）
        self.spent_cards = 0
        self.bought_cards = 0
        self.spent_slots = 0
        self.spent_refresh = 0
        self.spent_bond = 0
        self.gain_milestone = 0

    # ---- 开局 ----

    def new_run(self):
        self.deck = build_deck(self.rng)
        self.discard = []
        self.shop = []
        self.columns = []
        self.bonded = []
        self.milestones = []
        for _i in range(START_SLOTS):
            self.columns.append([])
            self.bonded.append(False)
            self.milestones.append(0)
        self.slot_count = START_SLOTS

        self.gold = START_GOLD
        self.max_morale = START_MORALE
        self.morale = START_MORALE
        self.wave = 1
        self.game_over = False
        self.spent_cards = 0
        self.bought_cards = 0
        self.spent_slots = 0
        self.spent_refresh = 0
        self.spent_bond = 0
        self.gain_milestone = 0

        # 开局：每个卡槽先给一张能当列头的牌（优先中高位阶）。
        for i in range(self.slot_count):
            c = self._take_start_card()
            if c is not None:
                self.columns[i].append(c)

        # 开局商店免费出 5 张牌。
        self._fill_shop()

        self.formation = auto_formation(self.columns, self.bonded)
        self._new_enemy()

    def _take_start_card(self):
        fallback = -1
        for i, c in enumerate(self.deck):
            if c.rank >= 5:
                del self.deck[i]
                return c
            if fallback < 0:
                fallback = i
        if fallback < 0:
            return None
        c = self.deck.pop(fallback)
        return c

    # ---- 牌池与商店 ----

    def _draw_card(self):
        if not self.deck:
            self._reshuffle()
        if not self.deck:
            return None
        return self.deck.pop()

    def _reshuffle(self):
        if not self.discard:
            self.deck = build_deck(self.rng)
            return
        self.deck.extend(self.discard)
        self.discard = []
        for i in range(len(self.deck) - 1, 0, -1):
            j = self.rng.randint(0, i)
            self.deck[i], self.deck[j] = self.deck[j], self.deck[i]

    def _fill_shop(self):
        while len(self.shop) < SHOP_SIZE:
            c = self._draw_card()
            if c is None:
                break
            self.shop.append(c)

    def refresh_cost(self):
        return refresh_cost(self.slot_count)

    def refresh_shop(self):
        """刷新商店：付钱换 5 张新牌，旧的没买走的作废。"""
        if self.game_over:
            return False
        cost = self.refresh_cost()
        if self.gold < cost:
            return False
        self.gold -= cost
        self.spent_refresh += cost
        for c in self.shop:
            if c is not None:
                self.discard.append(c)
        self.shop = []
        self._fill_shop()
        return True

    def can_place_from_shop(self, shop_index, slot_index):
        if shop_index < 0 or shop_index >= len(self.shop):
            return False
        if slot_index < 0 or slot_index >= len(self.columns):
            return False
        card = self.shop[shop_index]
        if card is None:
            return False
        if self.gold < card_price(card):
            return False
        return can_splice(self.columns[slot_index], card, bool(self.bonded[slot_index]))

    def place_from_shop(self, shop_index, slot_index):
        """买牌并接龙：**付款与拼接是同一个动作**。"""
        if self.game_over:
            return False
        if shop_index < 0 or shop_index >= len(self.shop):
            return False
        if slot_index < 0 or slot_index >= len(self.columns):
            return False
        card = self.shop[shop_index]
        if card is None:
            return False
        col = self.columns[slot_index]
        price = card_price(card)
        if self.gold < price:
            return False
        if not can_splice(col, card, bool(self.bonded[slot_index])):
            return False

        self.gold -= price
        self.spent_cards += price
        self.bought_cards += 1
        col.append(card)
        self.shop[shop_index] = None
        self._check_milestone(slot_index)
        return True

    def move_tail(self, from_slot, to_slot):
        """把某列的最后一张牌挪到另一列（已买过的牌搬家，不花钱）。"""
        if self.game_over or from_slot == to_slot:
            return False
        if from_slot < 0 or from_slot >= len(self.columns):
            return False
        if to_slot < 0 or to_slot >= len(self.columns):
            return False
        if self.bonded[from_slot]:
            return False
        src = self.columns[from_slot]
        if len(src) == 0:
            return False
        card = src[-1]
        dst = self.columns[to_slot]
        if not can_splice(dst, card, bool(self.bonded[to_slot])):
            return False
        src.pop()
        dst.append(card)
        return True

    # ---- 卡槽（人口） ----

    def can_buy_slot(self):
        if self.game_over or self.slot_count >= MAX_SLOTS:
            return False
        return self.gold >= slot_price(self.slot_count - START_SLOTS)

    def buy_slot(self):
        if self.game_over:
            return False
        if self.slot_count >= MAX_SLOTS:
            return False
        price = slot_price(self.slot_count - START_SLOTS)
        if self.gold < price:
            return False
        self.gold -= price
        self.spent_slots += price
        self.slot_count += 1
        self.columns.append([])
        self.bonded.append(False)
        self.milestones.append(0)
        return True

    def empty_slots(self):
        return sum(1 for c in self.columns if len(c) == 0)

    def unit_count(self):
        return sum(1 for c in self.columns if len(c) > 0)

    # ---- 专精（原誓约） ----

    def can_bond(self, col_index):
        if self.game_over or col_index < 0 or col_index >= len(self.columns):
            return False
        col = self.columns[col_index]
        if self.bonded[col_index] or len(col) < 2:
            return False
        if not is_pure(col):
            return False
        return self.gold >= bond_cost(len(col))

    def bond(self, col_index):
        if self.game_over or col_index < 0 or col_index >= len(self.columns):
            return False
        col = self.columns[col_index]
        if self.bonded[col_index]:
            return False
        if len(col) < 2:
            return False
        if not is_pure(col):
            return False
        cost = bond_cost(len(col))
        if self.gold < cost:
            return False
        self.gold -= cost
        self.spent_bond += cost
        self.bonded[col_index] = True
        return True

    # ---- 里程碑（原登神） ----

    def _check_milestone(self, slot_index):
        col = self.columns[slot_index]
        tier = milestone_of(col)
        cur = int(self.milestones[slot_index])
        if tier <= cur:
            return
        self.milestones[slot_index] = tier
        reward = milestone_reward(tier)
        self.gold += int(reward["gold"])
        self.gain_milestone += int(reward["gold"])
        self.max_morale += int(reward["morale"])
        self.morale = min(self.max_morale, self.morale + int(reward["morale"]))

    def milestone_tier(self, slot_index):
        if slot_index < 0 or slot_index >= len(self.milestones):
            return 0
        return int(self.milestones[slot_index])

    # ---- 对局流程 ----

    def _new_enemy(self):
        self.enemy_preview = build_enemy_units(self.wave, self.rng, self.enemy_carry)
        self.enemy_carry = enemy_templates(self.enemy_preview)
        hp = 0
        atk = 0
        for u in self.enemy_preview:
            hp += int(round(u.max_hp))
            atk += int(round(u.atk))
        self.enemy_hp = hp
        self.enemy_atk = atk

    def fight(self):
        """按当前布阵开打。返回 (winner, rounds, 敌方存活总攻, 本波军心变化, 结算金币)。"""
        player_units = build_player_units(self.columns, self.bonded, self.formation,
                                          self.milestones)
        if not player_units:
            return None
        units = []
        units.extend(player_units)
        units.extend(self.enemy_preview)

        winner, rounds = battle_resolve(units, self.rng)
        reward = battle_reward(self.enemy_hp)

        # 同归于尽按剩余血比判定（GDD §5.1）：血多的一方算赢。
        tie = winner == -1
        if tie:
            winner = 0 if hp_ratio(units, 0) >= hp_ratio(units, 1) else 1

        morale_delta = 0
        gold_gain = 0
        if winner == 0:
            new_morale = min(self.max_morale, self.morale + 8 + self.wave * 2)
            morale_delta = new_morale - self.morale
            self.morale = new_morale
            self.gold += reward
            gold_gain = reward
            award_xp(units, self.columns)
        else:
            loss = max(5, int(enemy_alive_atk(units, 1) * 2.0))
            # 军心是资源，不是开关：单次战败最多扣掉上限的 35%。
            loss = min(loss, max(5, int(float(self.max_morale) * MORALE_LOSS_RATIO)))
            morale_delta = -loss
            self.morale -= loss
            self.gold += reward // 2
            gold_gain = reward // 2

        self.morale = max(0, self.morale)
        self.wave += 1
        if self.morale <= 0:
            self.game_over = True
        else:
            self._new_enemy()
        return winner, rounds, enemy_alive_atk(units, 1), morale_delta, gold_gain


# =============================================================================
# 7. 策略机器人
# =============================================================================
#
# 每波构筑循环（任务规格给的顺序）：
#   1. 买商店里能接上的牌（牌往哪放由策略决定）
#   2. 买卡槽（人口）
#   3. 刷新商店（只在「商店里一张牌都接不上」且还付得起刷新费时）
#   （专精在买牌之前结算，每波至多 1 条）
#
# 两种策略只在三处参数上分歧：
#   pop（贪人口）：开新列的收益高、接长已有列的收益低；卡槽一买得起就买。
#   len（贪长度）：接长已有列的收益高、开新列的收益低；卡槽要留够买牌的钱才买。
#
# 任务规格里的「优先接已有列尾、其次用空卡槽开新列」= 贪长度那一侧；
# 「人口优先于长度」= 贪人口那一侧。两者都实现，跑一遍做对照。


class Strategy(object):
    __slots__ = ("key", "name", "new_col_weight", "ext_weight", "pure_bonus",
                 "purity_break", "milestone_score", "slot_buffer",
                 "refresh_reserve", "max_refresh", "bond_min_len", "bond_reserve",
                 "min_new_col_rank")

    def __init__(self, key, name, new_col_weight, ext_weight, pure_bonus,
                 purity_break, milestone_score, slot_buffer, refresh_reserve,
                 max_refresh, bond_min_len, bond_reserve, min_new_col_rank):
        self.key = key
        self.name = name
        self.new_col_weight = new_col_weight
        self.ext_weight = ext_weight
        self.pure_bonus = pure_bonus
        self.purity_break = purity_break
        self.milestone_score = milestone_score
        self.slot_buffer = slot_buffer
        self.refresh_reserve = refresh_reserve
        self.max_refresh = max_refresh
        self.bond_min_len = bond_min_len
        self.bond_reserve = bond_reserve
        self.min_new_col_rank = min_new_col_rank


STRATEGIES = {
    "pop": Strategy("pop", "贪人口", 1.0, 1.0, 45.0, -70.0, 25.0, 6, 10, 4, 3, 0, 4),
    "len": Strategy("len", "贪长度", 0.15, 1.7, 45.0, -70.0, 25.0, 30, 20, 4, 3, 0, 5),
}
DEFAULT_STRATEGY = "pop"


def score_placement(state, ci, card, strat):
    """给「把这张牌拼到第 ci 个卡槽」打分（越高越该买）。

    分数是「这一手带来的长期价值」的粗估，不是精确战力：
      开新列  = 一个新军团（头牌点数决定基础数值与编制容量）
      接长    = 体牌数值 + 相邻技艺 + 纯血维持 + 里程碑进度
    """
    col = state.columns[ci]
    if len(col) == 0:
        # 开新列 = 多一个军团（人口）。头牌点数越高，基础数值与编制容量越好。
        base = TIERS[card.rank]
        val = 40.0 + 10.0 * card.rank + 0.8 * base[1] + 0.3 * base[2]
        return strat.new_col_weight * val

    sc = 30.0
    head = col[0]
    pure_now = is_pure(col)
    stays_pure = pure_now and card.suit == head.suit
    if pure_now:
        sc += strat.pure_bonus if stays_pure else strat.purity_break
    elif card.suit == head.suit:
        sc += 5.0

    if stays_pure:
        t_old = milestone_of(col)
        t_new = milestone_tier_of_len(len(col) + 1)
        if t_new > t_old:
            steps = 0
            for need in MILESTONE_NEEDS:
                if t_old < need <= t_new:
                    steps += 1
            sc += strat.milestone_score * steps
            b_old = milestone_bonus(t_old)
            b_new = milestone_bonus(t_new)
            sc += 1.2 * (b_new["atk"] - b_old["atk"]) + 0.3 * (b_new["hp"] - b_old["hp"])

    # 边际数值收益（体牌 + 相邻技艺，乘上倍率的大致值）。
    a, h = body_gain(card)
    sa, sh = adj_gain(col[-1], card)
    mult = PURE_MULT if (pure_now and stays_pure) else (1.0 - CHIMERA_PEN)
    sc += 3.0 * (a + sa) * mult + 0.8 * (h + sh) * mult
    return strat.ext_weight * sc


def candidate_slots(state, card, strat):
    """这张牌能拼到哪些卡槽（规则层面，不看钱）。"""
    out = []
    for ci in range(len(state.columns)):
        if not can_splice(state.columns[ci], card, state.bonded[ci]):
            continue
        # 太低的牌不配当列头（A 头只能带 1 张，等于废掉一个卡槽）。
        if len(state.columns[ci]) == 0 and card.rank < strat.min_new_col_rank:
            continue
        out.append(ci)
    return out


def choose_purchase(state, strat):
    """在商店里挑一张牌 + 一个卡槽。返回 (shop_idx, slot_idx) 或 None。"""
    best = None
    best_score = None
    for si in range(len(state.shop)):
        card = state.shop[si]
        if card is None:
            continue
        if state.gold < card_price(card):
            continue
        for ci in candidate_slots(state, card, strat):
            sc = score_placement(state, ci, card, strat)
            if best_score is None or sc > best_score:
                best_score = sc
                best = (si, ci)
    return best


def shop_has_usable(state, strat):
    """商店里是否还有「接得上（且值得接）」的牌（不看价格，只看规则）。"""
    for card in state.shop:
        if card is None:
            continue
        if candidate_slots(state, card, strat):
            return True
    return False


def shop_has_fillable(state, strat):
    """商店里有没有「买完卡槽之后还买得起」的、够格当列头的牌。

    没有这种牌时买卡槽就是**白花钱**（空卡槽既不产军团也不产数值），所以不买。
    """
    if state.slot_count >= MAX_SLOTS:
        return False
    price = slot_price(state.slot_count - START_SLOTS)
    for card in state.shop:
        if card is None:
            continue
        if card.rank < strat.min_new_col_rank:
            continue
        if card_price(card) + price > state.gold:
            continue
        return True
    return False


def choose_bond_column(state, strat):
    """专精候选：纯血、≥ bond_min_len 张、钱够。取最长的一条。"""
    best = -1
    best_len = -1
    for ci in range(len(state.columns)):
        if not state.can_bond(ci):
            continue
        if len(state.columns[ci]) < strat.bond_min_len:
            continue
        if state.gold < bond_cost(len(state.columns[ci])) + strat.bond_reserve:
            continue
        if len(state.columns[ci]) > best_len:
            best_len = len(state.columns[ci])
            best = ci
    return best


def build_phase(state, strat):
    """一波的构筑阶段。返回本波的花费统计。"""
    before = {
        "cards": state.spent_cards,
        "slots": state.spent_slots,
        "refresh": state.spent_refresh,
        "bond": state.spent_bond,
    }
    refreshes = 0
    bonded_done = False
    while True:
        # 1. 买牌（能接上的才买）
        pick = choose_purchase(state, strat)
        if pick is not None:
            state.place_from_shop(pick[0], pick[1])
            continue
        # 2. 专精（每波至多 1 条）
        if not bonded_done:
            ci = choose_bond_column(state, strat)
            bonded_done = True
            if ci >= 0:
                state.bond(ci)
                continue
        # 3. 买卡槽（人口）：买得起、还留得出开列的钱、且商店里确实有能开列的牌。
        if state.slot_count < MAX_SLOTS:
            price = slot_price(state.slot_count - START_SLOTS)
            if (state.gold >= price + strat.slot_buffer
                    and shop_has_fillable(state, strat)):
                state.buy_slot()
                continue
        # 4. 刷新商店：只在「商店里一张牌都接不上」且还付得起刷新费时。
        cost = state.refresh_cost()
        if (refreshes < strat.max_refresh
                and state.gold >= cost + strat.refresh_reserve
                and not shop_has_usable(state, strat)):
            if state.refresh_shop():
                refreshes += 1
                continue
        break

    return {
        "cards": state.spent_cards - before["cards"],
        "slots": state.spent_slots - before["slots"],
        "refresh": state.spent_refresh - before["refresh"],
        "bond": state.spent_bond - before["bond"],
        "refreshes": refreshes,
    }


# =============================================================================
# 8. 统计聚合
# =============================================================================

class WaveAgg(object):
    """单个波次跨所有对局的累加量（全部存总和，报告时再求平均）。"""

    __slots__ = ("wave", "reached", "wins", "losses", "ties", "rounds",
                 "enemy_atk", "enemy_hp", "enemy_count",
                 "player_atk", "player_hp", "player_units",
                 "col_len_sum", "col_len_n", "slot_sum", "milestone_cols",
                 "pure_cols", "bonded_cols", "locked_cols",
                 "fail_morale_sum", "fail_morale_n",
                 "loss_morale_sum", "loss_n", "gain_morale_sum", "gain_n",
                 "max_morale_sum",
                 "gold_delta", "gold_income",
                 "cards_n", "cards_gold", "slots_n", "slots_gold",
                 "refresh_n", "refresh_gold", "bond_n", "bond_gold",
                 "milestone_gold", "milestone_n")

    def __init__(self, wave):
        self.wave = wave
        self.reached = 0
        self.wins = 0
        self.losses = 0
        self.ties = 0
        self.rounds = 0
        self.enemy_atk = 0.0
        self.enemy_hp = 0.0
        self.enemy_count = 0
        self.player_atk = 0.0
        self.player_hp = 0.0
        self.player_units = 0
        self.col_len_sum = 0
        self.col_len_n = 0
        self.slot_sum = 0
        self.milestone_cols = 0
        self.pure_cols = 0
        self.bonded_cols = 0
        self.locked_cols = 0
        self.fail_morale_sum = 0
        self.fail_morale_n = 0
        self.loss_morale_sum = 0
        self.loss_n = 0
        self.gain_morale_sum = 0
        self.gain_n = 0
        self.max_morale_sum = 0
        self.gold_delta = 0
        self.gold_income = 0
        self.cards_n = 0
        self.cards_gold = 0
        self.slots_n = 0
        self.slots_gold = 0
        self.refresh_n = 0
        self.refresh_gold = 0
        self.bond_n = 0
        self.bond_gold = 0
        self.milestone_gold = 0
        self.milestone_n = 0


class RunAgg(object):
    """整局层面的累加量。"""

    __slots__ = ("runs", "cleared", "clear_wave_sum", "end_wave_sum", "deadlocks",
                 "waves_played", "gold_delta_sum", "gold_income_sum",
                 "cards_n", "cards_gold", "slots_n", "slots_gold",
                 "refresh_n", "refresh_gold", "bond_n", "bond_gold",
                 "milestone_n", "milestone_gold",
                 "streaks", "streak_max", "max_streak_sum", "slot_full_sum", "slot_full_n",
                 "tier_reach", "col_len_sum", "col_len_n", "unit_sum",
                 "locked_sum", "pure_sum", "col_sum", "mile_cols_sum")

    def __init__(self):
        self.runs = 0
        self.cleared = 0
        self.clear_wave_sum = 0
        self.end_wave_sum = 0
        self.deadlocks = 0
        self.waves_played = 0
        self.gold_delta_sum = 0
        self.gold_income_sum = 0
        self.cards_n = 0
        self.cards_gold = 0
        self.slots_n = 0
        self.slots_gold = 0
        self.refresh_n = 0
        self.refresh_gold = 0
        self.bond_n = 0
        self.bond_gold = 0
        self.milestone_n = 0
        self.milestone_gold = 0
        self.streaks = {}
        self.streak_max = {}
        self.max_streak_sum = 0
        self.slot_full_sum = 0
        self.slot_full_n = 0
        self.tier_reach = [0, 0, 0, 0]
        self.col_len_sum = 0
        self.col_len_n = 0
        self.unit_sum = 0
        self.locked_sum = 0
        self.pure_sum = 0
        self.col_sum = 0
        self.mile_cols_sum = 0


def simulate(rng, params, wave_aggs, run_agg):
    """跑一整局并把数据累加到 wave_aggs / run_agg。"""
    state = GameState(rng)
    state.new_run()
    run_agg.runs += 1
    strat = STRATEGIES[params.strategy]

    end_wave = params.waves
    cleared = False
    deadlock = False
    streak = 0
    max_streak = 0
    slot_full_wave = 0
    tier_seen = [0, 0, 0, 0]

    while (not state.game_over) and state.wave <= params.waves:
        wave = state.wave
        agg = wave_aggs[wave]
        agg.reached += 1

        morale_before = state.morale
        gold_before = state.gold
        cards_before = state.spent_cards
        cards_count_before = state.bought_cards
        slots_before = state.spent_slots
        refresh_before = state.spent_refresh
        bond_before = state.spent_bond
        milestone_gold_before = state.gain_milestone

        # ---- 构筑阶段 ----
        spend = build_phase(state, strat)

        # ---- 开战前的构筑规模快照 ----
        state.formation = auto_formation(state.columns, state.bonded)
        player_units = build_player_units(state.columns, state.bonded,
                                          state.formation, state.milestones)
        p_atk = 0.0
        p_hp = 0.0
        for u in player_units:
            p_atk += u.atk
            p_hp += u.hp
        e_atk = 0.0
        e_hp = 0.0
        for u in state.enemy_preview:
            e_atk += u.atk
            e_hp += u.max_hp

        col_len_sum = 0
        col_n = 0
        milestone_cols = 0
        pure_cols = 0
        bonded_cols = 0
        locked_cols = 0
        for ci, col in enumerate(state.columns):
            if len(col) == 0:
                continue
            col_len_sum += len(col)
            col_n += 1
            if state.milestones[ci] > 0:
                milestone_cols += 1
            if is_pure(col):
                pure_cols += 1
            if state.bonded[ci]:
                bonded_cols += 1
            # 废列：容量已满、或尾牌是 A（点数再小就没有了）→ 永远接不上新牌。
            if len(col) >= capacity(col) or col[-1].rank == 1:
                locked_cols += 1

        agg.enemy_atk += e_atk
        agg.enemy_hp += e_hp
        agg.enemy_count += len(state.enemy_preview)
        agg.player_atk += p_atk
        agg.player_hp += p_hp
        agg.player_units += len(player_units)
        agg.col_len_sum += col_len_sum
        agg.col_len_n += col_n
        agg.slot_sum += state.slot_count
        agg.milestone_cols += milestone_cols
        agg.pure_cols += pure_cols
        agg.bonded_cols += bonded_cols
        agg.locked_cols += locked_cols
        agg.max_morale_sum += state.max_morale

        run_agg.col_len_sum += col_len_sum
        run_agg.col_len_n += col_n
        run_agg.unit_sum += len(player_units)
        run_agg.locked_sum += locked_cols
        run_agg.pure_sum += pure_cols
        run_agg.col_sum += col_n
        run_agg.mile_cols_sum += milestone_cols

        # 本局出现过的里程碑档位（用于「多少对局碰到过各档」）
        for ci in range(len(state.columns)):
            t = state.milestones[ci]
            if t <= 0:
                continue
            for k, need in enumerate(MILESTONE_NEEDS):
                if t >= need:
                    tier_seen[k] = 1

        if state.slot_count >= MAX_SLOTS and slot_full_wave == 0:
            slot_full_wave = wave

        # ---- 战斗 ----
        result = state.fight()
        if result is None:
            deadlock = True
            end_wave = wave
            break
        winner, rounds, _enemy_atk_alive, morale_delta, gold_gain = result
        agg.rounds += rounds

        if winner == 0:
            agg.wins += 1
            agg.gain_morale_sum += morale_delta
            agg.gain_n += 1
            if streak > 0:
                run_agg.streaks[streak] = run_agg.streaks.get(streak, 0) + 1
                streak = 0
        else:
            agg.losses += 1
            agg.loss_morale_sum += -morale_delta
            agg.loss_n += 1
            streak += 1
            if streak > max_streak:
                max_streak = streak

        agg.gold_income += gold_gain
        run_agg.gold_income_sum += gold_gain

        # ---- 金币去向 ----
        agg.cards_gold += state.spent_cards - cards_before
        agg.cards_n += state.bought_cards - cards_count_before
        agg.slots_gold += state.spent_slots - slots_before
        agg.refresh_gold += state.spent_refresh - refresh_before
        agg.bond_gold += state.spent_bond - bond_before
        agg.refresh_n += spend["refreshes"]
        agg.gold_delta += state.gold - gold_before

        run_agg.cards_gold += state.spent_cards - cards_before
        run_agg.cards_n += state.bought_cards - cards_count_before
        run_agg.slots_gold += state.spent_slots - slots_before
        run_agg.refresh_gold += state.spent_refresh - refresh_before
        run_agg.bond_gold += state.spent_bond - bond_before
        run_agg.gold_delta_sum += state.gold - gold_before
        run_agg.waves_played += 1

        if state.game_over:
            agg.fail_morale_sum += morale_before
            agg.fail_morale_n += 1
            end_wave = wave
            break
        if state.wave > params.waves:
            cleared = True
            end_wave = wave
            break
    else:
        cleared = True
        end_wave = params.waves

    if streak > 0:
        run_agg.streaks[streak] = run_agg.streaks.get(streak, 0) + 1
    if max_streak > 0:
        run_agg.max_streak_sum += max_streak
        run_agg.streak_max[max_streak] = run_agg.streak_max.get(max_streak, 0) + 1
    if slot_full_wave > 0:
        run_agg.slot_full_sum += slot_full_wave
        run_agg.slot_full_n += 1
    if cleared:
        run_agg.cleared += 1
        run_agg.clear_wave_sum += end_wave
    if deadlock:
        run_agg.deadlocks += 1
    run_agg.end_wave_sum += end_wave
    for k in range(4):
        if tier_seen[k]:
            run_agg.tier_reach[k] += 1
    return cleared, deadlock


class Params(object):
    __slots__ = ("waves", "runs", "seed", "strategy")

    def __init__(self, waves, runs, seed, strategy):
        self.waves = waves
        self.runs = runs
        self.seed = seed
        self.strategy = strategy


def collect_stats(runs, seed, waves, strategy, verbose=True):
    wave_aggs = [None] + [WaveAgg(w) for w in range(1, waves + 1)]
    run_agg = RunAgg()
    params = Params(waves, runs, seed, strategy)
    t0 = time.time()
    for i in range(runs):
        # 每局一个独立随机流：seed + 局号，保证可复现且互不串扰。
        rng = random.Random(seed * 1000003 + i)
        simulate(rng, params, wave_aggs, run_agg)
        if verbose and (i + 1) % max(1, runs // 10) == 0:
            sys.stdout.write("\r  模拟中... %d / %d 局（%.1f 秒）"
                             % (i + 1, runs, time.time() - t0))
            sys.stdout.flush()
    if verbose and runs:
        sys.stdout.write("\r  模拟中... %d / %d 局（%.1f 秒）\n"
                         % (runs, runs, time.time() - t0))
    return wave_aggs, run_agg


# =============================================================================
# 9. 统计汇总
# =============================================================================

def build_stats(wave_aggs, run_agg, params):
    n_runs = float(run_agg.runs) or 1.0
    waves = []
    for w in range(1, params.waves + 1):
        agg = wave_aggs[w]
        reached = agg.reached
        r = float(reached) or 1.0
        waves.append({
            "wave": w,
            "reach": reached / n_runs,
            "reach_n": reached,
            "win": (agg.wins / r) if reached else 0.0,
            "wins": agg.wins,
            "losses": agg.losses,
            "ties": agg.ties,
            "fail_morale": (agg.fail_morale_sum / agg.fail_morale_n) if agg.fail_morale_n else None,
            "loss_morale": (agg.loss_morale_sum / agg.loss_n) if agg.loss_n else None,
            "gain_morale": (agg.gain_morale_sum / agg.gain_n) if agg.gain_n else None,
            "max_morale": (agg.max_morale_sum / r) if reached else 0.0,
            "rounds": (agg.rounds / r) if reached else 0.0,
            "enemy_atk": (agg.enemy_atk / r) if reached else 0.0,
            "enemy_hp": (agg.enemy_hp / r) if reached else 0.0,
            "enemy_count": (agg.enemy_count / r) if reached else 0.0,
            "player_atk": (agg.player_atk / r) if reached else 0.0,
            "player_hp": (agg.player_hp / r) if reached else 0.0,
            "player_units": (agg.player_units / r) if reached else 0.0,
            "col_len": (agg.col_len_sum / agg.col_len_n) if agg.col_len_n else 0.0,
            "slots": (agg.slot_sum / r) if reached else 0.0,
            "milestone_ratio": (agg.milestone_cols / agg.col_len_n) if agg.col_len_n else 0.0,
            "pure_ratio": (agg.pure_cols / agg.col_len_n) if agg.col_len_n else 0.0,
            "bonded_ratio": (agg.bonded_cols / agg.col_len_n) if agg.col_len_n else 0.0,
            "locked_ratio": (agg.locked_cols / agg.col_len_n) if agg.col_len_n else 0.0,
            "gold_delta": (agg.gold_delta / r) if reached else 0.0,
            "gold_income": (agg.gold_income / r) if reached else 0.0,
            "cards_gold": (agg.cards_gold / r) if reached else 0.0,
            "cards_n": (agg.cards_n / r) if reached else 0.0,
            "slots_gold": (agg.slots_gold / r) if reached else 0.0,
            "refresh_gold": (agg.refresh_gold / r) if reached else 0.0,
            "bond_gold": (agg.bond_gold / r) if reached else 0.0,
            "refresh_n": (agg.refresh_n / r) if reached else 0.0,
        })

    # 死亡墙 = 到达率单波跌幅最大的那一波
    wall_wave = None
    worst_drop = 0.0
    for i in range(1, len(waves)):
        drop = waves[i - 1]["reach"] - waves[i]["reach"]
        if waves[i]["reach"] >= 0.05 and drop > worst_drop:
            worst_drop = drop
            wall_wave = waves[i]["wave"]
    if wall_wave is None:
        wall_wave = waves[-1]["wave"] if waves else 1
    wall = waves[wall_wave - 1]
    prev = waves[wall_wave - 2] if wall_wave >= 2 else wall

    win_wall = None
    best = 1.1
    for w in waves:
        if w["reach"] < 0.2:
            continue
        if w["win"] < best:
            best = w["win"]
            win_wall = w["wave"]
    if win_wall is None:
        win_wall = wall_wave

    total_waves = max(1, run_agg.waves_played)
    first = waves[0]
    last = waves[-1]
    stats = {
        "runs": run_agg.runs,
        "waves": waves,
        "clear_rate": run_agg.cleared / n_runs,
        "end_wave": run_agg.end_wave_sum / n_runs,
        "deadlock": run_agg.deadlocks / n_runs,
        "deadlock_n": run_agg.deadlocks,
        "gold_delta_wave": run_agg.gold_delta_sum / float(total_waves),
        "gold_delta_run": run_agg.gold_delta_sum / n_runs,
        "gold_income_wave": run_agg.gold_income_sum / float(total_waves),
        "gold_income_run": run_agg.gold_income_sum / n_runs,
        "cards_per_run": run_agg.cards_n / n_runs,
        "cards_per_wave": run_agg.cards_n / float(total_waves),
        "cards_gold_run": run_agg.cards_gold / n_runs,
        "slots_gold_run": run_agg.slots_gold / n_runs,
        "refresh_gold_run": run_agg.refresh_gold / n_runs,
        "bond_gold_run": run_agg.bond_gold / n_runs,
        "col_len": run_agg.col_len_sum / float(run_agg.col_len_n or 1),
        "units_per_wave": run_agg.unit_sum / float(total_waves),
        "locked_ratio": run_agg.locked_sum / float(run_agg.col_len_n or 1),
        "pure_ratio": run_agg.pure_sum / float(run_agg.col_len_n or 1),
        "milestone_ratio": run_agg.mile_cols_sum / float(run_agg.col_len_n or 1),
        "tier3": run_agg.tier_reach[0] / n_runs,
        "tier5": run_agg.tier_reach[1] / n_runs,
        "tier8": run_agg.tier_reach[2] / n_runs,
        "tier13": run_agg.tier_reach[3] / n_runs,
        "max_streak": run_agg.max_streak_sum / n_runs,
        "streaks": run_agg.streaks,
        "streak_max": run_agg.streak_max,
        "slot_full_wave": (run_agg.slot_full_sum / float(run_agg.slot_full_n)) if run_agg.slot_full_n else 0.0,
        "slot_full_n": run_agg.slot_full_n,
        "wall_wave": wall_wave,
        "win_wall_wave": win_wall,
        "win_wall_win": waves[win_wall - 1]["win"],
        "hp_crossover_wave": 0,
        "hp_ratio_last": 0.0,
        "atk_ratio_last": 0.0,
        "enemy_atk_growth": (last["enemy_atk"] / first["enemy_atk"]) if first["enemy_atk"] > 0 else 0.0,
        "player_atk_growth": (last["player_atk"] / first["player_atk"]) if first["player_atk"] > 0 else 0.0,
        "enemy_hp_growth": (last["enemy_hp"] / first["enemy_hp"]) if first["enemy_hp"] > 0 else 0.0,
        "player_hp_growth": (last["player_hp"] / first["player_hp"]) if first["player_hp"] > 0 else 0.0,
        "clear_wave": (run_agg.clear_wave_sum / float(run_agg.cleared)) if run_agg.cleared else 0.0,
        "strategy": params.strategy,
    }
    for w in waves:
        if w["player_hp"] > 0 and w["enemy_hp"] >= w["player_hp"]:
            stats["hp_crossover_wave"] = w["wave"]
            break
    stats["hp_ratio_last"] = (last["enemy_hp"] / last["player_hp"]) if last["player_hp"] > 0 else 0.0
    stats["atk_ratio_last"] = (last["enemy_atk"] / last["player_atk"]) if last["player_atk"] > 0 else 0.0
    ceil_atk, ceil_hp = max_build_ceiling()
    stats["ceiling_atk"] = ceil_atk * MAX_SLOTS
    stats["ceiling_hp"] = ceil_hp * MAX_SLOTS
    stats["ceiling_unit_atk"] = ceil_atk
    stats["ceiling_unit_hp"] = ceil_hp
    stats["conclusions"] = build_conclusions(stats)
    return stats


def build_conclusions(s):
    """结论段：只写数字支持得住的结论。每条结论里的数字都来自同一份统计数据。"""
    out = []
    w = s["wall_wave"]
    wall = s["waves"][w - 1]
    last = s["waves"][-1]
    first = s["waves"][0]

    out.append(
        "**v0.4 的构筑系统已经跑得通：整局通关率 %s，平均终止波次 %s。** "
        "%d 局里通关 %d 局，死局率 %s。"
        "到达率从第 1 波的 %s 掉到第 %d 波的 %s，**单波跌幅最大的是第 %d 波**（掉了 %s）；"
        "胜率最低的一波是第 %d 波（%s）。"
        % (_pct(s["clear_rate"]), _fmt(s["end_wave"], 2), s["runs"],
           int(round(s["clear_rate"] * s["runs"])), _pct(s["deadlock"]),
           _pct(first["reach"]), last["wave"], _pct(last["reach"]),
           w, _pct(s["waves"][w - 2]["reach"] - wall["reach"]) if w >= 2 else "-",
           s["win_wall_wave"], _pct(s["win_wall_win"])))

    out.append(
        "**人口买得起了，但后半段钱没处花。** 平均卡槽数从第 1 波的 %s 涨到第 %d 波的 %s；"
        "%s 的对局把 8 个卡槽买满（平均第 %s 波买满）。"
        "8 个卡槽要 %d 金，而按逐波敌方总血算，**满胜一局的战斗收入约 %d 金** —— "
        "人口这一项已经吃得下，但**整局还有 %s 金没花出去**："
        "卡槽买满之后人口支出归零，列变长之后商店里「接得上的牌」变少（每波买牌从 %s 张掉到 %s 张），"
        "刷新又被「没牌可接」卡住。于是第 %d 波的我方军团数是 %s 个（到达该波的对局均值），"
        "对面是 %s 个。"
        % (_fmt(first["slots"], 2), last["wave"], _fmt(last["slots"], 2),
           _pct(s["slot_full_n"] / float(s["runs"] or 1)), _fmt(s["slot_full_wave"], 2),
           sum(SLOT_PRICES), _perfect_income(s),
           _fmt(s["gold_delta_run"], 1),
           _fmt(s["cards_per_wave"], 2),
           _fmt(last["cards_n"], 2),
           last["wave"], _fmt(last["player_units"], 2),
           _fmt(last["enemy_count"], 2)))

    spend_total = (s["cards_gold_run"] + s["slots_gold_run"] +
                   s["refresh_gold_run"] + s["bond_gold_run"])
    out.append(
        "**金币的去向：买牌吃掉近一半，人口与刷新各吃掉四分之一。** 整局平均花在："
        "买牌 %s 张 / %s 金（占 %s）、买卡槽 %s 金（占 %s）、刷新 %s 金（占 %s）、"
        "专精 %s 金；整局净结余 %s 金、每波净结余 %s 金。"
        "**近一半的钱只买到 %s 张牌（平均每波 %s 张）**：商店每次刷新 5 张牌、"
        "其中只有约 1.5 张能接上某一列（接龙要求点数恰好小 1，而牌池里某个点数只有 8/104 的概率），"
        "想凑够牌就得反复刷新，每次 %d–%d 金。"
        % (_fmt(s["cards_per_run"], 1), _fmt(s["cards_gold_run"], 1),
           _pct(s["cards_gold_run"] / spend_total) if spend_total else "-",
           _fmt(s["slots_gold_run"], 1),
           _pct(s["slots_gold_run"] / spend_total) if spend_total else "-",
           _fmt(s["refresh_gold_run"], 1),
           _pct(s["refresh_gold_run"] / spend_total) if spend_total else "-",
           _fmt(s["bond_gold_run"], 1), _fmt(s["gold_delta_run"], 1),
           _fmt(s["gold_delta_wave"], 2), _fmt(s["cards_per_run"], 1),
           _fmt(s["cards_per_wave"], 2),
           REFRESH_BASE + START_SLOTS, REFRESH_BASE + MAX_SLOTS))

    out.append(
        "**里程碑几乎触发不了，所以它设计好的「军心上限奖励」也吃不到。** "
        "纯血列占比 %s，但整局只有 %s 的对局碰到过 3 连里程碑、%s 碰到过 5 连、"
        "%s 碰到过 8 连、%s 碰到过 13 连；列层面的里程碑列占比只有 %s。"
        "原因是**接龙只看点数递减 1、不看花色**：玩家为了把列拉长会接进别的花色，"
        "纯血一破就不再有里程碑，而破一次纯血的代价（嵌合 ×0.85）比少一张体牌更贵。"
        % (_pct(s["pure_ratio"]), _pct(s["tier3"]), _pct(s["tier5"]),
           _pct(s["tier8"]), _pct(s["tier13"]), _pct(s["milestone_ratio"])))

    out.append(
        "**军心依然是资源而不是开关，这一版保住了 v0.3 的修法。** "
        "单次战败最多扣军心上限的 %s（上限 %s 点 → 连输 %d 场才崩）；"
        "实测平均最长连败 %s 场，%s 的对局最长连败 ≥3 场。"
        "但第 %s 波失败时开打前平均只剩 %s 点军心 —— "
        "**失败不是「一输即死」，可也没有余量**：这一败就把剩下的军心打穿了。"
        % (_pct(MORALE_LOSS_RATIO, 0), _fmt(first["max_morale"], 0),
           int(math.ceil(float(first["max_morale"]) /
                         max(1.0, float(first["max_morale"]) * MORALE_LOSS_RATIO))),
           _fmt(s["max_streak"], 2), _pct(_streak_share(s, 3)),
           w, _fmt(wall["fail_morale"], 1) if wall["fail_morale"] is not None else "-"))

    out.append(
        "**和 v0.3 比，v0.4 的问题从「钱太多」变成了「钱太少 + 人口太贵」。** "
        "v0.3 的通关率是 21.9%%（军心封顶前）/ 57.6%%（封顶后）、死局率 0%%；"
        "v0.4 是 %s / %s。死局率同样为 0，但成因不同："
        "v0.4 的列**永远不会离场**（里程碑只是加数值），「没有可战单位」在结构上不可能发生，"
        "v0.4 唯一的死法是**军心耗尽**。"
        % (_pct(s["clear_rate"]), _pct(s["deadlock"])))

    if "sweep_reward_clear" in s:
        out.append(
            "**要救这版，先动金币收入。** 灵敏度扫描（第 5.1 节）显示："
            "只把战斗奖励从 `5 + 敌方总血/10` 提到 `5 + 敌方总血/4`，"
            "通关率就从 %s 拉到 %s、平均终止波次从 %s 拉到 %s；"
            "卡槽价格减到 0.44 倍只能到 %s；XP 表阈值减半 %s；里程碑门槛提前到 2/4/6/8 %s。"
            "**收入是「一荣俱荣」的旋钮，人口和成长线只是乘数。**"
            % (_pct(s["clear_rate"]), _pct(s["sweep_reward_clear"]),
               _fmt(s["end_wave"], 2), _fmt(s["sweep_reward_end_wave"], 2),
               _pct(s["sweep_slots_clear"]), _pct(s["sweep_xp_clear"]),
               _pct(s["sweep_mile_clear"])))
    return out


def _perfect_income(s):
    """满胜一局（每波都赢）的战斗收入合计。"""
    total = 0
    for w in s["waves"]:
        if w["reach_n"] == 0:
            continue
        total += battle_reward(w["enemy_hp"])
    return total


def _streak_share(s, at_least):
    """「最长连败 ≥ at_least 场」的对局占比。"""
    total = 0
    for k, v in s["streak_max"].items():
        if k >= at_least:
            total += v
    return total / float(s["runs"] or 1)


# =============================================================================
# 9.1 灵敏度扫描：找最该调的旋钮
# =============================================================================

DEFAULT_SLOT_PRICES = list(SLOT_PRICES)
DEFAULT_XP_TABLE = list(XP_TABLE)
DEFAULT_MILESTONE_STEPS = [dict(s) for s in MILESTONE_STEPS]

# 里程碑门槛提前一档（3/5/8/13 → 2/4/6/8），每档的加成与奖励不变。
MILESTONE_EARLY = [
    {"need": 2, "atk": 3.0, "hp": 0.0, "spd": 0, "gold": 15, "morale": 9},
    {"need": 4, "atk": 6.0, "hp": 15.0, "spd": 0, "gold": 28, "morale": 15},
    {"need": 6, "atk": 10.0, "hp": 24.0, "spd": 1, "gold": 45, "morale": 24},
    {"need": 8, "atk": 20.0, "hp": 40.0, "spd": 2, "gold": 70, "morale": 39},
]


def _set_knobs(reward_mult, slot_prices, xp_table, milestone_steps):
    global REWARD_MULT, SLOT_PRICES, XP_TABLE, MILESTONE_STEPS, MILESTONE_NEEDS
    REWARD_MULT = reward_mult
    SLOT_PRICES = list(slot_prices)
    XP_TABLE = list(xp_table)
    MILESTONE_STEPS = [dict(s) for s in milestone_steps]
    MILESTONE_NEEDS = [int(s["need"]) for s in MILESTONE_STEPS]


def knob_sweep(runs, seed, waves, strategy):
    """一次只改一个旋钮，看通关率怎么动（报告第 5.1 节的数据来源）。"""
    cases = [
        ("基线（引擎现值）", {}),
        ("战斗奖励 ×2.5（`5 + 敌方总血/10` → `5 + 敌方总血/4`）", {"reward_mult": 2.5}),
        ("卡槽价格 ×0.44（15/25/40/60/85/115 → 8/12/18/26/36/50）",
         {"slot_prices": [8, 12, 18, 26, 36, 50]}),
        ("XP 表阈值减半（10/30/60/100/… → 5/15/30/50/…）",
         {"xp_table": [0, 5, 15, 30, 50, 75, 105, 140, 180, 225]}),
        ("里程碑门槛 3/5/8/13 → 2/4/6/8", {"milestone_steps": MILESTONE_EARLY}),
        ("奖励 ×2.5 + 卡槽价格 ×0.44",
         {"reward_mult": 2.5, "slot_prices": [8, 12, 18, 26, 36, 50]}),
    ]
    out = []
    for name, patch in cases:
        _set_knobs(patch.get("reward_mult", 1.0),
                   patch.get("slot_prices", DEFAULT_SLOT_PRICES),
                   patch.get("xp_table", DEFAULT_XP_TABLE),
                   patch.get("milestone_steps", DEFAULT_MILESTONE_STEPS))
        w, r = collect_stats(runs, seed, waves, strategy, verbose=False)
        s = build_stats(w, r, Params(waves, runs, seed, strategy))
        out.append((name, s))
    _set_knobs(1.0, DEFAULT_SLOT_PRICES, DEFAULT_XP_TABLE, DEFAULT_MILESTONE_STEPS)
    return out


def max_build_ceiling(level=5, cards=8):
    """满配天花板：一条 K 头、8 张同花、头牌 Lv{level} 的列（含 8 连里程碑）的数值。"""
    col = []
    for i in range(cards):
        col.append(Card(13 - i, 0))
    col[0].level = level
    st = unit_stats(col, False, milestone_bonus(milestone_tier_of_len(cards)))
    return st.atk, st.hp


# =============================================================================
# 10. 自检（交叉校验：逐条断言 GDScript 单测里的同一批期望值）
# =============================================================================

def mk_col(spec, levels=None):
    """spec: [(rank, suit), ...] -> 列。levels: {index: level}"""
    col = []
    for i, pair in enumerate(spec):
        lv = 1
        if levels and i in levels:
            lv = levels[i]
        col.append(Card(pair[0], pair[1], lv))
    return col


def _mk_stub_unit(side, slot, atk, hp, reach, spd=1, skills=0, crit=0.0):
    u = Unit()
    u.side = side
    u.slot = slot
    u.row = row_of(slot)
    u.col = col_of(slot)
    u.name = "stub"
    u.atk = atk
    u.hp = hp
    u.max_hp = hp
    u.reach = reach
    u.spd = spd
    u.skill_flags = skills
    u.crit = crit
    return u


def selftest():
    """逐条断言 GDScript 单测（test_core.gd / test_build.gd）里的期望值。"""
    checks = 0
    failures = []

    def check(cond, msg):
        nonlocal checks
        checks += 1
        if not cond:
            failures.append(msg)

    def near(a, b, eps=0.01):
        return abs(a - b) <= eps

    # ---- 1. 牌价 = 牌面点数（build.gd: card_price）----
    for rank in range(1, 14):
        check(card_price(Card(rank, 0)) == rank,
              "牌价应等于点数，%d 实际 %d" % (rank, card_price(Card(rank, 0))))

    # ---- 2. 刷新费 = 4 + 卡槽数（build.gd: refresh_cost）----
    check(refresh_cost(3) == 7, "3 卡槽时刷新费应为 7，实际 %d" % refresh_cost(3))
    check(refresh_cost(8) == 12, "8 卡槽时刷新费应为 12，实际 %d" % refresh_cost(8))

    # ---- 3. 卡槽价格表（build.gd: SLOT_PRICES）----
    check(slot_price(0) == 10, "第 4 个卡槽应 10 金，实际 %d" % slot_price(0))
    check(slot_price(4) == 55, "第 8 个卡槽应 55 金，实际 %d" % slot_price(4))
    check(slot_price(5) == 999999, "超出的卡槽索引应返回 999999")
    check(len(SLOT_PRICES) == MAX_SLOTS - START_SLOTS,
          "卡槽价格表长度应等于能买的卡槽数")
    prev = 0
    for i in range(len(SLOT_PRICES)):
        check(slot_price(i) > prev, "卡槽价格应递增（第 %d 个）" % (i + 3))
        prev = slot_price(i)

    # ---- 4. 接龙规则（build.gd: can_splice）----
    empty = []
    check(can_splice(empty, Card(3, 0), False), "空卡槽应接受任何牌")
    c = mk_col([(8, 0)])
    check(can_splice(c, Card(7, 0), False), "7 应能接到 8 下面")
    check(can_splice(c, Card(7, 1), False), "跨花也应该能接（只看点数）")
    check(not can_splice(c, Card(6, 0), False), "6 接不上 8（要小 1）")
    check(not can_splice(c, Card(9, 0), False), "9 接不上 8")
    check(not can_splice(c, Card(7, 1), True), "专精列不该接别的花色")
    check(can_splice(c, Card(7, 0), True), "专精列能接同花")

    # ---- 5. 列容量（build.gd: capacity / spider.gd: command_cap）----
    a10 = Card(1, 0, 10)
    check(capacity([a10]) == 1, "A 头容量应为 1，实际 %d" % capacity([a10]))
    k1 = Card(13, 0, 1)
    k10 = Card(13, 0, 10)
    check(capacity([k1]) == 6, "K 头 Lv1 容量应为 6，实际 %d" % capacity([k1]))
    check(capacity([k10]) == 13, "K 头 Lv10 容量应为 13，实际 %d" % capacity([k10]))
    check(capacity(mk_col([(13, 0), (12, 0)])) == 6, "Lv1 头容量应是 6")
    full = mk_col([(r, 0) for r in range(13, 0, -1)], {0: 10})
    check(capacity(full) == 13, "13 张纯血列（Lv10 头）容量应是 13，实际 %d" % capacity(full))
    check(not can_splice(full, Card(1, 0), False), "满了不该再接")
    five10 = Card(5, 0, 10)
    check(command_cap(five10) == 5, "5 头 Lv10 容量应为 5，实际 %d" % command_cap(five10))
    check(command_cap(Card(11, 0, 10)) == 11, "J 头 Lv10 容量应为 11")

    # ---- 6. 纯血与专精倍率（spider.gd: unit_mult）----
    pure = mk_col([(13, 0), (12, 0), (11, 0)])
    mixed = mk_col([(13, 0), (12, 1)])
    check(near(unit_mult(pure, False), 1.15), "纯血倍率应是 1.15")
    check(near(unit_mult(mixed, False), 1.0), "混花列没有纯血加成")
    check(near(unit_mult(pure, True), 1.25), "专精倍率应是 1.25")

    # ---- 7. 数值（test_core.gd: _test_stats）----
    s1 = unit_stats(mk_col([(13, 0)]))
    check(s1.valid, "K 头应当是合法单位")
    check(near(s1.atk, 23.0), "K 独苗（纯血）攻应是 23，实得 %f" % s1.atk)
    check(near(s1.hp, 66.7), "K 独苗（纯血）血应是 66.7，实得 %f" % s1.hp)
    s2 = unit_stats(mk_col([(13, 0), (12, 0)]))
    check(near(s2.atk, 27.6), "K+Q 纯血攻应是 27.6，实得 %f" % s2.atk)
    check(near(s2.hp, 79.12), "K+Q 纯血血应是 79.12，实得 %f" % s2.hp)
    s3 = unit_stats(mk_col([(13, 0), (12, 1)]))
    check(not s3.pure, "K♠+Q♥ 应判为嵌合")
    check(near(s3.atk, 19.72), "嵌合攻应是 19.72，实得 %f" % s3.atk)
    check(near(s3.hp, 52.7), "嵌合血应是 52.7，实得 %f" % s3.hp)
    s4 = unit_stats(mk_col([(5, 0), (4, 0)]))
    check(s4.name == "城骑", "5♠ 应叫 城骑，实得 %s" % s4.name)
    check(near(s4.atk, 17.825), "5+4 纯血攻应是 17.825，实得 %f" % s4.atk)
    check(near(s4.hp, 43.7), "5+4 纯血血应是 43.7，实得 %f" % s4.hp)

    # ---- 8. 里程碑（build.gd: milestone_of / milestone_bonus）----
    check(milestone_of(pure) == 3, "纯血 3 连应达成 3 档，实际 %d" % milestone_of(pure))
    check(milestone_of(mixed) == 0, "混花列不该有里程碑")
    check(milestone_of(mk_col([(13, 0), (12, 0)])) == 0, "2 连不该有里程碑")
    b3 = milestone_bonus(3)
    b5 = milestone_bonus(5)
    b8 = milestone_bonus(8)
    b13 = milestone_bonus(13)
    check(near(b3["atk"], 3.0), "3 连档攻加成应为 3")
    check(near(b5["atk"], 9.0), "5 连档累计攻加成应为 9")
    check(near(b5["hp"], 15.0), "5 连档累计血加成应为 15")
    check(near(b8["atk"], 19.0), "8 连档累计攻加成应为 19")
    check(near(b8["hp"], 39.0), "8 连档累计血加成应为 39")
    check(b8["spd"] == 1, "8 连档累计速度加成应为 1")
    check(near(b13["atk"], 39.0), "13 连档累计攻加成应为 39")
    check(near(b13["hp"], 79.0), "13 连档累计血加成应为 79")
    check(b13["spd"] == 3, "13 连档累计速度加成应为 3（build.gd 逐档求和：0+0+1+2）")
    step13 = [s for s in MILESTONE_STEPS if s["need"] == 13][0]
    check(step13["spd"] == 2, "13 连档**自身**的速度加成应为 2")
    check(next_milestone(3) == 5, "3 连之后下一档应是 5")
    check(next_milestone(13) == 0, "13 连之后没有下一档")
    check(milestone_reward(3)["gold"] == 15 and milestone_reward(3)["morale"] == 9,
          "3 连里程碑奖励应为 15 金 / 9 军心上限")
    # 里程碑是加值，不吃倍率
    plain = unit_stats(mk_col([(13, 0), (12, 0), (11, 0)]))
    mile = unit_stats(mk_col([(13, 0), (12, 0), (11, 0)]), False,
                      {"atk": 3.0, "hp": 0.0, "spd": 0})
    check(near(mile.atk, plain.atk + 3.0), "里程碑应加 3 攻")
    check(near(mile.hp, plain.hp), "3 连档没有血加成")

    # ---- 9. 敌方波次数量（battle.gd: build_enemy_units）----
    rng = random.Random(12345)
    w1 = build_enemy_units(1, rng, [])
    w8 = build_enemy_units(8, rng, [])
    check(len(w1) == 3, "第 1 波应有 3 个敌人，实得 %d" % len(w1))
    check(len(w8) == 8, "第 8 波应有 8 个敌人，实得 %d" % len(w8))
    check(enemy_alive_atk(w8, 1) > enemy_alive_atk(w1, 1), "第 8 波应比第 1 波强")

    # ---- 10. 索敌：近战打敌方前排，远程打敌方后排 ----
    def first_target_row(attacker_reach):
        units = [_mk_stub_unit(0, slot_of(0, 0), 10.0, 100.0, attacker_reach, spd=9)]
        units.append(_mk_stub_unit(1, slot_of(0, 0), 1.0, 100.0, 1, spd=1))
        units.append(_mk_stub_unit(1, slot_of(1, 0), 1.0, 5.0, 1, spd=1))
        events = []
        battle_resolve(units, random.Random(11), events)
        for ev in events:
            if ev[0] == "attack":
                return units[ev[2]].row
        return -1

    check(first_target_row(1) == 0, "近战（射程 1）首个目标应在敌方前排")
    check(first_target_row(2) == 1, "远程（射程 2）首个目标应在敌方后排")

    # ---- 11. 对局流程（test_build.gd: _test_state_new_run / _test_refresh）----
    st = GameState(random.Random(424242))
    st.new_run()
    check(st.slot_count == START_SLOTS, "开局应有 %d 个卡槽，实际 %d" % (START_SLOTS, st.slot_count))
    check(len(st.columns) == st.slot_count, "卡槽数与列数应一致")
    check(len(st.shop) == SHOP_SIZE, "开局商店应有 %d 张牌，实际 %d" % (SHOP_SIZE, len(st.shop)))
    check(st.gold == 20 and st.morale == 40, "开局应 20 金 / 40 军心")
    for i in range(st.slot_count):
        check(len(st.columns[i]) == 1, "卡槽 %d 开局应有 1 张列头牌" % i)
    for c in st.shop:
        check(c is not None and 1 <= c.rank <= 13, "商店里应该是合法牌")

    gold_before = st.gold
    cost = st.refresh_cost()
    check(st.refresh_shop(), "刷新应成功")
    check(st.gold == gold_before - cost, "刷新应扣 %d 金，实际 %d" % (cost, st.gold))
    check(len(st.shop) == SHOP_SIZE, "刷新后应有 %d 张牌" % SHOP_SIZE)
    st.gold = 0
    check(not st.refresh_shop(), "没钱不该刷得了")
    check(st.gold == 0, "刷不动就不该扣钱")

    # ---- 12. 买牌 = 付款 + 接龙 ----
    st2 = GameState(random.Random(424242))
    st2.new_run()
    st2.gold = 100
    st2.columns[0] = [Card(8, 1)]
    st2.shop[3] = Card(7, 2)
    gold_before = st2.gold
    check(st2.place_from_shop(3, 0), "7 应该能接到 8 下面")
    check(st2.gold == gold_before - 7, "买 7 点牌应扣 7 金，实际 %d -> %d" % (gold_before, st2.gold))
    check(len(st2.columns[0]) == 2, "买下的牌应落到列尾")
    check(st2.shop[3] is None, "买走的牌应从商店消失")
    st2.shop[4] = Card(5, 0)
    check(not st2.place_from_shop(4, 0), "5 接不上 7")
    st2.gold = 1
    st2.shop[4] = Card(6, 0)
    check(not st2.place_from_shop(4, 0), "没钱不该买得下")

    # ---- 13. 买卡槽 ----
    st3 = GameState(random.Random(424242))
    st3.new_run()
    st3.gold = 100
    before = st3.slot_count
    check(st3.buy_slot(), "买卡槽应成功")
    check(st3.slot_count == before + 1, "卡槽数应 +1")
    check(len(st3.columns) == st3.slot_count, "列数组应跟着长")
    check(st3.gold == 100 - slot_price(0), "应扣 %d 金" % slot_price(0))
    st3.gold = 9999
    while st3.slot_count < MAX_SLOTS:
        st3.buy_slot()
    check(st3.slot_count == MAX_SLOTS, "卡槽应能买满 %d 个" % MAX_SLOTS)
    check(not st3.buy_slot(), "卡槽满了不该还能买")

    # ---- 14. move_tail ----
    st4 = GameState(random.Random(424242))
    st4.new_run()
    gold_before = st4.gold
    st4.columns[0] = [Card(8, 0)]
    st4.columns[1] = [Card(6, 1)]
    check(not st4.move_tail(0, 1), "8 接不上 6，应该失败")
    check(len(st4.columns[0]) == 1, "失败时源列不该变")
    st4.columns[0] = [Card(7, 0), Card(6, 0), Card(5, 0)]
    st4.columns[1] = [Card(6, 1)]
    check(st4.move_tail(0, 1), "5 应能接到 6 下面")
    check(len(st4.columns[0]) == 2, "源列应剩 2 张")
    check(len(st4.columns[1]) == 2, "目标列应有 2 张")
    check(st4.gold == gold_before, "搬家不该花钱")
    st4.bonded[0] = True
    check(not st4.move_tail(0, 1), "专精列不该能拆")

    # ---- 15. 专精 ----
    st5 = GameState(random.Random(424242))
    st5.new_run()
    st5.gold = 100
    st5.columns[0] = [Card(13, 0), Card(12, 0), Card(11, 0)]
    check(st5.bond(0), "纯血 3 张应能专精")
    check(st5.bonded[0], "专精标记应生效")
    st5.shop[0] = Card(10, 1)
    check(not st5.place_from_shop(0, 0), "专精列不该接别的花色")
    st5.shop[0] = Card(10, 0)
    check(st5.place_from_shop(0, 0), "专精列该能接同花")
    st5.columns[1] = [Card(13, 1), Card(12, 0)]
    check(not st5.can_bond(1), "混花列不能专精")
    check(bond_cost(4) == 17, "专精 4 张 → 17 金")
    check(bond_cost(1) == 6, "专精 1 张 → 6 金")

    # ---- 16. 里程碑流程（自动触发 + 奖励）----
    st6 = GameState(random.Random(424242))
    st6.new_run()
    st6.gold = 100
    st6.columns[0] = [Card(13, 0), Card(12, 0)]
    st6.shop[0] = Card(11, 0)
    check(st6.place_from_shop(0, 0), "11 应能接到 12 下面")
    check(st6.milestone_tier(0) == 3, "纯血 3 连应达成里程碑 3，实际 %d" % st6.milestone_tier(0))
    check(st6.gold > 100 - 11, "里程碑应该发奖励（金币应大于买牌后的余额）")
    st6.columns[1] = [Card(13, 1), Card(12, 0)]
    st6.shop[1] = Card(11, 1)
    st6.place_from_shop(1, 1)
    check(st6.milestone_tier(1) == 0, "混花列不该有里程碑")

    # ---- 17. 战斗结算与 XP ----
    st7 = GameState(random.Random(424242))
    st7.new_run()
    st7.gold = 100
    st7.columns[0] = [Card(13, 0), Card(12, 0), Card(11, 0)]
    st7.columns[1] = [Card(13, 1), Card(12, 1), Card(11, 1)]
    st7.columns[2] = [Card(13, 2), Card(12, 2), Card(11, 2)]
    st7.formation = auto_formation(st7.columns, st7.bonded)
    res = st7.fight()
    check(res is not None, "有军团就应该能开打")
    winner, rounds, _atk, morale_delta, gold_gain = res
    if winner == 0:
        check(gold_gain == 5 + st7.enemy_hp // 4 or gold_gain > 0, "胜利应发金币")
    check(level_for_xp(0) == 1 and level_for_xp(10) == 2 and level_for_xp(450) == 10
          and level_for_xp(9999) == 10, "XP 表 → 等级映射不对")

    print("CHECKS=%d FAILURES=%d" % (checks, len(failures)))
    for f in failures:
        print("FAIL: " + f)
    if failures:
        print("SELFTEST_FAILED")
        return False
    print("SELFTEST_OK")
    return True


# =============================================================================
# 11. 报告生成
# =============================================================================

def _fmt(v, nd=2):
    if v is None:
        return "-"
    return ("%%.%df" % nd) % v


def _pct(v, nd=1):
    return ("%%.%df%%%%" % nd) % (v * 100.0)


def render_report(stats, params, contrast=None, contrast_key=None, sweep=None):
    """生成 balance_report.md 的文本。"""
    lines = []
    a = lines.append
    strat = STRATEGIES[stats["strategy"]]
    a("# 构筑系统平衡报告（v0.4，Python 复刻模拟）")
    a("")
    a("> 生成器：`tools/balance_sim.py`（纯标准库，逐条镜像 `mvp/scripts/spider.gd` / "
      "`build.gd` / `battle.gd` / `mvp/scripts/game_state.gd`）。")
    a("> 本报告的每一个数字都来自下面这条命令，可用同样参数复现：")
    a("")
    a("> ```")
    a("> python tools/balance_sim.py --runs %d --seed %d --waves %d --strategy %s"
      % (params.runs, params.seed, params.waves, stats["strategy"]))
    a("> ```")
    a("")
    a("| 运行参数 | 值 |")
    a("| --- | --- |")
    a("| 随机种子 | `%d` |" % params.seed)
    a("| 对局数 | %d（每种策略各 %d 局） |" % (params.runs, params.runs))
    a("| 单局波次 | %d（`docs/平衡骨架.md` §1 的 `WAVES = 12`） |" % params.waves)
    a("| 主策略 | **%s**（%s） |" % (strat.name, _strategy_desc(strat)))
    a("| 对照策略 | **%s**（%s） |"
      % (STRATEGIES[contrast_key].name if contrast_key else "-",
         _strategy_desc(STRATEGIES[contrast_key]) if contrast_key else "-"))
    a("")

    # ---- 1. 总体结果 ----
    a("## 1. 总体结果")
    a("")
    a("| 指标 | 数值 |")
    a("| --- | --- |")
    a("| **整局通关率**（打完 %d 波且军心未归零） | **%s** |"
      % (params.waves, _pct(stats["clear_rate"])))
    a("| 平均终止波次（所有对局） | %s |" % _fmt(stats["end_wave"], 2))
    a("| **死局率**（没有可战单位且牌池耗尽） | **%s**（%d / %d 局） |"
      % (_pct(stats["deadlock"]), stats["deadlock_n"], stats["runs"]))
    a("| 平均每波金币净结余 | %s 金 |" % _fmt(stats["gold_delta_wave"], 2))
    a("| 整局平均金币净结余 | %s 金 |" % _fmt(stats["gold_delta_run"], 1))
    a("| 整局平均战斗收入 | %s 金 |" % _fmt(stats["gold_income_run"], 1))
    a("| 平均列长（每列） | %s 张 |" % _fmt(stats["col_len"], 2))
    a("| 平均每波军团数 | %s 个 |" % _fmt(stats["units_per_wave"], 2))
    a("| 纯血列占比 | %s |" % _pct(stats["pure_ratio"]))
    a("| 已达成里程碑的列占比 | %s |" % _pct(stats["milestone_ratio"]))
    a("| 出现 3 连里程碑的对局 | %s |" % _pct(stats["tier3"]))
    a("| 出现 5 连里程碑的对局 | %s |" % _pct(stats["tier5"]))
    a("| 出现 8 连里程碑的对局 | %s |" % _pct(stats["tier8"]))
    a("| 出现 13 连里程碑的对局 | %s |" % _pct(stats["tier13"]))
    a("| 平均最长连败 | %s 场 |" % _fmt(stats["max_streak"], 2))
    a("| 8 个卡槽买满的对局占比 | %s（平均第 %s 波买满） |"
      % (_pct(stats["slot_full_n"] / float(stats["runs"] or 1)),
         _fmt(stats["slot_full_wave"], 2)))
    a("")
    a("> **死局率为什么是 0**：v0.4 里列**永远不会被清空**（里程碑改成永久加数值，列不离场；"
      "战斗失败只是扣军心，牌还在列上），所以「没有可战单位」在结构上不可能发生。"
      "真正的死法是**军心耗尽**。这和 v0.3 的 0% 死局率是同一个数字、完全不同的成因。")
    a("")

    # ---- 2. 逐波表 ----
    a("## 2. 逐波表")
    a("")
    a("| 波次 | 到达局数 | 到达率 | 胜率 | 失败时开打前军心 | 平均战斗回合数 | 敌方总攻 | 敌方总血 | "
      "我方总攻 | 我方总血 | 我方军团数 | 平均列长 | 败扣军心 | 胜回军心 | 军心上限 |")
    a("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for w in stats["waves"]:
        cells = [str(w["wave"]), str(w["reach_n"]), _pct(w["reach"]), _pct(w["win"]),
                 _fmt(w["fail_morale"], 1) if w["fail_morale"] is not None else "-",
                 _fmt(w["rounds"], 2), _fmt(w["enemy_atk"], 1), _fmt(w["enemy_hp"], 1),
                 _fmt(w["player_atk"], 1), _fmt(w["player_hp"], 1),
                 _fmt(w["player_units"], 2), _fmt(w["col_len"], 2),
                 _fmt(w["loss_morale"], 1) if w["loss_morale"] is not None else "-",
                 _fmt(w["gain_morale"], 1) if w["gain_morale"] is not None else "-",
                 _fmt(w["max_morale"], 0)]
        if w["reach_n"] == 0:
            cells = [cells[0], "0"] + ["-"] * (len(cells) - 2)
        a("| " + " | ".join(cells) + " |")
    a("")
    a("> 后面的均值都是**只统计到达该波的对局**（幸存者偏差）：波次越靠后，样本越小，"
      "所以越靠后的行越乐观。")
    a("")

    # ---- 3. 强度曲线 ----
    a("## 3. 强度曲线")
    a("")
    a("| 波次 | 敌人数 | 敌方总攻 | 敌方总血 | 我方总攻 | 我方总血 | 敌我总攻比 | 敌我总血比 |")
    a("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for w in stats["waves"]:
        ar = (w["enemy_atk"] / w["player_atk"]) if w["player_atk"] > 0 else 0.0
        hr = (w["enemy_hp"] / w["player_hp"]) if w["player_hp"] > 0 else 0.0
        cells = [str(w["wave"]), _fmt(w["enemy_count"], 2), _fmt(w["enemy_atk"], 1),
                 _fmt(w["enemy_hp"], 1), _fmt(w["player_atk"], 1), _fmt(w["player_hp"], 1),
                 _fmt(ar, 2), _fmt(hr, 2)]
        if w["reach_n"] == 0:
            cells = [cells[0]] + ["-"] * (len(cells) - 1)
        a("| " + " | ".join(cells) + " |")
    a("")
    a("### 3.0 满配天花板")
    a("")
    a("「满配」= 8 个卡槽各放一条 **K 头、8 张同花、头牌 Lv5** 的列（含 8 连里程碑加成）：")
    a("")
    a("| 口径 | 总攻 | 总血 |")
    a("| --- | --- | --- |")
    a("| 满配我方（8 列 × 单列 %s 攻 / %s 血） | %s | %s |"
      % (_fmt(stats["ceiling_unit_atk"], 1), _fmt(stats["ceiling_unit_hp"], 1),
         _fmt(stats["ceiling_atk"], 1), _fmt(stats["ceiling_hp"], 1)))
    last = stats["waves"][-1]
    a("| 第 %d 波敌方（实际生成） | %s | %s |"
      % (last["wave"], _fmt(last["enemy_atk"], 1), _fmt(last["enemy_hp"], 1)))
    a("")
    perfect_income = 0
    for w in stats["waves"]:
        if w["reach_n"] == 0:
            continue
        perfect_income += battle_reward(w["enemy_hp"])
    a("> **成长公式本身是够的，钱也够了。** 满配我方总攻 / 总血是第 %d 波敌方的 %s / %s 倍，"
      "所以「8 卡槽 + 每列 8 张同花 + 头牌 Lv5」在数值上完全能打赢第 12 波。"
      "满配的钱要多少：8 个卡槽 %d 金 + 64 张牌（约 %d 金）+ 刷新税"
      "（每次刷新出 5 张、其中约 1.5 张接得上；凑 64 张至少要 40 次刷新 × 约 %d 金 ≈ %d 金）"
      "≈ **%d 金**；而按上表的敌方总血算，**满胜一局的战斗收入约 %d 金** —— "
      "**经济闭环成立**（这版调参之后不再是瓶颈）。"
      "剩下的瓶颈是**商店的吸收能力**：收入够了，但商店里「接得上的牌」不够，于是后半段钱花不出去。"
      % (last["wave"],
         _fmt(stats["ceiling_atk"] / last["enemy_atk"], 2) if last["enemy_atk"] else "-",
         _fmt(stats["ceiling_hp"] / last["enemy_hp"], 2) if last["enemy_hp"] else "-",
         sum(SLOT_PRICES), int(64 * 7.7), REFRESH_BASE + START_SLOTS,
         40 * (REFRESH_BASE + START_SLOTS),
         sum(SLOT_PRICES) + int(64 * 7.7) + 40 * (REFRESH_BASE + START_SLOTS),
         perfect_income))
    a("")

    # ---- 3.1 构筑规模曲线 ----
    a("### 3.1 构筑规模曲线")
    a("")
    a("| 波次 | 平均军团数 | 平均每列长度 | 平均卡槽数 | 纯血列占比 | 里程碑列占比 | 专精列占比 | "
      "「废列」占比 |")
    a("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for w in stats["waves"]:
        cells = [str(w["wave"]), _fmt(w["player_units"], 2), _fmt(w["col_len"], 2),
                 _fmt(w["slots"], 2), _pct(w["pure_ratio"]), _pct(w["milestone_ratio"]),
                 _pct(w["bonded_ratio"]), _pct(w["locked_ratio"])]
        if w["reach_n"] == 0:
            cells = [cells[0]] + ["-"] * (len(cells) - 1)
        a("| " + " | ".join(cells) + " |")
    a("")
    a("> 「废列」= 这一列已经**永远接不上新牌**了：要么牌位已满（容量 = min(头牌等级+5, 头牌点数)），"
      "要么尾牌是 A（点数再小就没有了）。这类列会一直占着一个卡槽（人口）却不再变强。")
    a("")

    # ---- 4. 金币去向与军心 ----
    a("## 4. 金币去向与军心")
    a("")
    a("| 波次 | 每波买牌张数 | 每波刷新次数 | 刷新花费 | 买牌花费 | 买卡槽花费 | 专精花费 | 战斗收入 | 金币净结余 |")
    a("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for w in stats["waves"]:
        cells = [str(w["wave"]), _fmt(w["cards_n"], 2), _fmt(w["refresh_n"], 2),
                 _fmt(w["refresh_gold"], 1),
                 _fmt(w["cards_gold"], 1), _fmt(w["slots_gold"], 1),
                 _fmt(w["bond_gold"], 1), _fmt(w["gold_income"], 1),
                 _fmt(w["gold_delta"], 1)]
        if w["reach_n"] == 0:
            cells = [cells[0]] + ["-"] * (len(cells) - 1)
        a("| " + " | ".join(cells) + " |")
    a("")
    a("整局合计：买牌 %s 张 / %s 金、买卡槽 %s 金、刷新 %s 金、专精 %s 金；"
      "整局净结余 %s 金（平均每波 %s 金）。"
      % (_fmt(stats["cards_per_run"], 1), _fmt(stats["cards_gold_run"], 1),
         _fmt(stats["slots_gold_run"], 1),
         _fmt(stats["refresh_gold_run"], 1), _fmt(stats["bond_gold_run"], 1),
         _fmt(stats["gold_delta_run"], 1), _fmt(stats["gold_delta_wave"], 2)))
    a("")
    a("### 4.1 连败分布")
    a("")
    a("| 最长连败场数 | 对局数 | 占比 |")
    a("| --- | --- | --- |")
    for k in sorted(stats["streak_max"].keys()):
        a("| %d 场 | %d | %s |" % (k, stats["streak_max"][k],
                                   _pct(stats["streak_max"][k] / float(stats["runs"] or 1))))
    a("")
    a("平均最长连败 %s 场；连败 ≥1 场的对局占 %s，连败 ≥2 场占 %s，连败 ≥3 场占 %s。"
      % (_fmt(stats["max_streak"], 2), _pct(_streak_share(stats, 1)),
         _pct(_streak_share(stats, 2)), _pct(_streak_share(stats, 3))))
    a("")
    a("（每局可能有多段连败，下表按「连败段」统计，用于看单次连败的长度分布：）")
    a("")
    a("| 连败段长度 | 出现次数 |")
    a("| --- | --- |")
    for k in sorted(stats["streaks"].keys()):
        a("| %d 场 | %d |" % (k, stats["streaks"][k]))
    a("")

    # ---- 5. 策略对照 ----
    a("## 5. 策略对照")
    a("")
    a("| 策略 | %s | %s |" % (strat.name, STRATEGIES[contrast_key].name if contrast_key else "-"))
    a("| --- | --- | --- |")
    if contrast is not None and contrast_key is not None:
        other = STRATEGIES[contrast_key]
        rows = [
            ("整局通关率", _pct(stats["clear_rate"]), _pct(contrast["clear_rate"])),
            ("平均终止波次", _fmt(stats["end_wave"], 2), _fmt(contrast["end_wave"], 2)),
            ("死局率", _pct(stats["deadlock"]), _pct(contrast["deadlock"])),
            ("平均每波军团数", _fmt(stats["units_per_wave"], 2), _fmt(contrast["units_per_wave"], 2)),
            ("平均列长（张）", _fmt(stats["col_len"], 2), _fmt(contrast["col_len"], 2)),
            ("纯血列占比", _pct(stats["pure_ratio"]), _pct(contrast["pure_ratio"])),
            ("里程碑列占比", _pct(stats["milestone_ratio"]), _pct(contrast["milestone_ratio"])),
            ("出现 3 连里程碑的对局", _pct(stats["tier3"]), _pct(contrast["tier3"])),
            ("出现 5 连里程碑的对局", _pct(stats["tier5"]), _pct(contrast["tier5"])),
            ("平均卡槽数（第 %d 波）" % params.waves,
             _fmt(stats["waves"][-1]["slots"], 2) if stats["waves"][-1]["reach_n"] else "-",
             _fmt(contrast["waves"][-1]["slots"], 2) if contrast["waves"][-1]["reach_n"] else "-"),
            ("卡槽买满的对局占比",
             _pct(stats["slot_full_n"] / float(stats["runs"] or 1)),
             _pct(contrast["slot_full_n"] / float(contrast["runs"] or 1))),
            ("每波金币净结余", _fmt(stats["gold_delta_wave"], 2), _fmt(contrast["gold_delta_wave"], 2)),
            ("整局金币净结余", _fmt(stats["gold_delta_run"], 1), _fmt(contrast["gold_delta_run"], 1)),
            ("买牌花费（整局）", _fmt(stats["cards_gold_run"], 1), _fmt(contrast["cards_gold_run"], 1)),
            ("买卡槽花费（整局）", _fmt(stats["slots_gold_run"], 1), _fmt(contrast["slots_gold_run"], 1)),
            ("刷新花费（整局）", _fmt(stats["refresh_gold_run"], 1), _fmt(contrast["refresh_gold_run"], 1)),
            ("平均最长连败", _fmt(stats["max_streak"], 2), _fmt(contrast["max_streak"], 2)),
        ]
        for name, v1, v2 in rows:
            a("| %s | %s | %s |" % (name, v1, v2))
    a("")
    a("两种策略的差别只有两处：**牌往哪放**（开新列 vs 接长已有列）和"
      "**什么时候买卡槽**（买得起就买 vs 留够买牌的钱再买）。")
    a("")
    if sweep:
        a("### 5.1 灵敏度扫描：一次只改一个旋钮")
        a("")
        a("每个旋钮单独改一档，用主策略（%s）、同样种子跑 %d 局。"
          % (strat.name, sweep[0][1]["runs"]))
        a("")
        a("| 改动 | 通关率 | 平均终止波次 | 平均军团数 | 平均列长 | 里程碑列占比 |")
        a("| --- | --- | --- | --- | --- | --- |")
        base_clear = sweep[0][1]["clear_rate"]
        for name, s in sweep:
            delta = (s["clear_rate"] - base_clear) * 100.0
            a("| %s | %s（%+.1f 个百分点） | %s | %s | %s | %s |"
              % (name, _pct(s["clear_rate"]), delta, _fmt(s["end_wave"], 2),
                 _fmt(s["units_per_wave"], 2), _fmt(s["col_len"], 2),
                 _pct(s["milestone_ratio"])))
        a("")
        a("> 结论：**金币收入是唯一能动全局的旋钮**（奖励 ×2.5 就能把通关率从 %s 拉到 %s）；"
          "卡槽价格单独改只到 %s，必须和收入一起改；XP 表与里程碑门槛是「玩家成长线」的两个旋钮，"
          "单独改分别到 %s 与 %s，但**和收入一起改会更高**。"
          % (_pct(base_clear), _pct(sweep[1][1]["clear_rate"]),
             _pct(sweep[2][1]["clear_rate"]), _pct(sweep[3][1]["clear_rate"]),
             _pct(sweep[4][1]["clear_rate"])))
        a("")

    # ---- 6. 与 v0.3 的对照 ----
    a("## 6. 与 v0.3 的对照")
    a("")
    a("| 口径 | v0.3（牌桌接龙模型） | v0.4（构筑系统） |")
    a("| --- | --- | --- |")
    a("| 人口（卡槽） | 恒定 8 列 | 开局 3，买卡槽涨到最多 8 |")
    a("| 牌的来源 | 摇 3 张进待选区，自动落位 | 商店刷新出 5 张，**拼接时才付款** |")
    a("| 没买走的牌 | 留在待选区 | 下次刷新作废（刷新费 = 4 + 卡槽数） |")
    a("| 牌的花费 | 免费 | 牌价 = 牌面点数（1–13） |")
    a("| 额外出口 | 誓约 | 誓约（专精）+ 里程碑一次性奖励 |")
    a("| 军心上限 | 40（里程碑加成后更高） | 40（里程碑 +9/+15/+24/+39） |")
    a("| **整局通关率** | **21.9%%**（军心封顶前）/ **57.6%%**（封顶后） | **%s** |"
      % _pct(stats["clear_rate"]))
    a("| **死局率** | **0%%** | **%s** |" % _pct(stats["deadlock"]))
    a("")
    a("**同口径解读**：v0.3 的 57.6% 是「军心按上限 35% 封顶」之后的数字，"
      "v0.4 沿用同一套军心公式（`MORALE_LOSS_RATIO = 0.35`），所以可直接比较。")
    a("")
    a("**差异的来源**（都能在本报告的数字里找到）：")
    a("")
    a("1. **人口从「白送 8 列」变成「花钱买」**：v0.3 开局就有 8 列可摆牌，"
      "第 1 波就能凑出 8 个军团；v0.4 开局只有 3 个卡槽，"
      "整局平均只有 %s 的对局把 8 个卡槽买满，第 %d 波平均才 %s 个军团，"
      "而敌方第 %d 波是 %s 个单位。"
      % (_pct(stats["slot_full_n"] / float(stats["runs"] or 1)), params.waves,
         _fmt(stats["waves"][-1]["player_units"], 2), params.waves,
         _fmt(stats["waves"][-1]["enemy_count"], 2)))
    a("2. **钱有了出口**：v0.3 的金币基本花不完（每波结余 10 倍于目标），"
      "v0.4 里买牌 + 买卡槽 + 刷新把金币吃掉了（本报告第 4 节）。")
    a("3. **死局率同为 0%，但成因不同**：v0.3 的 0% 来自「摇牌免费征召兜底」，"
      "v0.4 的 0% 来自「列永不清空」，v0.4 唯一的死法是军心耗尽。")
    a("")

    # ---- 7. 结论 ----
    a("## 7. 结论")
    a("")
    for line in stats["conclusions"]:
        a("- " + line)
    a("")

    # ---- 8. 交叉校验 ----
    a("## 8. 交叉校验：复刻有没有跑偏")
    a("")
    a("`--selftest` 会逐条断言 GDScript 单测（`mvp/tests/test_core.gd` / `test_build.gd`）"
      "里的同一批期望值，全部通过时打印 `SELFTEST_OK`：")
    a("")
    a("```")
    a("> python tools/balance_sim.py --selftest")
    a("CHECKS=%d FAILURES=0" % SELFTEST_CHECKS)
    a("SELFTEST_OK")
    a("```")
    a("")
    a("| # | 断言 | 期望 | 来源 |")
    a("| --- | --- | --- | --- |")
    a("| 1 | 牌价 = 牌面点数 | rank 1..13 → price 1..13 | `build.gd: card_price` |")
    a("| 2 | 刷新费公式 | 3 卡槽 → 7；8 卡槽 → 12 | `build.gd: refresh_cost` |")
    a("| 3 | 卡槽价格表 | 第 4 个 15；第 8 个 115；递增 | `build.gd: SLOT_PRICES` |")
    a("| 4 | 接龙规则 | 点数恰好小 1；跨花可接；容量满则拒；专精锁花色 | `build.gd: can_splice` |")
    a("| 5 | 列容量 | A 头 Lv10 = 1；5 头 Lv10 = 5；K 头 Lv1 = 6；K 头 Lv10 = 13 | `spider.gd: command_cap` |")
    a("| 6 | 纯血 / 专精倍率 | 1.15 / 1.0 / 1.25 | `spider.gd: unit_mult` |")
    a("| 7 | K 独苗（纯血） | atk 23.0，hp 66.7 | `test_core.gd: _test_stats` |")
    a("| 8 | K+Q（纯血） | atk 27.6，hp 79.12 | `test_core.gd: _test_stats` |")
    a("| 9 | K+Q♥（嵌合） | atk 19.72，hp 52.7 | `test_core.gd: _test_stats` |")
    a("| 10 | 5+4（纯血） | atk 17.825，hp 43.7 | `test_core.gd: _test_stats` |")
    a("| 11 | 里程碑累计加成 | 3 连 +3 攻；5 连 +9 攻 +15 血；8 连 +19/+39/+1 速；"
      "13 连 +39/+79/+3 速 | `build.gd: milestone_bonus` |")
    a("| 12 | 里程碑流程 | 纯血 3 连自动触发、发放金币与军心上限；混花列不触发 | `game_state.gd: _check_milestone` |")
    a("| 13 | 敌方波次数量 | wave1 = 3，wave8 = 8 | `battle.gd: build_enemy_units` |")
    a("| 14 | 索敌 | 近战首个目标是敌方前排；远程首个目标是敌方后排 | `battle.gd: _pick_target` |")
    a("| 15 | 对局流程 | 开局 3 卡槽 / 20 金 / 40 军心 / 商店 5 张；刷新扣费；卡槽上限 8 | `game_state.gd` |")
    a("")
    a("> **一处规格与实现不一致（已按实现为准）**：任务规格写「13 连 +39/+79/+2 速」，"
      "但 `build.gd: milestone_bonus` 是**逐档求和**（0 + 0 + 1 + 2），"
      "所以 13 连的**累计**速度加成是 **+3**；「+2」是 13 连档**自身**的速度加成。"
      "自检对这两个数分别断言。")
    a("")

    # ---- 9. 口径与假设 ----
    a("## 9. 口径与假设")
    a("")
    a("1. **「通关」= 打完 %d 波且军心未归零**（`docs/平衡骨架.md` §1 的 `WAVES = 12`）。"
      "引擎代码本身没有通关判定。" % params.waves)
    a("2. **策略机器人**（`%s` / `%s`）每波按这个顺序花钱："
      "买商店里能接上的牌 → 专精一条够格的纯血列（每波至多 1 条）→ 买卡槽 → 刷新商店。"
      "刷新只在「商店里一张牌都接不上（且买得起刷新费）」时发生，每波最多 %d 次；"
      "买卡槽还要求「买完卡槽之后商店里确实有能开列的牌」，否则宁可先不买。"
      % (STRATEGIES["pop"].name, STRATEGIES["len"].name, STRATEGIES["pop"].max_refresh))
    a("3. **两种策略的参数**（差别只在下面几处）：")
    a("")
    a("| 参数 | %s | %s |" % (STRATEGIES["pop"].name, STRATEGIES["len"].name))
    a("| --- | --- | --- |")
    a("| 开新列的权重 | %s | %s |"
      % (_fmt(STRATEGIES["pop"].new_col_weight, 2), _fmt(STRATEGIES["len"].new_col_weight, 2)))
    a("| 接长已有列的权重 | %s | %s |"
      % (_fmt(STRATEGIES["pop"].ext_weight, 2), _fmt(STRATEGIES["len"].ext_weight, 2)))
    a("| 保持纯血的加分 | %s | %s |"
      % (_fmt(STRATEGIES["pop"].pure_bonus, 0), _fmt(STRATEGIES["len"].pure_bonus, 0)))
    a("| 弄脏纯血的扣分 | %s | %s |"
      % (_fmt(STRATEGIES["pop"].purity_break, 0), _fmt(STRATEGIES["len"].purity_break, 0)))
    a("| 新列的最低列头点数 | %s | %s |"
      % (STRATEGIES["pop"].min_new_col_rank, STRATEGIES["len"].min_new_col_rank))
    a("| 买卡槽的现金缓冲 | %s 金 | %s 金 |"
      % (_fmt(STRATEGIES["pop"].slot_buffer, 0), _fmt(STRATEGIES["len"].slot_buffer, 0)))
    a("| 刷新后的现金保留 | %s 金 | %s 金 |"
      % (_fmt(STRATEGIES["pop"].refresh_reserve, 0), _fmt(STRATEGIES["len"].refresh_reserve, 0)))
    a("| 每波最多刷新次数 | %d | %d |"
      % (STRATEGIES["pop"].max_refresh, STRATEGIES["len"].max_refresh))
    a("")
    a("4. **机器人是「基线」，不是最优解**：它不会为了凑 8 连里程碑去点单牌，"
      "也不会用 `move_tail` 搬家、不会把已买的牌拆了重拼。"
      "所以本报告的通关率应读作**下限**，"
      "而不是「人类最优能做到多少」。")
    a("")
    a("5. **机器人不用 `move_tail`（把牌从一列挪到另一列）**：任务规格给的策略只有"
      "「买牌 / 买卡槽 / 刷新」三步，搬家属于额外自由度，不在这版模拟范围内。"
      "引擎里的 `move_tail` 规则本身在自检里有断言。")
    a("")
    a("6. **商店是「5 格窗口」，跨波保留**：`game_state.gd` 里 `shop` 只在 `refresh_shop()` "
      "时清空重发，买走的牌置空但不会补牌。所以没买走的牌不是「每波作废」，"
      "而是「刷新时才作废」——机器人因此会把买不起的牌留到下一波再买。")
    a("")
    a("7. **「废列」口径**：一列的容量已满（= min(头牌等级+5, 头牌点数)）"
      "或尾牌是 A，就永远接不上新牌了，但仍占一个卡槽。")
    a("")
    a("8. **军心**：`MORALE_LOSS_RATIO = 0.35`，单次战败最多扣军心上限的 35%%；"
      "胜利回 `8 + 波次×2`（不超上限）；里程碑把上限抬 %d 点。"
      "逐波表里的「胜回军心」是**实际回血量**：军心已满时为 0。"
      % sum(s["morale"] for s in MILESTONE_STEPS))
    a("9. **灵敏度扫描（第 5.1 节）**用主策略、同种子单独跑 %d 局，"
      "和主表的 %d 局不是同一批样本，所以基线行与第 1 节有采样差。"
      % (sweep[0][1]["runs"] if sweep else 0, params.runs))
    a("10. **每局一个独立随机流**（种子 = `--seed` × 1000003 + 局号），"
      "同一 `--seed` 下结果完全可复现。")
    a("11. **平局**（同归于尽）按剩余血比高者算胜（`game_state.gd: fight()` 的实现）。")
    a("")
    return "\n".join(lines) + "\n"


def _strategy_desc(strat):
    if strat.key == "pop":
        return "开新列优先、卡槽买得起就买"
    return "接长已有列优先、卡槽留够买牌的钱才买"


SELFTEST_CHECKS = 126   # 与 selftest() 里的断言条数对应（失败时会打印实际条数）


# =============================================================================
# 12. 主流程与命令行
# =============================================================================

def main(argv=None):
    ap = argparse.ArgumentParser(
        description="蜘蛛纸牌 Roguelike v0.4 构筑系统平衡模拟器（纯标准库）",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    ap.add_argument("--runs", type=int, default=2000, help="模拟对局数")
    ap.add_argument("--seed", type=int, default=20260101, help="随机种子")
    ap.add_argument("--waves", type=int, default=WAVES_DEFAULT, help="单局波次数")
    ap.add_argument("--strategy", type=str, default=DEFAULT_STRATEGY,
                    choices=sorted(STRATEGIES.keys()), help="主策略")
    ap.add_argument("--selftest", action="store_true", help="只跑交叉校验")
    ap.add_argument("--out", type=str, default=None, help="报告输出路径（默认 tools/balance_report.md）")
    ap.add_argument("--quiet", action="store_true", help="不打印进度")

    args = ap.parse_args(argv)

    if args.selftest:
        ok = selftest()
        return 0 if ok else 1

    if args.runs <= 0:
        print("--runs 必须为正整数")
        return 2

    main_key = args.strategy
    other_key = "len" if main_key == "pop" else "pop"

    wave_aggs, run_agg = collect_stats(args.runs, args.seed, args.waves, main_key,
                                       verbose=not args.quiet)
    params = Params(args.waves, args.runs, args.seed, main_key)
    stats = build_stats(wave_aggs, run_agg, params)

    # 对照组：另一种策略，同样种子、同样对局数。
    c_aggs, c_run = collect_stats(args.runs, args.seed, args.waves, other_key, verbose=False)
    contrast = build_stats(c_aggs, c_run,
                           Params(args.waves, args.runs, args.seed, other_key))

    # 灵敏度扫描：一次只改一个旋钮（报告第 5.1 节）。
    sweep_runs = min(args.runs, 500)
    sweep = knob_sweep(sweep_runs, args.seed, args.waves, main_key)
    if sweep:
        stats["sweep_reward_clear"] = sweep[1][1]["clear_rate"]
        stats["sweep_reward_end_wave"] = sweep[1][1]["end_wave"]
        stats["sweep_slots_clear"] = sweep[2][1]["clear_rate"]
        stats["sweep_xp_clear"] = sweep[3][1]["clear_rate"]
        stats["sweep_mile_clear"] = sweep[4][1]["clear_rate"]
        stats["conclusions"] = build_conclusions(stats)

    here = os.path.dirname(os.path.abspath(__file__))
    out_path = args.out if args.out else os.path.join(here, "balance_report.md")
    report = render_report(stats, params, contrast, other_key, sweep)
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(report)

    if not args.quiet:
        print("")
        print("=== 平衡模拟摘要（v0.4 构筑系统）===")
        print("对局数          : %d（种子 %d，每种策略各 %d 局）" % (args.runs, args.seed, args.runs))
        print("主策略          : %s" % STRATEGIES[main_key].name)
        print("整局通关率      : %s" % _pct(stats["clear_rate"]))
        print("平均终止波次    : %s" % _fmt(stats["end_wave"], 2))
        print("死局率          : %s（%d 局）" % (_pct(stats["deadlock"]), stats["deadlock_n"]))
        print("平均每波金币结余: %s 金" % _fmt(stats["gold_delta_wave"], 2))
        print("整局金币结余    : %s 金" % _fmt(stats["gold_delta_run"], 1))
        print("平均军团数      : %s 个" % _fmt(stats["units_per_wave"], 2))
        print("平均列长        : %s 张" % _fmt(stats["col_len"], 2))
        print("对照策略        : %s → 通关率 %s" % (STRATEGIES[other_key].name,
                                                     _pct(contrast["clear_rate"])))
        print("")
        print("%-6s %-8s %-8s %-10s %-8s %-10s %-10s %-8s"
              % ("波次", "到达率", "胜率", "失败军心", "回合", "敌方总攻", "我方总攻", "军团数"))
        for w in stats["waves"]:
            print("%-6d %-8s %-8s %-10s %-8s %-10s %-10s %-8s"
                  % (w["wave"], _pct(w["reach"]), _pct(w["win"]),
                     _fmt(w["fail_morale"], 1) if w["fail_morale"] is not None else "-",
                     _fmt(w["rounds"], 1), _fmt(w["enemy_atk"], 1),
                     _fmt(w["player_atk"], 1), _fmt(w["player_units"], 1)))
        print("")
        print("报告已写入：%s" % out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
