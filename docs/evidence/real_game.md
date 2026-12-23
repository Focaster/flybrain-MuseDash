# 真游戏补测（v0.7，2026-12-21）：复跑 ×3、真游戏消融 ×3、hold/rapid/boss

承接 [controls.md](controls.md)。这次把真 Muse Dash 的复跑、消融、特殊音符一次补齐。
游戏：Steam Muse Dash 6.9.0 + MelonLoader + ReadNotesMod（`musedash-mod`）；
曲目：**Heart Message feat. Aoi Tokimori**。输入仍是 `brain_adapter.py` → `brain_clone_loop.py --source=real`。

流程：vgamepad 在难度面板按 A 开曲（`--trigger`），一局判定约 **119 s** 结束
（[CHART] 到最后一个 [JUDGE] 的时长；之前说的「190.7 秒」是从 chart 到 stage_end 的墙钟，含结算屏停留）。
每局 [JUDGE] 计数来自 MelonLoader `Latest.log`，按 [CHART] 行切窗统计
（result 4 = Perfect，3 = Great，1 = Miss）。

## 1. 萌新（1★）复跑 3 局：全部通关

| run | 准确率（结算屏） | 评级 | 得分 | 最大连击 | 结算屏 P/G/M | 日志判定：P / G / M（总数） |
|---|---|---|---|---|---|---|
| 1 | 80.88 % | A | 39695 | 17 | 97 / 15 / 21 | 130 / 72 / 15（217） |
| 2 | 88.24 % | A | 43240 | 26 | 102 / 20 / 11 | 140 / 110 / 6（256） |
| 3 | 90.59 % | **S** | 44440 | 28 | 102 / 20 / 11 | 144 / 108 / 6（258） |

加上 12-19 那局（144 P / 94 G / 6 M），真游戏先后 4 局都通关。三局对照：同一难度、同一 decoder、同一阈值，仅大脑泊松噪声与时机不同。
截图：`docs/images/real_game_easy_run1.png` … `run3.png`；原始日志：`docs/evidence/real_game_20261221/`。

⚠️ 结算屏的 P/G/M 与 [JUDGE] 日志对不上：结算屏三局都是 133 个（run2 与 run3 甚至同为 102/20/11），
但准确率/得分不同，而日志 217→256→258 与准确率同向。**我们也不知道结算屏这个计数怎么来的**；
本文的准确率/评级/得分/最大连击取结算屏截图，判定分布取 [JUDGE] 日志。

## 2. 真游戏消融（同为 Heart Message 萌新）

| 条件 | 做了什么 | 结果 |
|---|---|---|
| **swap** | 左右刺激通道对调（`--ablation=swap`） | **准确率 26.76 %，评级 D，得分 10020，最大连击 3**；走完全曲到结算屏；日志 83 判定（42P/19G/22M） |
| **randdecoder** | 解码器权重随机初始化（`--ablation=randdecoder`） | 中途「失败」屏；日志 96 判定（20P/51G/25M），presses 2765（乱按） |
| **rewire** | 随机目标置换的脑 + 原解码器（`--ablation=rewire`） | 中途「失败」屏；**0 次按键**，28 判定（18P/10M），最后判定在开曲后 ~38 s |

方向与克隆版消融一致；区别是 swap 在真游戏里是「打完出 D 结算」而不是 HP 归零的失败屏。

## 3. 4.4 hold / rapid / boss：Heart Message **高手（3★）** 一局

在难度面板按 → 从 萌新 切到 高手；同一首曲子的 3★ 谱面，**258 个可按键音符**：

| kind | 条数 |
|---|---:|
| hold | 85 |
| rapid | 8 |
| boss | 52 |
| tap | 113 |
| 合计 | 258 |

（kind 统计来自 adapter 新增的逐条日志，完整日志见 `docs/evidence/real_game_20261221/adapter_hard.txt`。）

**成绩：准确率 85.00 %，评级 A，最大连击 42，得分 64410，最高分 94710**；
结算屏 152 P / 35 G / 15 M；日志 260 判定（178 P / 75 G / 7 M），全曲 119 s 走完。截图 `docs/images/real_game_hard.png`。

### 这次真游戏暴露的编码问题（未修，如实记）

- `brain_adapter.py` 原来想用 `long_ptick` 推 hold/rapid 时长：
  `dur = (long_ptick - hit_ms/1000)*1000`，条件是 `long_ptick > hit_ms/1000`。
- 实际 `long_ptick` **不是结束时间**：萌新里 hold 的值是 39.215686…（÷100 = 0.392 s ≈ 153 BPM 的一拍），
  高手里是 7.0588235…（≈ 850 BPM 的一拍）。条件永远不成立 → **93 个 hold/rapid 的 dur 全是 0**。
- 后果：hold 在游戏数据里本来就是一串相隔 100 ms 的子音符；每个 dur=0 的 hold 仍会给出一次 −320..0 ms 斜坡，
  于是 hold 组被连续斜坡大致「续」住了（所以能打）。**rapid 只有命中时的一次斜坡，没有 20on/30off 的连打持续刺激**。
  `boss` 类型在 `drive_channels` 里 fallback 到 tap 通道（训练谱面也没有 boss）。
- 所以：这局 85.00 % 是「按当前实现」的结果；**并没有验证按训练口径的 hold 持续 / rapid 连打 / release 脉冲**。
  修 `long_ptick` 的时长解释（或从连续子音符聚合成一段）是下一步工作。

## 4. 结论 / 边界

- 真游戏复跑 3/3 通关（80.88 / 88.24 / 90.59），高手 3★ 也通关 85.00；不再是一局孤证。
- 真游戏消融（swap / randdecoder / rewire）全部远低于正常局（swap D 26.76%，另两个中途失败），与克隆版一致。
- 更正早先 README 的说法：**萌新 谱面也有 hold 和 rapid**，不是「只有 tap」；`long_ptick` 判时长这条路径也不是没遇到，而是遇到后算出了 0。
- 仍是 1 首歌、2 个难度；判定窗口未与克隆版核对；特殊音符的时长编码未按训练口径验证（见上）。
