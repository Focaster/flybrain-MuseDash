# v0.8（2026-12-21 晚）：真游戏时长修复 + 真游戏无脑基线

承接 [real_game.md](real_game.md) 的「long_ptick 不是结束时间，dur 恒为 0」。

## 1. 找到了什么字段

用 dnfile 读 `Il2CppAssemblies/Assembly-CSharp.dll` 里 `Il2CppGameLogic.MusicData` 的字段：
`tick, configData, isLongPressing, isLongPressEnd, longPressPTick, endIndex, dt, longPressNum,
showTick, ...`。给 mod 加了 `[EXTRA]` 日志后看到实际值：

- `isLongPressStart` 只在头、`isLongPressEnd` 只在尾。
- 高手 3★ 的 14 个 hold 组：段数 5/7/9(10)，跨度 **392 / 588 / 784 ms**；头的 `longPressCount` = 4/6/8 = 段数 − 1。
  一个 hold 就是「头 + 每 ~100 ms 一个刻度」，例如 8134 → 8526（392 ms）。
- rapid：`longPressCount` = **12 / 8 / 14**（每次不同）——不像时间，像「期望连打次数」。
- `long_ptick` ≈ 头 hit 秒 − 1.075（绝对时间，不是时长）；`showTick = hit − dt`，`dt` 是提前量。两个都与 duration 无关。

## 2. 修了什么

- `musedash-mod/ReadNotesMod/ReadNotesMod.cs`：note 消息加 `lp_start / lp_end / lp_cnt / dt`（值来自上面那些字段）。
- `musedash-mod/brain_adapter.py`：新增 `build_vis()`
  - 同 lane 的 `lp_start … lp_end` hold 子音符合成为**一条** hold：`hit = 头 tick`，`dur = 尾 tick − 头 tick`。
    组齐了再发（在 hit 前 ~1.4 s 到齐，而 ramp 从 hit−320 ms 才开始，来得及）。
  - hold / rapid 被第一次 `[JUDGE]` 之后不再立刻删（旧逻辑会删）——保留到 `hit + dur + 100`，否则
    持续刺激 / release 脉冲会被截断。
  - rapid：`dur = lp_cnt × 50 ms`。**这是推断**（不是直接读到的字段）：我们的连打刺激是 50 ms 周期
    20on/30off，`lp_cnt` 次正好覆盖；8→400、12→600、14→700 ms（日志已确认出现）。
  - boss 的 Mul 连打此时仍 fallback 到 tap 通道 —— v0.10 修了（见 boss_mul_fix.md）。
- 旧 `long_ptick→dur` 的猜法删除。

## 3. 验证（同一 decoder、同一首歌，只改 adapter）

### 3.1 第一局对照（v0.8）

| 难度 | v0.7（修之前） | v0.8（修之后） |
|---|---|---|
| **萌新 1★** | 3 局 80.88 / 88.24 / **90.59 % S**，最大连击 28，日志 144P/108G/6M | **91.18 % S**，最大连击 36，47470 分，日志 148P/111G/6M（265） |
| **高手 3★** | **85.00 % A**，最大连击 42，178P/75G/7M（260） | **90.00 % S**，最大连击 161，85425 分，198P/73G/2M（273） |

高手按 kind（Melon [JUDGE] 日志）：
hold 20P/43G/5M/17无 → 25P/41G/2M/17无；
rapid 1P/7G → 6P/2G；
boss 36P/7G/1M/8无 → 26P/21G/2M/3无（boss 反而掉了，噪声大，不比单类）。

### 3.2 修后重复 3 局（v0.9，2026-12-21 22:44–22:57）

**萌新 1★**（修前 3 局均值 86.57，范围 80.88–90.59）

| run | 准确率 | 评级 | 最大连击 | 得分 | 日志 P/G/M |
|---|---|---|---|---|---|
| 1 (v0.8 首局) | 91.18 % | S | 36 | 47470 | 148/111/6 (265) |
| 2 | 92.06 % | S | 51 | 51250 | 149/110/3 (262) |
| 3 | 87.94 % | A | 78 | 51150 | 140/121/2 (263) |
| **均值** | **90.39** | | | | |

**高手 3★**（修前只有 1 局 85.00）

| run | 准确率 | 评级 | 最大连击 | 得分 | 日志 P/G/M |
|---|---|---|---|---|---|
| 1 (v0.8 首局) | 90.00 % | S | 161 | 85425 | 198/73/2 (273) |
| 2 | 89.78 % | A | 90 | 81245 | 196/76/1 (273) |
| 3 | 88.48 % | A | 48 | 69230 | 195/72/7 (274) |
| **均值** | **89.42** | | | | |

修后萌新 3 局最低 87.94 也高于修前均值 86.57；高手 3 局 88.48–90.00（vs 修前 85.00）。
均值提升：萌新 +3.8，高手 +4.4（高手修前 n=1）。**提升不是一局运气**，但 n=3 仍不是显著性的检验。

## 4. 真游戏无脑基线（补强）

`brain_clone_loop.py --source=real --baseline=drive`，萌新 1★（adapter 已含上面的修复）：

- **准确率 97.35 %，评级 S，最大连击 64，得分 55060**；结算屏 121P/5G/7M；日志 163P/107G/2M（272 判定）。
- busy 仅 **0.5 ms/帧**（不用跑 166,700 个神经元）。
- 比脑在环同难度 3 局均值 90.39 % 高 ~7 个点（最好 92.06 也更高）—— 把 v0.6 克隆版的结果搬到了真游戏。

## 5. 仍然没解决 / 边界

- 一首歌、两个难度；修后各 3 局（v0.9），修前高手只有 1 局样本；n=3 没做显著性检验。
- rapid 的 `dur = lp_cnt × 50 ms` 是假设；hold 的 dur 来自子音符刻度（不是直接的 duration 字段）。
- 结算屏的 P/G/M 计数与 [JUDGE] 日志仍对不上（如萌新修后：屏 108/14/10=132 vs 日志 265）。
- 没做：真游戏重连+重训、判定窗口与克隆版核对。
- 原始日志/截图：`docs/evidence/real_game_20261221/`（`*_fixed_*`, `easy_nobrain_*`）与
  `docs/images/real_game_hard_fixed.png` 等。
