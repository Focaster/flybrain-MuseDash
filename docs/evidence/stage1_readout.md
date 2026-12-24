# v1.4 Stage 1.5：配对条件反射后的脑状态，能被下游读出吗？

日期：2026-12-24。上接 v1.3（`ee3cd2d`）。结果：**配对（CS→DA）在 MBON 群体状态上留下
了比两个对照更明显的、可被固定线性分类器读出的差异**；但这不是游戏学习，也不是
「DN 真的会用它做决定」。controls 自己也能被读出来，所以结论只到「paired 比对照更可分」。

## 0. 一句话

30 seeds 的 Stage 1 数据里，每次 CS-only probe 都有 97 个 MBON 的 spike 计数向量。
在配对方案下，用**平衡的留一对最近质心分类器**区分 probe 前/后，准确率 84.3 %，
cs_only 67.7 %、unpaired 76.3 %；paired − cs_only = +16.7 个百分点（95 % CI 5.4–27.9，
p = .0052，Wilcoxon .0051）。配对带来的差异超过了「只重复 probe」和「DA 晚 500 ms」。

**但是**：cs_only 和 unpaired 的准确率也都高于 label-permutation 零分布（约 50 %，
p = .001）→ 光是重复 probe/时间本身也能让状态漂移；不能把「分类器能区分前后」全部算作
配对学习。而且这只是**离线的可读出性**，不是 DN 真的用了这个信息，也不是 Stage 2 的游戏成绩。

## 1. 问题与设计

v1.3 的 Stage 1（[replication_v13.md](replication_v13.md) 第 4 节）只剩一个摘要数字：
配对后 5 次 CS-only probe 的 MBON 总 spike 数平均 +1.67 %（paired−cs_only +1.99 pp）。
Stage 1.5 问的是：**把每次 probe 的 97 维 MBON 群体向量留下来，配对这个条件是否在
群体状态里留下了可以被一个固定、简单的下游分类器读出的痕迹？**

- 给 `stage1_conditioning.py` 加 `--record-vectors`：每个 seed × 模式仍是 3 次习惯化、
  5 次 pre probe、20 次训练 trial、5 次 post probe（完全相同，**没有重跑条件本身**）。
  区别只是每次 CS probe 的 `c[mb].astype(int32)`（97 个 MBON 的计数）也存下来。
  重跑 seed 0–29 后，标量字段（`pre_mbon/post_mbon/mbon_change_pct/dw_abs_sum/changed_edges`）
  与 v1.3 的 90 行 JSON 逐行一致（已 diff 检查）。
- 每个 seed、每个 mode 有 5 个 pre + 5 个 post 的 97 维向量。分类器只用这个向量，
  不用权重、不用总计数、不做超参数搜索：**欧氏最近质心**，在原始 97 维计数上。
- **主指标 `acc_mbon_pairout`（平衡留一对）**：留出同一 index 的 (pre_k, post_k) 一对，
  用其余 4 个 pre 与 4 个 post 的均值做两个质心，再把这一对分别分到 pre/post。
  每 seed 正确数 / 10，平均到 30 seeds。训练两类各有 4 个 probe，大小平衡。
- 原始的 `acc_mbon`（留一 probe、9 个训练）保留为稳健性检查，**但不能把它的准确率
  直接与 50 % 比**：留出的是 pre 时训练类是 4 vs 5，97 维最近质心会偏向样本多的一类。
  实测其 label-permutation 零分布均值为 44.5–45.5 %（不是 50 %）；一个一次性的
  Poisson 仿真（300 次、无任何前后差异）里 LOOCV 均值只有 36.9 %、pairout 为 51.2 %
  （探索性检查，未入库）。本实验因此把预先写的 primary 从 `acc_mbon` 改成
  `acc_mbon_pairout`，并把旧的 LOOCV 数字只作为与对照的相对比较。
