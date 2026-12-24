# flybrain-musedash

**中文** | [English](README.en.md)

**一个冻结的果蝇全中枢连接组（MaleCNS v1.0：166,700 个神经元、约 2,560 万条连接）以 60 fps 实时在环，驱动一款两轨节奏游戏——克隆版 Godot 和真正的 Steam《Muse Dash》都通关过。**

**最重要的结果是负面的：** 不看神经活动的「无脑基线」成绩更好（克隆版 85.9% vs 脑在环 74.6–81.7%；真游戏 97.35% S）；把接线随机打乱后**重新训练**读出层，成绩也完全恢复（0% → 85.9%）。所以这个项目能证明的是「一个真实连接组可以 60 fps 在环驱动游戏」，**不是**「果蝇在打」或「这个连接组不可替代」。

> 个人、AI 辅助（vibe coding）的探索记录，不是同行评审工作。
> **先读：** [一页速览](docs/showcase.md) · [给普通人的故事](docs/story.md) · [文档索引](docs/README.md) · [视频方案](docs/video_plan.md) · [技术报告 (v0.1–v0.5)](docs/closed_loop_report.md) · [全部证据](docs/evidence/)

## 数字速览（多数实验 1–6 局；学习曲线 30 局 ×2；v1.3–1.6 是离线多 seed）

| 实验 | 结果 |
|---|---|
| 克隆版 · 完好脑 · 4 局 | **4/4 通关**，accuracy 74.6–81.7 % |
| 克隆版 · 7 种消融（不重训） | 0–36 %，全部失败 |
| 克隆版 · **无脑基线** | **85.9 % × 3**（确定性）→ 比脑在环还好 |
| 克隆版 · 随机重连脑 + **重训**解码器 | **85.9 % × 3**（不重训 0 %） |
| 真 Muse Dash · 萌新 1★ | v0.7 三局 80.88 / 88.24 / 90.59 %；v0.9 三局均 90.39 %；v0.12 最高 **95.88 % S** |
| 真 Muse Dash · 高手 3★ | v0.8 最高 **90.00 % S**；v0.9 三局均 89.42 % |
| 真 Muse Dash · **无脑基线**（萌新） | **97.35 % S**，连击 64 → 比脑在环还好 |
| 真 Muse Dash · 消融（v0.7） | swap 26.76 % D；randdecoder / rewire 中途失败（0 按键） |
| 当前默认配置 v0.12 | 高手 3 局 85.22 / 89.57 / 88.48（均 87.76）；萌新 95.88（1 局，airborne 开、dives=4） |
| 学习尝试 v1.1 · clone tutorial | KC→MBON 33,496 边三因子可塑性：swap 6 局 31.72 % vs 无塑性 29.58 % → 未学会；正常 1/3 通关（无塑性 5/5） |
| 学习延长 v1.2 · clone tutorial | swap 30 局接续 30.66 ± 4.28（斜率 −0.06/局）；加 σ=0.1 探索噪声 + RPE 的 30 局 30.78 ± 3.33（斜率 +0.03）→ 仍 0/60 通关 |
| 复现 v1.3 · 离线，无阈值泄漏 | 10 seeds × 10 张新 held-out 谱（782 音符）：脑 90.68 ± 0.81 % vs 无脑 96.93 ± 0.07 %；差 −6.25 pp（95% CI −6.85…−5.65，p 2×10⁻⁹）→ 0/10 seeds 脑更好；Stage1 30 seeds：paired−cs_only +1.99 pp（CI 1.57–2.40） |
| Stage1.5 读出 v1.4 · 离线，30 seeds | 97 维 MBON 向量，平衡留一对最近质心：paired 84.3 % vs cs_only 67.7 %、unpaired 76.3 %；paired−cs_only +16.7 pp（CI 5.4–27.9，p .0052）。但两个对照也高于 ~50 % 的置换 null → 只能读出「配对额外可分」 |
| Stage1.6 读出 v1.5 · 离线，30 seeds | 1,314 维 DN 向量，平衡留一对最近质心：paired 65.7 % vs cs_only 69.3 %、unpaired 76.0 %；paired−cs_only −3.7 pp（CI −20.4…+13.1，p .658）→ **配对不优于对照，阴性**；KC→MBON 线停止 |
| v1.6 Stage1.6R · 换靶点 MBON→DN，离线 30 seeds | 151 条边（72 正 / 79 负，符号保持）的三因子可塑性：DN 配对读出 72.3 % vs cs_only 69.3 %、unpaired 70.7 %；paired−cs_only +3.0 pp（p .709）→ **阴性**；单 DN 扫描、单通道最小闭环也阴性 |

