# v1.6：MBON→DN 可塑性、单 DN 扫描、单通道最小闭环（全部阴性，2026-12-24）

在 v1.5 关掉 KC→MBON 线之后，v1.6 按预定计划试了三个更小的方向：
换可塑性靶点到 **MBON→DN**；在 1,314 个 DN 里做**单神经元**扫描；
以及一个**单通道 → 单 DN** 的最小闭环条件反射任务。三者都没有看到学习。

## 0. 一句话

把三因子规则换到输出端的 151 条 MBON→DN 边后，权重确实按 eligibility 变了
（`|Δw|₁ = 6.67`，`cs_only = 0`），但 DN 的总放电数和所有读出指标都没有配对特异优势。
单 DN 扫描和最小闭环也没有跑出「operant 优于 random」。

| 检验 | 结果 |
|---|---|
| Stage 1.6R · MBON→DN 30 seeds | DN 平衡留一对读出 paired 72.3 % vs cs_only 69.3 %、unpaired 70.7 %；paired−cs_only **+3.0 pp**（p .709）→ 阴性 |
| Stage 1.7 · 单 DN 扫描（1,314 个，2,000 次符号翻转） | paired−cs_only 最大 \|t\| 2.69，maxT **p .903**；BH<.05 的 DN = **0** → 没有单个 DN 过关 |
| Stage 1.8 · 单通道→单 DN 最小闭环（30 seeds） | operant 的 DN 变化 −11.7 % vs random −13.3 %（差 +1.7 pp，p .624）；命中率变化差 −4.7 pp（p .335）→ **与随机奖励无差** |

## 1. 改动：同一套规则换目标，并保留权重的符号

- 旧的 KC→MBON 目标全部是正权（33,496 条）。MBON→DN 有 **151 条**：**72 条正权 / 79 条负权**。
  Rule：`Δw = η · da · e · sign(w₀)`，`e ← 0.99·e + pre·post`，η=0.01。
  正权收到正 DA 变强；负权收到正 DA 变得更负（抑制增强）。对 KC→MBON，`sign(w₀)=+1`，与 v1.1 完全相同。
- 边界也按符号取：正权 `[0.05w₀, 4w₀]`，负权 `[4w₀, 0.05w₀]`。
- `brain/malecns/brain.py` 增加 `plastic_target="kc_mbon"|"mbon_dn"`（默认仍是旧的 `kc_mbon`，
  所有 v1.0–v1.5 数字不变）；`stage1_conditioning.py` 加 `--plastic-target`。
  目标边由 `class=="MBON"` 与 `superclass=="descending_neuron"` 的 CSR 行/列掩码选出。
- 单测在 `brain/tests/test_plasticity.py`：选出 151 条（72 正 / 79 负），
  正权 +η、负权 −η，负边在 −0.05|w₀| 处被下界钳住。**8 个测试通过**。

## 2. Stage 1.6R：30 seeds 的 MBON→DN 结果

设计完全沿用 v1.3 的 Stage 1：左 ALPN tap 组 340 Hz、200 ms 的 CS；20 个 trial；
3 次习惯化、5 次 pre、5 次 post probe（每次 100 步刺激 + 600 ms 静息）。
paired / cs_only / unpaired 三种条件各 30 个 seed（90 行），seed 一一配对。
`stage1_conditioning.py --seeds 0..29 --trials 20 --plastic-target mbon_dn --record-vectors --record-dn-vectors`
跑了 781 s。

| 指标（均值 ± sd，30 seeds） | paired | cs_only | unpaired |
|---|---:|---:|---:|
| \|Δw\|₁ | 6.670 ± 0.425 | 0 | 4.277 ± 0.631 |
| 改变的边数 | 46.23 ± 2.01 | 0 | 45.90 ± 2.15 |
| MBON 总放电变化 % | +0.061 ± 1.024 | −0.313 ± 0.879 | −0.041 ± 1.042 |
| DN 总放电变化 % | +1.845 ± 2.413 | +1.612 ± 2.026 | +0.942 ± 2.876 |

- 权重确实动：paired−cs_only 的 `|Δw|₁` = **6.67**（95% CI 6.51–6.83，t=85.99，p 1.8×10⁻³⁶），
  paired−unpaired = 2.39（CI 2.19–2.60，p 1.5×10⁻²⁰）。
