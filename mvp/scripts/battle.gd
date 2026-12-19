class_name Battle
extends RefCounted

## 自动战斗规则层：不碰任何节点，可单测。
##
## 一场战斗 = 双方单位列表（每个单位带站位 slot）→ 事件日志。
## UI 只负责按事件日志播放，不参与任何规则判断。
##
## 站位：战场 2 行 × 4 列 = 8 个槽位。slot 0-3 = 前排，slot 4-7 = 后排。
## 单位 = 牌桌上「有头牌的一列」，所以最多 8 个单位。

const ROWS := 2
const COLS_PER_ROW := 4
const SLOTS := 8
const MAX_ROUNDS := 30
const CRIT_MULT := 1.8
const SUMMON_MAX := 2

# 事件类型
const EV_ROUND := "round"
const EV_ATTACK := "attack"
const EV_DEATH := "death"
const EV_SUMMON := "summon"
const EV_END := "end"

const ENEMY_TITLES := ["黑铁", "白银", "黄金", "秘银", "神话"]


static func row_of(slot: int) -> int:
	return int(slot / COLS_PER_ROW)


static func col_of(slot: int) -> int:
	return slot % COLS_PER_ROW


static func slot_of(row: int, col: int) -> int:
	return row * COLS_PER_ROW + col


# ------------------------------------------------------------------ 玩家单位

## formation: slot -> 卡槽号（-1 表示空槽）。
## milestones: 卡槽号 -> 已获得的里程碑档位（可省）。
static func build_player_units(columns: Array, bonded: Array, formation: Array, milestones: Array = []) -> Array:
	var out: Array = []
	for slot in range(SLOTS):
		if slot >= formation.size():
			break
		var ci: int = int(formation[slot])
		if ci < 0 or ci >= columns.size():
			continue
		var col: Array = columns[ci]
		if col.is_empty():
			continue
		var is_bonded: bool = ci < bonded.size() and bool(bonded[ci])
		var tier := 0
		if ci < milestones.size():
			tier = int(milestones[ci])
		var u := _unit_from_column(col, is_bonded, 0, slot, Build.milestone_bonus(tier))
		u["col_index"] = ci
		out.append(u)
	return out


static func _unit_from_column(col: Array, is_bonded: bool, side: int, slot: int, bonus: Dictionary = {}) -> Dictionary:
	var head: Card = col[0]
	var st := Spider.unit_stats(col, is_bonded, bonus)
	return {
		"side": side, "slot": slot,
		"row": row_of(slot), "col": col_of(slot),
		"name": str(st["name"]), "tier": str(st["tier"]),
		"rank": head.rank, "suit": head.suit, "level": head.level,
		"atk": float(st["atk"]), "hp": float(st["hp"]), "max_hp": float(st["hp"]),
		"spd": int(st["spd"]), "range": int(st["range"]), "crit": float(st["crit"]),
		"skills": (st["skills"] as Array).duplicate(),
		"alive": true, "summon": false, "dmg_done": 0.0,
		"col_index": -1,
		"hit_first": false, "next_crit": false, "summons": 0,
	}


# ------------------------------------------------------------------ 敌方单位

## carry：上一波沿用的阵容模板（rank/suit），让玩家能学习对手。
static func build_enemy_units(wave: int, rng: RandomNumberGenerator, carry: Array = []) -> Array:
	var count := clampi(2 + wave, 3, SLOTS)
	var templates: Array = []
	for t in carry:
		if templates.size() >= count:
			break
		templates.append(t)
	while templates.size() < count:
		templates.append(_enemy_template(wave, rng))

	var units: Array = []
	for t in templates:
		var rank := int(t["rank"])
		var suit := int(t["suit"])
		var base: Dictionary = Spider.TIERS[rank]
		var am := 1.0 + 0.13 * float(wave - 1)
		var hm := 1.0 + 0.16 * float(wave - 1)
		var hp := float(base["hp"]) * hm
		units.append({
			"side": 1, "slot": -1, "row": 0, "col": 0,
			"name": "%s·%s" % [enemy_title(wave), Spider.character_name(Card.new(rank, suit))],
			"tier": str(base["tier"]), "rank": rank, "suit": suit, "level": 1,
			"atk": float(base["atk"]) * am, "hp": hp, "max_hp": hp,
			"spd": int(base["spd"]), "range": int(base["range"]),
			"crit": Spider.CRIT_BASE + (0.15 if suit == 3 else 0.0),
			"skills": [Spider.family_skill(suit)],
			"alive": true, "summon": false, "dmg_done": 0.0,
			"col_index": -1,
			"hit_first": false, "next_crit": false, "summons": 0,
		})

	_assign_slots(units)
	return units


