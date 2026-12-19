# Spider Solitaire Roguelike（工作标题）

以**蜘蛛纸牌机制**为核心的卡牌肉鸽。v0.4 起游戏分成两个板块：**构筑系统**（买牌接龙，把单位拼强）和**战斗系统**（布阵 + 自动战斗）。

当前状态：**MVP 可玩**（Godot 4.7.2，v0.4「构筑系统」）。

![MVP 截图](mvp/screenshot.png)

## 目录

```
mvp/          Godot 4.7.2 工程（可玩原型）
  scenes/     主场景 + 5 个组件场景（top_bar / column_view / card_view / game_log / stat_chip）
  scripts/    spider.gd 牌面规则 · build.gd 构筑规则 · battle.gd 战斗规则 · game_state.gd 对局状态 · main.gd 控制器 · 各组件脚本
  assets/     美术资源：52 卡面 + 12 主帅纹章 + 13 立绘 + 徽记 + 图标 + 桌布
  tests/      牌面 / 构筑 / 状态 / 战斗 / 场景 五套单测
docs/         设计文档
  GDD-核心机制.md    身份语法、承诺结构、规则条款
  GDD-战斗系统.md    v0.4 双板块设计：构筑（卡槽 / 商店 / 接龙 / 里程碑）与战斗（布阵 / 自动战斗 / 结算）
  平衡骨架.md        公式与可调参数
  美术需求-人物立绘.md  53 张立绘的提示词手册
diagrams/     正式图解（PNG + 合集 PDF）
tools/        设计辅助脚本（图解渲染、美术资源生成、平衡模拟器）
```

## 五条设计主线

1. **身份不挂在"排列图案"上，挂在"头牌"上** —— 只看每列最上面那一张牌，就知道这是谁。v0.3 起 13 个点数全部可当头牌，角色池从 12 扩到 **52**。
2. **成长不挂在"列"上，挂在"牌"上** —— 拆列不会丢等级，所以怎么揉都不心疼。
3. **构筑是"买 + 拼"，不是"发 + 捡"**（v0.4）—— 牌要花钱买（价 = 牌面点数），拼进某一列才算成交；**没有储备区**，想留牌得先有地方放。代价是丢掉了蜘蛛纸牌"翻牌未知"的手感，换来的是长列从运气变成规划。
4. **卡槽就是人口** —— 买一个卡槽 = 多一个能上场的军团；卡槽上限 8，正好等于战场阵位数。
5. **战斗是排兵布阵，不是算术** —— 战场 2 行 × 4 列 = 8 槽位，敌方阵容战前全可见，站位决定谁承伤、谁输出。

## 跑起来

```bash
Godot_v4.7.2-stable_win64.exe --path mvp
```

操作与实现范围见 [mvp/README.md](mvp/README.md)，设计依据见 [docs/README.md](docs/README.md)。

## 当前这一版在做什么

- **构筑系统**：商店刷新出 5 张牌，牌价 = 牌面点数；把牌拖到某一列下方就算买下并接龙（点数恰好小 1，跨花可接）。列的牌位容量 = `min(头牌等级+5, 头牌位阶点数)`，A 头最多 1 张、K 头最多 13 张——**选头牌就是选体型**。
- **卡槽即人口**：初始 3 个，最多 8 个（= 阵位数），花金币买。买卡槽就是多一个能上场的单位。
- **纯血与里程碑**：同花列 ×1.15 攻血，连张 3/5/8/13 自动触发**永久强化**（列不离场），并给一次性金币与军心上限奖励。
- **战斗系统**：开战前布阵（4 前排 + 4 后排），拖拽换位。近战打敌方前排、远程打敌方后排，同排内集火最脆的——敌方前排是你的墙。回合制，30 回合上限，四个家族各有签名技。

## 验证状态（重要）

本机装有 **Godot 4.7.2**（`D:\Godot_engine\godot.cmd`），v0.4 的代码**已经跑过真实引擎**：

```bash
godot --headless --path mvp --script res://tests/test_core.gd     # 36 条断言（牌面规则）
godot --headless --path mvp --script res://tests/test_build.gd    # 138 条断言（构筑系统）
godot --headless --path mvp --script res://tests/test_state.gd    # 26 条断言（对局状态）
godot --headless --path mvp --script res://tests/test_battle.gd   # 247 条断言（战斗规则）
godot --headless --path mvp --script res://tests/test_scene.gd    # 128 条断言（场景与组件）
```

五套测试合计 **575 条断言全部通过**（2026-12-11 实跑）。界面自检：

```bash
godot --path mvp --resolution 1440x860 -- --demo      # 构筑界面 + 截图
godot --path mvp --resolution 1440x860 -- --battle    # 布阵界面 + 自动开打回放 + 截图
godot --path mvp --resolution 1440x860 -- --shopdrag  # 商店牌拖进卡槽（= 买牌）
godot --path mvp --resolution 1440x860 -- --drag      # 列尾牌搬家
```

> 新增 `class_name` 脚本后如果 `--headless` 报 `Identifier "Battle" not declared`，
> 先跑一次 `godot --headless --path mvp --import` 刷新脚本类缓存。

平衡数字由 `tools/balance_sim.py`（Python 复刻模拟器）产出，报告见 `tools/balance_report.md`。
它逐条镜像 GDScript 规则，`--selftest` 交叉校验同一批期望值，并与真实引擎做过对照。
