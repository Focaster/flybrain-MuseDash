# v0.12 收尾验证（2026-12-21 23:28–23:39）

## 1. airborne 规则 A/B（高手 3★）

| 配置 | 局 | 准确率 | 均值 | dives |
|---|---|---|---|---|
| **with airborne**（v0.11 默认） | hard_airlock 87.61 % A；hard_airlock2 86.74 % A | **87.18** | 53 / 45 |
| **no airborne**（v0.10 默认，及 `--no-airborne` 局） | hard_bosmul 85.22 % A；hard_bosmul2 89.57 % A；hard_noair 88.48 % A | **87.76** | 0 |

带 airborne 反而略低 0.58（都在 ±2.5 的波动内）→ **没有可测的收益**。
按事先说好的标准「没用就回滚/默认关」：`--no-airborne` 改成 **`--airborne`（opt-in，默认关）**。
v0.11 的实现仍在，代码路径 `if real and args.airborne and not mash_on:`。`dives` 只在打开时才会 >0。

## 2. easy 在 v0.10 boss-mul 修复后补跑

`easy_airlock`（萌新 1★，airborne 默认开，dives=4）：

- **95.88 % S，最大连击 74，得分 55615**；结算屏 116 P / 12 G / 2 M；日志 157P/114G/0M（271）。
- **easy 的 BossMul2（idx 268）= 4（Perfect）**；修复前 easy_fixed2 / easy_fixed3 里它都是 1（MISS）。
- easy 之前（v0.9，boss-mul 未修）3 局 91.18 / 92.06 / 87.94（均 90.39）→ 95.88 是 easy 的新高。

## 3. 当前配置（v0.12 默认）的数字

- 高手 3★：85.22 / 89.57 / 88.48 → **均 87.76**（3 局，含 `--no-airborne` 对照局）
- 萌新 1★：95.88（1 局，含 dives=4）
- 配置 = v0.8 duration 修复 + v0.10 boss-mul 修复；airborne 默认关（`--airborne` 可开）。

## 4. 结论

- v0.11 airborne 规则**有实现但无收益 → 默认关**。
- v0.10 boss-mul 修复在 easy 也复现了：idx268 从 MISS → Perfect，easy 这局 95.88 % S。
- 数据文件：`hard_airlock2_*`, `hard_noair_*`, `easy_airlock_*`（本批新跑）、`results_v12.txt`；
  截图 `docs/images/real_game_hard_airlock2.png`, `real_game_hard_noair.png`, `real_game_easy_airlock.png`。
- 仍只一首歌两个难度；n 很小；没做判定窗口对比等。
