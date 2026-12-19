extends SceneTree

## 构筑系统规则层单测（v0.4）：卡槽、商店、接龙、纯血、里程碑、以及对应的对局流程。
##   godot --headless --path mvp --script res://tests/test_build.gd

var failures: Array = []
var checks: int = 0


func check(cond: bool, msg: String) -> void:
	checks += 1
	if not cond:
		failures.append(msg)


func near(a: float, b: float, eps: float = 0.01) -> bool:
	return absf(a - b) <= eps


func col(spec: Array) -> Array:
	var out: Array = []
	for pair in spec:
		out.append(Card.new(int(pair[0]), int(pair[1])))
	return out


func fresh() -> GameState:
	var st := GameState.new()
	st.rng.seed = 424242
	st.new_run()
	return st


func _initialize() -> void:
	_test_prices()
	_test_splice()
	_test_capacity()
	_test_pure_and_milestone()
	_test_state_new_run()
	_test_refresh()
	_test_buy_card()
	_test_buy_slot()
	_test_move_tail()
	_test_bond()
	_test_milestone_flow()
	_test_full_run()

	print("CHECKS=%d FAILURES=%d" % [checks, failures.size()])
	for f in failures:
		print("FAIL: ", f)
	if failures.is_empty():
		print("ALL_TESTS_PASSED")
	quit(0 if failures.is_empty() else 1)


# ------------------------------------------------------------------ 定价
func _test_prices() -> void:
	# 牌价 = 牌面点数。
	for rank in range(1, 14):
		check(Build.card_price(Card.new(rank, 0)) == rank,
			"牌价应等于点数，%d 实际 %d" % [rank, Build.card_price(Card.new(rank, 0))])
	# 刷新费 = 4 + 卡槽数。
	check(Build.refresh_cost(3) == 7, "3 卡槽时刷新费应为 7，实际 %d" % Build.refresh_cost(3))
	check(Build.refresh_cost(8) == 12, "8 卡槽时刷新费应为 12，实际 %d" % Build.refresh_cost(8))
	# 卡槽价格递增。
	check(Build.slot_price(0) == 10, "第 4 个卡槽应 10 金")
	check(Build.slot_price(Build.SLOT_PRICES.size() - 1) == 55, "第 8 个卡槽应 55 金")
	check(Build.SLOT_PRICES.size() == Build.MAX_SLOTS - Build.START_SLOTS,
		"卡槽价格表长度应等于能买的卡槽数（%d）" % (Build.MAX_SLOTS - Build.START_SLOTS))
	var prev := 0
	for i in range(Build.SLOT_PRICES.size()):
		check(Build.slot_price(i) > prev, "卡槽价格应递增（第 %d 个）" % (i + 3))
		prev = Build.slot_price(i)


# ------------------------------------------------------------------ 接龙
func _test_splice() -> void:
	var empty: Array = []
	# 空卡槽：任何牌都能开新列。
	check(Build.can_splice(empty, Card.new(3, 0), false), "空卡槽应接受任何牌")
	# 点数必须恰好小 1。
	var c := col([[8, 0]])
	check(Build.can_splice(c, Card.new(7, 0), false), "7 应能接到 8 下面")
	check(Build.can_splice(c, Card.new(7, 1), false), "跨花也应该能接（只看点数）")
	check(not Build.can_splice(c, Card.new(6, 0), false), "6 接不上 8（要小 1）")
	check(not Build.can_splice(c, Card.new(9, 0), false), "9 接不上 8")
	# 专精列锁花色。
	check(not Build.can_splice(c, Card.new(7, 1), true), "专精列不该接别的花色")
	check(Build.can_splice(c, Card.new(7, 0), true), "专精列能接同花")


