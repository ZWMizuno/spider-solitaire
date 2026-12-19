extends SceneTree

## GameState 战斗侧单测（v0.4）：开战、结算、军心、布阵。
## 构筑侧（刷新/买牌/买卡槽/专精/里程碑）见 test_build.gd。
##   godot --headless --path mvp --script res://tests/test_state.gd

var failures: Array = []
var checks: int = 0


func check(cond: bool, msg: String) -> void:
	checks += 1
	if not cond:
		failures.append(msg)


func fresh() -> GameState:
	var st := GameState.new()
	st.rng.seed = 424242
	st.new_run()
	return st


func _initialize() -> void:
	_test_new_run()
	_test_new_unit_seats()
	_test_formation()
	_test_fight()
	_test_fight_without_units()

	print("CHECKS=%d FAILURES=%d" % [checks, failures.size()])
	for f in failures:
		print("FAIL: ", f)
	if failures.is_empty():
		print("ALL_TESTS_PASSED")
	quit(0 if failures.is_empty() else 1)


func _test_new_run() -> void:
	var st := fresh()
	check(st.columns.size() == Build.START_SLOTS, "应有 %d 个卡槽，实际 %d" % [Build.START_SLOTS, st.columns.size()])
	check(st.gold == 20 and st.morale == 40 and st.max_morale == 40, "开局数值应为 20 金 / 40 军心")
	check(st.wave == 1 and not st.game_over, "开局应为第 1 波且未结束")
	check(st.shop.size() == Build.SHOP_SIZE, "开局商店应有 %d 张牌" % Build.SHOP_SIZE)
	check(st.formation.size() == Battle.SLOTS, "开局应该有 8 个阵位")
	check(not st.enemy_preview.is_empty(), "开局应该已经生成敌方阵容（战前可见）")
	check(st.unit_count() == st.slot_count, "开局每个卡槽都该有一列")
	check(_seated(st) == st.unit_count(), "开局阵位里应排着每一列")


## 阵位里排着几个单位。
func _seated(st: GameState) -> int:
	var n := 0
	for f in st.formation:
		if int(f) >= 0:
			n += 1
	return n


## 新建成的列必须占阵位，否则它永远不会上场（v0.4 修掉的洞）。
func _test_new_unit_seats() -> void:
	var st := fresh()
	st.gold = 200
	var before := _seated(st)
	st.buy_slot()
	var slot := st.slot_count - 1
	st.shop[0] = Card.new(5, 0)
	var r := st.place_from_shop(0, slot)
	check(bool(r["ok"]), "应该能开新列")
	check(_seated(st) == before + 1, "新列应占一个阵位（%d -> %d）" % [before, _seated(st)])

	# 把它挪走：源列被掏空后阵位要摘掉。
	st.columns[0] = [Card.new(9, 0)]
	st.shop[1] = Card.new(8, 0)
	st.place_from_shop(1, 0)
	var seated_before := _seated(st)
	st.columns[0] = []
	st._unseat_unit(0)
	check(_seated(st) == seated_before - 1, "空列应从阵位里摘掉")


func _test_formation() -> void:
	var st := fresh()
	# 开局每个卡槽都有一列 → 阵位里应有两个单位。
	check(st.formation.size() == Battle.SLOTS, "阵位应该是 8 个")
	var filled := 0
	for f in st.formation:
		if int(f) >= 0:
			filled += 1
	check(filled == st.unit_count(), "阵位里的单位数应等于军团数")
	# 换位。
	var a := -1
	var b := -1
	for i in range(st.formation.size()):
		if int(st.formation[i]) >= 0:
			if a < 0:
				a = i
			else:
				b = i
				break
	if a >= 0 and b >= 0:
		var before_a: int = int(st.formation[a])
		var before_b: int = int(st.formation[b])
		st.swap_slots(a, b)
		check(int(st.formation[a]) == before_b and int(st.formation[b]) == before_a, "换位应互换两个阵位")


func _test_fight() -> void:
	var st := fresh()
	var wave_before := st.wave
	var r := st.fight()
	check(bool(r["ok"]), "有军团时应能开战")
	check(st.wave == wave_before + 1, "打完后应进入下一波，实际 %d" % st.wave)
	check(r.has("battle"), "结果里应带战斗日志")
	var battle: Dictionary = r["battle"]
	check(not (battle["events"] as Array).is_empty(), "应该有战斗事件")
	check(st.morale >= 0 and st.morale <= st.max_morale, "军心应落在合法区间，实际 %d" % st.morale)


func _test_fight_without_units() -> void:
	# 没有军团时开战应失败（v0.3 修掉的洞：判空必须在并入敌方之前）。
	var st := fresh()
	for i in range(st.columns.size()):
		st.columns[i] = []
	st.formation = Battle.auto_formation(st.columns, st.bonded)
	var no_fight := st.fight()
	check(not bool(no_fight["ok"]), "没有军团时开战应失败")
	check(not (no_fight["msgs"] as Array).is_empty(), "失败应给出提示")

	# 强敌波次：单次战败**不会**直接终结本局 —— 军心单次最多扣上限的 35%，
	# 连输三次才崩。（v0.3 之前失败扣减不封顶，一输就结束本局。）
	var st3 := fresh()
	for i in range(st3.columns.size()):
		st3.columns[i] = []
	st3.columns[0] = [Card.new(1, 0)]
	st3.wave = 12
	st3.refresh_enemy()
	st3.formation = Battle.auto_formation(st3.columns, st3.bonded)

	var before := st3.morale
	var cap := maxi(5, int(float(st3.max_morale) * GameState.MORALE_LOSS_RATIO))
	st3.fight()
	check(not st3.game_over, "一次战败不该直接结束本局")
	check(st3.morale == before - cap,
		"战败应只扣 %d 点军心，实际 %d -> %d" % [cap, before, st3.morale])

	st3.fight()
	check(not st3.game_over, "两次战败还不该结束本局")
	st3.fight()
	check(st3.game_over, "连败三次应结束本局")
	check(st3.morale == 0, "军心不该为负，实际 %d" % st3.morale)
