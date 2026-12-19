class_name BattleView
extends Control

## 战斗界面：上半是敌方阵容（战前完全可见），下半是我方布阵（可拖拽换位）。
## 规则一行都不在这里 —— 开打由 GameState/Battle 负责，这里只负责画和播。

signal closed
signal battle_finished(result: Dictionary)

## 每类事件的停留时间。一场 30 回合的鏖战可能有 500+ 事件，
## 统一用一个步长会播两分钟，所以攻击事件走快节奏，回合分隔慢一点。
const STEP_ROUND := 0.20
const STEP_ATTACK := 0.07
const STEP_DEATH := 0.16
const STEP_SUMMON := 0.18
const STEP_END := 0.45

## 战斗日志最多保留多少行（超出就往上滚），免得把面板撑爆。
const LOG_LINES := 14

var _state: GameState
var _title: Label
var _enemy_grid: GridContainer
var _player_grid: GridContainer
var _log: Label
var _log_lines: Array = []
var _fight_btn: Button
var _back_btn: Button
var _slots: Dictionary = {}      # "P3" / "E3" -> BattleSlot
var _fighting := false


func _ready() -> void:
	# 注意：set_anchors_preset 只改锚点，不会把控件拉满父级；
	# 要"铺满"必须用 set_anchors_and_offsets_preset。
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_STOP

	var dim := ColorRect.new()
	dim.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	dim.color = Color(0.02, 0.04, 0.06, 0.9)
	dim.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(dim)

	var center := CenterContainer.new()
	center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	center.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(center)

	var panel := PanelContainer.new()
	var psb := StyleBoxFlat.new()
	psb.bg_color = Color("#0d1319")
	psb.border_color = Color("#2b3846")
	psb.set_border_width_all(2)
	psb.set_corner_radius_all(12)
	psb.set_content_margin_all(14)
	panel.add_theme_stylebox_override("panel", psb)
	center.add_child(panel)

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 8)
	panel.add_child(v)

	_title = Label.new()
	_title.add_theme_font_size_override("font_size", 20)
	_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	v.add_child(_title)

	v.add_child(_section_label("敌方阵容（战前完全可见）"))
	_enemy_grid = _make_grid()
	v.add_child(_enemy_grid)

	v.add_child(_section_label("我方军团 · 拖拽卡牌换位（上排＝前排，下排＝后排）"))
	_player_grid = _make_grid()
	v.add_child(_player_grid)

	_log = Label.new()
	_log.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_log.custom_minimum_size = Vector2(700, 150)
	_log.add_theme_font_size_override("font_size", 12)
	_log.add_theme_color_override("font_color", Color("#9fb2c4"))
	v.add_child(_log)

	var row := HBoxContainer.new()
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	row.add_theme_constant_override("separation", 12)
	v.add_child(row)

	_fight_btn = Button.new()
	_fight_btn.text = "开打"
	_fight_btn.custom_minimum_size = Vector2(120, 38)
	_fight_btn.pressed.connect(_on_fight)
	row.add_child(_fight_btn)

	_back_btn = Button.new()
	_back_btn.text = "返回牌桌"
	_back_btn.custom_minimum_size = Vector2(120, 38)
	_back_btn.pressed.connect(func() -> void: closed.emit())
	row.add_child(_back_btn)


func _section_label(text: String) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_size_override("font_size", 13)
	l.add_theme_color_override("font_color", Color("#c08a2e"))
	return l


func _make_grid() -> GridContainer:
	var g := GridContainer.new()
	g.columns = Battle.COLS_PER_ROW
	g.add_theme_constant_override("h_separation", 6)
	g.add_theme_constant_override("v_separation", 6)
	return g


# ------------------------------------------------------------------ 打开与刷新
func open(state: GameState) -> void:
	_state = state
	_log_lines.clear()
	_log.text = ""
	_fighting = false
	_fight_btn.disabled = false
	_fight_btn.text = "开打"
	_back_btn.disabled = false
	_back_btn.text = "返回牌桌"
	_rebuild()


func _rebuild() -> void:
	if _state == null:
		return
	var preview := _state.battle_preview()
	var player: Array = preview["player"]
	var enemy: Array = preview["enemy"]

	_title.text = "第 %d 波 · 布阵" % _state.wave
	_slots.clear()
	_fill_grid(_player_grid, player, 0, true)
	_fill_grid(_enemy_grid, enemy, 1, false)


func _fill_grid(grid: GridContainer, units: Array, side: int, draggable: bool) -> void:
	for ch in grid.get_children():
		grid.remove_child(ch)
		ch.queue_free()

	for slot in range(Battle.SLOTS):
		var unit := _unit_in_slot(units, slot)
		var bs := BattleSlot.new()
		grid.add_child(bs)
		bs.slot_dropped.connect(_on_slot_dropped)
		bs.set_unit(unit, side, slot, draggable and not unit.is_empty())
		_slots[_key(side, slot)] = bs


