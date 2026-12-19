class_name GameState
extends RefCounted

## 一局游戏的全部状态与规则操作。**不含任何节点、不碰任何 UI。**
##
## v0.4「构筑系统」：
##   - 卡槽（Slot）是人口：一个卡槽放一整列 = 一个作战单位，上限 8（= 战场阵位数）。
##   - 商店（Shop）：刷新出 5 张牌，牌价 = 牌面点数，**付款时机 = 拼接时机**。
##     没有储备区：没买走的牌在下次刷新时作废，所以"刷新费"才是真正的门票。
##   - 接龙只看点数递减 1，跨花可接；同花列 = 纯血列（更强，且能触发里程碑）。
##   - 登神改成**里程碑**：纯血列连张 3/5/8/13 自动永久强化，列不离场。
##
## 每个操作都返回统一结构：
##   { ok: bool, msgs: Array[String], settle: int }
## settle >= 0 时表示"第几个卡槽需要播放落牌动画"，由控制器去驱动视图。

## 单次战败最多扣掉的军心上限比例。军心必须是"资源"而不是"开关"：
## 不封顶的话，第 5 波一次失败就扣 77 点，直接击穿 40 点的血条，等于每输一次就终结一局。
const MORALE_LOSS_RATIO := 0.35

var deck: Array = []            # 牌池（商店抽牌来源）
var discard: Array = []         # 刷新时作废的牌
var columns: Array = []         # 卡槽 i → 列（Array[Card]），空数组 = 空卡槽
var bonded: Array = []          # 卡槽 i → 是否专精（誓约）
var milestones: Array = []      # 卡槽 i → 已获得的里程碑档位（0 = 无）
var shop: Array = []            # 商店（最多 Build.SHOP_SIZE 张，位置存 null 表示已售出）

var slot_count: int = Build.START_SLOTS   # 已拥有的卡槽数（人口）
var formation: Array = []        # 阵位 → 卡槽号（-1 空槽）
var enemy_preview: Array = []    # 本波敌方单位（战前可见）
var enemy_carry: Array = []      # 下一波沿用的敌方阵容模板

var gold: int = 20
var morale: int = 40
var max_morale: int = 40
var wave: int = 1
var enemy_hp: int = 0
var enemy_atk: int = 0
var game_over: bool = false

var rng := RandomNumberGenerator.new()


func _res(ok: bool, msgs: Array = [], settle: int = -1) -> Dictionary:
	return {"ok": ok, "msgs": msgs, "settle": settle}


# ------------------------------------------------------------------ 开局
func new_run() -> Dictionary:
	deck = Spider.build_deck(rng)
	discard.clear()
	shop.clear()
	columns.clear()
	bonded.clear()
	milestones.clear()
	for i in range(Build.START_SLOTS):
		columns.append([])
		bonded.append(false)
		milestones.append(0)
	slot_count = Build.START_SLOTS

	gold = 20
	max_morale = 40
	morale = 40
	wave = 1
	game_over = false

	# 开局：每个卡槽先给一张能当列头的牌（优先中高位阶），这样玩家一开局就有军团可打。
	for i in range(slot_count):
		var c := _take_start_card()
		if c != null:
			columns[i].append(c)

	# 开局商店免费出 5 张牌。
	_fill_shop()

	formation = Battle.auto_formation(columns, bonded)
	_new_enemy()
	return _res(true, [
		"开局：%d 个卡槽（人口），每个卡槽先给你一张列头牌。" % slot_count,
		"刷新商店会出 5 张牌；把牌拖到某列下方就算买下（价 = 牌面点数）。",
		"买卡槽 = 多一个人口 = 多一个能上场的军团。点「开战」进入布阵。",
	])


## 开局卡槽的列头牌：优先中高位阶（rank ≥ 5），低牌留到商店里去。
func _take_start_card() -> Card:
	var fallback := -1
	for i in range(deck.size()):
		var c: Card = deck[i]
		if c.rank >= 5:
			deck.remove_at(i)
			return c
		if fallback < 0:
			fallback = i
	if fallback < 0:
		return null
	var c2: Card = deck[fallback]
	deck.remove_at(fallback)
	return c2


# ------------------------------------------------------------------ 牌池与商店
func _draw_card() -> Card:
	if deck.is_empty():
		_reshuffle()
	if deck.is_empty():
		return null
	return deck.pop_back()


func _reshuffle() -> void:
	if discard.is_empty():
		# 104 张全被买走了：重新发一副，绝不让玩家卡在没有牌可买的状态。
		deck = Spider.build_deck(rng)
		return
	deck.append_array(discard)
	discard.clear()
	for i in range(deck.size() - 1, 0, -1):
		var j: int = rng.randi_range(0, i)
		var tmp = deck[i]
		deck[i] = deck[j]
		deck[j] = tmp


