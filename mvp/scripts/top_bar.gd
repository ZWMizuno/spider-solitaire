class_name TopBar
extends HBoxContainer

## 顶栏组件：4 个数值胶囊 + 5 个按钮。
## 它对外只说"我被按了什么"和"把我更新成这样"，不认识主控的任何状态。

signal refresh_pressed
signal slot_pressed
signal bond_pressed
signal fight_pressed
signal reset_pressed

@onready var _gold: StatChip = $GoldChip
@onready var _wave: StatChip = $WaveChip
@onready var _morale: StatChip = $MoraleChip
@onready var _enemy: StatChip = $EnemyChip
@onready var _buttons: Dictionary = {
	"refresh": $RefreshBtn,
	"slot": $SlotBtn,
	"bond": $BondBtn,
	"fight": $FightBtn,
	"reset": $ResetBtn,
}


func _ready() -> void:
	$RefreshBtn.pressed.connect(func() -> void: refresh_pressed.emit())
	$SlotBtn.pressed.connect(func() -> void: slot_pressed.emit())
	$BondBtn.pressed.connect(func() -> void: bond_pressed.emit())
	$FightBtn.pressed.connect(func() -> void: fight_pressed.emit())
	$ResetBtn.pressed.connect(func() -> void: reset_pressed.emit())


func set_gold(value: int) -> void:
	_gold.set_text("金币 %d" % value)


func set_wave(value: int) -> void:
	_wave.set_text("第 %d 波" % value)


func set_morale(value: int, maximum: int) -> void:
	_morale.set_text("军心 %d/%d" % [value, maximum])


func set_enemy(hp: int, atk: int) -> void:
	_enemy.set_text("敌人  血 %d · 攻 %d" % [hp, atk])


func set_button(key: String, text: String, enabled: bool) -> void:
	var b: Button = _buttons.get(key) as Button
	if b == null:
		return
	b.text = text
	b.disabled = not enabled


func get_button_text(key: String) -> String:
	var b: Button = _buttons.get(key) as Button
	return b.text if b != null else ""