func _unit_in_slot(units: Array, slot: int) -> Dictionary:
	for u in units:
		var d: Dictionary = u
		if int(d["slot"]) == slot:
			return d
	return {}


func _key(side: int, slot: int) -> String:
	return ("P" if side == 0 else "E") + str(slot)


# ------------------------------------------------------------------ 布阵交互
func _on_slot_dropped(from_slot: int, to_slot: int) -> void:
	if _fighting or _state == null:
		return
	_state.swap_slots(from_slot, to_slot)
	_rebuild()


# ------------------------------------------------------------------ 开打与回放
func _on_fight() -> void:
	if _fighting or _state == null:
		return
	var res := _state.fight()
	if not bool(res.get("ok", false)):
		var msgs: Array = res.get("msgs", [])
		_append(str(msgs[0]) if not msgs.is_empty() else "开战失败。")
		return
	_fighting = true
	_fight_btn.disabled = true
	_back_btn.disabled = true
	await _play(res["battle"])
	_fighting = false
	# 一局只打一次：开打按钮永久禁用，"返回牌桌"回到牌桌准备下一波。
	_fight_btn.text = "已开战"
	_back_btn.disabled = false
	_back_btn.text = "回到牌桌（下一波）"
	for m in res.get("msgs", []):
		_append("· " + str(m))
	battle_finished.emit(res)


func _play(battle: Dictionary) -> void:
	var events: Array = battle["events"]
	var units: Array = battle["units"]
	for ev in events:
		var e: Dictionary = ev
		var t := str(e["type"])
		var wait := STEP_ATTACK
		if t == Battle.EV_ROUND:
			_append("—— 第 %d 回合 ——" % int(e["round"]))
			wait = STEP_ROUND
		elif t == Battle.EV_ATTACK:
			_paint_attack(units, e)
		elif t == Battle.EV_DEATH:
			_mark_dead(units, int(e["src"]))
			_append("✖ %s 阵亡" % str(e["name"]))
			wait = STEP_DEATH
		elif t == Battle.EV_SUMMON:
			_paint_summon(units, e)
			wait = STEP_SUMMON
		elif t == Battle.EV_END:
			var w := int(e["winner"])
			_append("★ " + ("我方胜" if w == 0 else ("敌方胜" if w == 1 else "同归于尽")))
			wait = STEP_END
		await get_tree().create_timer(wait).timeout


func _paint_attack(units: Array, e: Dictionary) -> void:
	var src := int(e["src"])
	var dst := int(e["dst"])
	var su: Dictionary = units[src]
	var tu: Dictionary = units[dst]
	var s_slot := _slot_widget(su)
	var t_slot := _slot_widget(tu)
	if s_slot != null:
		s_slot.set_hp(float(e.get("src_hp", float(su["hp"]))), float(su["max_hp"]))
	if t_slot != null:
		t_slot.set_hp(float(e.get("dst_hp", float(tu["hp"]))), float(tu["max_hp"]))
	var crit := "（暴击）" if bool(e.get("crit", false)) else ""
	_append("  %s → %s，%d 伤害%s" % [
		str(su["name"]), str(tu["name"]), int(round(float(e["amount"]))), crit,
	])


func _paint_summon(units: Array, e: Dictionary) -> void:
	# 事件里 unit 是被召唤出来的单位索引（它被追加在 units 末尾）。
	var idx := int(e.get("unit", units.size() - 1))
	if idx < 0 or idx >= units.size():
		return
	var u: Dictionary = units[idx]
	var slot := _slot_widget(u)
	if slot != null:
		slot.set_unit(u, int(u["side"]), int(u["slot"]), false)
	_append("✦ %s 入场" % str(e["name"]))


func _mark_dead(units: Array, idx: int) -> void:
	if idx < 0 or idx >= units.size():
		return
	var u: Dictionary = units[idx]
	var slot := _slot_widget(u)
	if slot != null:
		slot.mark_dead()


func _slot_widget(unit: Dictionary) -> BattleSlot:
	if unit.is_empty():
		return null
	return _slots.get(_key(int(unit["side"]), int(unit["slot"]))) as BattleSlot


## 追加一行日志。只保留最后 LOG_LINES 行，防止面板被撑爆。
func _append(text: String) -> void:
	for line in str(text).split("\n"):
		_log_lines.append(line)
	while _log_lines.size() > LOG_LINES:
		_log_lines.pop_front()
	_log.text = "\n".join(PackedStringArray(_log_lines))
