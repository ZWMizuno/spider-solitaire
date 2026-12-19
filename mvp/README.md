# MVP · 蜘蛛纸牌肉鸽（灰盒原型）

Godot 4.7.2 工程。跑通一条完整循环：**刷新商店 → 买牌接龙 → 买卡槽 / 专精 → 布阵 → 开打 → 下一波**。

游戏分成两个板块：**构筑系统**（牌桌主舞台，买牌把单位拼强）和**战斗系统**（2×4 布阵 + 自动战斗）。

美术资源目前是程序化生成的占位图，目的是验证机制而不是好看。

![构筑界面](screenshot.png)

![布阵与战斗回放](screenshot_battle.png)

> 上：构筑界面 —— 上面是 8 个卡槽（每个卡槽是一列 = 一个军团），下面是商店（5 张牌，价 = 牌面点数）。
> 下：布阵界面 —— 敌方阵容战前完全可见，下方 8 个阵位可拖拽换位，开打后按事件日志回放。

## 运行

```bash
# 编辑器
Godot_v4.7.2-stable_win64.exe --path mvp

# 直接跑
Godot_v4.7.2-stable_win64.exe --path mvp --resolution 1440x860
```

主场景：[`scenes/main.tscn`](scenes/main.tscn)

## 架构：五层，每层只做一件事

```
spider.gd        牌面规则      52 角色、13 档位阶、单位数值、容量、相邻技艺、等级表（无节点，可单测）
build.gd         构筑规则      卡槽价格、刷新费、牌价、接龙判定、纯血/专精倍率、里程碑（无节点，可单测）
battle.gd        战斗规则      单位构建、2×4 布阵、索敌、自动战斗、事件日志（无节点，可单测）
game_state.gd    对局状态      卡槽/列/商店/金币/军心/波次/布阵/敌方阵容 + 所有操作（无节点，可单测）
scenes/*.tscn    组件          每个组件自带脚本与信号，不知道彼此存在
main.gd          控制器        接信号 → 调 GameState → 把结果画回组件
```

规则和状态都**不依赖任何节点**，所以能脱离界面直接跑测试；界面组件也**不认识游戏状态**，只认"给我一份数据、我画出来"。

## 组件清单

| 场景 / 脚本 | 职责 | 对外信号 |
| --- | --- | --- |
| `scenes/main.tscn` / `scripts/main.gd` | 接线、刷新、自检模式 | — |
| `scenes/top_bar.tscn` / `scripts/top_bar.gd` | 4 个数值胶囊 + 5 个按钮 | `refresh/slot/bond/fight/reset_pressed` |
| `scenes/stat_chip.tscn` / `scripts/stat_chip.gd` | 图标 + 数值 | — |
| `scenes/column_view.tscn` / `scripts/column_view.gd` | **一个卡槽**：身份行、叠牌、立绘、承接拖拽 | `splice_requested` / `selected` |
| `scenes/card_view.tscn` / `scripts/card_view.gd` | 一张牌的贴图（缺图退回文字） | — |
| `scripts/shop_row.gd` | **商店**：5 张牌（代码构建，无场景文件） | — |
| `scripts/shop_card.gd` | **商店里的一张牌**：牌面 + 价格，可拖走 | — |
| `scenes/game_log.tscn` / `scripts/game_log.gd` | 日志（封顶 40 行、自动滚动） | — |
| `scripts/battle_view.gd` | **布阵界面 + 战斗回放**（代码构建，无场景文件） | `closed` / `battle_finished` |
| `scripts/battle_slot.gd` | **一个战场阵位**（画单位 + 承接拖拽） | `slot_dropped` |

## 场景树

在编辑器中打开 [`scenes/main.tscn`](scenes/main.tscn) 就能看到全部节点。

