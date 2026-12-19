extends SceneTree

## 纯规则层单测。用 headless 跑：
##   godot --headless --path mvp --script res://tests/test_core.gd

var failures: Array = []
var checks: int = 0


func check(cond: bool, msg: String) -> void:
	checks += 1
	if not cond:
		failures.append(msg)


func mk(spec: Array) -> Array:
	var out: Array = []
	for pair in spec:
		out.append(Card.new(int(pair[0]), int(pair[1])))
	return out


func near(a: float, b: float, eps: float = 0.01) -> bool:
	return absf(a - b) <= eps


func _initialize() -> void:
	_test_deck()
	_test_run_legal()
	_test_can_place()
	_test_cap()
	_test_stats()
	_test_costs()
	_test_ascend()

	print("CHECKS=%d FAILURES=%d" % [checks, failures.size()])
	for f in failures:
		print("FAIL: ", f)
	if failures.is_empty():
		print("ALL_TESTS_PASSED")
	quit(0 if failures.is_empty() else 1)


func _test_deck() -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = 12345
	var deck: Array = Spider.build_deck(rng)
	check(deck.size() == 104, "deck size should be 104, got %d" % deck.size())
	var count := 0
	for c in deck:
		if c.rank == 13 and c.suit == 0:
			count += 1
	check(count == 2, "should hold exactly 2x KS, got %d" % count)


func _test_run_legal() -> void:
	var pure: Array = mk([[13, 0], [12, 0], [11, 0]])
	check(Spider.run_legal(pure, 0), "pure K-Q-J should be draggable from 0")
	check(Spider.run_legal(pure, 1), "Q-J should be draggable from 1")

	var mixed: Array = mk([[13, 0], [12, 1], [11, 0]])
	check(not Spider.run_legal(mixed, 0), "mixed suits must not form a run")
	check(Spider.run_legal(mixed, 2), "single tail card is always draggable")


func _test_can_place() -> void:
	var col: Array = mk([[13, 0]])
	check(Spider.can_place(12, col), "Q can sit on K")
	check(not Spider.can_place(11, col), "J cannot sit on K")
	check(Spider.can_place(7, []), "empty column accepts anything")


func _test_cap() -> void:
	var k := Card.new(13, 0)
	k.level = 1
	check(Spider.command_cap(k) == 6, "Lv1 cap should be 6")
	k.level = 5
	check(Spider.command_cap(k) == 10, "Lv5 cap should be 10")
	k.level = 10
	check(Spider.command_cap(k) == 13, "Lv10 cap should be 13")

	# 容量同时被位阶卡住：A 头最多 1 张，5 头最多 5 张。
	var a := Card.new(1, 0)
	a.level = 10
	check(Spider.command_cap(a) == 1, "A head cap should be 1, got %d" % Spider.command_cap(a))
	var five := Card.new(5, 0)
	five.level = 10
	check(Spider.command_cap(five) == 5, "5 head cap should be 5, got %d" % Spider.command_cap(five))


func _test_stats() -> void:
	var alone: Array = mk([[13, 0]])
	var s1: Dictionary = Spider.unit_stats(alone)
	check(bool(s1["valid"]), "K head should be a valid character")
	# v0.4：纯血列 ×1.15（K 独苗 = 20/58 × 1.15）
	check(near(float(s1["atk"]), 23.0), "K alone atk 23, got %f" % float(s1["atk"]))
	check(near(float(s1["hp"]), 66.7), "K alone hp 66.7, got %f" % float(s1["hp"]))

	var kq: Array = mk([[13, 0], [12, 0]])
	var s2: Dictionary = Spider.unit_stats(kq)
	# 20 + 体牌 Q(+1 攻 +4.8 血) + 王朝(+3 攻 +6 血) = 24 / 68.8，再 ×1.15
	check(near(float(s2["atk"]), 27.6), "K+Q atk 27.6, got %f" % float(s2["atk"]))
	check(near(float(s2["hp"]), 79.12), "K+Q hp 79.12, got %f" % float(s2["hp"]))

	var chimera: Array = mk([[13, 0], [12, 1]])
	var s3: Dictionary = Spider.unit_stats(chimera)
	check(not bool(s3["pure"]), "K-spade + Q-heart is a chimera")
	# 嵌合不吃纯血加成，只吃 ×0.85 惩罚
	check(near(float(s3["atk"]), 19.72), "chimera atk 19.72, got %f" % float(s3["atk"]))
	check(near(float(s3["hp"]), 52.7), "chimera hp 52.7, got %f" % float(s3["hp"]))

	# 低位阶也能当主帅（v0.3 起没有「只有 J/Q/K 能战斗」的限制）
	var low: Array = mk([[5, 0], [4, 0]])
	var s4: Dictionary = Spider.unit_stats(low)
	check(bool(s4["valid"]), "5 head is also a character")
	check(str(s4["name"]) == "城骑", "5-spade should be 城骑, got %s" % str(s4["name"]))
	# 11 + 1.5 + 3（奔袭）= 15.5，×1.15 = 17.825
	check(near(float(s4["atk"]), 17.825), "5+4 atk 17.825, got %f" % float(s4["atk"]))
	check(near(float(s4["hp"]), 43.7), "5+4 hp 43.7, got %f" % float(s4["hp"]))

	# 里程碑是加值，不吃倍率
	var plain := Spider.unit_stats(mk([[13, 0], [12, 0], [11, 0]]))
	var mile := Spider.unit_stats(mk([[13, 0], [12, 0], [11, 0]]), false,
		{"atk": 3.0, "hp": 0.0, "spd": 0})
	check(near(float(mile["atk"]), float(plain["atk"]) + 3.0),
		"里程碑应加 3 攻，got %f vs %f" % [float(mile["atk"]), float(plain["atk"])])


func _test_costs() -> void:
	check(Spider.roll_cost(0) == 2, "0 empty -> 2 gold")
	check(Spider.roll_cost(2) == 4, "2 empty -> 4 gold")
	check(Spider.roll_cost(5) == 10, "5 empty -> 10 gold")
	check(Spider.bond_cost(4) == 17, "bond 4 cards -> 17 gold, got %d" % Spider.bond_cost(4))
	check(Spider.bond_cost(1) == 6, "bond 1 card -> 6 gold")


func _test_ascend() -> void:
	check(Spider.ascend_tier(mk([[13, 0], [12, 0], [11, 0]])) == 1, "3 pure -> tier 1")
	check(Spider.ascend_tier(mk([[13, 0], [12, 1], [11, 0]])) == 0, "chimera cannot ascend")
	check(Spider.ascend_tier(mk([[13, 0], [12, 0], [11, 0], [10, 0], [9, 0]])) == 2, "5 pure -> tier 2")

	var full: Array = []
	for r in range(13, 0, -1):
		full.append([r, 0])
	check(Spider.ascend_tier(mk(full)) == 4, "13 pure -> tier 4")