- MBON 总放电变化：paired−cs_only = +0.37 个百分点（t=2.00，p **.0547**，不显著）。
- DN 总放电变化：paired−cs_only = +0.23 个百分点（t=0.47，p **.642**），
  paired−unpaired = +0.90 个百分点（t=1.65，p .110）。
- **DN 读出**（1,314 维、平衡留一对最近质心，1000 次标签置换检验）：

| 读出指标 | paired | cs_only | unpaired | paired−cs_only p |
|---|---:|---:|---:|---:|
| **acc_dn_pairout（主读出）** | **72.3 ± 27.3** | 69.3 ± 28.6 | 70.7 ± 29.0 | **.709** |
| acc_dn（LOOCV） | 67.3 ± 31.9 | 64.3 ± 34.1 | 62.7 ± 34.8 | .745 |
| acc_dn_rate（标量总计数） | 57.7 ± 25.3 | 52.3 ± 29.3 | 61.0 ± 20.9 | .372 |
| acc_dn_pattern（标准化向量） | 67.7 ± 31.4 | 63.3 ± 34.8 | 62.7 ± 35.4 | .632 |

  paired−cs_only 的 acc_dn_pairout 差是 **+3.0 pp**（95% CI −15.7…+21.7），paired−unpaired +1.7 pp（p .796）。
  三个条件的置换 null 均值都是约 50%，p=.001（重复 probe 的漂移仍在），但**配对并不比对照更可分**。
- 同一批数据的 **97 维 MBON 读出**也没有配对优势：acc_mbon_pairout paired 68.0 %、cs_only 67.7 %、
  unpaired 69.0 %；paired−cs_only p .950、paired−unpaired p .831；其余 3 个指标也都不显著（p≥.215）。
- 权重改动小、且只改 151 条边，本身不足以改变大的 DN 总放电；数据里没有任何「配对特异」的读出。

## 3. Stage 1.7：1,314 个 DN 逐个扫描

读完 v1.5 的 DN 向量后，想确认群体读出是否盖住了**某一个** DN 的变化。对每个 DN
`Δ = mean(post 5 probes) − mean(pre 5 probes)`，做 30 个 seed 的配对 t（paired 对每个 control）；
用「按 seed 整块翻转符号」的 max-\|t\| 置换检验校准 1,314 次比较，并报告 BH-FDR。

- paired−cs_only：最大 \|t\| = **2.69**（b.dn 向量位置 69）；maxT 置换 **p=.903**；
  未校准 p<.05 的 DN 有 9 个，**BH<.05 有 0 个**。
- paired−unpaired：最大 \|t\| = **3.43**（位置 28）；maxT **p=.298**；未校准 p<.05 有 20 个，**BH<.05 有 0 个**。

（**坐标**：这里的 69、28 是 `b.dn` 向量下标 0–1313，不是 neurons.parquet 的 global index。
global 1210 对应位置 231，两者不要混用。）

1,314 个单 DN 都没有通过多重比较；这个结果与 Stage 1.6R 的群体读出阴性一致。

## 4. Stage 1.8：单通道 → 单 DN 的最小闭环

如果游戏太复杂，能不能至少在一个只有 1 个输入通道、1 个输出单位的最小条件反射任务里看到学习？

- **输入**：左 ALPN 第一组 86 个神经元，340 Hz × 200 ms（与 Stage 1 的 CS 同一通道），随后 600 ms 静息。
- **输出**：**global DN 1210**（`b.dn` 位置 231；有 3 条 MBON→DN 入边、净 MBON 权重和 184 最大、
  CS 平均约 4.5–5.1 个 spike）。它是先按 MBON 权重选的，不看结果。
- **任务**：3 次习惯化 → 5 次 pre probe → 用 5 次 pre probe 的**中位数**作为本 seed 的阈值 →
  20 个 trial 的 CS 中，DN 计数 ≥ 阈值算 hit。
  **operant**：hit 后立刻 `reward(+1)`（这条 DN 的放电控制奖励）；
  **random**：不管 DN，按 p=.5 独立给 `reward(+1)`。两组同一批 seed=0..29，各 20 trials；
  每 trial 后 600 ms 静息，最后再量 5 次 post probe。
