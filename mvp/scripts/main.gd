extends Control

## 主控只做三件事：
##   1. 把组件的信号接到 GameState 的操作上；
##   2. 把 GameState 的结果画回组件；
##   3. 承载自检模式（--demo / --drag / --shopdrag / --battle）。
##
## 规则一行都不在这里 —— 它们在 game_state.gd（对局状态）、spider.gd（牌面规则）、
## build.gd（构筑规则）和 battle.gd（战斗规则）。
##
## v0.4 布局：顶栏 + 8 个卡槽（每个卡槽是一列 = 一个军团）+ 商店（5 张牌）+ 日志。

var state := GameState.new()
var selected_slot: int = -1

var _slot_views: Array = []
var _font: Font
var _battle_view: BattleView = null

@onready var _top: TopBar = $Margin/Root/TopBar
@onready var _slots: HBoxContainer = $Margin/Root/Scroll/Slots
@onready var _shop: ShopRow = $Margin/Root/ShopRow
@onready var _game_log: GameLog = $Margin/Root/Log


func _ready() -> void:
	var demo := OS.get_cmdline_user_args().has("--demo")
	state.rng.randomize()
	if demo:
		state.rng.seed = 20260101     # 自检模式固定种子，便于复现

	_font = _make_font()
	var th := Theme.new()
	th.default_font = _font
	th.default_font_size = 15
	theme = th

	_wire()
	_new_run()

	if OS.get_cmdline_user_args().has("--shot"):
		_capture()
	elif OS.get_cmdline_user_args().has("--drag"):
		_drag_demo()
	elif OS.get_cmdline_user_args().has("--shopdrag"):
		_shopdrag_demo()
	elif OS.get_cmdline_user_args().has("--battle"):
		_battle_demo()
	elif demo:
		_demo()


func _make_font() -> Font:
	var f := SystemFont.new()
	f.font_names = PackedStringArray([
		"Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "PingFang SC", "sans-serif"
	])
	f.allow_system_fallback = true
	return f


# ------------------------------------------------------------------ 组件接线
func _wire() -> void:
	_slot_views = _slots.get_children()
	for cv in _slot_views:
		cv.splice_requested.connect(_on_splice)
		cv.selected.connect(_on_select)

	_top.refresh_pressed.connect(_on_refresh)
	_top.slot_pressed.connect(_on_buy_slot)
	_top.bond_pressed.connect(_on_bond)
	_top.fight_pressed.connect(_on_fight)
	_top.reset_pressed.connect(_new_run)


# ------------------------------------------------------------------ 操作转发
func _new_run() -> void:
	_game_log.clear_log()
	selected_slot = -1
	_apply(state.new_run())


func _on_refresh() -> void:
	_apply(state.refresh_shop())


func _on_buy_slot() -> void:
	_apply(state.buy_slot())


func _on_bond() -> void:
	if selected_slot < 0:
		return
	var r := state.bond(selected_slot)
	if bool(r["ok"]):
		selected_slot = -1
	_apply(r)


## 商店牌拖进卡槽 = 买下并接龙；尾牌搬家 = 不花钱。
func _on_splice(payload: Dictionary, to_slot: int) -> void:
	var kind := str(payload.get("kind", ""))
	if kind == "shop":
		_apply(state.place_from_shop(int(payload.get("shop_index", -1)), to_slot))
	elif kind == "tail":
		_apply(state.move_tail(int(payload.get("from_slot", -1)), to_slot))


func _on_fight() -> void:
	# 开战 = 进布阵界面：先看清敌方阵容，再决定谁站前排。
	if _battle_view != null:
		return
	_battle_view = BattleView.new()
	add_child(_battle_view)
	_battle_view.closed.connect(_on_battle_closed)
	_battle_view.battle_finished.connect(_on_battle_finished)
	_battle_view.open(state)


func _on_battle_closed() -> void:
	if _battle_view == null:
		return
	_battle_view.queue_free()
	_battle_view = null


func _on_battle_finished(result: Dictionary) -> void:
	_apply(result)


func _on_select(index: int) -> void:
	selected_slot = index
	_refresh()


# ------------------------------------------------------------------ 状态 -> 界面
func _apply(result: Dictionary) -> void:
	for m in result.get("msgs", []):
		_game_log.say(str(m))
	_refresh()
	var settle: int = int(result.get("settle", -1))
	if settle >= 0 and settle < _slot_views.size():
		_slot_views[settle].play_settle()