func _test_capacity() -> void:
	# 容量 = min(等级+5, 头牌点数)
	var a := Card.new(1, 0)
	a.level = 10
	check(Build.capacity([a]) == 1, "A 头容量应为 1，实际 %d" % Build.capacity([a]))
	var k := Card.new(13, 0)
	k.level = 1
	check(Build.capacity([k]) == 6, "K 头 Lv1 容量应为 6，实际 %d" % Build.capacity([k]))
	k.level = 10
	check(Build.capacity([k]) == 13, "K 头 Lv10 容量应为 13，实际 %d" % Build.capacity([k]))
	# 容量满了就接不进。（容量看的是**头牌等级**，不是列长）
	var full: Array = []
	for r in range(13, 0, -1):
		full.append(Card.new(r, 0))
	full[0].level = 10
	check(full.size() == 13, "测试列应有 13 张")
	check(Build.capacity(full) == 13, "13 张纯血列（Lv10 头）容量应是 13，实际 %d" % Build.capacity(full))
	check(not Build.can_splice(full, Card.new(0, 0), false), "满了不该再接")
	# 头牌等级不够时，容量会卡在等级 + 5。
	var low_head: Array = [Card.new(13, 0), Card.new(12, 0)]
	check(Build.capacity(low_head) == 6, "Lv1 头容量应是 6，实际 %d" % Build.capacity(low_head))


# ------------------------------------------------------------------ 纯血与里程碑
func _test_pure_and_milestone() -> void:
	var pure := col([[13, 0], [12, 0], [11, 0]])
	var mixed := col([[13, 0], [12, 1]])
	check(Build.milestone_of(pure) == 3, "纯血 3 连应达成 3 档，实际 %d" % Build.milestone_of(pure))
	check(Build.milestone_of(mixed) == 0, "混花列不该有里程碑")
	check(Build.milestone_of(col([[13, 0], [12, 0]])) == 0, "2 连不该有里程碑")

	# 累计加成：5 连 = 3 连档 + 5 连档。
	var b3 := Build.milestone_bonus(3)
	var b5 := Build.milestone_bonus(5)
	check(near(float(b3["atk"]), 3.0), "3 连档攻加成应为 3")
	check(near(float(b5["atk"]), 9.0), "5 连档累计攻加成应为 9")
	check(float(b5["atk"]) > float(b3["atk"]), "高档里程碑应更强")
	check(Build.next_milestone(3) == 5, "3 连之后下一档应是 5")
	check(Build.next_milestone(13) == 0, "13 连之后没有下一档")

	# 纯血 / 专精倍率。
	check(near(Spider.unit_mult(pure, false), 1.15), "纯血倍率应是 1.15")
	check(near(Spider.unit_mult(mixed, false), 1.0), "混花列没有纯血加成")
	check(near(Spider.unit_mult(pure, true), 1.25), "专精倍率应是 1.25")

	# 纯血加成真的进了数值。
	var st1 := Spider.unit_stats(col([[13, 0]]))
	check(near(float(st1["atk"]), 23.0), "K 独苗（纯血）攻应是 23，实际 %f" % float(st1["atk"]))
	check(near(float(st1["hp"]), 66.7), "K 独苗（纯血）血应是 66.7，实际 %f" % float(st1["hp"]))
	var st2 := Spider.unit_stats(col([[13, 0], [12, 1]]))
	check(near(float(st2["atk"]), 19.72), "嵌合列不吃纯血加成，实际 %f" % float(st2["atk"]))


# ------------------------------------------------------------------ 对局流程
func _test_state_new_run() -> void:
	var st := fresh()
	check(st.slot_count == Build.START_SLOTS, "开局应有 %d 个卡槽，实际 %d" % [Build.START_SLOTS, st.slot_count])
	check(st.columns.size() == st.slot_count, "卡槽数与列数应一致")
	check(st.shop.size() == Build.SHOP_SIZE, "开局商店应有 %d 张牌，实际 %d" % [Build.SHOP_SIZE, st.shop.size()])
	check(st.gold == 20 and st.morale == 40, "开局应 20 金 / 40 军心")
	# 每个卡槽都有一张列头牌（至少是一张能开列的牌）。
	for i in range(st.slot_count):
		check(st.columns[i].size() == 1, "卡槽 %d 开局应有 1 张列头牌" % i)
	# 商店里的牌都是真牌。
	for c in st.shop:
		check(c != null and c.rank >= 1 and c.rank <= 13, "商店里应该是合法牌")
	# 没有储备区这回事。
	check(not st.has_method("place_from_staging"), "v0.4 不该再有储备区接口")


