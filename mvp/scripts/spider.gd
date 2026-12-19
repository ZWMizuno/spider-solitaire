class_name Spider
extends RefCounted

## 纯规则层：不碰任何节点，可单测。
## 列是一个 Array[Card]，下标 0 = 最上面（点数最高）= 主帅，末尾 = 最后一张（可接收新牌）。
##
## v0.3「军团列阵」的两条地基：
##   1. 任何点数都能当主帅 —— 身份 = 点数 × 花色 = 13 档位阶 × 4 家族 = 52 个角色。
##      原来的「无主列」概念随之消失：任何非空列都有主帅。
##   2. 容量上限 = min(等级 + 5, 头牌位阶点数) —— 头牌同时决定身份和编制规模。
##      A 头最多带 1 张，K 头最多带 13 张。

const COLS := 8
const MAX_LEN := 13
const HEAD_MIN_RANK := 1          # 任何点数都能当主帅
const CAP_BASE := 5
const ROLL_BASE := 2
const ROLL_N := 3
const STAGE_MAX := 5
const FIB := [0, 1, 2, 3, 5, 8, 13]

const CHIMERA_PEN := 0.15         # 嵌合（混花）属性惩罚
const BOND_MULT := 1.25           # 专精（誓约）倍率
const PURE_MULT := 1.15           # 纯血列倍率
const CRIT_BASE := 0.15           # 基础暴击率

const SUIT_GLYPHS := ["♠", "♥", "♣", "♦"]
const SUIT_CODES := ["spade", "heart", "club", "diamond"]
const FAMILY_NAMES := ["守序", "狂战", "召唤", "诡术"]
const FAMILY_COLORS := ["#568cd2", "#c84e4e", "#3ea57a", "#966ad6"]
const RANK_LABELS := ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]

## 13 档位阶：点数 = 强度层级 + 编制规模。
## 数值只写一次；家族差异走签名技与体牌修饰，不进这张表。
const TIERS := {
	1:  {"tier": "侍从", "atk": 7,  "hp": 26, "spd": 6, "range": 1},
	2:  {"tier": "步卒", "atk": 8,  "hp": 30, "spd": 5, "range": 1},
	3:  {"tier": "弓手", "atk": 10, "hp": 26, "spd": 4, "range": 3},
	4:  {"tier": "枪兵", "atk": 9,  "hp": 34, "spd": 4, "range": 1},
	5:  {"tier": "骑士", "atk": 11, "hp": 38, "spd": 3, "range": 1},
	6:  {"tier": "盾卫", "atk": 8,  "hp": 50, "spd": 2, "range": 1},
	7:  {"tier": "游侠", "atk": 13, "hp": 30, "spd": 5, "range": 2},
	8:  {"tier": "术士", "atk": 16, "hp": 32, "spd": 4, "range": 3},
	9:  {"tier": "祭司", "atk": 9,  "hp": 38, "spd": 4, "range": 2},
	10: {"tier": "将领", "atk": 14, "hp": 42, "spd": 4, "range": 1},
	11: {"tier": "统领", "atk": 16, "hp": 46, "spd": 3, "range": 1},
	12: {"tier": "军师", "atk": 17, "hp": 44, "spd": 4, "range": 2},
	13: {"tier": "王",   "atk": 20, "hp": 58, "spd": 3, "range": 1},
}

## 52 个具名角色：家族（花色）× 位阶（点数）。
const NAMES := {
	0: {
		"A": "石童", "2": "铁卒", "3": "弩手", "4": "戟兵", "5": "城骑", "6": "壁垒",
		"7": "游骑", "8": "律法者", "9": "守钟人", "10": "督军", "J": "卫士",
		"Q": "军师", "K": "石王",
	},
	1: {
		"A": "血仆", "2": "狂徒", "3": "火矢", "4": "刃兵", "5": "斗狂", "6": "血卫",
		"7": "焚林者", "8": "炎术", "9": "血祭", "10": "悍将", "J": "斗士",
		"Q": "舞姬", "K": "血王",
	},
	2: {
		"A": "苗裔", "2": "树童", "3": "猎手", "4": "骨兵", "5": "鹿骑", "6": "荆棘卫",
		"7": "林行者", "8": "唤者", "9": "萨满", "10": "牧者", "J": "巫祝",
		"Q": "先知", "K": "祭王",
	},
	3: {
		"A": "影童", "2": "潜徒", "3": "毒镖", "4": "幻刃", "5": "夜行者", "6": "铃侍",
		"7": "噬影", "8": "咒术师", "9": "织梦", "10": "影将", "J": "刺客",
		"Q": "影姬", "K": "诡王",
	},
}