func _refresh() -> void:
	_top.set_gold(state.gold)
	_top.set_wave(state.wave)
	_top.set_morale(state.morale, state.max_morale)
	_top.set_enemy(state.enemy_hp, state.enemy_atk)

	var rc := state.refresh_cost()
	_top.set_button("refresh", "刷新商店（%d 金）" % rc, state.gold >= rc and not state.game_over)
	if state.slot_count < Build.MAX_SLOTS:
		var sp := Build.slot_price(state.slot_count - Build.START_SLOTS)
		_top.set_button("slot", "买卡槽（%d 金）" % sp, state.can_buy_slot())
	else:
		_top.set_button("slot", "卡槽已满", false)
	_top.set_button("fight", "布阵·开战", not state.game_over)

	var can_bond := state.can_bond(selected_slot)
	if selected_slot >= 0 and state.columns[selected_slot].size() >= 2:
		_top.set_button("bond",
			"专精（%d 金）" % Spider.bond_cost(state.columns[selected_slot].size()),
			can_bond)
	else:
		_top.set_button("bond", "专精", can_bond)

	for i in range(_slot_views.size()):
		var cv: ColumnView = _slot_views[i]
		var owned := i < state.slot_count
		cv.set_locked(not owned)
		if owned:
			cv.configure(i, state.columns[i], state.bonded[i],
				_head_text(i), _foot_text(i), selected_slot == i)
		else:
			cv.configure(i, [], false, _locked_head_text(i), "—", false)

	_shop.set_cards(state.shop_cards(), state.gold)


func _head_text(slot: int) -> String:
	var col: Array = state.columns[slot]
	if col.is_empty():
		return "空卡槽\n可放任意牌"
	var h: Card = col[0]
	var line2 := "Lv%d" % h.level
	if state.bonded[slot]:
		line2 += " · 专精"
	return "%s %s\n%s" % [h.text(), Spider.character_name(h), line2]


func _locked_head_text(slot: int) -> String:
	return "卡槽 %d\n未解锁" % (slot + 1)


func _foot_text(slot: int) -> String:
	var col: Array = state.columns[slot]
	if col.is_empty():
		return "—"
	var tier := state.milestone_tier(slot)
	var st: Dictionary = Spider.unit_stats(col, bool(state.bonded[slot]),
		Build.milestone_bonus(tier))
	var pure_tag := "纯血" if bool(st["pure"]) else "嵌合"
	var nxt := Build.next_milestone(tier)
	var mile := "里程碑满阶"
	if nxt > 0:
		mile = "距 %d 连差 %d" % [nxt, Build.milestone_progress(col, tier)]
	return "攻 %d · 血 %d\n编制 %d/%d · %s\n%s" % [
		int(round(float(st["atk"]))), int(round(float(st["hp"]))),
		col.size(), Build.capacity(col), pure_tag, mile
	]


# ------------------------------------------------------------------ 自检
func _demo() -> void:
	await get_tree().process_frame
	for _round in range(8):
		# 先把商店里买得起的牌买掉，再考虑买卡槽、刷新。
		for _try in range(6):
			if not _auto_buy():
				break
			await get_tree().process_frame
		if state.can_buy_slot():
			_on_buy_slot()
			await get_tree().process_frame
		if state.gold >= state.refresh_cost():
			_on_refresh()
			await get_tree().process_frame
	state.fight()
	await get_tree().process_frame

	for i in range(state.slot_count):
		selected_slot = i
		if state.can_bond(i):
			_on_bond()
			break

	await get_tree().process_frame
	await _capture()


## 自检用的"买牌"策略：优先接到已有列的尾巴上，其次开新列；同条件下买点数大的。
func _auto_buy() -> bool:
	var best_shop := -1
	var best_slot := -1
	var best_score := -1
	for i in range(state.shop.size()):
		var card: Card = state.shop[i]
		if card == null:
			continue
		if state.gold < Build.card_price(card):
			continue
		for s in range(state.slot_count):
			var col: Array = state.columns[s]
			if not Build.can_splice(col, card, bool(state.bonded[s])):
				continue
			var score := card.rank
			if col.is_empty():
				score += 10
			else:
				score += 20
			if score > best_score:
				best_score = score
				best_shop = i
				best_slot = s
	if best_shop < 0:
		return false
	_apply(state.place_from_shop(best_shop, best_slot))
	return true


# ------------------------------------------------------------------ 自检：模拟真实拖拽
func _send_press(pos: Vector2, down: bool) -> void:
	var ev := InputEventMouseButton.new()
	ev.button_index = MOUSE_BUTTON_LEFT
	ev.pressed = down
	ev.position = pos
	ev.global_position = pos
	Input.parse_input_event(ev)