func _test_refresh() -> void:
	var st := fresh()
	var gold_before := st.gold
	var cost := st.refresh_cost()
	var r := st.refresh_shop()
	check(bool(r["ok"]), "刷新应成功")
	check(st.gold == gold_before - cost, "刷新应扣 %d 金，实际 %d" % [cost, st.gold])
	check(st.shop.size() == Build.SHOP_SIZE, "刷新后应有 %d 张牌" % Build.SHOP_SIZE)
	# 钱不够刷不动。
	st.gold = 0
	var r2 := st.refresh_shop()
	check(not bool(r2["ok"]), "没钱不该刷得了")
	check(st.gold == 0, "刷不动就不该扣钱")


func _test_buy_card() -> void:
	var st := fresh()
	st.gold = 100
	st.shop[0] = Card.new(7, 0)
	st.shop[1] = Card.new(3, 0)
	st.shop[2] = Card.new(9, 0)

	# 买牌 = 付款 + 接龙，两件事一起发生。
	var slot := -1
	for i in range(st.slot_count):
		var c: Array = st.columns[i]
		if c.is_empty() or int(c[0].rank) == 8:
			slot = i
			break
	if slot < 0:
		# 开局没有空槽就拿一个 8 开头的槽来试（上面已构造 8）
		slot = 0
	st.columns[0] = [Card.new(8, 1)]
	st.shop[3] = Card.new(7, 2)

	var gold_before := st.gold
	var r := st.place_from_shop(3, 0)
	check(bool(r["ok"]), "7 应该能接到 8 下面，实际失败：%s" % str(r.get("msgs", [])))
	check(st.gold == gold_before - 7, "买 7 点牌应扣 7 金，实际 %d -> %d" % [gold_before, st.gold])
	check(st.columns[0].size() == 2, "买下的牌应落到列尾")
	check(st.shop[3] == null, "买走的牌应从商店消失")

	# 点数接不上。
	st.shop[4] = Card.new(5, 0)
	var bad := st.place_from_shop(4, 0)
	check(not bool(bad["ok"]), "5 接不上 7")
	check(not (bad["msgs"] as Array).is_empty(), "接不上应给出原因")

	# 钱不够。
	st.gold = 1
	st.shop[4] = Card.new(6, 0)
	var poor := st.place_from_shop(4, 0)
	check(not bool(poor["ok"]), "没钱不该买得下")


func _test_buy_slot() -> void:
	var st := fresh()
	st.gold = 100
	var before := st.slot_count
	var r := st.buy_slot()
	check(bool(r["ok"]), "买卡槽应成功")
	check(st.slot_count == before + 1, "卡槽数应 +1")
	check(st.columns.size() == st.slot_count, "列数组应跟着长")
	check(st.gold == 100 - Build.slot_price(0), "应扣 %d 金" % Build.slot_price(0))
	# 买满 8 个之后不能再买。
	st.gold = 9999
	while st.slot_count < Build.MAX_SLOTS:
		st.buy_slot()
	check(st.slot_count == Build.MAX_SLOTS, "卡槽应能买满 %d 个" % Build.MAX_SLOTS)
	var over := st.buy_slot()
	check(not bool(over["ok"]), "卡槽满了不该还能买")


func _test_move_tail() -> void:
	var st := fresh()
	var gold_before := st.gold
	# 8 接不上 6（要点数刚好小 1）。
	st.columns[0] = [Card.new(8, 0)]
	st.columns[1] = [Card.new(6, 1)]
	var bad := st.move_tail(0, 1)
	check(not bool(bad["ok"]), "8 接不上 6，应该失败")
	check(st.columns[0].size() == 1, "失败时源列不该变")

	# 5 接得上 6（接龙是"往长的方向"，新牌比尾牌小 1）。
	st.columns[0] = [Card.new(7, 0), Card.new(6, 0), Card.new(5, 0)]
	st.columns[1] = [Card.new(6, 1)]
	var r := st.move_tail(0, 1)
	check(bool(r["ok"]), "5 应能接到 6 下面")
	check(st.columns[0].size() == 2, "源列应剩 2 张，实际 %d" % st.columns[0].size())
	check(st.columns[1].size() == 2, "目标列应有 2 张，实际 %d" % st.columns[1].size())
	check(st.gold == gold_before, "搬家不该花钱")

	# 专精列不能拆。
	st.bonded[0] = true
	var locked := st.move_tail(0, 1)
	check(not bool(locked["ok"]), "专精列不该能拆")