## 家族签名技：四个家族各一条，所有该家族单位共有。
const FAMILY_SKILLS := ["壁垒", "狂怒", "征召", "诡计"]

## 相邻技艺：键 = 两张牌中较低的点数（相邻必然差 1）。
const SKILLS := {
	1: {"name": "处决", "atk": 3.0, "hp": 0.0},
	2: {"name": "连击", "atk": 2.0, "hp": 0.0},
	3: {"name": "护甲", "atk": 0.0, "hp": 8.0},
	4: {"name": "奔袭", "atk": 3.0, "hp": 0.0},
	5: {"name": "守势", "atk": 0.0, "hp": 10.0},
	6: {"name": "韧性", "atk": 0.0, "hp": 10.0},
	7: {"name": "巧手", "atk": 1.0, "hp": 6.0},
	8: {"name": "突刺", "atk": 3.0, "hp": 0.0},
	9: {"name": "破甲", "atk": 2.0, "hp": 0.0},
	10: {"name": "号令", "atk": 2.0, "hp": 0.0},
	11: {"name": "并肩", "atk": 0.0, "hp": 6.0},
	12: {"name": "王朝", "atk": 3.0, "hp": 6.0},
}

## 等级累计 XP（Lv1..Lv10）
const XP_TABLE := [0, 10, 30, 60, 100, 150, 210, 280, 360, 450]


static func build_deck(rng: RandomNumberGenerator) -> Array:
	var deck: Array = []
	for _copy in range(2):
		for s in range(4):
			for r in range(1, 14):
				deck.append(Card.new(r, s))
	for i in range(deck.size() - 1, 0, -1):
		var j: int = rng.randi_range(0, i)
		var tmp: Card = deck[i]
		deck[i] = deck[j]
		deck[j] = tmp
	return deck


## 任何点数都能当主帅。
static func is_head(card: Card) -> bool:
	return card.rank >= HEAD_MIN_RANK


## 非空列即有主帅（v0.3 取消了「无主列」）。
static func is_character(column: Array) -> bool:
	return not column.is_empty()


static func is_pure(column: Array) -> bool:
	if column.size() <= 1:
		return true
	var s: int = column[0].suit
	for c in column:
		if c.suit != s:
			return false
	return true


static func character_name(card: Card) -> String:
	return str(NAMES[card.suit][RANK_LABELS[card.rank - 1]])


static func tier_name(rank: int) -> String:
	if not TIERS.has(rank):
		return "?"
	return str(TIERS[rank]["tier"])


static func family_skill(suit: int) -> String:
	return str(FAMILY_SKILLS[suit])


## 能否整段拖走：[start..end] 必须同花且逐张降 1。
static func run_legal(column: Array, start: int) -> bool:
	if start < 0 or start >= column.size():
		return false
	for i in range(start, column.size() - 1):
		var a: Card = column[i]
		var b: Card = column[i + 1]
		if a.suit != b.suit:
			return false
		if a.rank != b.rank + 1:
			return false
	return true


## 落点规则：被落下的那段，头牌点数必须正好比目标尾牌小 1。
static func can_place(head_rank: int, column: Array) -> bool:
	if column.is_empty():
		return true
	var tail: Card = column[-1]
	return head_rank == tail.rank - 1


## 编制容量 = min(等级 + 5, 头牌位阶点数)。
## 头牌位阶同时就是这一列最多能堆多深：A 头 1 张，5 头 5 张，K 头 13 张。
static func command_cap(head: Card) -> int:
	return clampi(mini(head.level + CAP_BASE, head.rank), 1, MAX_LEN)


static func bond_cost(n: int) -> int:
	return int(ceil(6.0 * pow(float(n), 0.75)))


static func roll_cost(empty_cols: int) -> int:
	return ROLL_BASE + int(FIB[clampi(empty_cols, 0, FIB.size() - 1)])


