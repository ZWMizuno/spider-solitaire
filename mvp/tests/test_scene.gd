extends SceneTree

## 场景结构测试：确认 main.tscn 不是空壳，节点树与脚本引用路径一致。
##   godot --headless --path mvp --script res://tests/test_scene.gd

var failures: Array = []
var checks: int = 0


func check(cond: bool, msg: String) -> void:
	checks += 1
	if not cond:
		failures.append(msg)


func _initialize() -> void:
	var ps: PackedScene = load("res://scenes/main.tscn")
	check(ps != null, "main.tscn 应该能加载")
	if ps == null:
		_report()
		return

	var root: Node = ps.instantiate()
	check(root != null, "main.tscn 应该能实例化")
	if root == null:
		_report()
		return

	check(root.name == "Main", "根节点名应为 Main")

	var paths := [
		"BG",
		"Margin/Root/TopBar",
		"Margin/Root/TopBar/GoldChip",
		"Margin/Root/TopBar/WaveChip",
		"Margin/Root/TopBar/MoraleChip",
		"Margin/Root/TopBar/EnemyChip",
		"Margin/Root/TopBar/RefreshBtn",
		"Margin/Root/TopBar/SlotBtn",
		"Margin/Root/TopBar/BondBtn",
		"Margin/Root/TopBar/FightBtn",
		"Margin/Root/TopBar/ResetBtn",
		"Margin/Root/Scroll/Slots",
		"Margin/Root/ShopRow",
		"Margin/Root/Log",
	]
	for p in paths:
		check(root.get_node_or_null(p) != null, "缺少节点 " + str(p))

	# v0.4：没有待选区、没有弃牌区了（商店即采购界面）。
	check(root.get_node_or_null("Margin/Root/StageRow") == null, "v0.4 不该再有 StageRow")

	var slots: Node = root.get_node_or_null("Margin/Root/Scroll/Slots")
	if slots != null:
		check(slots.get_child_count() == Build.MAX_SLOTS,
			"卡槽行应有 %d 个卡槽，实际 %d" % [Build.MAX_SLOTS, slots.get_child_count()])
		if slots.get_child_count() > 0:
			var col: Node = slots.get_child(0)
			for sub in ["Frame/Head", "Frame/Cards", "Frame/Foot",
					"Frame/Portrait", "Frame/Portrait/Art", "Frame/Portrait/TagBox/VBox/Tag"]:
				check(col.get_node_or_null(sub) != null, "卡槽缺少子节点 " + sub)

	# 立绘契约：现有 12 位 J/Q/K 主帅 + 1 张空列占位
	# （v0.3 的 52 位角色里，A~10 的 40 位立绘还没画，缺图时退回纹章兜底）
	for suit in Spider.SUIT_CODES:
		for code in ["J", "Q", "K"]:
			var p := "res://assets/portraits/%s_%s.png" % [suit, code]
			check(ResourceLoader.exists(p), "缺少立绘 " + p)
	check(ResourceLoader.exists("res://assets/portraits/unknown.png"), "缺少空列占位立绘")

	# 卡面契约：4 花 × 13 点 = 52 张
	for suit in Spider.SUIT_CODES:
		for code in Spider.RANK_LABELS:
			var cp := "res://assets/cards/%s_%s.png" % [suit, code]
			check(ResourceLoader.exists(cp), "缺少卡面 " + cp)

	# UI 契约：6 个图标 + 桌布，且主场景真的挂上了
	for icon_name in ["coin", "morale", "enemy", "deck", "ascend", "bond"]:
		var up := "res://assets/ui/%s.png" % icon_name
		check(ResourceLoader.exists(up), "缺少图标 " + up)
	check(ResourceLoader.exists("res://assets/backgrounds/table.png"), "缺少桌布")
	var bg_node: Node = root.get_node_or_null("BG")
	check(bg_node != null and bg_node is TextureRect and bg_node.texture != null,
		"背景节点应挂上桌布贴图")
	var roll_btn: Node = root.get_node_or_null("Margin/Root/TopBar/RefreshBtn")
	check(roll_btn != null and roll_btn.icon != null, "刷新按钮应有图标")

	# 长列压紧：牌堆高度必须封顶，否则底部立绘会被顶出视口
	# 注意必须挂到真实的场景树上，否则 _ready() 不跑、@onready 全是 null，断言会空转。
	var col_scene: PackedScene = load("res://scenes/column_view.tscn")
	var cv: Node = col_scene.instantiate()
	get_root().add_child(cv)
	await process_frame    # 让 _ready() 跑完，@onready 才会绑定

	var short_col: Array = []
	for i in range(2):
		short_col.append(Card.new(13 - i, 0))
	cv.configure(0, short_col, false, "测试头", "测试脚", false)
	check(cv.get_node("Frame/Head").text == "测试头", "configure 应该真的写到节点上")
	check(int(cv.get_node("Frame/Cards").custom_minimum_size.y) == 178,
		"2 张时应保持 32 叠距（178），实际 %d" % int(cv.get_node("Frame/Cards").custom_minimum_size.y))

	var long_col: Array = []
	for i in range(10):
		long_col.append(Card.new(13 - i, 0))
	cv.configure(0, long_col, false, "t", "t", false)
	var stack_h: float = cv.get_node("Frame/Cards").custom_minimum_size.y
	check(stack_h <= 320.0, "10 张时牌堆应压紧到 320 以内，实际 %f" % stack_h)
	check(stack_h >= 146.0, "牌堆至少要有牌高")

	# 立绘随头牌切换
	cv.configure(0, [Card.new(13, 0)], false, "t", "t", false)
	check(cv.get_node("Frame/Portrait/Art").texture != null, "J/Q/K 头牌应加载到立绘")
	check(cv.get_node("Frame/Portrait").visible, "有牌的列应显示立绘区")
	check(cv.get_node("Frame/Portrait/TagBox/VBox/Tag").text == "石王", "标签应是角色名")
	cv.configure(0, [], false, "空列", "—", false)
	# v0.3：空列不再是"坏掉的空框"，而是摆一张压暗的占位图（unknown.png），
	# 提示"这里能放任意牌"。没有占位图时也要显示空框与"空列"标签。
	check(cv.get_node("Frame/Portrait").visible, "空列应显示占位立绘区")
	check(cv.get_node("Frame/Portrait/TagBox/VBox/Tag").text == "空列", "空列标签应是「空列」")

	get_root().remove_child(cv)
	cv.queue_free()

	# 拖拽手感：整段预览 / 源牌变暗 / 落牌回弹
	var cv2: Node = col_scene.instantiate()
	get_root().add_child(cv2)
	await process_frame
	var three: Array = [Card.new(13, 0), Card.new(12, 0), Card.new(11, 0)]
	cv2.configure(0, three, false, "t", "t", false)

	var preview: Control = cv2._build_drag_preview(1)
	check(preview != null, "拖拽预览应能构建")
	check(preview.get_child_count() == 3,
		"预览应为 1 个投影 + 2 张牌，实际 %d" % preview.get_child_count())
	var first_card: Control = preview.get_child(1)
	check(first_card.position.x < 0.0 and first_card.position.y < 0.0,
		"预览牌应画在光标左上方（视觉居中），实际 %s" % str(first_card.position))
	check(first_card.get_node("Art").texture != null, "预览牌应有贴图")

	cv2._set_drag_dim(1, true)
	var nodes: Array = cv2._card_nodes
	check(is_equal_approx(nodes[0].modulate.a, 1.0), "未拖动的那一半不该变暗")
	check(nodes[1].modulate.a < 0.6, "被拖走的牌应变暗，实际 %f" % nodes[1].modulate.a)
	cv2._set_drag_dim(0, false)
	check(is_equal_approx(nodes[1].modulate.a, 1.0), "拖拽结束后亮度应恢复")

	cv2.play_settle()
	check(not cv2._cards_box.scale.is_equal_approx(Vector2.ONE),
		"落牌回弹应以缩放动画起始")

	get_root().remove_child(cv2)
	cv2.queue_free()

	# v0.4 拖拽协议：商店牌能拖进卡槽；卡槽只放得下"点数小 1"的牌。
	var cv3: Node = col_scene.instantiate()
	get_root().add_child(cv3)
	await process_frame
	cv3.configure(0, [Card.new(8, 0)], false, "t", "t", false)
	var shop_payload := {"kind": "shop", "shop_index": 0, "rank": 7, "suit": 1}
	check(cv3._can_drop_data(Vector2.ZERO, shop_payload),
		"点数小 1 的商店牌应能落进卡槽（跨花也行）")
	var bad_payload := {"kind": "shop", "shop_index": 0, "rank": 5, "suit": 1}
	check(not cv3._can_drop_data(Vector2.ZERO, bad_payload),
		"点数接不上的商店牌不该能落下")
	check(not cv3._can_drop_data(Vector2.ZERO, "nonsense"), "非拖拽数据应被拒")
	var dropped := {"payload": {}}
	cv3.splice_requested.connect(func(p, s): dropped["payload"] = p)
	cv3._drop_data(Vector2.ZERO, shop_payload)
	check(str(dropped["payload"].get("kind", "")) == "shop",
		"落下后应发出 splice_requested")
	get_root().remove_child(cv3)
	cv3.queue_free()

	# 商店：5 张牌 + 价格，买不起的牌拖不动。
	var sr: Node = ShopRow.new()
	get_root().add_child(sr)
	await process_frame
	var cards: Array = []
	for i in range(Build.SHOP_SIZE):
		cards.append(Card.new(i + 1, 0))
	sr.set_cards(cards, 100)
	var shop_count: int = sr.get_child_count()
	check(shop_count == Build.SHOP_SIZE, "商店应有 %d 个位置，实际 %d" % [Build.SHOP_SIZE, shop_count])
	var sc: Node = sr.get_child(0)
	check(sc.card_ref != null, "商店第一格应有牌")
	check(sc._get_drag_data(Vector2.ZERO) != null, "买得起的牌应该能拖")
	sc.set_card(Card.new(13, 0), 0)
	check(sc._get_drag_data(Vector2.ZERO) == null, "买不起的牌不该能拖")
	get_root().remove_child(sr)
	sr.queue_free()

	# 打印实际节点树，便于肉眼确认不是空壳
	# 组件行为：信号与显示
	var tb: Node = load("res://scenes/top_bar.tscn").instantiate()
	get_root().add_child(tb)
	await process_frame
	var fired := {"refresh": false}
	tb.refresh_pressed.connect(func() -> void: fired["refresh"] = true)
	tb.get_node("RefreshBtn").pressed.emit()
	check(fired["refresh"], "点刷新按钮应发出 refresh_pressed")
	tb.set_gold(42)
	check(tb.get_node("GoldChip/Value").text == "金币 42",
		"set_gold 应写进标签，实际 %s" % tb.get_node("GoldChip/Value").text)
	get_root().remove_child(tb)
	tb.queue_free()

	var gl: Node = load("res://scenes/game_log.tscn").instantiate()
	get_root().add_child(gl)
	await process_frame
	for n in range(45):
		gl.say("line %d" % n)
	check(gl.line_count() == 40, "日志应封顶 40 行，实际 %d" % gl.line_count())
	check(gl.text.begins_with("line 5"), "超出后应丢掉最早的行，实际开头：%s" % gl.text.substr(0, 10))
	get_root().remove_child(gl)
	gl.queue_free()

	print("--- main.tscn 节点树 ---")
	_dump(root, 0)

	root.free()
	_report()


func _dump(node: Node, depth: int) -> void:
	print("  ".repeat(depth), node.name, " <", node.get_class(), ">")
	for c in node.get_children():
		_dump(c, depth + 1)


func _report() -> void:
	print("CHECKS=%d FAILURES=%d" % [checks, failures.size()])
	for f in failures:
		print("FAIL: ", f)
	if failures.is_empty():
		print("ALL_TESTS_PASSED")
	quit(0 if failures.is_empty() else 1)