func _test_bond() -> void:
	var st := fresh()
	st.gold = 100
	st.columns[0] = [Card.new(13, 0), Card.new(12, 0), Card.new(11, 0)]
	var r := st.bond(0)
	check(bool(r["ok"]), "纯血 3 张应能专精")
	check(st.bonded[0], "专精标记应生效")
	# 专精后只能接同花。
	st.shop[0] = Card.new(10, 1)
	var wrong := st.place_from_shop(0, 0)
	check(not bool(wrong["ok"]), "专精列不该接别的花色")
	st.shop[0] = Card.new(10, 0)
	var right := st.place_from_shop(0, 0)
	check(bool(right["ok"]), "专精列该能接同花")
	# 混花不能专精。
	st.columns[1] = [Card.new(13, 1), Card.new(12, 0)]
	check(not st.can_bond(1), "混花列不能专精")


func _test_milestone_flow() -> void:
	var st := fresh()
	st.gold = 100
	# 造一条纯血 3 连，验证里程碑自动触发。
	st.columns[0] = [Card.new(13, 0), Card.new(12, 0)]
	st.shop[0] = Card.new(11, 0)
	var r := st.place_from_shop(0, 0)
	check(bool(r["ok"]), "11 应能接到 12 下面")
	check(st.milestone_tier(0) == 3, "纯血 3 连应达成里程碑 3，实际 %d" % st.milestone_tier(0))
	check(st.gold > 100 - 11, "里程碑应该发奖励（金币应大于买牌后的余额）")
	var tier_bonus := Build.milestone_bonus(3)
	var st1 := Spider.unit_stats(st.columns[0], false, tier_bonus)
	var st2 := Spider.unit_stats(st.columns[0], false)
	check(float(st1["atk"]) > float(st2["atk"]), "里程碑应该真的提升战力")
	# 混花列不该触发里程碑。
	st.columns[1] = [Card.new(13, 1), Card.new(12, 0)]
	st.shop[1] = Card.new(11, 1)
	st.place_from_shop(1, 1)
	check(st.milestone_tier(1) == 0, "混花列不该有里程碑")


## 冒烟测试：连打 12 波，检查不变量。
func _test_full_run() -> void:
	var st := fresh()
	var waves := 0
	for _w in range(12):
		# 买牌：商店里能接的就接。
		for i in range(Build.SHOP_SIZE):
			for s in range(st.slot_count):
				if st.can_place_from_shop(i, s):
					st.place_from_shop(i, s)
					break
		if st.can_buy_slot():
			st.buy_slot()
		if st.gold >= st.refresh_cost():
			st.refresh_shop()
		var r := st.fight()
		check(bool(r["ok"]), "第 %d 波应能开战" % (waves + 1))
		if st.game_over:
			break
		waves += 1

	check(waves > 0, "至少应该打掉一波")
	check(st.gold >= 0, "金币不该为负，实际 %d" % st.gold)
	check(st.morale >= 0, "军心不该为负，实际 %d" % st.morale)
	check(st.shop.size() <= Build.SHOP_SIZE, "商店不该超过 %d 张" % Build.SHOP_SIZE)
	# 不变量：每个非空列都占着阵位，且没超容量。
	var seated: Dictionary = {}
	for f in st.formation:
		if int(f) >= 0:
			seated[int(f)] = true
	for s in range(st.slot_count):
		var col: Array = st.columns[s]
		if col.is_empty():
			continue
		check(col.size() <= Build.capacity(col),
			"卡槽 %d 超容量：%d / %d" % [s, col.size(), Build.capacity(col)])
		check(seated.has(s), "卡槽 %d 有牌却没占阵位" % s)
		# 接龙顺序必须严格递减 1。
		for i in range(1, col.size()):
			var a: Card = col[i - 1]
			var b: Card = col[i]
			check(b.rank == a.rank - 1, "卡槽 %d 第 %d 张接龙断了" % [s, i])
