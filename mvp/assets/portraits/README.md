# 人物立绘

13 张已就位（12 位 J/Q/K 主帅 + 1 张空列占位），游戏会自动加载。每列最下面显示的就是这里对应头牌的那张。

> **v0.3 缺口**：角色池扩到 52 位（A~K × 四家族），A~10 的 40 位立绘还没画，
> 目前会退回 `characters/` 里的纹章或文字标签。完整提示词见 [docs/美术需求-人物立绘.md](../../docs/美术需求-人物立绘.md)。

规格与提示词手册见 **[docs/美术需求-人物立绘.md](../../docs/美术需求-人物立绘.md)**。

| 文件名 | 角色 | 家族 |
| --- | --- | --- |
| `spade_J.png` | 卫士 | ♠ 守序 |
| `spade_Q.png` | 军师 | ♠ 守序 |
| `spade_K.png` | 石王 | ♠ 守序 |
| `heart_J.png` | 斗士 | ♥ 狂战 |
| `heart_Q.png` | 舞姬 | ♥ 狂战 |
| `heart_K.png` | 血王 | ♥ 狂战 |
| `club_J.png` | 巫祝 | ♣ 召唤 |
| `club_Q.png` | 先知 | ♣ 召唤 |
| `club_K.png` | 祭王 | ♣ 召唤 |
| `diamond_J.png` | 刺客 | ♦ 诡术 |
| `diamond_Q.png` | 影姬 | ♦ 诡术 |
| `diamond_K.png` | 诡王 | ♦ 诡术 |
| `unknown.png` | 空列占位 | — |

## 加载规则

`column_view.gd` 的查找顺序（先命中者胜）：

1. `res://assets/portraits/{花色}_{位阶}.png` ← 就是这里的文件
2. `res://assets/characters/{花色}_{位阶}.png` ← 纹章兜底
3. 都没有 → 空框

新换图后重跑一次导入即可：

```bash
godot --headless --path mvp --import
```

## 已知待优化

这批图的 alpha 通道是 ~221 而不是 255，叠在深色面板上会损失约 13% 亮度。如果要更亮，导出时把 alpha 拉满到 255 即可；或者在 `column_view.gd` 里给 `Art` 加一层叠加补偿。
