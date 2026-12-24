# v1.1–v1.2 学习尝试：KC→MBON 三因子可塑性（2026-12-23–24）

状态：`learning` 分支（基于 v1.0 `bd4b285`）已推送 GitHub；v1.1 = `817a7fe`，v1.2 追加 30 局曲线与探索/RPE。结论是**负面的**：
三因子规则确实按 eligibility 改了 KC→MBON 权重（Stage 1），但没能在游戏里学会
（Stage 2，swap 反向任务与正常任务都没有超过基线）。所以 v1.0 的事实没有变：

> 后续：v1.3 复现见 [replication_v13.md](replication_v13.md)；v1.4 Stage1.5 离线读出见
> [stage1_readout.md](stage1_readout.md)（配对后 MBON 状态比对照更可分，但不是游戏学习）。
>
> v1.5 Stage1.6 把同一批 probe 的 1,314 维 DN 向量拿去读出：paired 不优于对照（阴性），
> 详见 [stage1_dn_readout.md](stage1_dn_readout.md)。
>
> v1.6 换靶点到 MBON→DN（151 条边）、做单 DN 扫描与单通道最小闭环：全部阴性，学习线暂停，
> 详见 [stage1_mbon_dn_readout.md](stage1_mbon_dn_readout.md)。

> 连接组在 v1.0/v1.1 的默认配置里冻结；本次实验**不是**「果蝇学会了打游戏」。

## 0. 一句话结果

| 组（clone tutorial，77 notes） | 局数 | accuracy 均值 ± sd（%） | 逐局 | 通关 |
|---|---|---|---|---|
| swap 反向输入，无塑性 | 6 | 29.58 ± 5.45 | 22.4 / 36.0 / 23.8 / 33.6 / 29.6 / 32.1 | 0/6 |
| swap 反向输入 + 三因子塑性 | 6 | 31.72 ± 3.39 | 36.0 / 33.3 / 29.1 / 26.5 / 32.1 / 33.3 | 0/6 |
| swap 反向输入 + 随机 DA 对照 | 3 | 33.0 ± 0.52 | 33.3 / 33.3 / 32.4 | 0/3 |
| 正常输入 + 三因子塑性 | 3 | 74.6 ± 5.31 | 68.9 / 79.4 / 75.5 | 1/3 |
| 正常输入，无塑性 | v1.0 历史 4 局 + 本次 1 局 | — | v1.0 74.6 / 78.8 / 81.7 / 76.1；本次 79.0 | 5/5 |
| **v1.2 swap 30 局接续** | 30 | 30.66 ± 4.28 | 见第 5 节 | 0/30 |
| **v1.2 + 探索噪声 σ=0.1 + RPE** | 30 | 30.78 ± 3.33 | 见第 5 节 | 0/30 |

- swap + 塑性的 6 局里**每一局都是 16 Miss、max combo 2、HP 0**；和 6 局 swap 基线在同一个范围（只高 2.14 个点，
  而基线 sd 5.45、塑性 sd 3.39 → 不是可声称的改善）。
- 正常输入 + 塑性的 3 局里有 2 局失败；v1.0 的无塑性正常 4 局全 cleared → 也没有看到「越练越好」。
- 试验记录：[stage1_conditioning.json](learning/stage1_conditioning.json) · [stage1_conditioning.log](learning/stage1_conditioning.log) ·
  [results_stage2.txt](learning/results_stage2.txt) · 原始日志 `learning/stage2/<run>/`（已把本机绝对路径脱敏成 `<learning>/`）。

## 1. 机制：只加在真实存在的 KC→MBON 边上

`brain/malecns/brain.py` 新增可选参数（默认全部关，旧实验不受影响）：

- 可塑边：`Kenyon_Cell → MBON`，在 `min_synapses=5` 的图上 **33,496 条**（总非零边 6,242,118）。
  选择方式：CSR 是 (post, pre)，`row∈MBON & col∈KC`。第一次弄反得到 262 条 MBON→KC，已更正。
- eligibility（逐 2 ms 子步、在每次 `Brain.step` 内）：
  `e ← trace_decay · e + spike_pre · spike_post`（`trace_decay=0.99`）
- 权重更新（收到标量 DA 时，`reward(da)`）：
  `w[i] += eta · da · e[i]`，`eta=0.01`。
- 每个可塑权重的硬钳位 `[0.05·w0, 4·w0]`（防止变号/跑飞）。**测试抓到过** 高级索引副本上的
  `clamp_()` 写不回原张量；现在是 `vals[idx] = vals[idx].clamp(...)`，并有针对上下界的回归测试。
