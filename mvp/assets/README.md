# 美术资源（程序化生成）

这里所有图都是 `tools/gen_assets.py` 用 Pillow 画出来的，**没有任何外部素材**，可随时重新生成或改参数重出。

放在 `mvp/assets/` 而不是仓库根目录，是因为 Godot 只导入项目目录（`res://`）内的文件 —— 根目录的素材引擎看不见。

## 目录

```
assets/
├── cards/          52 张卡面 + back.png（320×448）
├── characters/     12 张主帅纹章：J/Q/K × 4 家族（512×512，透明底）
├── portraits/      13 张人物立绘：显示在每列最下面（1024×1024，见 docs/美术需求-人物立绘.md）
├── badges/         4 个家族徽记（256×256）
├── ui/             6 个图标（128×128）
├── backgrounds/    table.png 桌布（1920×1080）
├── manifest.json   路径与数值映射
└── preview.png     全部资源预览（不参与游戏）
```

> `characters/`（纹章）和 `portraits/`（立绘）是两套东西：纹章画在卡面中央，立绘显示在**每一列最下面**。立绘缺失时，列底部会自动退回用纹章顶上。

## 命名

| 类型 | 规则 | 例子 |
| --- | --- | --- |
| 卡面 | `cards/{suit}_{rank}.png`，suit ∈ `spade/heart/club/diamond`，rank ∈ `A,2..10,J,Q,K` | `cards/heart_Q.png` |
| 卡背 | `cards/back.png` | |
| 纹章 | `characters/{suit}_{J|Q|K}.png` | `characters/spade_K.png` |
| 徽记 | `badges/{suit}.png` | `badges/club.png` |
| 图标 | `ui/{coin,morale,enemy,deck,ascend,bond}.png` | `ui/coin.png` |
| 桌布 | `backgrounds/table.png` | |

## 视觉语言

深色石板 + 金色描边 + 家族色点缀。家族色是四个花色各自的身份色，同时也对应设计文档里的「家族」：

| 花色 | 家族 | RGB | 颜色 |
| --- | --- | --- | --- |
| ♠ spade | 守序 | `#568CD2` | 钢蓝 |
| ♥ heart | 狂战 | `#C84E4E` | 猩红 |
| ♣ club | 召唤 | `#3EA57A` | 翠绿 |
| ♦ diamond | 诡术 | `#966AD6` | 紫罗兰 |

位阶纹章用三种剪影区分，扫一眼就能分辨：

- **J** 剑（护手在剑身下方）
- **Q** 三尖冠
- **K** 五尖冠 + 十字

## 重新生成

```bash
python tools/gen_assets.py
```

改配色改 `SUIT_RGB`，改尺寸改 `CARD_W/CARD_H`，改卡面画法改 `draw_card()`。生成完会自动刷新 `preview.png`。

生成后在 Godot 里重新导入一次即可：

```bash
godot --headless --path mvp --import
```

## 在 Godot 里用

```gdscript
var tex := load("res://assets/cards/spade_K.png") as Texture2D
var crest := load("res://assets/characters/spade_K.png") as Texture2D
```

## 接入状态

| 资源 | 是否已进游戏 |
| --- | --- |
| `cards/` | ✅ 列内叠牌、待选区、拖拽预览都用上了 |
| `portraits/` | ✅ 每列最下面按头牌显示 |
| `ui/` | ✅ coin / morale / enemy 进顶栏，deck / bond / ascend 进按钮，trash 进弃牌区（共 7 个） |
| `backgrounds/` | ✅ 作为全屏桌布（KEEP_ASPECT_COVERED） |
| `characters/` | ⚠️ 仅作立绘缺失时的兜底；卡面里的纹章是画在贴图里的，不读这个目录 |
| `badges/` | ❌ 未使用（家族色目前靠列边框体现） |
