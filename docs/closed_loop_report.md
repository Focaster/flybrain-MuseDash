# 果蝇全脑闭环打音游：报告（2026-12-19）

> **阶段快照：v0.1–v0.5。** 之后 v0.6 的对照实验（无脑基线 85.9%、重连后重训也 85.9%）推翻了
> 本报告里「消融失败 → 接线是必要的」这一推论；v0.7–v0.12 又做了真游戏复跑/消融和三个 bug 的修复。
> 当前结论见 [README](../README.md)、[story.md](story.md) 与 [evidence/](evidence/)。

## 1. 一句话

固定连接组的果蝇全脑模型（MaleCNS，166,700 神经元、25.6M 连接）通过一个**训练出来的动作解码器**
驱动两条轨道的音游：在克隆版 Godot 游戏里连续 4 局通关（accuracy 74.6–81.7%），
7 种破坏对照全部失败（0–36%）。连接组本身没有被训练，训练的是输入编码与读出头。

## 2. 管线

```
游戏（克隆版 Godot / 真游戏 mod）
  ├─ 每帧状态：{"t": ms, "notes":[{id,lane,kind,hit_at,duration,hits}]}
  ▼
大脑客户端 brain_clone_loop.py
  ├─ 输入编码：每侧 ALPN 343 个神经元分成 4 组（tap / hold / rapid / release）
  │    tap: -320..0 ms 斜坡；hold: 持续到 end-100 ms；rapid: 20 ms 开/30 ms 关 脉冲
  │    hold 结束前 100 ms 在 release 组给脉冲（补偿网络 ~100 ms 响应延迟）
  ├─ 大脑：brain.py（MaleCNS，LIF，dt=2 ms，8/8/9 步进 ≈ 60 Hz），dt 与游戏时钟对齐
  ├─ 读出头（训练得到）：DN 活动 PCA(128) → 16 帧窗口 + 8 个短时差 (3072 维)
  │    → MLP(128) → 3 个输出：ground / air / mash
  │    （行为克隆：规则 bot 的按键作标签；训练只用 4 张随机谱面，tutorial 从未参与）
  ├─ 后处理：2 帧平滑；滞回 按下 0.3 / 松开 0.2；双押对齐（最多延迟 air 2 帧）；
  │    mash 头 → 50 ms 节奏（20 ms 按下 / 30 ms 松开）的连打
  ▼
  └─ 立即回传 {"events":[{lane, action}]}
```

为什么需要“类型编码”：最初的真游戏版本只按轨道刺激 ALPN，长按/连打和 tap 的输入**完全一样**，
任何解码器都不可能区分。探针实验显示换 ALPN 子群后 DN 活动能 100% 线性解码类型，
因此把类型编进输入通道。

## 3. 闭环结果（克隆版，tutorial 谱面，74 个非陷阱音符）

最终设置（阈值 0.3/0.3、松开 0.2、双押对齐）：

| 局 | 结果 | accuracy | Perfect | Great | Miss | HP |
|---|---|---|---|---|---|---|
| 1 | 通关 | 76.1% | 48 | 14 | 14 | 24.8 |
| 2 | 通关 | 78.8% | 53 | 11 | 13 | 25.2 |
| 3 | 通关 | 81.7% | 58 | 7 | 12 | 32.0 |
| 4 | 通关 | 74.6% | 47 | 16 | 15 | 4.0 |

连打 4 段中多数 24/24（少数 23/24）。剩下的 miss 主要是 tap 漏按（模型概率低或双押被滞空拦截）。

## 4. 消融（每种条件独立跑 2 局，正常 4 局）

| 条件 | 说明 | 结果 |
|---|---|---|
| 正常 | 真实连接组 + 训练好的解码器 | 74.6 / 78.8 / 81.7 / 76.1 %，全部通关 |
| swap | 左右 ALPN 刺激通道对调 | 27.8 / 33.6 %，失败 |
| rewire (perm) | 随机置换边目标（保留 out-degree 与权重多重集） | 0 / 0 %，失败 |
| rewire_swap | 度数保持双交换重连（保留 in/out degree 与每条边权重） | 14.2 / 18.5 %，失败 |
| randdecoder | 解码器权重随机初始化 | 25.2 / 25.2 %，失败 |
| silence | 解码器输入 DN 计数清零 | 0 / 0 %，失败 |
| shuf_time | 用最近 120 帧里随机一帧替代当前 DN 活动 | 32.7 / 19.5 %，失败 |
| swap_out | 解码器 ground/air 输出对调 | 36.0 / 25.2 %，失败 |

注意：rewire / silence 的 0 分是“没有按键”导致的失败（网络被打乱或没有信号）；
swap、randdecoder、swap_out、shuf_time 保留了活动/解码器但破坏了对齐，更接近“同样的输出通道，错的内容”。

## 5. 诚实边界

- 真 Muse Dash 只为 **1 局**（Heart Message 萌新）跑通了闭环（见第 6 节）；其余结论来自克隆版。
- 解码器从未见过 tutorial 谱面（只用 4 张随机谱面训练），但阈值与双押对齐参数是在
  tutorial 的一条闭环 trace 上调的（轻微测试集使用）。
- 训练标签来自规则 bot（行为克隆）；连接组冻结，“学会”的是读出层与编码，不是果蝇的突触。
- 克隆版与真游戏不一致（缺蓝色触碰音符、齿轮语义不同、判定窗口/血量/计分为自制）。
- 消融每条件只有 2 局；随机种子固定（大脑 Poisson 噪声每次运行不同，有随机性）。

