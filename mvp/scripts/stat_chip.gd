class_name StatChip
extends HBoxContainer

## 顶栏里的一个"图标 + 数值"胶囊。图标和颜色由组装它的场景用导出属性指定。

@export var icon_texture: Texture2D
@export var value_color: Color = Color("#dbe4ee")

@onready var _icon: TextureRect = $Icon
@onready var _value: Label = $Value


func _ready() -> void:
	_icon.texture = icon_texture
	_icon.visible = icon_texture != null
	_value.add_theme_color_override("font_color", value_color)


func set_text(s: String) -> void:
	if _value != null:
		_value.text = s


func get_text() -> String:
	return _value.text if _value != null else ""