func _fill_shop() -> void:
	while shop.size() < Build.SHOP_SIZE:
		var c := _draw_card()
		shop.append(c)
		if c == null:
			break


## 刷新商店：付钱换 5 张新牌，旧的没买走的作废。
func refresh_shop() -> Dictionary:
	if game_over:
		return _res(false)
	var cost := refresh_cost()
	if gold < cost:
		return _res(false, ["金币不够刷新商店（需要 %d）。" % cost])
	gold -= cost
	for c in shop:
		if c != null:
			discard.append(c)
	shop.clear()
	_fill_shop()
	return _res(true, ["刷新商店：-%d 金，出 %d 张牌。" % [cost, shop.size()]])


func refresh_cost() -> int:
	return Build.refresh_cost(slot_count)


func shop_cards() -> Array:
	return shop


## 商店里第 i 张牌能否买进第 slot 个卡槽（同时看钱够不够）。
func can_place_from_shop(shop_index: int, slot_index: int) -> bool:
	if shop_index < 0 or shop_index >= shop.size():
		return false
	if slot_index < 0 or slot_index >= columns.size():
		return false
	var card: Card = shop[shop_index]
	if card == null:
		return false
	if gold < Build.card_price(card):
		return false
	return Build.can_splice(columns[slot_index], card, bool(bonded[slot_index]))


## 买牌并接龙。**付款与拼接是同一个动作**：钱在这一刻扣，牌在这一刻落到列尾。
func place_from_shop(shop_index: int, slot_index: int) -> Dictionary:
	if game_over:
		return _res(false)
	if shop_index < 0 or shop_index >= shop.size():
		return _res(false)
	if slot_index < 0 or slot_index >= columns.size():
		return _res(false)
	var card: Card = shop[shop_index]
	if card == null:
		return _res(false, ["这张牌已经卖出去了。"])

	var col: Array = columns[slot_index]
	var price := Build.card_price(card)
	if gold < price:
		return _res(false, ["金币不够买 %s（需要 %d）。" % [card.text(), price]])
	if not Build.can_splice(col, card, bool(bonded[slot_index])):
		return _res(false, [_reject_reason(col, card, slot_index)])

	gold -= price
	var was_empty := col.is_empty()
	col.append(card)
	shop[shop_index] = null
	if was_empty:
		# 新列要占一个阵位，否则它永远不会上场。
		_seat_unit(slot_index)

	var msgs: Array = ["买下 %s（-%d 金），编入 %s（现 %d 张）。"
		% [card.text(), price, _who(col), col.size()]]
	_check_milestone(slot_index, msgs)
	return _res(true, msgs, slot_index)


## 买牌失败时的具体原因（给玩家看，不要只说"不行"）。
func _reject_reason(col: Array, card: Card, slot_index: int) -> String:
	if col.is_empty():
		return "这张牌开不了新列。"
	if col.size() >= Build.capacity(col):
		return "%s 的编制已满（%d 张），放不下了。" % [_who(col), Build.capacity(col)]
	var tail: Card = col[col.size() - 1]
	if card.rank != tail.rank - 1:
		return ("%s 的尾牌是 %s，接不上 %s（要点数刚好小 1）。"
			% [_who(col), tail.text(), card.text()])
	if bool(bonded[slot_index]):
		return "%s 已经专精锁定花色了，接不了别的花色。" % _who(col)
	return "接不上。"


## 把某列的最后一张牌挪到另一列（已买过的牌搬家，不花钱）。
func move_tail(from_slot: int, to_slot: int) -> Dictionary:
	if game_over:
		return _res(false)
	if from_slot == to_slot:
		return _res(false)
	if from_slot < 0 or from_slot >= columns.size():
		return _res(false)
	if to_slot < 0 or to_slot >= columns.size():
		return _res(false)
	if bool(bonded[from_slot]):
		return _res(false, ["专精列不能拆。"])
	var src: Array = columns[from_slot]
	if src.is_empty():
		return _res(false)
	var card: Card = src[src.size() - 1]
	var dst: Array = columns[to_slot]
	if not Build.can_splice(dst, card, bool(bonded[to_slot])):
		return _res(false, [_reject_reason(dst, card, to_slot)])

	src.remove_at(src.size() - 1)
	var dst_was_empty := dst.is_empty()
	dst.append(card)
	if src.is_empty():
		# 源列被掏空了，阵位也要摘掉。
		_unseat_unit(from_slot)
	if dst_was_empty:
		# 目标列原本是空的（这一列刚被掏空过），现在有牌了，要占一个阵位。
		_seat_unit(to_slot)
	return _res(true, ["%s 挪到 %s。" % [card.text(), _who(dst)]], to_slot)