## 同花连续张数决定登神档位：3 / 5 / 8 / 13。
static func ascend_tier(column: Array) -> int:
	if not is_character(column) or not is_pure(column):
		return 0
	var n: int = column.size()
	if n >= 13:
		return 4
	if n >= 8:
		return 3
	if n >= 5:
		return 2
	if n >= 3:
		return 1
	return 0


## 累计 XP -> 等级（Lv1..Lv10）
static func level_for_xp(xp: int) -> int:
	var lv := 1
	for i in range(XP_TABLE.size()):
		if xp >= int(XP_TABLE[i]):
			lv = i + 1
	return clampi(lv, 1, XP_TABLE.size())


## 一个单位的完整数值。bonded = 该列是否已专精（誓约）。
## bonus = 里程碑的累计永久强化 {"atk": float, "hp": float, "spd": int}（没有就传空字典）。
## 返回：valid / name / tier / rank / suit / atk / hp / spd / range / crit / pure / skills / level
static func unit_stats(column: Array, bonded: bool = false, bonus: Dictionary = {}) -> Dictionary:
	var out := {
		"valid": false, "name": "空", "tier": "", "rank": 0, "suit": -1,
		"atk": 0.0, "hp": 0.0, "spd": 0, "range": 1, "crit": CRIT_BASE,
		"pure": true, "skills": [], "level": 1, "bonded": bonded,
	}
	if column.is_empty():
		return out

	var head: Card = column[0]
	var base: Dictionary = TIERS[head.rank]
	var mult := 1.0 + 0.20 * float(head.level - 1)
	var atk := float(base["atk"]) * mult
	var hp := float(base["hp"]) * mult

	# 体牌贡献：点数给数值，花色给修饰。
	var body_atk := 0.0
	var body_hp := 0.0
	for i in range(1, column.size()):
		var c: Card = column[i]
		var a := 0.0
		var h := 0.0
		if c.rank == 1:
			a = 1.0
		elif c.rank <= 5:
			a = 1.5
		elif c.rank <= 10:
			h = 6.0
		else:
			a = 1.0
			h = 4.0
		match c.suit:
			0: h *= 1.20      # ♠ 守序：厚重
			1: a *= 1.20      # ♥ 狂战：锋利
			2: a += 1.0       # ♣ 召唤：随从多
			_: h += 1.0       # ♦ 诡术：护体
		body_atk += a
		body_hp += h
	atk += body_atk
	hp += body_hp

	# 相邻技艺：同花相邻触发；跨花相邻算「合议」。
	for i in range(0, column.size() - 1):
		var x: Card = column[i]
		var y: Card = column[i + 1]
		if x.suit != y.suit:
			atk += 2.0
			continue
		var low: int = mini(x.rank, y.rank)
		if SKILLS.has(low):
			atk += float(SKILLS[low]["atk"])
			hp += float(SKILLS[low]["hp"])

	var pure := is_pure(column)
	if not pure:
		atk *= (1.0 - CHIMERA_PEN)
		hp *= (1.0 - CHIMERA_PEN)

	# 纯血 / 专精倍率（专精 > 纯血 > 普通）。
	var mult_unit := unit_mult(column, bonded)
	atk *= mult_unit
	hp *= mult_unit

	# 里程碑的永久强化是加值，不吃倍率。
	if not bonus.is_empty():
		atk += float(bonus.get("atk", 0.0))
		hp += float(bonus.get("hp", 0.0))

	out["valid"] = true
	out["name"] = character_name(head)
	out["tier"] = tier_name(head.rank)
	out["rank"] = head.rank
	out["suit"] = head.suit
	out["atk"] = atk
	out["hp"] = hp
	out["spd"] = int(base["spd"]) + int(bonus.get("spd", 0))
	out["range"] = int(base["range"])
	out["pure"] = pure
	out["skills"] = [family_skill(head.suit)]
	out["level"] = head.level
	out["crit"] = CRIT_BASE + (0.15 if head.suit == 3 else 0.0)
	return out


## 一列的攻血倍率：专精 > 纯血 > 普通。混花列（嵌合）没有纯血加成。
static func unit_mult(column: Array, bonded: bool = false) -> float:
	if bonded:
		return BOND_MULT
	if is_pure(column):
		return PURE_MULT
	return 1.0