（v0.7 的三局和 v0.8–0.12 的「修后」数字之间修了 hold/rapid 时长的 bug；细节在 evidence。）

## 它怎么工作

```
      克隆版 Godot / 真 Muse Dash + mod
         │ 每帧: {"t": ms, "notes":[{id,lane,kind,hit_at,duration}]}
         ▼
  brain_clone_loop.py
    ├─ 输入编码：每侧 ALPN 343 个神经元分 4 组 (tap/hold/rapid/release)
    │    tap: −320..0 ms 斜坡到 340 Hz；hold: 持续到 dur−100 ms + 松手前 release 脉冲
    │    rapid: 20 ms 开 / 30 ms 关
    ├─ 全脑：MaleCNS LIF，dt=2 ms，60 fps（每帧 8/8/9 步），gain=0.62，min_synapses=5
    ├─ 读出层（训练得到）：1314 个 DN 的 60 Hz spike 数 → PCA(128)
    │    → 16 帧窗口 + 8 个差分 (3072 维) → MLP(128) → ground / air / mash
    │    行为克隆：规则 bot 的按键当标签；4 张随机训练谱，tutorial 只做测试
    ├─ 后处理：2 帧平滑；滞回 0.30 按 / 0.20 松；双押对齐；mash → 50 ms 周期
    ▼
  立即回传 {"events":[{lane, action}]} → 虚拟 Xbox 手柄（真游戏）/ 游戏输入（克隆版）
```

默认配置里连接组始终不动（v1.1 的可塑性是 opt-in，见下）；我们训练的是读出层，输入编码也是我们设计的。**大脑没有摄像头/视觉**：
游戏把音符的时间表以数据送进来，我们把它翻译成 ALPN 上的刺激。
（更多细节：[closed_loop_report.md](docs/closed_loop_report.md)）

## 三个真游戏 bug（v0.8–v0.12）

| 版本 | bug | 修法 / 效果 |
|---|---|---|
| v0.8 | `long_ptick` 不是结束时间（≈ hit−1.075 s）→ hold/rapid 的 `dur` 恒为 0 | hold 用 `isLongPressStart…isLongPressEnd` 合并（尾−头）；rapid 用 `longPressCount×50 ms`（推断）→ 高手 85.00→90.00 % S，萌新 90.59→91.18 % S |
| v0.10 | `isBossNote` 覆盖 `isMul` → boss 连打被当 tap | 看消息里原生的 `mul` 字段 → idx268/276 从 MISS/GREAT 变 Perfect |
| v0.11–12 | 空中 0.46 s 不能二段跳 | 加了状态机（滞空想跳 → 先按地面急降再跳）；A/B：87.18 vs 87.76 → 无收益，**默认关**（`--airborne` opt-in） |

详细记录：[duration_fix](docs/evidence/duration_fix.md) · [boss_mul_fix](docs/evidence/boss_mul_fix.md) · [airborne_fix](docs/evidence/airborne_fix.md) · [wrapup_validation](docs/evidence/wrapup_validation.md)

## 学习尝试（v1.1–v1.6；游戏学习仍是负结果）

