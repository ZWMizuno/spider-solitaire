extends SceneTree

## 自动战斗规则层单测。用 headless 跑：
##   godot --headless --path mvp --script res://tests/test_battle.gd

var failures: Array = []
var checks: int = 0


func check(cond: bool, msg: String) -> void:
	checks += 1
	if not cond:
		failures.append(msg)


func rng_for(seed_value: int) -> RandomNumberGenerator:
	var r := RandomNumberGenerator.new()
	r.seed = seed_value
	return r


func col(rank: int, suit: int) -> Array:
	return [Card.new(rank, suit)]


func _initialize() -> void:
	_test_roster()
	_test_tiers()
	_test_capacity()
	_test_unit_build()
	_test_formation()
	_test_targeting()
	_test_battle_flow()
	_test_enemy_scaling()
	_test_summon()
	_test_xp()

	print("CHECKS=%d FAILURES=%d" % [checks, failures.size()])
	for f in failures:
		print("FAIL: ", f)
	if failures.is_empty():
		print("ALL_TESTS_PASSED")
	quit(0 if failures.is_empty() else 1)


# ------------------------------------------------------------------ 52 角色
func _test_roster() -> void:
	var seen: Dictionary = {}
	for suit in range(4):
		for rank in range(1, 14):
			var name := Spider.character_name(Card.new(rank, suit))
			check(name != "" and name != "无主", "缺名字：%d-%d" % [suit, rank])
			check(not seen.has(name), "名字重复：%s" % name)
			seen[name] = true
	check(seen.size() == 52, "应该是 52 个角色，实际 %d" % seen.size())

	# 任何点数都能当主帅
	for rank in range(1, 14):
		check(Spider.is_head(Card.new(rank, 0)), "%d 应当能当主帅" % rank)
	var st := Spider.unit_stats(col(1, 0))
	check(bool(st["valid"]), "A 头也是合法军团")
	check(str(st["name"]) == "石童", "A♠ 应该是石童，实际 %s" % str(st["name"]))


func _test_tiers() -> void:
	check(Spider.TIERS.size() == 13, "位阶表应该 13 档")
	# 位阶刻意**不是**"点数越大越强"：攻血都故意不单调（盾卫血厚但攻低、祭司攻低但射程远），
	# 差异来自角色定位。所以这里逐档钉死数值，而不是断言单调递增。
	var golden := {
		1: [7, 26, 6, 1], 2: [8, 30, 5, 1], 3: [10, 26, 4, 3],
		4: [9, 34, 4, 1], 5: [11, 38, 3, 1], 6: [8, 50, 2, 1],
		7: [13, 30, 5, 2], 8: [16, 32, 4, 3], 9: [9, 38, 4, 2],
		10: [14, 42, 4, 1], 11: [16, 46, 3, 1], 12: [17, 44, 4, 2],
		13: [20, 58, 3, 1],
	}
	for rank in range(1, 14):
		var base: Dictionary = Spider.TIERS[rank]
		var g: Array = golden[rank]
		check(int(base["atk"]) == int(g[0]),
			"位阶 %d 攻应为 %d，实际 %d" % [rank, int(g[0]), int(base["atk"])])
		check(int(base["hp"]) == int(g[1]),
			"位阶 %d 血应为 %d，实际 %d" % [rank, int(g[1]), int(base["hp"])])
		check(int(base["spd"]) == int(g[2]),
			"位阶 %d 速应为 %d，实际 %d" % [rank, int(g[2]), int(base["spd"])])
		check(int(base["range"]) == int(g[3]),
			"位阶 %d 射程应为 %d，实际 %d" % [rank, int(g[3]), int(base["range"])])
	# 定位要有区分度：盾卫血最高、侍从最快、术士射程最远
	check(int(Spider.TIERS[6]["hp"]) == 50, "盾卫血应为 50")
	check(int(Spider.TIERS[1]["spd"]) == 6, "侍从速度应为 6")
	check(int(Spider.TIERS[8]["range"]) == 3, "术士射程应为 3")


func _test_capacity() -> void:
	# 容量 = min(等级 + 5, 位阶点数)
	var a := Card.new(1, 0)
	a.level = 10
	check(Spider.command_cap(a) == 1, "A 头最多 1 张，实际 %d" % Spider.command_cap(a))
	var five := Card.new(5, 0)
	check(Spider.command_cap(five) == 5, "5 头最多 5 张，实际 %d" % Spider.command_cap(five))
	var k := Card.new(13, 0)
	k.level = 1
	check(Spider.command_cap(k) == 6, "K 头 Lv1 应为 6，实际 %d" % Spider.command_cap(k))
	k.level = 10
	check(Spider.command_cap(k) == 13, "K 头 Lv10 应为 13，实际 %d" % Spider.command_cap(k))
	var j := Card.new(11, 0)
	j.level = 10
	check(Spider.command_cap(j) == 11, "J 头 Lv10 应被位阶卡在 11，实际 %d" % Spider.command_cap(j))