static func enemy_title(wave: int) -> String:
	var idx := clampi(int((wave - 1) / 2), 0, ENEMY_TITLES.size() - 1)
	return str(ENEMY_TITLES[idx])


static func _enemy_template(wave: int, rng: RandomNumberGenerator) -> Dictionary:
	var rank := clampi(3 + wave + rng.randi_range(-2, 2), 1, 13)
	return {"rank": rank, "suit": rng.randi_range(0, 3)}


## 前排放最耐打的，后排放脆的；每排内按血量从高到低。
static func _assign_slots(units: Array) -> void:
	var sorted: Array = units.duplicate()
	sorted.sort_custom(func(a, b): return float(a["max_hp"]) > float(b["max_hp"]))
	var front: int = mini(COLS_PER_ROW, sorted.size())
	for i in range(sorted.size()):
		var u: Dictionary = sorted[i]
		var row := 0 if i < front else 1
		var col := i if row == 0 else i - front
		var slot := slot_of(row, col)
		u["slot"] = slot
		u["row"] = row
		u["col"] = col


## 敌方阵容模板（供下一波沿用）。
static func enemy_templates(units: Array, keep_ratio: float = 0.6) -> Array:
	var out: Array = []
	var keep := int(floor(float(units.size()) * keep_ratio))
	for i in range(mini(keep, units.size())):
		var u: Dictionary = units[i]
		out.append({"rank": int(u["rank"]), "suit": int(u["suit"])})
	return out


# ------------------------------------------------------------------ 自动布阵

## 按「耐打的在前排」自动排阵，返回 slot -> 列号。
static func auto_formation(columns: Array, bonded: Array) -> Array:
	var formation: Array = []
	for i in range(SLOTS):
		formation.append(-1)

	var entries: Array = []
	for ci in range(columns.size()):
		var col: Array = columns[ci]
		if col.is_empty():
			continue
		var st := Spider.unit_stats(col, ci < bonded.size() and bool(bonded[ci]))
		entries.append({"col": ci, "hp": float(st["hp"]), "atk": float(st["atk"])})
	entries.sort_custom(func(a, b): return float(a["hp"]) > float(b["hp"]))

	var front: int = mini(COLS_PER_ROW, entries.size())
	for i in range(entries.size()):
		var e: Dictionary = entries[i]
		var row := 0 if i < front else 1
		var col := i if row == 0 else i - front
		formation[slot_of(row, col)] = int(e["col"])
	return formation


# ------------------------------------------------------------------ 战斗

## 跑完整场战斗。units 会被就地修改（血量、存活状态），返回事件日志与胜负。
static func resolve(units: Array, rng: RandomNumberGenerator) -> Dictionary:
	var events: Array = []
	var round_no := 0
	while round_no < MAX_ROUNDS:
		round_no += 1
		events.append({"type": EV_ROUND, "round": round_no})
		_round_start(units, events, round_no)
		for idx in _action_order(units):
			if idx < 0 or idx >= units.size():
				continue
			var u: Dictionary = units[idx]
			if not bool(u["alive"]):
				continue
			_act(idx, units, events, rng)
		_cleanup_dead(units, events)
		if _alive_count(units, 0) == 0 or _alive_count(units, 1) == 0:
			break

	var winner := _winner(units)
	events.append({"type": EV_END, "winner": winner, "round": round_no})
	return {"events": events, "winner": winner, "rounds": round_no, "units": units}


