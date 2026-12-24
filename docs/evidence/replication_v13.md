# v1.3 复现：无阈值泄漏的多 seed 读出层比较 + Stage1 30 seeds

日期：2026-12-24。状态：本地 `main`（v1.3，接 v1.2 `905a9ae`）。结果仍是负面的：
v1.1–v1.2 的可塑性没有让果蝇学会游戏；放开旧的“阈值在测试谱上调过”的问题后，
**无脑基线仍然稳定优于脑在环**。

## 1. 为什么之前不够硬

- v1.0 的读出层只在 4 张随机谱（`random_1/2/4/5`）上训练，tutorial 从未进训练集；
  但闭环后处理的阈值（0.30 按 / 0.20 松、mash 0.5/0.3、双押对齐窗口）是在 tutorial 的
  trace 上调的 → tutorial 不再是严格意义的 held-out；而且只有 1 个读出层 seed。
- v1.1–v1.2 学习曲线是 30 局但只有**单条 seed 链**、单张谱面；Stage1 机制测试只有 3 个 seed。

## 2. v1.3 的 held-out 协议

新评估脚本 `brain/malecns/replicate_eval.py`（离线，不改默认闭环配置）：

- 训练集仍是 `random_1/2/4/5`，阈值只用验证谱 `random_3`（每个 seed、每个头在
  `np.linspace(0.05,0.95,19)` 上选 frame-F1 最大点）——**不看任何测试谱**。
- 测试集：tutorial（74 个可判定音符）+ 10 张全新谱 `gen_chart(101..110)`（共 782 个音符），
  从没进过训练、验证或阈值选择。
- 10 个读出层 seed（0–9）× 2 个条件：brain（1314 DN → PCA128 → 3072 维窗口 → MLP）
  与 no-brain（8 路 drive 通道 → 192 维窗口 → 同结构 MLP）。两边同 40 epochs、Adam、
  同标签、同训练集/验证集/测试集。
- brain 的泊松噪声 seed 固定为 11（沿用 `train_decoder.simulate`），所以 seed 方差只覆盖
  读出层初始化与训练；不覆盖脑噪声。
- 指标用 `train_decoder.grade_note_abs` 的离线逐音符判定，加权准确率
  `(PERFECT + 0.7·GREAT)/n`；它是离线量，不是游戏结算屏的 accuracy。

## 3. 结果：无脑基线仍然更好（10/10 seeds、10/10 谱）

| 条件（10 seeds） | 10 张新 held-out 谱 加权准确率 | 范围 | tutorial | 每 seed 平均 P/G/M（782 音符） |
|---|---:|---:|---:|---:|
| brain | 90.68 ± 0.81 % | 89.34–91.88 % | 86.72 ± 3.15 % | 650.5 / 83.5 / 48.0 |
| no-brain | **96.93 ± 0.07 %** | 96.76–97.01 % | 98.38 % | 702.2 / 79.7 / 0.1 |

- 逐 seed 配对差（brain − no-brain）：**−6.25 个百分点**，sd 0.84，95% CI
  [−6.85, −5.65]，t(9)=−23.59，p=2.1×10⁻⁹；**brain 更好的 seed 0/10**。
- 逐谱差：brain 平均 88.70–93.15 %，no-brain 95.94–97.66 %；每张谱都是 no-brain 更高
  （0/10），差 −3.89 到 −8.31 个百分点。
- brain 每 seed 平均 48 个 miss（782 中 6.1%），0/10 个 seed 能全 Perfect/Great；
  no-brain 平均 0.1 个 miss（只在 seed 4 的 `random_109` 有 1 个 miss，9/10 个 seed 零 miss）。
- 和旧结论方向一致：**不是**“某个 seed 走运”或“阈值在 tutorial 上调过”造成的。

**边界**：这是离线 note-level 复现，不是新的一批真游戏或闭环局；测试谱仍由同一个合成
发生器生成；只变了读出层 seed，没有重新抽脑泊松噪声。它不能证明“连接组一定有害”，
只能说明在这个固定脑模型 + 这个读出层 + 这套评测里，去掉脑得到的 8 路输入已经更好。

