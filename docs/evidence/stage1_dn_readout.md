# v1.5 Stage 1.6：配对后的差异，传到了 DN 吗？

日期：2026-12-24。上接 v1.4（`eceec52`）。**结果阴性**：在 v1.4 里，97 维 MBON 状态
在 paired 条件下比两个对照更可分；这次把同一批 30 seeds 的 **1,314 维 DN spike 计数向量**
拿出来，用同一个平衡留一对最近质心读出。paired 的准确率 **没有** 高于两个对照
（65.7 % vs cs_only 69.3 %、unpaired 76.0 %）。所以 KC→MBON 三因子可塑性的这条线，
按我们事先定的判据（拿不到配对特异的 DN 读出就收手）到此为止。

## 0. 一句话

给 `stage1_conditioning.py` 加 `--record-dn-vectors`，重跑完全相同的 30 seeds × 3 modes
Stage 1 协议，把每次 CS-only probe 的 1,314 个 DN spike 计数也留下来。用固定欧氏最近质心
做平衡留一对分类（和 v1.4 的 `acc_mbon_pairout` 只换了向量）：

- paired **65.7 ± 32.6 %**、cs_only **69.3 ± 28.6 %**、unpaired **76.0 ± 27.5 %**；
  paired − cs_only = **−3.7 pp**（95 % CI −20.4…+13.1，p=.658），
  paired − unpaired = **−10.3 pp**（CI −26.6…+5.9，p=.203）。
- 三个条件都明显高于自己的 label-permutation 零分布（null ≈ 50 %，p=.001）——
  重复 probe / 时间本身在 DN 上也有漂移；**但 paired 没有任何超过对照的额外可分性**。
- 4 个读出指标（pairout、LOOCV、pattern、rate）的 paired−cs_only 对比全部为负且不显著。
  没有看到「KC→MBON 的配对差异传到 DN」的证据。

## 1. 问题与设计

- **动机**：v1.4 的 MBON 结果虽是阳性，但分类器是在事后读 97 维 MBON 计数；它没有证明
  下游神经回路也能读到这个差别。DN（descending neurons）是脑的输出端；这轮问：
  **同样的配对协议，是否在 DN 群体状态上也留下一个超过对照的、可读出的差别？**
- **数据**：v1.3 Stage 1 用的同一个协议、同样 30 seeds（0–29）。每 seed × mode：
  3 次习惯化 → 5 次 pre CS-only probe → 20 次 trial（paired = CS→DA 紧接；
  cs_only = CS + rest；unpaired = CS 后 250 ms 再 DA）→ 5 次 post probe。
  trial 数 20、η=.01、decay=.99 均不变。唯一的改动是 `cs()` 额外返回
  `c[b.dn].astype(np.int32).tolist()`（1,314 个 DN），并保存为 `pre_dn_vec` / `post_dn_vec`。
  `--record-vectors` 仍会同时保存原本的 `pre_mbon_vec` / `post_mbon_vec`。
- **读法**：和 v1.4 一样，**不使用权重、不使用总计数、不调超参**；用欧氏最近质心。
  - **主指标 `acc_dn_pairout`**（平衡留一对）：留出同一 index 的 (pre_k, post_k) 一对，
    用剩余 4 个 pre / 4 个 post 的均值做两个质心，把这一对分别分到 pre/post。
    每 seed 正确数 / 10，再对 30 seeds 求均值。训练两类等大，避免 v1.4 里 LOOCV 遇到的不平衡偏差。
  - 次要读数与 v1.4 相同但换成 1314 维：`acc_dn`（留一 probe，9 个训练，**不要直接和 50 % 比**）、
    `acc_dn_pattern`（每个 1314 维向量除以自己的 L1 范数，LOOCV）、
    `acc_dn_rate`（只用 1314 个 DN 的总 spike 数这 1 个特征，LOOCV）。
  - **标签置换零分布**：在每个 seed 的 10 个 probe 内随机打乱 pre/post 标签 1,000 次，
    重新计算 30-seed 平均准确率。每个 mode、每个指标有自己的 null 和 p 值，
    `p = (1 + #{null ≥ obs}) / 1001`，最小 .001。这样吸收了特征维度和分类器本身的偏差。
  - 对比：对 30 个同 seed 的配对差做 mean ± sd、配对 t 的 95 % CI 与双侧 Wilcoxon 符号秩检验。
    多个指标 / 多个对比均为探索性 follow-up，**没有做多重比较校正**。

## 2. 结果

每格是 30 seeds 的准确率均值 ± sd；每项自己的置换 null 见下一张表。

| 读数（1314 维 DN） | paired | cs_only | unpaired | paired−cs_only | paired−unpaired |
|---|---:|---:|---:|---:|---:|
| **平衡留一对（主）** | **.657 ± .326** | **.693 ± .286** | **.760 ± .275** | **−.037** [−.204, .131]，p=.658；W .819，11/30 seed 正 | **−.103** [−.266, .059]，p=.203；W .204，8/30 |
| 留一 probe（LOOCV） | .600 ± .360 | .643 ± .341 | .710 ± .329 | −.043 [−.225, .138]，p=.630；W .605 | −.110 [−.283, .063]，p=.204；W .201 |
| pattern only（L1 归一化，LOOCV） | .593 ± .361 | .633 ± .348 | .703 ± .335 | −.040 [−.225, .145]，p=.662；W .640 | −.110 [−.279, .059]，p=.194；W .183 |
| rate only（总计数 1-D，LOOCV） | .587 ± .222 | .523 ± .293 | .560 ± .295 | +.063 [−.075, .201]，p=.356；W .315 | +.027 [−.114, .167]，p=.701；W .686 |

