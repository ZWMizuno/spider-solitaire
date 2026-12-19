class_name ShopCard
extends Control

## 商店里的一张牌：牌面 + 价格（金币 = 牌面点数）。
## 拖到某个卡槽上就算"买下"——**付款和拼接是同一个动作**。
## 钱不够时这张牌拖不动（也不会被买走）。

const CARD_SCENE := preload("res://scenes/card_view.tscn")
const CARD_W := 104
const CARD_H := 146

var shop_index: int = -1
var card_ref: Card = null
var gold: int = 0

var _view: CardView = null
var _price: Label = null
var _holder: Control = null
var _sold: Label = null


func _ready() -> void:
	custom_minimum_size = Vector2(CARD_W, CARD_H + 24)
	mouse_filter = Control.MOUSE_FILTER_STOP

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 2)
	v.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(v)

	_holder = Control.new()
	_holder.custom_minimum_size = Vector2(CARD_W, CARD_H)
	_holder.mouse_filter = Control.MOUSE_FILTER_IGNORE
	v.add_child(_holder)

	_view = CARD_SCENE.instantiate() as CardView
	_view.anchor_left = 0.5
	_view.anchor_right = 0.5
	_view.offset_left = -CARD_W * 0.5
	_view.offset_right = CARD_W * 0.5
	_view.offset_top = 0.0
	_view.offset_bottom = CARD_H
	_view.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_holder.add_child(_view)

	_sold = Label.new()
	_sold.set_anchors_preset(Control.PRESET_FULL_RECT)
	_sold.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_sold.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_sold.add_theme_font_size_override("font_size", 16)
	_sold.add_theme_color_override("font_color", Color("#55606b"))
	_sold.visible = false
	_holder.add_child(_sold)

	_price = Label.new()
	_price.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_price.add_theme_font_size_override("font_size", 13)
	_price.mouse_filter = Control.MOUSE_FILTER_IGNORE
	v.add_child(_price)


func set_card(card: Card, p_gold: int) -> void:
	card_ref = card
	gold = p_gold
	if _view == null:
		return
	if card == null:
		_view.clear_card()
		_sold.visible = true
		_sold.text = "已售出"
		_price.text = ""
		modulate = Color(1, 1, 1, 1)
		return
	_sold.visible = false
	_view.set_card(card)
	var price := Build.card_price(card)
	_price.text = "%d 金" % price
	if gold < price:
		_price.add_theme_color_override("font_color", Color("#e2605f"))
		modulate = Color(1, 1, 1, 0.55)
	else:
		_price.add_theme_color_override("font_color", Color("#f0c94f"))
		modulate = Color(1, 1, 1, 1)


func _get_drag_data(_pos: Vector2) -> Variant:
	if card_ref == null:
		return null
	var price := Build.card_price(card_ref)
	if gold < price:
		return null
	var preview := Label.new()
	preview.text = "  %s · %d 金  " % [card_ref.text(), price]
	preview.add_theme_font_size_override("font_size", 16)
	preview.add_theme_color_override("font_color", Color("#f0c94f"))
	set_drag_preview(preview)
	return {
		"kind": "shop",
		"shop_index": shop_index,
		"rank": card_ref.rank,
		"suit": card_ref.suit,
	}
