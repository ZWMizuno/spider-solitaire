class_name ColumnView
extends PanelContainer

## 一列的视图。结构写在 scenes/column_view.tscn 里，这里只负责：
## 套样式、按数据生成卡牌行、在列底显示头牌对应的人物立绘、认拖拽、报告落子。
##
## 立绘查找顺序（先命中者胜）：
##   res://assets/portraits/{suit}_{rank}.png   正式立绘
##   res://assets/characters/{suit}_{rank}.png  纹章兜底（当前美术还没到位时）
##   都没有 -> 只显示空框与文字标签

signal splice_requested(payload: Dictionary, to_slot: int)
signal selected(col: int)

const CARD_W := 104
const CARD_H := 146
const CARD_OVERLAP := 32
const MAX_STACK_H := 300          # 牌堆高度上限，超过就压紧叠距，保证底部立绘可见
const MIN_OVERLAP := 18
const UNKNOWN_PATH := "res://assets/portraits/unknown.png"
const CARD_SCENE := preload("res://scenes/card_view.tscn")

var col_index: int = 0
var cards_ref: Array = []
var is_bonded: bool = false
var is_selected: bool = false
var is_locked: bool = false      # 还没买下来的卡槽：不能放牌、不能拖出

var _overlap: int = CARD_OVERLAP
var _card_nodes: Array = []
var _hovering := false
var _hover_time := 0.0

@onready var _head_lbl: Label = $Frame/Head
@onready var _cards_box: Control = $Frame/Cards
@onready var _foot_lbl: Label = $Frame/Foot
@onready var _portrait_panel: PanelContainer = $Frame/Portrait
@onready var _portrait_art: TextureRect = $Frame/Portrait/Art
@onready var _portrait_tag: Label = $Frame/Portrait/TagBox/VBox/Tag

static var _tex_cache: Dictionary = {}


func _ready() -> void:
	_apply_style()


func configure(index: int, cards: Array, bonded: bool, head_text: String,
		foot_text: String, selected_flag: bool) -> void:
	col_index = index
	cards_ref = cards
	is_bonded = bonded
	is_selected = selected_flag
	_head_lbl.text = head_text
	_foot_lbl.text = foot_text
	_apply_style()
	_rebuild_cards()
	_update_portrait()


## 还没买下来的卡槽（人口不够时后面的槽位）。
func set_locked(flag: bool) -> void:
	if is_locked == flag:
		return
	is_locked = flag
	_apply_style()


# ------------------------------------------------------------------ 样式
func _family_color(suit: int) -> Color:
	return Color(Spider.FAMILY_COLORS[suit])


func _apply_style() -> void:
	var sb := StyleBoxFlat.new()
	if is_locked:
		sb.bg_color = Color(Color("#0b0f14"), 0.6)
		sb.border_color = Color("#1b232c")
	elif is_selected:
		sb.bg_color = Color(Color("#16222f"), 0.92)
		sb.border_color = Color("#4c9fff")
	elif is_bonded:
		sb.bg_color = Color(Color("#1b1710"), 0.92)
		sb.border_color = Color("#c08a2e")
	else:
		sb.bg_color = Color(Color("#111822"), 0.88)
		sb.border_color = Color("#26313d")
	sb.set_border_width_all(2)
	sb.set_corner_radius_all(10)
	sb.set_content_margin_all(8)
	if _hovering:
		sb.border_color = Color("#5ee08a")
		sb.set_border_width_all(3)
	add_theme_stylebox_override("panel", sb)


## 拖拽经过时给一个"可落点"的绿框。_can_drop_data 每帧都会被调用，
## 用一个短超时来判定"鼠标已经离开"，省得自己去接 exit 事件。
func _process(delta: float) -> void:
	if _hovering:
		_hover_time -= delta
		if _hover_time <= 0.0:
			_hovering = false
			_apply_style()


func _notification(what: int) -> void:
	if what == NOTIFICATION_DRAG_END:
		_set_drag_dim(0, false)
		if _hovering:
			_hovering = false
			_apply_style()


