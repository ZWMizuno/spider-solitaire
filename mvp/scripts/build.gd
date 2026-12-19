class_name Build
extends RefCounted

## 构筑系统（v0.4）的纯规则层：卡槽（人口）、商店、接龙（拼列）、纯血与里程碑。
## 和 spider.gd（牌面规则）、battle.gd（战斗规则）一样**不碰任何节点**，可脱离界面单测。
##
## 构筑循环：
##   刷新商店（付费，出 5 张牌） → 把商店牌拖到某列下方（**付款时机 = 拼接时机**，价 = 牌面点数）
##   → 列变长变强。卡槽是人口：买一个卡槽 = 多一个能上场的单位。
##
## 三个概念不要混：
##   卡槽（Slot）  = 人口。一个卡槽放一整列，上限 8（正好 = 战场阵位数）。
##   列（Column）  = 一个作战单位。列内部的牌位容量由头牌决定：cap = min(头牌等级+5, 头牌点数)。
##   商店（Shop）  = 每次刷新出的 5 张牌。没被买走的牌在下次刷新时作废。

const MAX_SLOTS := 8            # 卡槽上限 = 战场阵位数（2 行 × 4 列）
const START_SLOTS := 3          # 开局卡槽数
const SHOP_SIZE := 5            # 每次刷新出的牌数

const REFRESH_BASE := 4         # 刷新费 = REFRESH_BASE + 当前卡槽数（人越多，补给越贵）
const SLOT_PRICES := [10, 18, 28, 40, 55]   # 第 4 / 5 / 6 / 7 / 8 个卡槽的价格（买满 8 个共 151 金）
# 纯血 / 专精的倍率定义在 Spider（单位数值层），这里只转发，避免两个类互相引用。

## 里程碑：纯血列连张数达标时**自动**触发一次永久强化，列不离场。
## need = 需要的连张数；atk/hp/spd 是**这一档自己**的加成（累计值由 milestone_bonus 求和）。
## gold / morale = 首次达成时的一次性奖励。
const MILESTONE_STEPS := [
	{"need": 3, "atk": 3.0, "hp": 0.0, "spd": 0, "gold": 15, "morale": 9},
	{"need": 5, "atk": 6.0, "hp": 15.0, "spd": 0, "gold": 28, "morale": 15},
	{"need": 8, "atk": 10.0, "hp": 24.0, "spd": 1, "gold": 45, "morale": 24},
	{"need": 13, "atk": 20.0, "hp": 40.0, "spd": 2, "gold": 70, "morale": 39},
]


## 刷新商店要多少钱。
static func refresh_cost(slot_count: int) -> int:
	return REFRESH_BASE + slot_count


## 买「下一个」卡槽的价格。slot_index 从 0 起：0 = 第 3 个卡槽。
static func slot_price(slot_index: int) -> int:
	if slot_index < 0 or slot_index >= SLOT_PRICES.size():
		return 999999
	return int(SLOT_PRICES[slot_index])


## 牌价 = 牌面点数。这让"点数"同时是强度刻度和预算刻度。
static func card_price(card: Card) -> int:
	if card == null:
		return 0
	return card.rank


## 列的牌位容量：头牌同时决定身份和能带几张牌。
static func capacity(column: Array) -> int:
	if column.is_empty():
		return 0
	return Spider.command_cap(column[0])


## 这张牌能不能接在某列下方（跨花可接，只看点数恰好递减 1）。
## 空列 = 开新列，任何牌都能当列头。
static func can_splice(column: Array, card: Card, bonded_flag: bool) -> bool:
	if card == null:
		return false
	if column.is_empty():
		return true
	if column.size() >= capacity(column):
		return false
	var tail: Card = column[column.size() - 1]
	if card.rank != tail.rank - 1:
		return false
	if bonded_flag:
		# 专精列锁定了花色路线，只能接同花。
		var head: Card = column[0]
		if card.suit != head.suit:
			return false
	return true


## 这一列的攻血倍率：专精 > 纯血 > 普通。
static func unit_mult(column: Array, bonded_flag: bool) -> float:
	return Spider.unit_mult(column, bonded_flag)


## 这一列当前满足的里程碑档位（0 = 无）。必须是纯血列。
static func milestone_of(column: Array) -> int:
	if column.is_empty() or not Spider.is_pure(column):
		return 0
	var n: int = column.size()
	var tier := 0
	for step in MILESTONE_STEPS:
		if n >= int(step["need"]):
			tier = int(step["need"])
	return tier


## 已获得的里程碑档位对应的累计永久强化。
static func milestone_bonus(tier: int) -> Dictionary:
	var atk := 0.0
	var hp := 0.0
	var spd := 0
	for step in MILESTONE_STEPS:
		if int(step["need"]) <= tier:
			atk += float(step["atk"])
			hp += float(step["hp"])
			spd += int(step["spd"])
	return {"atk": atk, "hp": hp, "spd": spd}


## 首次达成某档里程碑的一次性奖励。
static func milestone_reward(tier: int) -> Dictionary:
	for step in MILESTONE_STEPS:
		if int(step["need"]) == tier:
			return {"gold": int(step["gold"]), "morale": int(step["morale"])}
	return {"gold": 0, "morale": 0}


## 下一个该达成的里程碑档位（用来提示玩家）。
static func next_milestone(tier: int) -> int:
	for step in MILESTONE_STEPS:
		if int(step["need"]) > tier:
			return int(step["need"])
	return 0


## 这一列离下一个里程碑还差几张牌（纯血才有效）。
static func milestone_progress(column: Array, tier: int) -> int:
	var nxt := next_milestone(tier)
	if nxt <= 0 or column.is_empty():
		return 0
	return maxi(0, nxt - column.size())