v1.0 之后，`learning` 分支加了**可选**的三因子可塑性：只有 KC→MBON 的 33,496 条边有 eligibility
（`e ← 0.99·e + pre·post`），收到 DA 才更新（`w += η·da·e`，η=0.01，钳位 0.05–4×w0）；
DA 来自 clone 的 Perfect/Great/Miss（+1/0/−1）与 rapid 完成（±0.5）。

- **Stage 1（无游戏条件反射）**：v1.1 的 3 seeds 里 paired 的 |Δw|₁ = 10,248，cs_only = 0，
  unpaired = 3,979；但 MBON spike 计数改变 +0.63 ± 1.28 %，当时不显著。
  **v1.3 扩到 30 seeds**：paired +1.67 ± 1.01 %，cs_only −0.31 %，unpaired +0.72 %；
  paired−cs_only = +1.99 pp（95% CI 1.57–2.40，p 1.1×10⁻¹⁰）→ 配对机制有真实但很小的行为读数信号。
- **Stage 2（clone tutorial，swap 反向输入）**：6 局塑性 31.72 ± 3.39 vs 无塑性 29.58 ± 5.45（全 failed）；
  随机 DA 对照 33.0；正常输入 + 塑性 3 局 1/3 cleared vs 无塑性 5/5 → **没学会**。
- **v1.2 延长 30 局 + 探索**：swap 接续 30 局 30.66 ± 4.28（斜率 −0.057/局，t −0.62，0/30 cleared）；
  加 σ=0.1 探索噪声 + RPE 的 30 局 30.78 ± 3.33（斜率 +0.029，t 0.41，0/30 cleared），vs 无塑性 29.58 ± 5.45 →
  **还是没学会**（60 局全 16 Miss）。
- **v1.3 复现**：把阈值选择移到验证谱 `random_3`，用 10 个读出层 seed × 10 张新 held-out 谱
  （782 音符）重测：脑 90.68 ± 0.81 % vs 无脑 96.93 ± 0.07 %，逐 seed 差 −6.25 pp
  （95% CI −6.85…−5.65），0/10 seeds、0/10 谱脑更好 → 「无脑更好」不是阈值泄漏或幸运 seed。
  这是**离线 note-level** 指标，不是游戏结算 accuracy；详见 [replication_v13.md](docs/evidence/replication_v13.md)。
- **Stage 1.5（v1.4，离线 30 seeds）**：把 Stage1 的 5+5 次 probe 留成 97 维 MBON 向量，
  用固定欧氏最近质心分类。平衡留一对准确率 paired 84.3 %、cs_only 67.7 %、unpaired 76.3 %；
  paired−cs_only +16.7 pp（95% CI 5.4–27.9，p .0052）→ 配对在脑状态上留下可读出的额外差异。
  但两个对照的 97-D 状态也高于 label-permutation null（p .001）→ 重复 probe 本身也会漂移；
  且这不等 DN 会用，更不等游戏学会。详见 [stage1_readout.md](docs/evidence/stage1_readout.md)。
- **Stage 1.6（v1.5，离线 30 seeds）**：同一批 Stage1 probe 改留 1,314 维 DN spike 计数向量，
  同样做平衡留一对最近质心：paired 65.7 %、cs_only 69.3 %、unpaired 76.0 %；paired−cs_only
  −3.7 pp（95% CI −20.4…+13.1，p .658）。4 个读出指标的配对差都不显著；三个条件又都高于
  各自的 permutation null → 重复 probe 有漂移，但**配对没有任何额外可分性传到 DN**。
  按事先定下的判据停止 KC→MBON 可塑性线。详见 [stage1_dn_readout.md](docs/evidence/stage1_dn_readout.md)。
- **v1.6 · 换靶点到 MBON→DN（151 条边，72 正 / 79 负，符号保持）**：30 seeds。权重确实变
  （paired |Δw|₁ 6.67 vs cs_only 0），但 DN 的配对读出 paired 72.3 % vs cs_only 69.3 %、
  unpaired 70.7 % → paired−cs_only +3.0 pp（p .709），**阴性**。逐个扫描 1,314 个 DN
  （maxT 置换 p .903 / .298，BH<.05 = 0）、单通道→单 DN 的 operant vs random 最小闭环
  （DN 变化差 +1.7 pp，p .624）也都没有看到学习。详见 [stage1_mbon_dn_readout.md](docs/evidence/stage1_mbon_dn_readout.md)。