# ------------------------------------------------------------------ 立绘
func _texture_for(suit: int, rank: int) -> Texture2D:
	var key := "%d_%d" % [suit, rank]
	if _tex_cache.has(key):
		return _tex_cache[key]

	var tex: Texture2D = null
	if suit >= 0:
		var s: String = Spider.SUIT_CODES[suit]
		var code: String = Spider.RANK_LABELS[rank - 1]
		for dir in ["portraits", "characters"]:
			var path := "res://assets/%s/%s_%s.png" % [dir, s, code]
			if ResourceLoader.exists(path):
				tex = load(path) as Texture2D
				break
	else:
		if ResourceLoader.exists(UNKNOWN_PATH):
			tex = load(UNKNOWN_PATH) as Texture2D

	_tex_cache[key] = tex
	return tex


func _update_portrait() -> void:
	var tex: Texture2D = null
	var tag := "空列"
	var accent := Color("#2b3846")
	var art_alpha := 0.0

	# v0.3 起任何点数都能当主帅，所以非空列一定有角色立绘；
	# 空列没有主帅，只摆一张压暗的占位图，提示"这里能放任意牌"。
	_portrait_panel.visible = true

	if not cards_ref.is_empty():
		var head: Card = cards_ref[0]
		tex = _texture_for(head.suit, head.rank)
		tag = Spider.character_name(head)
		accent = _family_color(head.suit)
		art_alpha = 1.0
	else:
		tex = _texture_for(-1, 0)
		tag = "空列"
		accent = Color("#2b3846")
		art_alpha = 0.35

	_portrait_art.texture = tex
	_portrait_art.modulate = Color(1.0, 1.0, 1.0, art_alpha)
	_portrait_tag.text = tag

	var sb := StyleBoxFlat.new()
	sb.bg_color = Color("#0a1016") if art_alpha > 0.0 else Color("#0d1319")
	sb.border_color = accent
	sb.set_border_width_all(2)
	sb.set_corner_radius_all(8)
	sb.set_content_margin_all(0)
	_portrait_panel.add_theme_stylebox_override("panel", sb)


# ------------------------------------------------------------------ 卡牌行
func _rebuild_cards() -> void:
	for ch in _cards_box.get_children():
		_cards_box.remove_child(ch)
		ch.queue_free()
	_card_nodes.clear()
	_cards_box.scale = Vector2.ONE
	_cards_box.modulate.a = 1.0

	var n := cards_ref.size()
	if n == 0:
		_cards_box.custom_minimum_size = Vector2.ZERO
		return

	# 叠牌：每张只露出顶部一条，最后一张露全脸。
	# 牌多时压紧叠距，把整堆高度锁在 MAX_STACK_H 以内，免得把底部立绘顶出视口。
	var raw := int(floor(float(MAX_STACK_H - CARD_H) / float(maxi(1, n - 1))))
	_overlap = clampi(raw, MIN_OVERLAP, CARD_OVERLAP)

	_cards_box.custom_minimum_size = Vector2(0, CARD_H + (n - 1) * _overlap)

	for i in range(n):
		var c: Card = cards_ref[i]
		var top := float(i * _overlap)

		var view := CARD_SCENE.instantiate() as CardView
		view.mouse_filter = Control.MOUSE_FILTER_IGNORE
		view.anchor_left = 0.5
		view.anchor_right = 0.5
		view.offset_left = -CARD_W * 0.5
		view.offset_right = CARD_W * 0.5
		view.offset_top = top
		view.offset_bottom = top + CARD_H
		_cards_box.add_child(view)
		view.set_card(c)          # 必须入树后再设，@onready 才拿得到子节点
		_card_nodes.append(view)


## 落牌回弹：新牌落位时轻微缩放 + 淡入，消除"瞬移"感。
func play_settle() -> void:
	if _cards_box == null:
		return
	_cards_box.pivot_offset = Vector2(CARD_W * 0.5, 0.0)
	_cards_box.scale = Vector2(0.92, 0.92)
	_cards_box.modulate.a = 0.45
	var tw := create_tween()
	tw.set_parallel(true)
	tw.tween_property(_cards_box, "scale", Vector2.ONE, 0.24) \
		.set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
	tw.tween_property(_cards_box, "modulate:a", 1.0, 0.18)


