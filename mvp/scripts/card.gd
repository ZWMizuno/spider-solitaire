class_name Card
extends RefCounted

## 一张牌 = 一名家臣（永久资产）。等级与经验存在牌上，不随列走。

var rank: int = 1   # 1..13 => A..K
var suit: int = 0   # 0 ♠ 1 ♥ 2 ♣ 3 ♦
var level: int = 1
var xp: int = 0

static var _tex_cache: Dictionary = {}


func _init(p_rank: int = 1, p_suit: int = 0) -> void:
	rank = p_rank
	suit = p_suit


## 卡面贴图：res://assets/cards/{suit}_{rank}.png
static func texture_for(p_rank: int, p_suit: int) -> Texture2D:
	var key := "%d_%d" % [p_suit, p_rank]
	if _tex_cache.has(key):
		return _tex_cache[key]
	var path := "res://assets/cards/%s_%s.png" % [
		Spider.SUIT_CODES[p_suit], Spider.RANK_LABELS[p_rank - 1]
	]
	var tex: Texture2D = null
	if ResourceLoader.exists(path):
		tex = load(path) as Texture2D
	_tex_cache[key] = tex
	return tex


func texture() -> Texture2D:
	return texture_for(rank, suit)


func text() -> String:
	return Spider.SUIT_GLYPHS[suit] + Spider.RANK_LABELS[rank - 1]


func is_red() -> bool:
	return suit == 1 or suit == 3


func tint() -> Color:
	return Color("#e2605f") if is_red() else Color("#d8e0ea")


func family_name() -> String:
	return Spider.FAMILY_NAMES[suit]