- 默认关闭（`--plasticity` opt-in；每局 `--plastic-load/--plastic-save` 可接续）。
  详见 [learning.md](docs/evidence/learning.md)，原始日志 [docs/evidence/learning/](docs/evidence/learning/)。

## 可视化

![real-game showcase poster](docs/visualization/showcase/real_game_showcase_poster.png)

**v1.9 · 同一局真游戏 showcase（带原声）**：[real_game_showcase.mp4](docs/visualization/showcase/real_game_showcase.mp4)
（2560×1440 · 30 fps · 123.5 s · 48 kHz 立体声）。左边是真 Muse Dash，右上是同一局全脑记录，
下方四卡是同一帧的 ALPN 刺激 / DN / 读出层概率 / 手柄按键。这局是 Heart Message 高手，
结算屏 95.22 % S（174 P / 16 G / 6 M；日志 200 P / 66 G / 4 M）— 展示局，不进此前均值与显著性。
数据 [real_game_record.npz](docs/visualization/showcase/real_game_record.npz) ·
说明 [showcase_recording.md](docs/evidence/showcase_recording.md)。

![dashboard preview](docs/visualization/dashboard_preview.gif)

（40.5 s / 1600×900 / 30 fps 视频：[dashboard.mp4](docs/visualization/dashboard.mp4) · 静帧 [dashboard_still.png](docs/visualization/dashboard_still.png)）

左：两轨游戏；右上：8 路刺激；右中：80 个最活跃的 DN；右下：decoder 三个概率。
来自一局 81.3 % 通关（57P/8G/12M）。数据/重渲染命令见 [docs/visualization/README.md](docs/visualization/README.md)。

![3D brain point cloud](docs/visualization/brain3d/preview.png)

`docs/visualization/brain3d/` 是原生 WebGL 网页（无外网依赖）：**139,662 个有坐标的神经元** 3D 点云、按脑区上色、
30 fps 点亮有 spike 的神经元；可拖动/缩放/时间轴/0.25–4× 速度。本地：

```bash
python -m http.server 8000 -d docs/visualization/brain3d     # → http://localhost:8000/
```

**实时版**（SSE，30 Hz）：`python brain/malecns/brain_clone_loop.py --serve 8770` → `http://127.0.0.1:8770/?live=1`。

## 仓库结构

```
README.md
brain/malecns/     brain.py（MaleCNS LIF 包装）· encoding.py（音符→ALPN）· decoder.py（读出层）
                   train_decoder.py · brain_clone_loop.py（闭环客户端）· stage1_conditioning.py · stage1_readout.py
                   stage1_single_dn.py · stage1_reflex.py · replicate_eval.py
                   probe_*.py · fetch.py/build_graph.py
                   decoder_model*.pt / decoder_artifacts*.npz（主模型 + 无脑/重训对照）
brain/tools/       render_dashboard.py · render_showcase.py · build_brain3d.py · live_server.py · no_brain_baseline.py
brain/tests/       test_core.py（8 项 CPU 单元测试）· test_plasticity.py（8 项可塑性测试，需数据）
                   · test_stage1_readout.py（5 项 Stage1.5–1.6 读出检查）· test_stage1_single_dn.py（3 项单 DN 扫描检查）
clone/             Godot 4.7 两轨音游（脚本 scripts/ · 谱面 charts/ · 33 项无头测试 tests/）
musedash-mod/      MelonLoader mod（ReadNotesMod）· brain_adapter.py · prebuilt/ReadNotesMod.dll
docs/              索引 docs/README.md · showcase.md · story.md · video_plan.md · closed_loop_report.md
                   evidence/（本批实验与原始日志）· images/ · visualization/
```