- 30 seeds × 2 模式、629 s。**未调 η=0.01 / decay=0.99 / 151 条 MBON→DN 边**。

| 指标（均值 ± sd） | operant | random | operant−random |
|---|---:|---:|---:|
| pre CS 平均计数 | 5.147 | 5.147 | — |
| post CS 平均计数 | 4.473 ± 0.987 | 4.393 ± 0.854 | +0.08（95% CI −0.27…+0.43，p .647） |
| DN 变化 % | −11.66 ± 22.56 | −13.33 ± 19.59 | +1.68 pp（CI −5.25…+8.60，p .624） |
| 前→后命中率 | .72 → .427 | .72 → .473 | 命中率变化差 −4.7 pp（p .335） |
| 训练 20 trial 命中率 | .533 | .532 | +0.002（p .943） |
| 前 10 / 后 10 trial 命中率 | .567 / .500 | .537 / .527 | 两组第一半 vs 第二半分别 p .156 / .762 |
| \|Δw\|₁ / 改变边数 | 3.61 ± 1.66 / 44.6 | 3.44 ± 0.81 / 45.5 | p .543 |

- **operant 没有优于 random**：所有指标差值都在噪声以内。两组的 post 都比 pre 低
  （−11.7 % / −13.3 %），命中率的下降也相似。阈值用同一批 pre 数据的中位数定，
  「均值回归」可能解释一部分下降 —— 但即使这样，也没有看到 operant 的相对提升。
- 训练前半 vs 后半命中率也没有上升：operant .567→.500（p .156）vs random .537→.527（p .762）。
- 这是「单条通路、单个目标 DN、20 trial、一个 η」的阴性结果，不能外推到所有可塑性规则或所有 DN；
  但它没有给「先在最简单任务里学会、再回游戏」这个策略提供任何正证据。

## 5. 复现与数据

```bash
# Stage 1.6R（30 seeds × 3 条件；约 13 min）
python brain/malecns/stage1_conditioning.py --seeds 0 1 ... 29 --trials 20 \
  --plastic-target mbon_dn --record-vectors --record-dn-vectors --out <out.json>
# 读出（DN 主读出 / MBON 一致性读出 / 单 DN 扫描）
python brain/malecns/stage1_readout.py --input <out.json> --vector dn --out <dn_readout.json>
python brain/malecns/stage1_readout.py --input <out.json> --vector mbon --out <mbon_readout.json>
python brain/malecns/stage1_single_dn.py --input <out.json> --out <single_dn.json>
# Stage 1.8（30 seeds × operant / random；约 10 min）
python brain/malecns/stage1_reflex.py --seeds 0 1 ... 29 --out <reflex.json>
```

`--record-dn-vectors` 会把 5×1314 的 DN 向量一起保存进每一行；本文件所有数字都由脚本原始输出算出，
不是重新跑过一遍的近似。

文件（都在 [`learning/`](learning/)）：

- `stage1_mbon_dn_raw.json.gz`（30 seeds，90 行）· `stage1_mbon_dn_raw.log`
- `stage1_mbon_dn_dn_readout.json/.log` · `stage1_mbon_dn_mbon_readout.json/.log`
- `stage1_mbon_dn_single_dn.json/.log`
- `stage1_reflex.json/.log`

测试：`python brain/tests/test_plasticity.py`（8 项）· `test_stage1_readout.py`（5 项）·
`test_stage1_single_dn.py`（3 项）· `test_stage_core.py`（8 项）；
Godot 端 33 项。核心 CPU 测试全部通过。

## 6. 结论与下一步

- v1.6 试的三个方向（换输出端靶点、单 DN 扫描、最简单闭环）**全阴性**。
  到目前为止，KC→MBON（v1.1–v1.5）和 MBON→DN（v1.6）两条可塑性路线都没有让行为学会；
  无脑基线仍比冻结大脑的在线成绩好（v1.3 复现）。
- 可以诚实说：**连接组能 60 fps 在环驱动游戏，但它不是这里的英雄；我们试过的学习规则也没学会。**
  不能因为这些阴性结果就说「生物可塑性不行」——这只否定了已测的具体规则、靶点、任务和预算。
- 建议把学习线停在这里，把 v1.6 当作负结果档案；不再继续调 η/试更多目标除非有新的明确机制假设。