func _test_unit_build() -> void:
	var columns: Array = [col(13, 0), col(9, 1), [], col(5, 2)]
	var bonded: Array = [false, false, false, false]
	var formation: Array = [0, 1, -1, 2, 3, -1, -1, -1]
	var units := Battle.build_player_units(columns, bonded, formation)
	check(units.size() == 3, "空列不该产生单位，实际 %d" % units.size())
	var u0: Dictionary = units[0]
	check(int(u0["slot"]) == 0 and int(u0["row"]) == 0 and int(u0["col"]) == 0, "槽位映射错了")
	check(int(u0["col_index"]) == 0, "单位要记住自己属于哪一列")
	# formation = [0, 1, -1, 2, 3, ...]：slot 3 留给第 3 列，但第 3 列是空的，
	# 空列不产生单位，所以第 4 列的单位落在 slot 4（后排最左）。
	var u3: Dictionary = units[2]
	check(int(u3["slot"]) == 4, "第 4 个单位应落在 slot 4，实际 %d" % int(u3["slot"]))
	check(int(u3["row"]) == 1 and int(u3["col"]) == 0, "slot 4 应是后排最左")
	check(int(u3["col_index"]) == 3, "第 4 个单位应记住自己属于第 4 列")

	# 专精列（誓约）比纯血列再高一档：纯血 ×1.15，专精 ×1.25。
	var plain := Spider.unit_stats(col(13, 0), false)
	var oath := Spider.unit_stats(col(13, 0), true)
	check(float(oath["atk"]) > float(plain["atk"]), "专精应该加攻")
	check(absf(float(oath["atk"]) - float(plain["atk"]) * (1.25 / 1.15)) < 0.01,
		"专精攻应是纯血的 1.25/1.15 倍，实际 %f vs %f" % [float(oath["atk"]), float(plain["atk"])])


func _test_formation() -> void:
	var columns: Array = [col(6, 0), col(13, 0), col(1, 0)]
	var bonded: Array = [false, false, false]
	var f := Battle.auto_formation(columns, bonded)
	check(f.size() == Battle.SLOTS, "阵位应该是 8 个")
	var front_col := -1
	for slot in range(Battle.COLS_PER_ROW):
		if int(f[slot]) >= 0:
			front_col = int(f[slot])
			break
	check(front_col == 1, "血最厚的单位应排前排，实际前排首个是第 %d 列" % front_col)


func _test_targeting() -> void:
	# 近战打敌方前排，远程打敌方后排。
	# 把三个敌人全部 stamp 掉：这样速度统一为 3，我方（spd 3，位置更靠前）必定先手，
	# 第一个 EV_ATTACK 一定是我方发出来的。
	var player_units := Battle.build_player_units([col(5, 0)], [false], [0])
	var enemies := Battle.build_enemy_units(1, rng_for(7), [])
	_stamp(enemies, 0, 30.0, 100.0, 0, 0)     # 前排：血多
	_stamp(enemies, 1, 30.0, 5.0, 1, 0)       # 后排：血最少
	_stamp(enemies, 2, 30.0, 50.0, 1, 1)      # 后排：血中等

	var all: Array = []
	all.append_array(player_units)
	all.append_array(enemies)
	var res := Battle.resolve(all, rng_for(11))
	var first_dst := -1
	for ev in res["events"]:
		var e: Dictionary = ev
		if str(e["type"]) == Battle.EV_ATTACK:
			first_dst = int(e["dst"])
			break
	# 我方 1 个单位占全局索引 0，敌方前排是 enemies[0] → 全局索引 1。
	check(first_dst == 1, "近战应先打敌方前排（全局索引 1），实际 %d" % first_dst)

	# 远程（射程 2）优先打后排，并且集火后排里血最少的那只。
	var ranged := Battle.build_player_units([col(7, 0)], [false], [0])
	var r0: Dictionary = ranged[0]
	r0["range"] = 2
	r0["spd"] = 9
	var e2 := Battle.build_enemy_units(1, rng_for(7), [])
	_stamp(e2, 0, 30.0, 100.0, 0, 0)
	_stamp(e2, 1, 30.0, 5.0, 1, 0)
	_stamp(e2, 2, 30.0, 50.0, 1, 1)
	var all2: Array = []
	all2.append_array(ranged)
	all2.append_array(e2)
	var res2 := Battle.resolve(all2, rng_for(11))
	var first2 := -1
	for ev in res2["events"]:
		var e: Dictionary = ev
		if str(e["type"]) == Battle.EV_ATTACK:
			first2 = int(e["dst"])
			break
	check(first2 == 2, "远程应先打敌方后排里最脆的（全局索引 2），实际 %d" % first2)


