# 补充对照（2026-12-21）：无脑基线 & 重训对照

这两项是回应「消融让成绩崩了 → 接线是必要的吗？」的对照。结论对项目是**不利的（negative）**，
但它把“能说什么”划得更准。原始输出在 `docs/evidence/`。

## 1. 无脑强基线（no-brain baseline）

代码：`brain/tools/no_brain_baseline.py`（`--baseline=drive` 是闭环里的使用方式）。

- 输入：**8 个刺激通道本身**（ground/air × tap/hold/rapid/release，0–340 Hz，÷340），不用脑、不用 PCA。
- 同样的 16 帧因果窗口 + 8 个一阶差分（8×24 = 192 维）、同一 MLP（128 隐层、3 个输出）：
  `Decoder(192)`，同一批标签（规则 bot）、同 4 张训练谱面（random_1/2/4/5）、同验证（random_3）、
  同 tutorial 测试、同 40 epoch Adam。
- 训练只需 3 秒（不用模拟 166,700 个神经元）。

### 离线（validation 阈值的口径）

| | 无脑基线 | 脑读出层（v0.5 的 decoder） |
|---|---|---|
| tutorial frame P/R — ground | .81 / .81 | .73 / .56 |
| — air | .89 / .91 | .81 / .86 |
| — mash | .92 / .99 | .79 / .99 |
| tutorial 判定 | **70 PERFECT / 4 GREAT / 0 MISS** | 62 P / 7 G / 5 M |
| validation 判定 | 65 P / 9 G / 0 M | 64 P / 5 G / 5 M |

### 闭环（同一套阈值 / 双押对齐 / mash 节奏）

`python brain/malecns/brain_clone_loop.py --source=clone --baseline=drive`，3 次：

| run | accuracy | P / G / M | HP | cleared |
|---|---|---|---|---|
| 1–3（完全相同） | **85.9%** | 67 / 0 / 11 | 32.4 | ✅ |

（基线是确定性的——没有脑噪声，三次逐位相同；score 11044，presses 172。）

作为对照，完好的脑在环 4 局是 74.6–81.7%，4/4 通关；后面补的几局在 74.6–82.3% 间。

## 2. 重训对照（rewire + retrain）

- `python brain/malecns/train_decoder.py --rewire`：与正常训练同一套代码/超参，只是 `Brain` 用
  `rewire_seed=12345, rewire_mode="perm"`（和之前 `--ablation=rewire` 用的同一个随机重连）。
- 离线 tutorial：**62 P / 8 G / 4 M**（validation 65 P / 9 G）；和完好脑训出来的 62 / 7 / 5 一样好。
- 闭环：`--ablation=rewire --decoder-tag=rewire`，3 次全部 **85.9% · 67 P / 0 G / 11 M · HP 32.4**。

对比之前的 `rewire` 消融（重连脑 + **完好脑上训的**解码器）：0% / 0%（不按键，失败）。
**重训后完全恢复**，而且和“完全不用脑”的无脑基线一样好。

## 怎么解读

- 之前的“不重训”消融（swap / rewire / randdecoder … 崩掉）只说明**解码器和这个脑是配对训练的**：
  换掉任意一边当然会错。它**不能**说明这个连接组是必要或不可替代的。
- **无脑基线**（完全不看神经活动）在离线与闭环都**不低于**脑在环——所以这套系统里能把游戏打好的是
  输入编码 + 训练出的解码器 + 工程控制逻辑，连接组在这里是一个**计算基质**，不是稀缺的“脑力”。
- 能继续诚实地说的：
  - 一个冻结的 166,700 神经元 MaleCNS 模型可以在 60 fps 闭环里驱动游戏并通关（工程 demo）；
  - 固定连接组上的动力学是确定性的、可复现的，并且有可测的时序结构（探针：类型 100% 线性可解码）；
  - **不能**说：接线被打乱成绩就崩 → 接线不可替代；也**不能**说这是「果蝇在打」。
- 一个可能的加强版（没做）：拿无脑基线去做真游戏、或给两边都调阈值后比较——目前无脑基线用的
  仍是脑模型的阈值（0.3/0.2）与后处理，它已经赢了，所以比较方向对脑更不利而不是更利。
- 本对照的局限：pipeline 的阈值/双押对齐仍是原先（在 tutorial trace 上调的）；只有 1 张 tutorial 测试谱面。

## 数字来源

- `brain/tools/no_brain_baseline.py` → `docs/evidence/no_brain_result.txt`
- `train_decoder.py --rewire` → `docs/evidence/rewire_retrain_result.txt`
- 闭环成绩 → `docs/evidence/closedloop_results.txt`