- DA 映射（`brain_clone_loop.py`，只接受 clone 的 feedback；`--plasticity` 与 `--source=real`/`--baseline` 互斥）：
  - `judge`：Perfect +1，Great 0，Miss −1
  - `rapid_end`：`complete` +0.5，否则 −0.5（单个 rapid 的逐 hit 只有 partial credit）
  - `--random-reward`：每个事件用固定 seed 的 RNG 在 `{+1, 0, −1}` 里随机抽 DA（对照）
- 快照：`--plastic-load` / `--plastic-save` 读写 33,496 个值并核对 pre 索引顺序。每次 `reward` 后权重仍受夹紧。

## 2. Stage 1：隔离的「条件反射」测试（没有游戏）

脚本：`brain/malecns/stage1_conditioning.py`。`--seeds 0 1 2 --trials 20 --eta .01 --decay .99`。

- CS = **左侧 tap ALPN 组（86 个神经元）340 Hz × 100 步（200 ms）**；先 3 次习惯化，再 5 次 CS-only probe
  测 MBON / DN spike 总数（取均值）；训练后同样 5 次 probe。
- 三种模式都做 20 次 trial，trial 间隔 600 ms：
  - `paired`：CS 结束后立即 `reward(+1)`；
  - `cs_only`：只有 CS，没有 DA；
  - `unpaired`：CS 结束后先过 **250 步（500 ms）**，再 `reward(+1)`，再 50 步。
- probe 不发 DA，所以 probe 不会改权重。

| 模式（3 seeds） | MBON spike 改变均值（%） | 逐 seed | \|Δw\|₁ 均值 | 改动的边（逐 seed） |
|---|---:|---|---:|---|
| paired | **+0.63 ± 1.28** | +1.46 / +1.28 / −0.84 | **10,248** | 20069 / 20422 / 21463 |
| cs_only | −1.30 ± 1.28 | −1.12 / −0.12 / −2.65 | **0** | 0 / 0 / 0 |
| unpaired | +0.06 ± 1.32 | +1.12 / +0.48 / −1.43 | **3,979** | 20069 / 20431 / 21372 |

> **v1.3 更新（2026-12-24）**：把 Stage1 扩到 30 seeds 后，paired +1.67 ± 1.01 %，
> cs_only −0.31 %，unpaired +0.72 %；paired−cs_only = +1.99 pp（95% CI 1.57–2.40，
> p 1.1×10⁻¹⁰）。**所以下面“行为侧不显著”只适用于 v1.1 的 3-seed 样本**；
> 30 seeds 的配对效应是统计显著的（但幅度很小）。详见 [replication_v13.md](replication_v13.md) 第 4 节。

读法（诚实）：

- **权重侧是清楚的**：`cs_only` 的 |Δw|₁ 严格为 0（没有 DA 不改权重）；paired 和 unpaired 都改了权重，
  paired 的 |Δw|₁ 约是 unpaired 的 2.6 倍 → 时间近的 eligibility 更大。这是机制「按预想生效」的正面证据。
- **行为（MBON spike 计数）侧在 v1.1 的 3 seeds 里不显著**：paired−cs_only 的差是 1.93 个点，但 seed 间 sd 约 1.3、n=3；
  没有做统计检验。MBON 下游还有固定的 DN 权重（见下）→ 不能把 spike 均值变化直接当作「学会」。
- 未作 seed 分层检验；da=0 更新只增加计数、不改权重（有单元测试）。

## 3. Stage 2：把输入接线对调后，让可塑性来救（clone）

设置：`--ablation=swap` 把送给 ALPN 的 ground/air 输入组对调（输出标签仍是原方向），decoder 不重训。
正常输入下脑在环约 74.6–81.7% 全 cleared；swap 后掉到约 30%（v1.0 里修好训练后也没恢复）。
本轮把 KC→MBON 的 33,496 条权重放开，`--plasticity --eta .01 --trace-decay .99`，每局一次 tutorial：

| 组 | 逐局 accuracy | 每局 reward P/Z/N（DA 和） |
|---|---|---|
| swap 无塑性（6 局） | 22.4, 36.0, 23.8, 33.6, 29.6, 32.1 | 无 learning 行 |
| swap + 塑性 e1..e6 | **36.0 → 33.3 → 29.1 → 26.5 → 32.1 → 33.3** | 9/0/16 (−6.5)；8/0/16 (−7.5)；6/1/16 (−9.5)；5/3/15 (−10.5)；7/1/16 (−8.5)；9/0/15 (−6.5) |
| swap + 随机 DA e1..e3 | 33.3, 33.3, 32.4 | 8/8/8 (−0.0)；8/8/8 (0.0)；8/9/8 (0.0) |
| 正常 + 塑性 e1..e3 | 68.9, 79.4 (cleared), 75.5 | 36/15/17 (+19.5)；61/7/14 (+45.0)；54/7/16 (+37.0) |
| 正常无塑性（本轮） | 79.0 (cleared) | 无 learning 行 |