**读代码顺序**：`brain_clone_loop.py` → `encoding.py` → `brain.py` → `decoder.py` → `train_decoder.py`。

## 快速开始（克隆版，不需要 Muse Dash）

需要 Python 3.11+、CUDA torch、Godot 4.7；约 3 GB 磁盘。

```bash
pip install -r requirements.txt

# 1) MaleCNS v1.0 数据（CC BY 4.0，约 1.06 GB）
cd brain/malecns && python fetch.py && python build_graph.py && cd ../..

# 2) Eon fly-brain 代码（GPL-2.0，不随仓库分发）
#    https://github.com/philshiu/Drosophila_brain_model → brain/eon/fly-brain-main/
#    （brain.py 会 import brain/eon/fly-brain-main/code/run_pytorch.py）

# 3) Godot 先生成类缓存（首次约 1 分钟）
Godot_v4.7.2-stable_win64_console.exe --headless --path clone --editor --quit-after 120
# 4) 起克隆版（等大脑连上才开始计时）
Godot_v4.7.2-stable_win64_console.exe --headless --path clone --quit-after 12000 -- --brain --headless-run
# 5) 另一个终端：大脑客户端
python brain/malecns/brain_clone_loop.py
```

应看到 `RESULT {... "reason":"cleared"}`。
**自检**：`python brain/tests/test_core.py -v`（8 项 CPU 测试，不需要数据/GPU）；
Godot：`Godot... --headless --path clone --script res://tests/test_core.gd --quit-after 300`（33 项）。
**对照**：`--ablation=swap|rewire|…`；`--baseline=drive`（无脑）；`--decoder-tag=rewire`。
**重训**：`python brain/malecns/train_decoder.py`（约 2–3 分钟；会覆盖主 decoder 文件）。

## 真 Muse Dash（可选）

需要 Muse Dash 6.9.0（Steam）+ MelonLoader 0.7.3 + .NET 6 SDK。步骤、编译、坑见
[musedash-mod/README.md](musedash-mod/README.md)。简要：

```bash
python musedash-mod/brain_adapter.py --trigger=start.trig --timeout=480   # 连 8766，听 8765
python brain/malecns/brain_clone_loop.py --source=real                    # 另一个终端
# 写 start.trig → adapter 用虚拟 Xbox 手柄按 A 开局
```

脚本会过滤 `cfg_type=7` 的蓝 Music 音符。`--airborne` 默认关（A/B 无收益，见上）。
真游戏其他常用开关：`--source=real --baseline=drive`、`--ablation=swap`。

## 诚实边界（摘要）

- **不是「果蝇学会了打游戏」**：默认连接组冻结，训练的是输入编码与读出层（行为克隆自规则 bot）；v1.1–v1.6 的可塑性也还没学会。
- **不是「连接组必要」**：无脑基线更好；重连后重训恢复（见 [controls.md](docs/evidence/controls.md)）。
- ⚠️ 真游戏样本小（1–4 局）；学习曲线 30 局但仍为单 seed 链；泊松噪声。v1.3 的读出层复现是 10 seed × 11 谱离线评测、Stage1 是 30 seed 带 CI；闭环与真游戏仍没有显著性检验。
- ⚠️ v1.0 的闭环阈值与双押对齐参数在 tutorial trace 上调过（轻微测试集泄漏）；v1.3 只用验证谱选阈值，但只覆盖离线评测。读出层只用 4 张随机谱训练。
- ⚠️ 克隆版是自定规则的实验台（判定/血量/计分自定），与真 Muse Dash 不同，判定窗口未核对。
- ⚠️ 真游戏只有一首 Heart Message、两个难度；rapid 的 `dur = lp_cnt×50 ms` 是推断。
- ⚠️ 结算屏的 PERFECT/GREAT/MISS 计数与 [JUDGE] 日志对不上（我们分别引用：分数看屏、分布看日志）。
- ⚠️ v0.1 的 4/4 是 4 局；v0.2 清理后另跑 3 局是 2 通 1 败（同样 16 Miss，HP 0/1.6/7.6）→ 成功率不是 100%。
- ⚠️ v1.1–v1.2 的 KC→MBON 三因子可塑性改了权重但没学会（swap 6 局 31.72 vs 无塑性 29.58；正常 1/3 cleared）；v1.2 30 局 30.66、探索 σ0.1+RPE 30.78 → 仍没学会；默认关。
- ⚠️ v1.4 Stage1.5 只说明配对后的 MBON 状态比两个对照更可分；对照本身也高于置换零分布（重复 probe 效应），且这只是离线线性可读性，不等于 DN 用到或游戏学习。
- ⚠️ v1.5 Stage1.6 的 DN 读出是**阴性**：paired 65.7 % 不高于 cs_only 69.3 %、unpaired 76.0 %；只测了一个固定的最近质心读出，不能证明 DN 不用该信号，但按预定判据已停止 KC→MBON 线。
- ⚠️ v1.6 把可塑性换到 MBON→DN（151 条边）、做单 DN 扫描和单通道最小闭环也全阴性；这些只否定已测的具体规则、靶点、任务和预算，不能推出「生物可塑性不行」。
- ⚠️ 更完整的边界与更正见 [docs/evidence/](docs/evidence/) 与 [closed_loop_report.md](docs/closed_loop_report.md) 的「诚实边界」。