```
Main (Control)                          main.gd — 只接线和刷新
├── BG (TextureRect)                    桌布
└── Margin
    └── Root (VBox)
        ├── TopBar                      top_bar.tscn
        │   ├── GoldChip / WaveChip / MoraleChip / EnemyChip    stat_chip.tscn
        │   ├── TopSpacer
        │   └── RefreshBtn / SlotBtn / BondBtn / FightBtn / ResetBtn
        ├── Scroll
        │   └── Slots (HBoxContainer)
        │       └── Slot0 … Slot7       column_view.tscn —— 每个卡槽一列
        │           └── Frame
        │               ├── Head (身份) / Cards / Foot (战力) / Portrait (立绘区)
        ├── ShopRow                    shop_row.gd —— 商店（5 张牌，运行时生成）
        └── Log                        game_log.tscn
```

`Cards` 里的牌是 `card_view.tscn` 的实例（一列几张牌就有几个），这是唯一在运行时按数据生成的节点。

**布阵界面**（`battle_view.gd`）是在运行时叠加到 `Main` 上的全屏浮层，不在场景树里：上方是敌方阵容（只读），下方是我方 8 个阵位（可拖拽换位），底部是战斗日志与「开打 / 返回牌桌」。

## 操作

| 操作 | 说明 |
| --- | --- |
| 点「刷新商店」 | 花金币换 5 张新牌。刷新费 = 4 + 当前卡槽数；**没买走的牌刷新时作废** |
| 拖商店的牌到某一列 | **买下它**（付款 = 牌面点数），同时接到那列的下方。点数要恰好比尾牌小 1，跨花可以 |
| 拖商店的牌到空卡槽 | 开一个新列，这张牌成为列头 |
| 拖某一列的**尾牌**到另一列 | 搬家，**不花钱**（点必须小 1；专精列锁死花色，接不上） |
| 点「买卡槽」 | 花金币加一个人口：多一个卡槽 = 多一个能上场的军团 |
| 点一列再点「专精」 | 花金币把这列锁成同花路线，攻血 ×1.25 |
| 点「布阵·开战」 | 进入布阵界面：看清敌方阵容，拖拽换位，然后「开打」看自动战斗回放 |

> **没有储备区**：牌只有被拼进某一列时才付款。所以"买不起"和"接不上"都是硬约束——想留牌就得先有地方放。

## 已经实现的机制

- **身份 = 头牌**：每列只看最上面那张牌。**A ~ K 全部 13 个点数都能当头牌**，共 52 个具名角色（13 档位阶 × 4 家族），没有"无主列"了。
- **卡槽 = 人口**：初始 3 个，最多 8 个（= 战场阵位数）。买卡槽 = 多一个人口 = 多一个能上场的单位。
- **商店买牌**：刷新出 5 张，**价 = 牌面点数**，付款时机 = 拼接时机。便宜牌单卡效率高但只能当独苗列，贵牌贵但能撑起长列。
- **编制容量 = min(头牌等级 + 5, 头牌位阶点数)**：A 头最多 1 张，K 头最多 13 张。选头牌就是选这个军团有多大。
- **接龙只看点数**：跨花可接（同花列 = 纯血，更强且能触发里程碑）。
- **纯血 / 嵌合**：纯血列 ×1.15；混花列 ×0.85 且拿不到里程碑。
- **专精**（原誓约）：把"锁定花色路线"做成一个花金币能买断的动作，攻血 ×1.25。
- **里程碑**（原登神）：纯血列连张 3/5/8/13 自动触发，**列不离场**，改成永久加攻/加血/加速 + 一次性金币与军心上限奖励。
- **布阵**：2 行 × 4 列 = 8 阵位，敌方阵容战前完全可见，拖拽换位。
- **自动战斗**：回合制（上限 30 回合）。近战打敌方前排、远程打敌方后排，同排内集火最脆的；速度决定出手顺序；四个家族各有签名技（壁垒 / 狂怒 / 征召 / 诡计）。
- **军心是资源不是开关**：单次战败最多扣上限的 35%，连输三场才崩。

## 美术资源

`assets/` 里是一整套程序化生成的资源，可直接接入：

| 目录 | 内容 |
| --- | --- |
| `cards/` | 52 张卡面（320×448）+ 卡背，点数用真实扑克点位布局 |
| `characters/` | 12 张主帅纹章（J 剑 / Q 三尖冠 / K 五尖冠 + 十字），对应设计里的 12 位具名角色 |
| `portraits/` | 13 张人物立绘（1024×1024），显示在每列最下面，随头牌切换 |
| `badges/` | 4 个家族徽记 |
| `ui/` | 金币 / 军心 / 敌人 / 牌堆 / 登神 / 誓约 图标 |
| `backgrounds/` | 1920×1080 桌布 |

