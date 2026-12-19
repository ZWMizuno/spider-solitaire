class_name ShopRow
extends HBoxContainer

## 商店：刷新出来的 5 张牌。拖到某个卡槽上就买下它。
## 这里只负责画牌和显示价格，不管"买不买得起"以外的规则——规则在 GameState。

var _cards: Array = []


func _ready() -> void:
	add_theme_constant_override("separation", 12)
	for i in range(Build.SHOP_SIZE):
		var c := ShopCard.new()
		c.shop_index = i
		add_child(c)
		_cards.append(c)


func set_cards(cards: Array, gold: int) -> void:
	for i in range(_cards.size()):
		var c: ShopCard = _cards[i]
		var card: Card = null
		if i < cards.size():
			card = cards[i]
		c.set_card(card, gold)


## 商店里某个位置的牌（给自检脚本用）。
func card_at(index: int) -> Card:
	if index < 0 or index >= _cards.size():
		return null
	return (_cards[index] as ShopCard).card_ref