数据：[replicate_eval.json](learning/replicate_eval.json) · [replicate_eval.log](learning/replicate_eval.log)
（原始 JSON 含每 seed 阈值、每谱 P/G/M 和逐谱配对差）。

复现（普通可写 checkout；本机 Python 写 repo 受限，所以把 `--out/--cache` 指到 scratch 再拷回）：

```bash
python -B brain/malecns/replicate_eval.py --out docs/evidence/learning/replicate_eval.json
```

耗时约 267 s（RTX 5070 Laptop，16 张谱 simulation ≈230 s，20 个 readout 训练 ≈37 s）。

## 4. Stage1 三因子条件反射：3 seeds → 30 seeds

旧版（v1.1）Stage1 只有 3 个 seed：paired 的 CS→MBON 计数 +0.63 ± 1.28 %、cs_only −1.30 %、
unpaired +0.06 %。我们用同一个脚本把 seed 0–29 全部跑完（每 seed × 3 模式，共 90 行；
20 trials，η=0.01，decay=0.99，CS 是左侧 tap ALPN 组 340 Hz×200 ms，探测 5 次取平均），
并在同一 seed 内做配对对比（两模式各自 `torch.manual_seed(seed)`，所以是同 seed 配对）。

| 模式（30 seeds） | CS→MBON 计数变化均值 ± sd | 95% CI | \|Δw\|₁ 均值 ± sd |
|---|---:|---:|---:|
| paired（CS 后立即 DA=+1） | **+1.67 ± 1.01 %** | [1.30, 2.05] | 10,370 ± 593 |
| cs_only（无 DA） | −0.31 ± 0.88 % | [−0.64, 0.01] | 0 |
| unpaired（CS 结束 500 ms 后才 DA） | +0.72 ± 0.99 % | [0.35, 1.09] | 4,197 ± 614 |

- **配对对比（同 seed，n=30）**：paired − cs_only = **+1.99 个百分点**，95% CI
  [1.57, 2.40]，t(29)=9.78，p=1.1×10⁻¹⁰（29/30 个 seed 为正）；
  paired − unpaired = **+0.96 个百分点**，95% CI [0.61, 1.30]，t(29)=5.69，p=3.8×10⁻⁶
  （27/30 个 seed 为正）。
- 权重侧：paired 平均改动 20,253/33,496 条边（均 \|Δw\|₁ 10,370）；cs_only 0 条；
  unpaired 也改了 4,197（延迟 500 ms 后 eligibility 已经衰减，但不是 0）。
- 30 seeds 里 paired 的计数增加为正的有 28/30 个；旧 3 seeds 的结果只是**样本太小**，
  不是错。v1.3 因此更正 v1.2 文档的一句话：**Stage1 的配对效应现在在行为读数
  （MBON spike 计数）上统计显著了**，但幅度只有 ~1.7 %，而且它仍只是 Stage1 的
  CS→MBON 响应，不是打游戏的成绩。
- 诚实的限定：unpaired 相对 cs_only 也是正的（均值 +0.72 %），说明“时间特异性”是
  有梯度而不是全有全无；因此最好把这读成“paired 最强、有衰减的 eligibility 信号”，
  不是严格的时序门。没有做多重比较校正；这两个对比是事先想看的方向。

数据：[stage1_conditioning_30.json](learning/stage1_conditioning_30.json) ·
[stage1_conditioning_30.log](learning/stage1_conditioning_30.log)（旧 3-seed 数据保留在
`learning/stage1_conditioning.json`）。复现：

```bash
python -B brain/malecns/stage1_conditioning.py --seeds 0 1 ... 29 --trials 20 \
  --eta 0.01 --decay 0.99 --out docs/evidence/learning/stage1_conditioning_30.json
```

耗时 748 s（RTX 5070 Laptop）。`stage1_conditioning.py` 的 v1.3 版本新增了 `mean_ci` 和
`paired_contrast`，输出 JSON 多了 `summary[*].mbon_change_pct` / `dw_abs_sum` 的
95% CI 与 `contrasts`（不改变旧字段或实验本身）。