# ------------------------------------------------------------------ 卡槽（人口）
func can_buy_slot() -> bool:
	if game_over or slot_count >= Build.MAX_SLOTS:
		return false
	return gold >= Build.slot_price(slot_count - Build.START_SLOTS)


func buy_slot() -> Dictionary:
	if game_over:
		return _res(false)
	if slot_count >= Build.MAX_SLOTS:
		return _res(false, ["卡槽已满（上限 %d 个）。" % Build.MAX_SLOTS])
	var price := Build.slot_price(slot_count - Build.START_SLOTS)
	if gold < price:
		return _res(false, ["金币不够买卡槽（需要 %d）。" % price])
	gold -= price
	slot_count += 1
	columns.append([])
	bonded.append(false)
	milestones.append(0)
	return _res(true, ["买下第 %d 个卡槽：-%d 金。现在最多能同时上场 %d 个军团。"
		% [slot_count, price, slot_count]])


## 空卡槽数 = 还能新开多少列。
func empty_slots() -> int:
	var n := 0
	for c in columns:
		if c.is_empty():
			n += 1
	return n


## 已经建成的军团数（= 能上场的单位数）。
func unit_count() -> int:
	var n := 0
	for c in columns:
		if not c.is_empty():
			n += 1
	return n


# ------------------------------------------------------------------ 专精（原誓约）
## 专精：这一列锁死花色路线，攻血 ×1.25，代价是不能再接别的花色。
func can_bond(col_index: int) -> bool:
	if game_over or col_index < 0 or col_index >= columns.size():
		return false
	var col: Array = columns[col_index]
	if bool(bonded[col_index]) or col.size() < 2:
		return false
	if not Spider.is_pure(col):
		return false
	return gold >= Spider.bond_cost(col.size())


func bond(col_index: int) -> Dictionary:
	if game_over or col_index < 0 or col_index >= columns.size():
		return _res(false)
	var col: Array = columns[col_index]
	if bool(bonded[col_index]):
		return _res(false, ["这一列已经专精了。"])
	if col.size() < 2:
		return _res(false, ["至少 2 张牌才能专精。"])
	if not Spider.is_pure(col):
		return _res(false, ["这一列不是纯血的，专精不了。"])
	var cost := Spider.bond_cost(col.size())
	if gold < cost:
		return _res(false, ["金币不够专精（需要 %d）。" % cost])
	gold -= cost
	bonded[col_index] = true
	return _res(true, ["专精：%s 锁定花色路线，攻血 ×1.25，-%d 金。"
		% [Spider.character_name(col[0]), cost]])


# ------------------------------------------------------------------ 里程碑（原登神）
## 纯血列连张数达标时自动触发。列**不离场**，改成永久强化。
func _check_milestone(slot_index: int, msgs: Array) -> void:
	var col: Array = columns[slot_index]
	var tier := Build.milestone_of(col)
	var cur: int = int(milestones[slot_index])
	if tier <= cur:
		return
	milestones[slot_index] = tier
	var reward := Build.milestone_reward(tier)
	var bonus := Build.milestone_bonus(tier)
	gold += int(reward["gold"])
	max_morale += int(reward["morale"])
	morale = mini(max_morale, morale + int(reward["morale"]))
	msgs.append("里程碑达成（%d 连）：%s 永久强化（攻 +%d · 血 +%d），+%d 金，军心上限 +%d。"
		% [tier, Spider.character_name(col[0]),
			int(bonus["atk"]), int(bonus["hp"]),
			int(reward["gold"]), int(reward["morale"])])


func milestone_tier(slot_index: int) -> int:
	if slot_index < 0 or slot_index >= milestones.size():
		return 0
	return int(milestones[slot_index])


# ------------------------------------------------------------------ 查询
func _who(col: Array) -> String:
	if Spider.is_character(col):
		return "%s %s" % [col[0].text(), Spider.character_name(col[0])]
	return "空卡槽"


## 重新生成当前波次的敌方阵容（调试与测试用）。
func refresh_enemy() -> void:
	_new_enemy()


func _new_enemy() -> void:
	enemy_preview = Battle.build_enemy_units(wave, rng, enemy_carry)
	enemy_carry = Battle.enemy_templates(enemy_preview)
	var hp := 0
	var atk := 0
	for u in enemy_preview:
		var d: Dictionary = u
		hp += int(round(float(d["max_hp"])))
		atk += int(round(float(d["atk"])))
	enemy_hp = hp
	enemy_atk = atk


# ------------------------------------------------------------------ 布阵与战斗
## 布阵预览：双方单位（不含结果），供界面显示。
func battle_preview() -> Dictionary:
	return {
		"player": Battle.build_player_units(columns, bonded, formation, milestones),
		"enemy": enemy_preview.duplicate(true),
		"formation": formation.duplicate(),
	}