- **标签置换零分布**：在每个 seed 的 10 个 probe 内随机打乱 pre/post 标签 1000 次，
  重算 30-seed 平均准确率，得到每个 mode、每个指标自己的 null 均值和 p 值
  （p = (1 + #{null ≥ obs}) / 1001，最小 .001）。它自动吸收了分类器自身的偏差。
- 次要读数：`acc_pattern`（每个 97 维向量除以总数，去掉整体增益，LOOCV）与
  `acc_rate`（只用 97 个 MBON 的总 spike 数这 1 个特征，LOOCV）。
- 误差：30 个同 seed 读出的配对差，mean ± sd、配对 t 的 95 % CI、双侧 Wilcoxon
  符号秩检验；**未做多重比较校正**（这是探索性 follow-up，不是预注册实验）。

## 2. 结果

每格是 30 seeds 的准确率均值 ± sd（随机分类约 50 %）。

| 读数 | paired | cs_only | unpaired | paired−cs_only | paired−unpaired |
|---|---:|---:|---:|---:|---:|
| **平衡留一对 97-D（主）** | **.843 ± .161** | .677 ± .308 | .763 ± .268 | **+.167** [.054, .279]，t=3.02，p=.0052；Wilcoxon .0051（17/30 seed 正） | **+.080** [.003, .157]，t=2.11，p=.043；Wilcoxon .044（13/30） |
| 留一 probe 97-D（稳健性） | .823 ± .168 | .550 ± .346 | .673 ± .270 | +.273 [.146, .400]，p=.000134；W .00077 | +.150 [.069, .231]，p=.000738；W .00097 |
| pattern only（L1 归一化 97-D，LOOCV） | .830 ± .188 | .583 ± .338 | .680 ± .294 | +.247 [.120, .374]，p=.00043 | +.150 [.053, .247]，p=.00363 |
| rate only（总计数 1-D，LOOCV） | .660 ± .173 | .410 ± .217 | .507 ± .273 | +.250 [.144, .356]，p=4.4×10⁻⁵ | +.153 [.053, .253]，p=.00387 |

**逐指标 vs label-permutation 零分布**（mean 是 null 均值；括号是 perm p）：

| 读数 | paired | cs_only | unpaired |
|---|---:|---:|---:|
| 平衡留一对 | .501（.001） | .501（.001） | .501（.001） |
| 留一 probe 97-D | .455（.001） | .446（.005） | .445（.001） |
| pattern only | .450（.001） | .443（.001） | .444（.001） |
| rate only | .486（.001） | .475（.942） | .481（.276） |

读法：

- **主指标正面**：paired 的 84.3 % 明显高于 cs_only 的 67.7 %，差 +16.7 pp，CI 和 Wilcoxon
  一致；paired−unpaired 也在零边上（CI 下界 +0.25 pp，t p=.043）。四种读数方向一致
  （paired 都是最高、两个对照都比它低）。
- **但不能说「分类器能区分前后 = 配对学习」**：cs_only 和 unpaired 的 97-D 读数也都高于
  各自 null（p=.001），pairout 的 67.7 % / 76.3 % 也远超 50 %。重复 CS probe 本身
  （适应/疲劳/状态漂移）就能让前后状态变得可分。**唯一配对特异的陈述是 paired 比两个
  对照更可分**（paired−cs、paired−unpaired 的对比）。
- **rate-only 更干净**：只有 paired 的总 spike 数超过置换 null（.660 vs .486，p=.001）；
  cs_only .410、unpaired .507 与 null 不可分（p=.942、.276）。这跟 v1.3 的
  paired 平均计数 +1.67 % 一致：配对确实改了整体 MBON 响应，而对照没有总体变化。
  但 rate 的 data 是 1 维、5+5 个点，单 seed 准确率波动大，只能作为辅助。
- 这些是「能读出来」的证据，**强度中等、样本只有一个连接组/一个协议**：30 个 seed
  不是 30 只果蝇，也不是 30 次独立实验条件；同一 seed 的 5+5 个 probe 也不独立。
  没有做多重比较；paired−unpaired 的 p=.043 是边缘的，不要只引用它。

## 3. 它不说明什么（诚实边界）

- **不是游戏学习**：Stage 2 的 60 局学习实验仍全部 failed（0/60 cleared，全 16 Miss）；
  这个 Stage 1.5 只是离线分类 Stage 1 的 probe 向量，不改变任何游戏结果。
- **不是「DN 会用」**：分类器是在事后看 MBON 计数的最近质心；它不参与闭环，也没证明
  下游 DVN/命令神经元或已训练的 decoder 能读到这种差异。能线性读出 ≠ 行为上有用。
- **不是「配对才改变了状态」**：两个对照的 97-D 状态也能高于其置换零分布。
  重复 probe 的时间效应与配对的额外效应都存在，本实验只把后者分离到「对比显著」。
- **不是「生物可塑性成功」**：可塑性只在 KC→MBON 33,496 条边上、η=.01 的单条设定；
  没有扫描 eta/decay/trials，也没有多连接组。数值是 30 个 torch seed 的统计。
- 预先写的 `acc_mbon` LOOCV 在发现 97-D 不平衡偏差后改为 `acc_mbon_pairout` 主指标。
  我们没有隐藏旧读数（表里仍列），但请以主指标 + 置换 null 为准；
  **不要把原来的 .823 vs 50 % 当成显著性**。

## 4. 复现 / 文件

- 新增 `brain/malecns/stage1_readout.py`；修改 `brain/malecns/stage1_conditioning.py`
  （只加 `--record-vectors` 与向量字段）；新增 `brain/tests/test_stage1_readout.py`（4 项）。
- 数据：[stage1_readout_raw.json](learning/stage1_readout_raw.json)（30×3 行，每行 5×97
  的 pre/post 向量，1.37 MB）· [stage1_readout_summary.json](learning/stage1_readout_summary.json)
  （全部 summary/contrasts/permutation_null）· [raw.log](learning/stage1_readout_raw.log) ·
  [summary.log](learning/stage1_readout_summary.log)（已转 UTF-8、脱敏）。

```bash
python -B brain/malecns/stage1_conditioning.py --seeds 0 1 2 ... 29 --trials 20 \
  --record-vectors --out docs/evidence/learning/stage1_readout_raw.json      # 753 s
python -B brain/malecns/stage1_readout.py \
  --input docs/evidence/learning/stage1_readout_raw.json \
  --out docs/evidence/learning/stage1_readout_summary.json --n-perm 1000     # 52 s
python -B brain/tests/test_stage1_readout.py -v                              # 4 tests OK
```

本机上 Python 不能写仓库目录（会 WinError 5），所以上面两条实际先写到 scratch 的
`stage15/` 再拷进 `docs/evidence/learning/`；原始日志里的绝对路径已替换为 `<scratch>/stage15/…`。
`stage1_readout_summary.json` 的 `config.primary` 为 `acc_mbon_pairout`，
`permutation_null` 记录了每个指标的 1000 次置换均值、sd、p。