## 数据、许可与出处

- **MaleCNS v1.0**（FlyEM / HHMI Janelia）— **CC BY 4.0**，<https://male-cns.janelia.org/>；数据由 `brain/malecns/fetch.py` 下载，不入库。
- **Eon Systems Drosophila_brain_model** — **GPL-2.0**，<https://github.com/philshiu/Drosophila_brain_model>；不随仓库分发。
- **Muse Dash** — (c) PeroPeroGames；仓库不含游戏素材；`musedash-mod/` 只读本机安装并驱动虚拟手柄。
- 本仓库自有代码：**MIT**（见 [LICENSE](LICENSE)）。
- 之前 `clone/addons/godot_ai`（开发用的编辑器 MCP 插件）已从仓库移除；它只与开发工具有关，与游戏无关。

## 版本历史

公开仓库从 **v1.0** 开始（单个初始提交）。下面 v0.1–v0.12 是本地开发期间的版本记录（旧历史未上传）。

`v0.1` 快照 → `v0.2` 清理 → `v0.3` dashboard → `v0.4` 3D 点云 → `v0.5` SSE 实时 → `v0.6` 对照（负结果）→ `v0.7` 真游戏复跑/消融/高手 → `v0.8` 时长修复+真游戏无脑基线 → `v0.9` 修后 3+3 局 → `v0.10` boss Mul 修复 → `v0.11` 滞空规则 → `v0.12` A/B 默认关+easy → **`v1.0` 文档/仓库整理 + 故事 + 视频方案** → **`v1.1`（`learning` 分支）学习尝试：KC→MBON 三因子可塑性，负结果** → **`v1.2` 30 局曲线 + 探索/RPE：还是没学会** → **`v1.3` 无泄漏多 seed 复现 + Stage1 30 seeds** → **`v1.4` Stage1.5：配对后 MBON 状态更可分（对照也有漂移；仍非游戏学习）** → **`v1.5` Stage1.6：DN 读出阴性，KC→MBON 线停止** → **`v1.6` 换靶点 MBON→DN + 单 DN 扫描 + 单通道最小闭环：全阴，学习线暂停** → **`v1.7` 仓库收尾：删 164 个 0 字节日志、补回缺失的证据日志、清理 lint/文档笔误** → **`v1.8` 同一局真游戏 showcase：屏幕 + 全脑 + 读出层 + 手柄逐帧合成** → **`v1.9` 带原声重录：同一首高手 95.22 % S，WASAPI loopback 音轨混入**。

（这个仓库是 AI 辅助的 vibe coding 个人记录；请以文档里的数字与边界为准。）
