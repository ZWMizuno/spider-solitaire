class_name CardView
extends Control

## 一张牌的"脸"。只负责把贴图显示出来，缺图时退回文字。
## 尺寸由 ColumnView 在布局时设置（CARD_W × CARD_H）。
##
## 注意：拖拽预览里的 CardView 是**不在场景树里**的（Godot 的预览控件事后才挂上去），
## 所以这里不能用 @onready —— 那要到 _ready() 才解析，预览场景永远等不到。
## 改成懒取子节点，任何时刻调用 set_card() 都能工作。

var _art: TextureRect
var _fallback: Label


func _ensure_nodes() -> void:
	if _art != null:
		return
	_art = get_node_or_null("Art") as TextureRect
	_fallback = get_node_or_null("Fallback") as Label


func set_card(card: Card) -> void:
	_ensure_nodes()
	if _art == null:
		return
	var tex: Texture2D = card.texture()
	var missing := tex == null
	_art.texture = tex
	_art.visible = not missing
	if _fallback != null:
		_fallback.visible = missing
		if missing:
			_fallback.text = card.text()


func clear_card() -> void:
	_ensure_nodes()
	if _art == null:
		return
	_art.texture = null
	_art.visible = false
	if _fallback != null:
		_fallback.visible = false