（`reward P/Z/N` 按 DA 符号计数——包含 rapid_end 的 ±0.5，所以 P−N 不一定等于 da_sum。）

- `--plastic-load` 上一局快照 → `--plastic-save` 下一局；所以 e1..e6 是**一条连续学习的链**，不是 6 个独立的从头开始的重复。
  随机奖励与正常条件链也同样接续。**注意这条链没有随机化/交替，没有显著检验。**
- swap + 塑性：每局 |Δw|₁ ≈ 1765–2507，改了约 2.87 万–2.88 万条边，w_mean 7.303 → 7.335（几乎没变）。
  DA 总额为负（大多 Miss），权重主要走向 depressed。准确率没有上升，全部 failed。
- 随机 DA 对照 |Δw|₁ 约 760–852，准确率 33.0（3 局）→ 不是「乱改也能变好」。
- 正常条件：e1 68.9 失败，e2 79.4 cleared，e3 75.5 失败；v1.0 的无塑性 4 局全部 cleared（74.6–81.7）。
  没有证据显示 3 局塑性后超越了它。e2 的 da_sum 最大 (+45) 但之后的 e3 没有继续提升。
- **pilot**：先用 40-note 的 `brain_test` 做了两局（swap 无塑性 0.0%，swap+塑性 0.0%，17 miss；权重有改）→
  说明规则确实会在原地改动权重；随后换到 77-note tutorial。
- **修 clamp 后的回归冒烟**（不计入上表）：从 e6 快照接续 `clampfix_smoke` = 30.8%（6P/2G/16M），
  rewards=7/2/15，da_sum=−8.5，|Δw|₁=2250.7，w_mean=7.287 → 修复没有破坏学习路径。
- 上面两组 `t_swap_plast_e6` 之后没有再做更多实验（这一轮就到这）。

### 为什么没学会？（推断，不是已证实的结论）

1. **只能在 KC→MBON 上改**（33,496 条）不能直接改 MBON→DN 的 40 条、DN→MBON 151、MBON→ALPN 34；
   下游和 decoder 都是冻结的 → 可塑性能改的行为空间很窄，最后还要穿过一层已训练好的 DN 读出。
2. **奖励是标量而且太晚/太粗**：Miss 时只知道「错了」，不知道要按哪边；swap 条件下大部分是负 DA（抑制），
   而正确按键没有机会得到强化。正常条件 77 notes 也才 36–61 个正 DA。
3. 单次 trial 的 eligibility 衰减（0.99/2ms 子步）只覆盖很短窗口；也许应该更长、或者用更结构化的 credit。
4. 只跑了 6 局接续、每局 1 条 chart、只有 1 条 seed 链 → 任何细小的趋势也不可能在这个样本上证实。

## 4. 复现 / 代码

改动的文件：

- `brain/malecns/brain.py`：`plasticity`, `eta`, `trace_decay`, `_init_plasticity`, `reward`, `plastic_weights`, `set_plastic_weights`；
- `brain/malecns/brain_clone_loop.py`：`--plasticity --eta --trace-decay --plastic-load --plastic-save --random-reward`；
  接受 clone feedback 并调用 `b.reward(da)`（`--plasticity` 与 real/baseline 互斥，防止真游戏静默无效）；
- `clone/scripts/brain_link.gd` + `clone/scripts/game.gd`：每帧带 `feedback`（`judge` / `rapid_end`）；
- `brain/malecns/stage1_conditioning.py`（新脚本）；`brain/tests/test_plasticity.py`（6 项 CPU 数据测试）。

```bash
python -B brain/tests/test_plasticity.py -v   # 6 项（需要 MaleCNS parquet）
python -B brain/tests/test_core.py -v         # 仍 8 项 OK
# Stage1:
python -B brain/malecns/stage1_conditioning.py --seeds 0 1 2 --trials 20 --eta 0.01 --decay 0.99 \
  --out docs/evidence/learning/stage1_conditioning.json
# Stage2（clone headless；Godot 起在另一个终端，等大脑连上）：
python -B brain/malecns/brain_clone_loop.py --source=clone --ablation=swap --plasticity --eta 0.01 \
  --plastic-load=<前一快照>.npz --plastic-save=<下一快照>.npz
```