**每个读数 vs label-permutation null**（括号是 null 均值；p 是置换 p）：

| 读数 | paired | cs_only | unpaired |
|---|---:|---:|---:|
| 平衡留一对（主） | .657（.498，p .001） | .693（.500，p .001） | .760（.501，p .001） |
| 留一 probe（LOOCV） | .600（.459，p .001） | .643（.472，p .001） | .710（.482，p .001） |
| pattern only | .593（.452，p .001） | .633（.469，p .001） | .703（.476，p .001） |
| rate only | .587（.494，p .016） | .523（.497，p .304） | .560（.486，p .035） |

读法：

- **主指标阴性**：paired 65.7 % 比 cs_only 69.3 % 还低 3.7 pp；对比 95 % CI −20.4…+13.1 pp，
  不显著。paired 也比 unpaired（76.0 %）低 10.3 pp。4 个读数的配对差都没有正显著性。
- **不能读成「DN 不参与」**：三个条件本身的准确率都高于各自 permutation null
  （pairout 69.3 %、76.0 % 也远高于 ~50 %），说明反复 CS probe / 时间本身就能让 DN 状态
  前后变得可分。**只有 paired 相对两个对照的额外可分性**才和 KC→MBON 学习有关，而这个没有出现。
- **rate-only 也不支持配对特异**：paired .587 的 perm p=.016、unpaired .560 的 p=.035
  都略高于各自的 permutation null，cs_only p=.304；pattern-only 三个 mode 的 p 都是 .001，
  分不出条件。在 4 个指标 × 多个对比里，这些零散的边缘 p 不构成一致证据。
- 这个阴性结果与「v1.4 的 MBON 差别只是群体的末端读出、没有传到 DN」相容，但本轮只测了
  这一个固定最近质心读出；它**没有证明** DN 使用不到这种差别，也不代表所有下游读出都不可能。
- 置信区间仍容许轻度正效应（pairout 的 paired−cs_only CI 上界 +13.1 pp），所以正确的说法是
  **未发现证据**、按预定的停止规则收手，不是证明「效应恰好为零」。

## 3. 它与 v1.4 的关系 / 诚实边界

- **不是游戏学习，也不是行为结果**：v1.3–v1.4 的 Stage 2 学习曲线仍是 60 局 0 通关、全 16 Miss；
  本轮纯离线，只重分析了 Stage 1 的 probe 向量。没有新的游戏局。
- **不是「DN 没用」**：只看到一个固定的欧氏最近质心读出；1314 维比 97 维难读，
  现有证据不能区分「信息没传到 DN」和「这个读出器读不出来」。没做线性判别、没做降维、
  没做超参搜索，也没有重新训练 decoder 或改动闭环。
- **不是独立的 30 只果蝇**：30 是 torch seed，来自同一个 MaleCNS 连接组、同一个刺激协议；
  同一 seed 的 5+5 个 probe 也不独立。没有做多重比较校正，没有预先注册。
- **不是可塑性已被否定**：只测了 KC→MBON、η=.01、20 trials 这条设定；没有扫 η/decay/trials，
  没有换突触群或换连接组。
- **与 v1.4 的指标一致**：v1.4 主指标 `acc_mbon_pairout` 同时发现 LOOCV 有 97 维不平衡偏差；
  本轮从一开始就用 pairout 主指标，未改旧 MBON 结果。

## 4. 复现 / 文件

- 改 `brain/malecns/stage1_conditioning.py`：新增 `--record-dn-vectors`（及向量字段）。
- 改 `brain/malecns/stage1_readout.py`：`--vector {mbon,dn}`、1314 维 DN 指标与 null，
  并支持读取 `.json.gz`；`--vector mbon` 回归验证 summary 与 v1.4 完全一致（仅 config.vector 多一个键）。
- 改 `brain/tests/test_stage1_readout.py`：新增 DN 向量指标 / 置换 null / 错误 shape 的检查（5 项）。
- 数据（都在 `docs/evidence/learning/`）：
  - [stage1_dn_raw.json.gz](learning/stage1_dn_raw.json.gz)（30×3 行，每行 5×1314 的 pre/post DN 向量；
    压缩后 439,801 B，原 JSON 17,990,868 B 未入库）
  - [stage1_dn_summary.json](learning/stage1_dn_summary.json)（summary / contrasts / permutation_null）
  - [stage1_dn_raw.log](learning/stage1_dn_raw.log) · [stage1_dn_summary.log](learning/stage1_dn_summary.log)
    （UTF-8、绝对路径已换为 `<scratch>/stage16/…`）

```bash
python -B brain/malecns/stage1_conditioning.py --seeds 0 1 2 ... 29 --trials 20 \
  --record-vectors --record-dn-vectors --out docs/evidence/learning/stage1_dn_raw.json   # 768 s
gzip -9 stage1_dn_raw.json                                  # → 439,801 B
python -B brain/malecns/stage1_readout.py \
  --input docs/evidence/learning/stage1_dn_raw.json.gz \
  --out docs/evidence/learning/stage1_dn_summary.json --vector dn --n-perm 1000
python -B brain/tests/test_stage1_readout.py -v             # 5 tests OK
```

本机上 Python 写仓库目录会 WinError 5：上面两条实际先写到 scratch 的 `stage16/`，再用
PowerShell 拷进 `docs/evidence/learning/`；日志去掉绝对路径。验证时用 gz 输入重跑 summary，
除 `config.source` 变为 `stage1_dn_raw.json.gz` 外，其余字段与原文完全相同。