## 6. 真游戏（Muse Dash）闭环：Heart Message 萌新 通关（2026-12-19 19:16–19:19）

- 导航：游戏在前台时鼠标注入不可用（`SetCursorPos` 返回 0），CUA 的 `systemInput` 也是 false。
  改用**虚拟 Xbox 手柄（vgamepad）**：游戏里选好难度（萌新）后按 A 开局；adapter 的
  `--trigger=<file>` 在 brain 客户端连上后用同一块虚拟手柄按一次 A。
- adapter 改动（`musedash-mod/brain_adapter.py`）：
  - 过滤 `cfg_type=7` / Music（蓝色触碰音符，这次 41 个）——它们自动收集，不应让大脑按；
  - 在见到新的 `chart` 事件之前忽略残留的 note/judge/stage_end（上局队列）；
  - 持续音符过命中点后仍留在可见列表，用 `long_ptick` 推时长；
  - 状态流间隔 16 ms → 12 ms（实测 60.8 fps）。
- 结果（MelonLoader 日志）：19:16:01 chart → 19:19:19 stage_end，约 **190.7 秒**；
  244 个判定 = **144 Perfect / 94 Great / 6 Miss**，HP 未归零 → **通关**。
  大脑客户端 60.8 fps、busy ≈ 12.6 ms/帧；adapter：notes=238、judged=240、
  music_skipped=41、brain_events=1746、presses=873。
- 画面证据：`musedash-mod/real_game14.png`（93 s：9315 分、17 连击、PERFECT）、
  `real_game15.png`（约 190 s：38580 分、19 连击、HP 300/300、FEVER）。
- 之前第一次真游戏尝试（约 35.8 s 失败）的原因：蓝色 Music 音符被当成要按的 tap 送进大脑；
  adapter 状态流只跑到 ~48 Hz；并且收到了上局残留的 stage_end 导致 adapter 提前退出。
- 局限：**只跑了 1 局**；真游戏判定窗口/计分未与克隆版核对；解码器仍是克隆版随机谱面训练的。
  （12-21 更正：这首歌也有 hold/rapid 音符，12-19 时“全是 cfg 1 的 tap”的说法是错的；
  另：这里的“190.7 秒”是 chart→stage_end 的墙钟，判定在 ~119 s 就结束了。见第 9 节。）
  通关画面（结算屏）当时没有截到。

## 7. 文件

| 文件 | 说明 |
|---|---|
| `brain/malecns/brain.py` | MaleCNS 包装；新增 `rewire_seed / rewire_mode` 对照参数 |
| `brain/malecns/train_decoder.py` | 60 Hz 训练、类型编码、mash 头、hold 提前 100 ms |
| `brain/malecns/brain_clone_loop.py` | 闭环客户端（clone / real / ablation） |
| `brain/malecns/decoder_artifacts.npz` / `decoder_model.pt` | 最终模型 |
| `brain/malecns/probe_types.py` / `probe_dynamics.py` | 表示探针 / 持续-反复响应测量 |
| `brain/malecns/ablation_results.txt` | 消融数值存档 |
| `musedash-mod/brain_adapter.py` | 真游戏 adapter（已跑通 1 局） |
| `clone/scripts/game.gd` | headless 的 JUDGE/EVENT 调试日志 |

## 8. 补充对照（v0.6，2026-12-21）：无脑基线 & 重训对照

- **无脑强基线**（`brain/tools/no_brain_baseline.py`）：只看 8 个刺激通道（不经过脑），
  同窗口 / MLP / 标签 / 训练设置。离线 tutorial **70 P / 4 G / 0 M**（脑 decoder 62 / 7 / 5）；
  闭环 **85.9% × 3**（67 P / 0 G / 11 M，HP 32.4，全部通关），比完好脑 74.6–81.7% 更好。
- **重连后重训**（`train_decoder.py --rewire`；`--ablation=rewire --decoder-tag=rewire`）：
  离线 62 P / 8 G / 4 M；闭环 **85.9% × 3**。对照：重连 + 原 decoder 0%。
- 解读：不重训消融只证明解码器与这个脑的配对；重训后恢复 + 无脑基线更好 →
  **不能说这个连接组是必要/不可替代的**。详见 `docs/evidence/controls.md` 与 `docs/evidence/`。

## 9. 真游戏补测（v0.7，2026-12-21）：复跑、消融、hold/rapid/boss

- **萌新复跑 3 局全部通关**（结算屏）：**80.88% A / 88.24% A / 90.59% S**（得分 39695 / 43240 / 44440）；
  加上 12-19 那局共 4 局。每局 ~119 s 判定（不是 190.7 s）。
- **真游戏消融**：swap 26.76% D（走完全曲）、randdecoder 中途失败、rewire 中途失败（0 按键）。
- **高手（3★）一局**：**85.00% A**，258 音符（hold 85 / rapid 8 / boss 52 / tap 113）→ 三类都出现过并通关。
- ⚠️ `long_ptick` 不是结束时间 → `_dur` 恒为 0：hold 靠 100 ms 子音符的斜坡撑住，rapid 没有持续连打刺激，
  boss 走 tap 通道。特殊音符覆盖到了，但**没有按训练口径验证**。
- 完整数据与文件见 `docs/evidence/real_game.md`，原始日志 `docs/evidence/real_game_20261221/`。