## 拖动时把被拖走的这一段压暗，留在原地看着像"被拎起来了"。
func _set_drag_dim(from_index: int, dim: bool) -> void:
	for i in range(_card_nodes.size()):
		var node: Node = _card_nodes[i]
		if node is CanvasItem:
			(node as CanvasItem).modulate.a = 0.45 if (dim and i >= from_index) else 1.0


## 拖动预览：整段牌，带投影，跟着鼠标走。
func _build_drag_preview(from_index: int) -> Control:
	var count := cards_ref.size() - from_index
	var total_h := CARD_H + (count - 1) * _overlap

	# Godot 每帧都会把预览控件钉在光标位置（position 无效），
	# 所以要让"牌"以光标为中心，只能把牌本体画在负偏移处。
	var root := Control.new()
	root.size = Vector2(CARD_W, total_h)
	var origin := -Vector2(CARD_W, total_h) * 0.5

	var shadow := Panel.new()
	shadow.size = Vector2(CARD_W, total_h)
	shadow.position = origin + Vector2(7, 10)
	shadow.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var ssb := StyleBoxFlat.new()
	ssb.bg_color = Color(0, 0, 0, 0.42)
	ssb.set_corner_radius_all(14)
	shadow.add_theme_stylebox_override("panel", ssb)
	root.add_child(shadow)

	for i in range(count):
		var view := CARD_SCENE.instantiate() as CardView
		view.position = origin + Vector2(0, i * _overlap)
		view.size = Vector2(CARD_W, CARD_H)
		view.mouse_filter = Control.MOUSE_FILTER_IGNORE
		root.add_child(view)
		view.set_card(cards_ref[from_index + i])

	return root


# ------------------------------------------------------------------ 拖拽
## v0.4 拖拽协议：
##   往里拖  {"kind": "shop", "shop_index", "rank", "suit"}  —— 商店牌，落下即买
##            {"kind": "tail", "from_slot", "rank", "suit"}   —— 另一列的尾牌，搬家不花钱
##   往外拖  只有**尾牌**能拖走（专精列锁死，拖不动）。
func _get_drag_data(_pos: Vector2) -> Variant:
	if is_locked or is_bonded or cards_ref.is_empty():
		return null
	var idx := cards_ref.size() - 1
	set_drag_preview(_build_drag_preview(idx))
	_set_drag_dim(idx, true)
	return {
		"kind": "tail",
		"from_slot": col_index,
		"rank": cards_ref[idx].rank,
		"suit": cards_ref[idx].suit,
	}


func _can_drop_data(_pos: Vector2, data: Variant) -> bool:
	var ok := false
	if typeof(data) == TYPE_DICTIONARY and not is_locked:
		var kind := str(data.get("kind", ""))
		var rank := int(data.get("rank", 0))
		var suit := int(data.get("suit", -1))
		if kind == "shop" or kind == "tail":
			if kind == "tail" and int(data.get("from_slot", -1)) == col_index:
				return false
			if cards_ref.is_empty():
				# 空卡槽：任何牌都能开新列，容量由新列头决定。
				ok = true
			else:
				var tail: Card = cards_ref[cards_ref.size() - 1]
				ok = (rank == tail.rank - 1)
				if ok and is_bonded:
					ok = (suit == int(cards_ref[0].suit))
				if ok:
					ok = cards_ref.size() + 1 <= Spider.command_cap(cards_ref[0])
	if ok:
		_hover_time = 0.25
		if not _hovering:
			_hovering = true
			_apply_style()
	return ok


func _drop_data(_pos: Vector2, data: Variant) -> void:
	if typeof(data) != TYPE_DICTIONARY:
		return
	splice_requested.emit(data, col_index)


func _gui_input(event: InputEvent) -> void:
	if event is InputEventMouseButton:
		var mb := event as InputEventMouseButton
		if mb.pressed and mb.button_index == MOUSE_BUTTON_LEFT:
			selected.emit(col_index)