![资源预览](assets/preview.png)

重新生成：`python tools/gen_assets.py`。细节见 [assets/README.md](assets/README.md)。

> **立绘缺口**：角色池是 52 位，现有立绘只覆盖 J/Q/K 十二位 + 空列占位。A~10 的 40 位角色目前会退回纹章/文字兜底。完整需求见 [../docs/美术需求-人物立绘.md](../docs/美术需求-人物立绘.md)。
>
> 注意：卡面用的是**家族色**（♠蓝 ♥红 ♣绿 ♦紫），而运行时 `card.gd` 的 `tint()` 还是红/白两色。接贴图时把 `tint()` 换成家族色即可统一。

## 尚未实现

- 存档 / 元进度 / 图鉴
- 敌人多样性（当前敌人由波次公式生成，同波次角色随机）
- 圣物、每波三选一的构筑变量
- 真正的动画与音效
- "叠阶"（喂重复牌升级），这是 13 连里程碑在单局内可达的前提

## 自检

```bash
# 牌面规则单测（36 项）
godot --headless --path mvp --script res://tests/test_core.gd

# 构筑系统单测（138 项：定价 / 接龙 / 容量 / 纯血 / 里程碑 / 商店流程 / 12 波冒烟）
godot --headless --path mvp --script res://tests/test_build.gd

# 对局状态单测（26 项，开战 / 结算 / 军心 / 布阵）
godot --headless --path mvp --script res://tests/test_state.gd

# 战斗规则单测（247 项：52 角色 / 容量 / 布阵 / 索敌 / 召唤 / 经验）
godot --headless --path mvp --script res://tests/test_battle.gd

# 场景 / 组件 / 资源测试（128 项，并打印真实节点树）
godot --headless --path mvp --script res://tests/test_scene.gd

# 固定种子的自动演示：买牌 → 买卡槽 → 战斗后截图
godot --path mvp --resolution 1440x860 -- --demo

# 打开布阵界面 → 自动开打 → 截一张"打完"的图
godot --path mvp --resolution 1440x860 -- --battle

# 另外两种自检：--drag（列尾牌搬家）、--shopdrag（商店牌拖进卡槽 = 买牌）
```

> 五套测试合计 **575 条断言**，已在 Godot 4.7.2 上实跑通过（2026-12-11）。
> **改动数值后请重跑一遍**——`tools/balance_sim.py` 的结论依赖同一套规则。
> 新增 `class_name` 脚本后若报 `Identifier "Battle" not declared`，
> 先 `godot --headless --path mvp --import` 刷新脚本类缓存。

## 参数在哪

牌面数值在 [`scripts/spider.gd`](scripts/spider.gd) 顶部常量：
`MAX_LEN` / `CAP_BASE` / `CHIMERA_PEN` / `BOND_MULT` / `PURE_MULT` / `CRIT_BASE`，
以及 13 档数值表 `TIERS`、52 个角色名 `NAMES`、4 条家族签名技 `FAMILY_SKILLS`、12 条相邻技艺 `SKILLS`、等级累计 XP 表 `XP_TABLE`。

构筑数值在 [`scripts/build.gd`](scripts/build.gd)：`MAX_SLOTS` / `START_SLOTS` / `SHOP_SIZE` / `REFRESH_BASE` / `SLOT_PRICES` / `MILESTONE_STEPS`。

战斗侧常量在 [`scripts/battle.gd`](scripts/battle.gd)：`SLOTS` / `MAX_ROUNDS` / `CRIT_MULT` / `SUMMON_MAX`。

改这些不需要动界面代码；加卡槽只要在 `scenes/main.tscn` 的 `Slots` 下多实例化一个 `column_view.tscn`（同时改 `Build.MAX_SLOTS`）。新增一个点数＝加 4 张脸＋1 条位阶数值（`NAMES` 与 `TIERS`），不需要改 `Spider.HEAD_MIN_RANK`（它现在是 1，即任意点数都能当主帅）。