static func _round_start(units: Array, events: Array, round_no: int) -> void:
	for i in range(units.size()):
		var u: Dictionary = units[i]
		u["hit_first"] = false
		if not bool(u["alive"]):
			continue
		var skills: Array = u["skills"]
		if skills.has("诡计") and round_no % 3 == 0:
			u["next_crit"] = true
		if skills.has("征召"):
			_summon(i, units, events)


static func _summon(idx: int, units: Array, events: Array) -> void:
	var u: Dictionary = units[idx]
	if int(u["summons"]) >= SUMMON_MAX:
		return
	var slot := _free_slot(units, int(u["side"]))
	if slot < 0:
		return
	var m := {
		"side": int(u["side"]), "slot": slot,
		"row": row_of(slot), "col": col_of(slot),
		"name": "%s随从" % str(u["name"]),
		"tier": "随从", "rank": 0, "suit": int(u["suit"]), "level": 1,
		"atk": 1.0, "hp": 1.0, "max_hp": 1.0,
		"spd": 4, "range": 1, "crit": 0.0, "skills": [],
		"alive": true, "summon": true, "dmg_done": 0.0,
		"col_index": -1,
		"hit_first": false, "next_crit": false, "summons": 0,
	}
	units.append(m)
	u["summons"] = int(u["summons"]) + 1
	events.append({
		"type": EV_SUMMON, "src": idx, "unit": units.size() - 1,
		"slot": slot, "name": str(m["name"]),
	})


static func _free_slot(units: Array, side: int) -> int:
	var used: Dictionary = {}
	for u in units:
		var d: Dictionary = u
		if int(d["side"]) == side:
			used[int(d["slot"])] = true
	for slot in range(SLOTS):
		if not used.has(slot):
			return slot
	return -1


## 行动顺序：速度降序 → 前排优先 → 左→右 → 玩家方优先。
static func _action_order(units: Array) -> Array:
	var pairs: Array = []
	for i in range(units.size()):
		var u: Dictionary = units[i]
		if not bool(u["alive"]):
			continue
		pairs.append([_sort_key(u), i])
	pairs.sort_custom(func(a, b): return float(a[0]) > float(b[0]) if float(a[0]) != float(b[0]) else int(a[1]) < int(b[1]))
	var out: Array = []
	for p in pairs:
		out.append(int(p[1]))
	return out


static func _sort_key(u: Dictionary) -> float:
	return float(u["spd"]) * 1000.0 \
		- float(u["row"]) * 100.0 \
		- float(u["col"]) * 10.0 \
		- float(u["side"])


static func _act(idx: int, units: Array, events: Array, rng: RandomNumberGenerator) -> void:
	var a: Dictionary = units[idx]
	if not bool(a["alive"]):
		return
	var tgt := _pick_target(a, units)
	if tgt < 0:
		return
	var t: Dictionary = units[tgt]

	var atk := float(a["atk"])
	var skills: Array = a["skills"]
	if skills.has("狂怒"):
		var missing := 1.0 - float(a["hp"]) / maxf(0.001, float(a["max_hp"]))
		atk += floor(missing * 10.0)

	var forced := bool(a["next_crit"])
	var is_crit := forced or (float(a["crit"]) > 0.0 and rng.randf() < float(a["crit"]))
	if forced:
		a["next_crit"] = false

	var dmg := atk
	if is_crit:
		dmg *= CRIT_MULT

	# 壁垒：每回合首次受到的伤害减半。
	var t_skills: Array = t["skills"]
	if t_skills.has("壁垒") and not bool(t["hit_first"]):
		dmg *= 0.5
		t["hit_first"] = true

	t["hp"] = maxf(0.0, float(t["hp"]) - dmg)
	a["dmg_done"] = float(a["dmg_done"]) + dmg
	events.append({
		"type": EV_ATTACK, "src": idx, "dst": tgt,
		"amount": dmg, "crit": is_crit,
		"src_hp": float(a["hp"]), "dst_hp": float(t["hp"]),
		"src_name": str(a["name"]), "dst_name": str(t["name"]),
	})