func _send_motion(pos: Vector2, rel: Vector2) -> void:
	var ev := InputEventMouseMotion.new()
	ev.position = pos
	ev.global_position = pos
	ev.relative = rel
	ev.button_mask = MOUSE_BUTTON_MASK_LEFT
	Input.parse_input_event(ev)


func _drag_to(from: Vector2, to: Vector2) -> void:
	_send_press(from, true)
	await get_tree().process_frame
	for step in range(6):
		_send_motion(from.lerp(to, float(step + 1) / 6.0), Vector2(8, 8))
		await get_tree().process_frame
	_send_press(to, false)
	await get_tree().process_frame
	await get_tree().process_frame


## 自检：把某列的尾牌拖到另一列（搬家不花钱）。
func _drag_demo() -> void:
	await get_tree().process_frame
	# 摆一个确定的局面：卡槽 0 = 9♠8♠（尾牌 8），卡槽 1 = 9♥（尾牌 9）→ 8 能接到 9 下面。
	state.columns[0] = [Card.new(9, 0), Card.new(8, 0)]
	state.columns[1] = [Card.new(9, 1)]
	state.bonded[0] = false
	state.bonded[1] = false
	_refresh()
	await get_tree().process_frame

	var src := 0
	var tgt := 1
	if not Build.can_splice(state.columns[tgt], state.columns[src][-1], false):
		print("DRAG_DEMO: setup invalid")
		await _capture()
		return

	var scv: ColumnView = _slot_views[src]
	var tcv: ColumnView = _slot_views[tgt]
	var sbox: Control = scv.get_node("Frame/Cards")
	var grab := sbox.global_position + Vector2(sbox.size.x * 0.5, 20.0)
	var drop := tcv.get_global_rect().get_center() + Vector2(0, 40.0)

	var before: int = state.columns[src].size()
	print("DRAG_DEMO: tail of slot %d -> slot %d (before col=%d)" % [src, tgt, before])
	await _drag_to(grab, drop)
	print("DRAG_DEMO_RESULT: col %d %d -> %d, col %d %d -> %d"
		% [src, before, state.columns[src].size(), tgt, 1, state.columns[tgt].size()])
	await _capture()


## 自检：把商店的牌拖进卡槽（= 买下并接龙）。
func _shopdrag_demo() -> void:
	await get_tree().process_frame

	var shop_idx := -1
	var slot_idx := -1
	for i in range(state.shop.size()):
		var card: Card = state.shop[i]
		if card == null:
			continue
		if state.gold < Build.card_price(card):
			continue
		for s in range(state.slot_count):
			if Build.can_splice(state.columns[s], card, bool(state.bonded[s])):
				shop_idx = i
				slot_idx = s
				break
		if shop_idx >= 0:
			break

	if shop_idx < 0:
		print("SHOPDRAG: no placeable card in shop")
		await _capture()
		return

	var card_node: Control = _shop.get_child(shop_idx)
	var tcv: ColumnView = _slot_views[slot_idx]
	var from: Vector2 = card_node.get_global_rect().get_center()
	var to: Vector2 = tcv.get_global_rect().get_center() + Vector2(0, 40.0)

	var before_gold := state.gold
	var before_len: int = state.columns[slot_idx].size()
	print("SHOPDRAG: shop[%d] -> slot %d (before: gold=%d col=%d)"
		% [shop_idx, slot_idx, before_gold, before_len])
	await _drag_to(from, to)
	print("SHOPDRAG_RESULT: gold %d -> %d, col %d -> %d"
		% [before_gold, state.gold, before_len, state.columns[slot_idx].size()])
	await _capture()


## 自检：打开布阵界面 → 自动开打 → 截一张"打完"的图，确认敌方阵容、回放与战果都正常。
func _battle_demo() -> void:
	await get_tree().process_frame
	_on_fight()
	await get_tree().create_timer(0.8).timeout
	if _battle_view != null:
		_battle_view.call("_on_fight")
	await get_tree().create_timer(6.0).timeout
	await _capture()


func _snap() -> void:
	await get_tree().process_frame
	await get_tree().process_frame
	await RenderingServer.frame_post_draw
	var img := get_viewport().get_texture().get_image()
	print("SHOT_ERR=", img.save_png("res://screenshot.png"))


func _capture() -> void:
	await _snap()
	get_tree().quit()