## 交换两个阵位上的单位（拖拽换位）。
func swap_slots(a: int, b: int) -> Dictionary:
	if game_over or a < 0 or b < 0 or a >= Battle.SLOTS or b >= Battle.SLOTS:
		return _res(false)
	if a == b:
		return _res(false)
	var tmp: int = int(formation[a])
	formation[a] = int(formation[b])
	formation[b] = tmp
	return _res(true)


## 把某个卡槽的军团拖到某个阵位（阵位上的原单位换到该卡槽原来的阵位）。
func place_unit_in_slot(col_index: int, slot: int) -> Dictionary:
	if game_over or col_index < 0 or col_index >= columns.size():
		return _res(false)
	if slot < 0 or slot >= Battle.SLOTS:
		return _res(false)
	var from_slot := -1
	for i in range(formation.size()):
		if int(formation[i]) == col_index:
			from_slot = i
			break
	if from_slot < 0:
		return _res(false)
	var other: int = int(formation[slot])
	formation[slot] = col_index
	formation[from_slot] = other
	return _res(true)


## 按当前布阵开打。返回 battle 事件日志，由界面播放。
func fight() -> Dictionary:
	if game_over:
		return _res(false)

	# 先单独取我方单位做判空：units 后面还会并入敌方，直接判空会漏掉"没有军团就开战"。
	var player_units := Battle.build_player_units(columns, bonded, formation, milestones)
	if player_units.is_empty():
		return _res(false, ["没有可战之军团。至少要有一列成型。"])

	var units: Array = []
	units.append_array(player_units)
	units.append_array(enemy_preview)

	var res := Battle.resolve(units, rng)
	var winner := int(res["winner"])
	var msgs: Array = []
	# 奖励跟着敌方总血走：商店模型下金币是"编制预算"，
	# 收入太少会让人连牌都买不起（实测 /10 时通关率只有 0.8%）。
	var reward := 5 + int(float(enemy_hp) / 4.0)

	# 同归于尽按剩余血比判定（GDD §5.1）：血多的一方算赢。
	var tie := winner == -1
	if tie:
		winner = 0 if Battle.hp_ratio(units, 0) >= Battle.hp_ratio(units, 1) else 1

	if winner == 0:
		morale = mini(max_morale, morale + 8 + wave * 2)
		gold += reward
		for g in Battle.award_xp(units, columns, winner):
			msgs.append("%s 获得 %d 经验（Lv%d）。"
				% [str(g["name"]), int(g["xp"]), int(g["level"])])
		msgs.append("第 %d 波：%s，+%d 金。" % [wave, "险胜（同归于尽按血比判定）" if tie else "击破敌军", reward])
	elif winner == 1:
		var loss := maxi(5, int(Battle.enemy_alive_atk(units, 1) * 2.0))
		# 军心是资源，不是开关：单次战败最多扣掉上限的 35%。
		# 不封顶的话，第 5 波一次失败就要扣 77 点，直接击穿 40 点的血条 —— 每输一次就终结一局。
		loss = mini(loss, maxi(5, int(float(max_morale) * MORALE_LOSS_RATIO)))
		morale -= loss
		gold += reward / 2
		msgs.append("第 %d 波：战败，军心 -%d。" % [wave, loss])

	morale = maxi(0, morale)
	wave += 1
	if morale <= 0:
		game_over = true
		msgs.append("军心崩溃 —— 本局结束。点「重开」再来。")
	else:
		_new_enemy()

	return {"ok": true, "msgs": msgs, "battle": res, "settle": -1}


func _refresh_formation() -> void:
	# 列被清空后，把失效的卡槽从阵位里摘掉，空出来的槽位往后挪。
	var kept: Array = []
	for s in range(formation.size()):
		var ci := int(formation[s])
		if ci >= 0 and ci < columns.size() and not columns[ci].is_empty():
			kept.append({"slot": s, "col": ci})
	kept.sort_custom(func(a, b): return int(a["slot"]) < int(b["slot"]))
	formation.clear()
	for i in range(Battle.SLOTS):
		formation.append(-1)
	for i in range(kept.size()):
		var e: Dictionary = kept[i]
		formation[i] = int(e["col"])


## 新建成的列占一个阵位（优先填空位，不打乱玩家已有的布阵）。
func _seat_unit(col_index: int) -> void:
	for s in range(formation.size()):
		if int(formation[s]) < 0:
			formation[s] = col_index
			return


## 列被掏空后从阵位里摘掉，后面的往前挪。
func _unseat_unit(col_index: int) -> void:
	var kept: Array = []
	for s in range(formation.size()):
		var ci := int(formation[s])
		if ci >= 0 and ci != col_index:
			kept.append(ci)
	for i in range(formation.size()):
		formation[i] = int(kept[i]) if i < kept.size() else -1