## 近战打敌方前排（打不到就穿到后排），远程优先打敌方后排。
static func _pick_target(a: Dictionary, units: Array) -> int:
	var side := int(a["side"])
	var prefer := 1 if int(a["range"]) >= 2 else 0
	var other := 0 if prefer == 1 else 1
	var best := _weakest_in_row(units, side, prefer)
	if best < 0:
		best = _weakest_in_row(units, side, other)
	return best


## 同一排里挑当前血量最低的（集火最脆的），血量相同取最左。
static func _weakest_in_row(units: Array, side: int, row: int) -> int:
	var best := -1
	var best_hp := 1.0e20
	var best_col := 99
	for i in range(units.size()):
		var t: Dictionary = units[i]
		if not bool(t["alive"]):
			continue
		if int(t["side"]) == side or int(t["row"]) != row:
			continue
		var hp := float(t["hp"])
		var c := int(t["col"])
		if hp < best_hp or (hp == best_hp and c < best_col):
			best_hp = hp
			best_col = c
			best = i
	return best


static func _cleanup_dead(units: Array, events: Array) -> void:
	for i in range(units.size()):
		var u: Dictionary = units[i]
		if bool(u["alive"]) and float(u["hp"]) <= 0.0:
			u["alive"] = false
			events.append({
				"type": EV_DEATH, "src": i, "side": int(u["side"]),
				"name": str(u["name"]),
			})


static func _alive_count(units: Array, side: int) -> int:
	var n := 0
	for u in units:
		var d: Dictionary = u
		if int(d["side"]) == side and bool(d["alive"]):
			n += 1
	return n


## 0 = 玩家胜，1 = 敌方胜，-1 = 同归于尽。
static func _winner(units: Array) -> int:
	var p := _alive_count(units, 0)
	var e := _alive_count(units, 1)
	if p > 0 and e == 0:
		return 0
	if e > 0 and p == 0:
		return 1
	if p == 0 and e == 0:
		return -1
	# 30 回合打不完：比剩余血量百分比。
	return 0 if hp_ratio(units, 0) >= hp_ratio(units, 1) else 1


## 某一方存活单位的剩余血量百分比（用来判平局）。
static func hp_ratio(units: Array, side: int) -> float:
	var cur := 0.0
	var max_hp := 0.0
	for u in units:
		var d: Dictionary = u
		if int(d["side"]) != side or not bool(d["alive"]):
			continue
		cur += float(d["hp"])
		max_hp += float(d["max_hp"])
	if max_hp <= 0.0:
		return 0.0
	return cur / max_hp


## 敌方存活单位的总攻（失败时用来扣军心）。
static func enemy_alive_atk(units: Array, side: int = 1) -> float:
	var total := 0.0
	for u in units:
		var d: Dictionary = u
		if int(d["side"]) == side and bool(d["alive"]):
			total += float(d["atk"])
	return total


## 我方单位按造成伤害换 XP（只有打赢才有）。
static func award_xp(units: Array, columns: Array, winner: int) -> Array:
	var gained: Array = []
	if winner != 0:
		return gained
	for u in units:
		var d: Dictionary = u
		if int(d["side"]) != 0 or bool(d["summon"]):
			continue
		var ci := int(d["col_index"])
		if ci < 0 or ci >= columns.size():
			continue
		var col: Array = columns[ci]
		if col.is_empty():
			continue
		var head: Card = col[0]
		var xp := int(floor(float(d["dmg_done"]) / 10.0)) + 2
		if xp <= 0:
			continue
		head.xp += xp
		var lv := Spider.level_for_xp(head.xp)
		if lv != head.level:
			head.level = lv
		gained.append({"col": ci, "xp": xp, "level": head.level, "name": str(d["name"])})
	return gained