func _test_battle_flow() -> void:
	# 4 个 K 军团（20 攻 / 58 血）打第 1 波的 3 个杂兵：必胜，不靠运气。
	var columns: Array = [col(13, 0), col(13, 0), col(13, 0), col(13, 0)]
	var units := Battle.build_player_units(columns, [false, false, false, false],
		[0, 1, 2, 3, -1, -1, -1, -1])
	var enemies := Battle.build_enemy_units(1, rng_for(3), [])
	var all: Array = []
	all.append_array(units)
	all.append_array(enemies)
	var res := Battle.resolve(all, rng_for(5))
	check(int(res["winner"]) == 0, "四个 K 军团应该赢，实际 winner=%d" % int(res["winner"]))
	check(int(res["rounds"]) <= Battle.MAX_ROUNDS, "战斗不该超过回合上限")
	var saw_attack := false
	var saw_death := false
	for ev in res["events"]:
		var e: Dictionary = ev
		if str(e["type"]) == Battle.EV_ATTACK:
			saw_attack = true
			check(float(e["amount"]) > 0.0, "伤害应该大于 0")
		if str(e["type"]) == Battle.EV_DEATH:
			saw_death = true
	check(saw_attack, "应该产生攻击事件")
	check(saw_death, "应该产生死亡事件")


func _test_enemy_scaling() -> void:
	var w1 := Battle.build_enemy_units(1, rng_for(9), [])
	var w8 := Battle.build_enemy_units(8, rng_for(9), [])
	check(w1.size() >= 3, "第 1 波至少 3 个敌人，实际 %d" % w1.size())
	check(w8.size() <= Battle.SLOTS, "敌方不该超过 8 个")
	var atk1 := Battle.enemy_alive_atk(w1, 1)
	var atk8 := Battle.enemy_alive_atk(w8, 1)
	check(atk8 > atk1, "第 8 波应该更强：%.1f vs %.1f" % [atk8, atk1])
	# 敌方单位也要落在 8 槽位里
	for u in w8:
		var d: Dictionary = u
		check(int(d["slot"]) >= 0 and int(d["slot"]) < Battle.SLOTS, "敌方站位越界")


func _test_summon() -> void:
	# ♣ 召唤：回合开始召唤 1/1 随从
	var units := Battle.build_player_units([col(13, 2)], [false], [0])
	var u: Dictionary = units[0]
	check((u["skills"] as Array).has("征召"), "♣ 家族应该有征召")
	var enemies := Battle.build_enemy_units(1, rng_for(13), [])
	var all: Array = []
	all.append_array(units)
	all.append_array(enemies)
	var before := all.size()
	var res := Battle.resolve(all, rng_for(17))
	check(all.size() > before, "应该召唤出随从：%d -> %d" % [before, all.size()])
	var saw_summon := false
	for ev in res["events"]:
		var e: Dictionary = ev
		if str(e["type"]) == Battle.EV_SUMMON:
			saw_summon = true
	check(saw_summon, "应该产生召唤事件")


func _test_xp() -> void:
	# 单个 K 军团打不过第 1 波的 3 个敌人，所以这里用 4 个 K 军团，确保打赢才谈得上经验。
	var columns: Array = [col(13, 0), col(13, 0), col(13, 0), col(13, 0)]
	var units := Battle.build_player_units(columns, [false, false, false, false],
		[0, 1, 2, 3, -1, -1, -1, -1])
	var enemies := Battle.build_enemy_units(1, rng_for(21), [])
	var all: Array = []
	all.append_array(units)
	all.append_array(enemies)
	var res := Battle.resolve(all, rng_for(23))
	check(int(res["winner"]) == 0, "四个 K 军团应该赢，实际 winner=%d" % int(res["winner"]))
	var gained := Battle.award_xp(all, columns, 0)
	check(gained.size() >= 1, "打赢应该有经验")
	var head: Card = columns[0][0]
	check(head.xp > 0, "头牌经验应该增加，实际 %d" % head.xp)
	check(head.level >= 1, "等级不能倒退")


## 直接改写单位字段，构造精确的战斗局面。
func _stamp(units: Array, idx: int, atk: float, hp: float, row: int, col: int) -> void:
	if idx >= units.size():
		return
	var u: Dictionary = units[idx]
	u["atk"] = atk
	u["hp"] = hp
	u["max_hp"] = hp
	u["slot"] = Battle.slot_of(row, col)
	u["row"] = row
	u["col"] = col
	u["alive"] = true
	u["skills"] = []
	u["spd"] = 3
	u["range"] = 1
	u["crit"] = 0.0
	u["dmg_done"] = 0.0
