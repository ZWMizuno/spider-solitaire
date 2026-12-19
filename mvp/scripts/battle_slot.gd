class_name BattleSlot
extends PanelContainer

## 战斗布阵里的一个槽位。只负责画一个单位 + 承接拖拽，不认识 GameState。
##
## 槽位编号 = row * 4 + col：0-3 前排，4-7 后排。

signal slot_dropped(from_slot: int, to_slot: int)

const SLOT_W := 168.0
const SLOT_H := 104.0

var slot_index: int = -1
var side: int = 0
var unit_ref: Dictionary = {}
var draggable: bool = false

var _name_lbl: Label
var _meta_lbl: Label
var _hp_bar: ProgressBar
var _hp_lbl: Label
var _atk_lbl: Label
var _skill_lbl: Label


func _ready() -> void:
	custom_minimum_size = Vector2(SLOT_W, SLOT_H)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 1)
	add_child(v)

	_name_lbl = Label.new()
	_name_lbl.add_theme_font_size_override("font_size", 14)
	v.add_child(_name_lbl)

	_meta_lbl = Label.new()
	_meta_lbl.add_theme_font_size_override("font_size", 11)
	_meta_lbl.add_theme_color_override("font_color", Color("#8fa3b8"))
	v.add_child(_meta_lbl)

	_hp_bar = ProgressBar.new()
	_hp_bar.custom_minimum_size = Vector2(0, 12)
	_hp_bar.show_percentage = false
	_hp_bar.max_value = 1.0
	v.add_child(_hp_bar)

	_hp_lbl = Label.new()
	_hp_lbl.add_theme_font_size_override("font_size", 11)
	v.add_child(_hp_lbl)

	_atk_lbl = Label.new()
	_atk_lbl.add_theme_font_size_override("font_size", 11)
	v.add_child(_atk_lbl)

	_skill_lbl = Label.new()
	_skill_lbl.add_theme_font_size_override("font_size", 10)
	_skill_lbl.add_theme_color_override("font_color", Color("#c9a227"))
	v.add_child(_skill_lbl)


func set_unit(unit: Dictionary, p_side: int, p_slot: int, p_draggable: bool) -> void:
	unit_ref = unit
	side = p_side
	slot_index = p_slot
	draggable = p_draggable

	if unit.is_empty():
		_name_lbl.text = "空位"
		_meta_lbl.text = "前排" if p_slot < 4 else "后排"
		_hp_bar.visible = false
		_hp_lbl.text = ""
		_atk_lbl.text = ""
		_skill_lbl.text = ""
		_apply_style()
		return

	_hp_bar.visible = true
	var max_hp := maxf(1.0, float(unit["max_hp"]))
	var hp := clampf(float(unit["hp"]) / max_hp, 0.0, 1.0)
	_hp_bar.value = hp
	_hp_bar.modulate = Color("#5ee08a") if hp > 0.5 else Color("#e2605f")

	_name_lbl.text = str(unit["name"])
	_meta_lbl.text = "%s · %s" % [
		str(unit["tier"]),
		("前排" if p_slot < 4 else "后排"),
	]
	_hp_lbl.text = "血 %d / %d" % [int(round(float(unit["hp"]))), int(round(max_hp))]
	_atk_lbl.text = "攻 %d · 速 %d · 程 %d" % [
		int(round(float(unit["atk"]))), int(unit["spd"]), int(unit["range"]),
	]
	var skills: Array = unit["skills"]
	_skill_lbl.text = " ".join(PackedStringArray(skills))
	_apply_style()


## 战斗中刷新血条（单位数据已经变了）。
func refresh_hp(unit: Dictionary) -> void:
	if unit.is_empty():
		return
	set_hp(float(unit["hp"]), maxf(1.0, float(unit["max_hp"])))


## 直接按数值刷血条（回放时用事件里的血量快照，不看最终状态）。
func set_hp(hp: float, max_hp: float) -> void:
	var ratio := clampf(hp / maxf(1.0, max_hp), 0.0, 1.0)
	_hp_bar.value = ratio
	_hp_bar.modulate = Color("#5ee08a") if hp > 0.0 else Color("#e2605f")
	_hp_lbl.text = "血 %d / %d" % [int(round(hp)), int(round(max_hp))]


func mark_dead() -> void:
	_name_lbl.add_theme_color_override("font_color", Color("#55606b"))
	_meta_lbl.text = "阵亡"
	_hp_bar.value = 0.0
	_hp_bar.modulate = Color("#55606b")


func _apply_style() -> void:
	var sb := StyleBoxFlat.new()
	if unit_ref.is_empty():
		sb.bg_color = Color(0.05, 0.08, 0.11, 0.85)
		sb.border_color = Color("#26313d")
	else:
		sb.bg_color = Color("#111822")
		sb.border_color = Color(Spider.FAMILY_COLORS[int(unit_ref["suit"])]) if int(unit_ref["suit"]) >= 0 else Color("#26313d")
	sb.set_border_width_all(2)
	sb.set_corner_radius_all(8)
	sb.set_content_margin_all(5)
	add_theme_stylebox_override("panel", sb)


# ------------------------------------------------------------------ 拖拽
func _get_drag_data(_pos: Vector2) -> Variant:
	if not draggable or unit_ref.is_empty():
		return null
	var preview := Label.new()
	preview.text = "  %s  " % str(unit_ref["name"])
	preview.add_theme_font_size_override("font_size", 15)
	set_drag_preview(preview)
	return {"slot": slot_index, "side": side}


func _can_drop_data(_pos: Vector2, data: Variant) -> bool:
	if typeof(data) != TYPE_DICTIONARY:
		return false
	if int(data.get("side", -1)) != side:
		return false
	return true


func _drop_data(_pos: Vector2, data: Variant) -> void:
	if typeof(data) != TYPE_DICTIONARY:
		return
	slot_dropped.emit(int(data["slot"]), slot_index)