- 结果来源：clone 的 `RESULT {...}` JSON（accuracy/perfect/great/miss/max_combo/score/hp）；
  `learning: rewards=… da_sum=… |dw|_1=… changed=… w_mean=…` 是 `brain_clone_loop.py` 结束时打印。
- `stage1_conditioning.json` 是 clamp 修复后用同一命令重跑的结果：`rows` 与 `summary` 和修复前逐字段相同。
- 权重快照未入库（每个 670 KB）；它们当时在 `.tmp/learning/w_*.npz`，包含 `values`（33,496 个 float32）与
  `pre`/`post`。可按上表的重放或重训；路径和每局 live 输出在 `learning/stage2/<run>/`。
- 上述 v1.1/v1.2 实验都**没有改默认**：`--plasticity` 默认关、`--airborne` 默认关，v1.0 所有公开数字/结论不变。
- **未做**：把学习推到真游戏、多歌/多 seed、改下游读出（MBON→DN）、更多奖惩结构、显著检验。

## 5. v1.2：30 局学习曲线 + 探索噪声 / RPE（还是没学会）

v1.1 的 6 局是**一条**接续链，准确率没有上升。v1.2 只延长预算（并补一个 exploration 变体），不改可塑边、不重训 decoder：

- **swap30**：从初始权重重新开始 `--source=clone --ablation=swap --plasticity --eta 0.01` 接续 **30 局 tutorial**（每局保存快照，下一局载入；没有重置）。
- **explore30**：同上 30 局，另加 `--explore-sigma 0.1`（在阈值前的三个 decoder 概率上加高斯噪声）与 `--rpe --rpe-alpha 0.05`（`advantage = da − baseline`；baseline 为 da 的指数滑动平均）。σ=0.1 是一条无塑性 swap 局的三维概率阈值重放选出的（单点，不是扫描）。
- 每个条件仍是**单条 seed 链、一条 tutorial 谱面**，没有多 seed/交替。

| 条件（clone tutorial，77 notes） | 局数 | accuracy 均值 ± sd (%) | 前 10 局 | 后 10 局 | 每局斜率 (SE) | w_mean 首 → 末 | cleared |
|---|---:|---:|---:|---:|---:|---:|---:|
| swap 无塑性（v1.1 基线） | 6 | 29.58 ± 5.45 | — | — | — | — | 0/6 |
| swap + 三因子（v1.2 swap30） | 30 | 30.66 ± 4.28 | 31.40 | 30.34 | −0.0568 (0.0913) | 7.421 → 6.640 | 0/30 |
| swap + 三因子 + σ0.1 + RPE（explore30） | 30 | 30.78 ± 3.33 | 29.94 | 30.86 | +0.0293 (0.0712) | 7.456 → 7.883 | 0/30 |

- 60 局全部 **16 Miss**、最高连击 2（explore 有 1 局 3）**全部 failed**；对比无塑性基线的差分别为 +1.08 / +1.20 个百分点，Welch t ≈ 0.46 / 0.52 → 在噪声范围内。
- 权重**确实一直在变**：两组每局改约 28,700 / 33,496 条边，|Δw|₁ 均值 2096.72 / 1943.19；swap30 的 w_mean 从 7.421 降到 6.640（主要是 Miss 的负 DA），explore30 用 RPE 后从 7.456 升到 7.883（advantage 总和仍为负：均值 −5.32、总 −159.6；swap30 的 da_sum −8.63、总 −259；30/30 都为负）。
- **没有看到学习**：均值差在 sd 内，斜率相对 SE 分别 t=−0.62 / +0.41（不是改善）。这只否定「这个具体设定 + 这个预算」的有效性，不等于「生物可塑性不行」。
- `brain_clone_loop.py` 的 v1.2 追加开关：`--explore-sigma`（默认 0）、`--rpe`、`--rpe-alpha`（默认 .05）；默认关闭，行为与 v1.1 相同。
- 数据：[`learning/curve30/results_curve30.txt`](learning/curve30/results_curve30.txt)（60 行 + 表头）、[`summary_swap30.json`](learning/curve30/summary_swap30.json)、[`summary_explore30.json`](learning/curve30/summary_explore30.json)，60 组原始 stdout 在 `learning/curve30/<run>/`（已脱敏）。每行的 `reward_pos/zero/neg` 是 DA 符号计数；explore30 的 `da_sum` 是 advantage 之和。
