# docs/ — 从这里开始

主入口是仓库根的 [README.md](../README.md)。下面按「你是谁 / 想了解什么」指路。

| 你想知道 | 读这个 |
|---|---|
| 两分钟看完整个项目 | [showcase.md](showcase.md) |
| 完全不懂代码，想听人话版的故事 | [story.md](story.md) |
| 项目现在能说什么、不能说什么 | [../README.md](../README.md) 的「诚实边界」；[evidence/](evidence/) |
| 完整技术报告（v0.1–v0.5 阶段） | [closed_loop_report.md](closed_loop_report.md) |
| 后面对照、真游戏实验、学习与复现（v0.6–v1.8） | 下表 + [evidence/](evidence/) |
| 怎么拍视频 | [video_plan.md](video_plan.md) |
| 可视化（真游戏 showcase / dashboard / 3D 点云 / 实时网页） | [visualization/README.md](visualization/README.md) · [visualization/brain3d/README.md](visualization/brain3d/README.md) |
| 截图 | [images/](images/) |

## evidence/ 对照与实验（按版本）

| 文档 | 版本 | 一句话 |
|---|---|---|
| [controls.md](evidence/controls.md) | v0.6 | **负面结论**：无脑基线 85.9%、重连后重训 85.9% → 连接组不是必要的 |
| [real_game.md](evidence/real_game.md) | v0.7 | 真 Muse Dash 复跑 3 局、真游戏消融、高手 3★（hold/rapid/boss） |
| [duration_fix.md](evidence/duration_fix.md) | v0.8 | long_ptick 不是结束时间 → 时长 bug；修后 90.00 % S / 91.18 % S；真游戏无脑基线 97.35 % S |
| [boss_mul_fix.md](evidence/boss_mul_fix.md) | v0.10 | boss 连打被当 tap（isBossNote 覆盖 isMul）→ 用 mul 字段修 |
| [airborne_fix.md](evidence/airborne_fix.md) | v0.11 | 滞空 0.46 s 规则的状态机（后来 A/B 无收益 → 默认关） |
| [wrapup_validation.md](evidence/wrapup_validation.md) | v0.12 | airborne A/B（87.18 vs 87.76 → 默认关）；easy 修后 95.88 % S |
| [learning.md](evidence/learning.md) | v1.1–v1.2 | **负面结论**：KC→MBON 33,496 边三因子可塑性（Stage1 机制 + Stage2 clone 31.72 vs 29.58；v1.2 30 局曲线 30.66、探索+RPE 30.78 → 没学会） |
| [replication_v13.md](evidence/replication_v13.md) | v1.3 | 无阈值泄漏的 10 seeds × 10 新 held-out 谱复现：脑 90.68 ± 0.81 % vs 无脑 96.93 ± 0.07 %（0/10 seeds 脑更好）；Stage1 扩到 30 seeds，paired−cs_only +1.99 pp（CI 1.57–2.40） |
| [stage1_readout.md](evidence/stage1_readout.md) | v1.4 | Stage1.5 离线读出：97 维 MBON 向量，balanced 留一对 paired 84.3 % vs cs_only 67.7 %、unpaired 76.3 %；paired−cs_only +16.7 pp（p .0052），但 controls 也有状态漂移；非游戏学习 |
| [stage1_dn_readout.md](evidence/stage1_dn_readout.md) | v1.5 | Stage1.6 DN 读出（阴性）：1,314 维 DN 向量，balanced 留一对 paired 65.7 % vs cs_only 69.3 %、unpaired 76.0 %；paired−cs_only −3.7 pp（p .658）→ 配对不优于对照，KC→MBON 线停止 |
| [stage1_mbon_dn_readout.md](evidence/stage1_mbon_dn_readout.md) | v1.6 | 换靶点 MBON→DN（151 边）30 seeds 阴性；单 DN 扫描 maxT p .903 / .298、BH<.05=0；单通道最小闭环 operant−random +1.7 pp（p .624）→ 全部阴性 |
| [showcase_recording.md](evidence/showcase_recording.md) | v1.9 | 同一局真游戏 showcase（带原声）：屏幕 + `--record-brain` 全脑 + 解码器/刺激/手柄逐帧合成 + WASAPI loopback 音轨；高手 95.22 % S（展示局，不改实验结论） |

**v1.7** 是仓库清理（删 164 个 0 字节日志、补回 `stage1_conditioning.log`、修 lint/文档笔误），没有新增实验数字。

**v1.8** 是展示素材：把同一局真游戏（Heart Message 高手，94.35 % S）的 1920×1080 屏幕采集与
`--record` / `--record-brain` 数据按帧合成 2560×1440 / 30 fps 成片（无声）。
**v1.9** 用同样的版式重录了一局（Heart Message 高手，95.22 % S）并用 WASAPI loopback 录下扬声器原声，成片 123.5 s、48 kHz 立体声；v1.8 的无声版留在 tag `v1.8`。数字属于这一局，未改实验结论。

`evidence/real_game_20261221/` 是 2026-12-21 真游戏那一批的**原始日志**：

- `<run>_adapter.txt` = `brain_adapter.py` stdout（收到的 note、kind/lane、音符字段）
- `<run>_brain.txt` = `brain_clone_loop.py` stdout（fps、busy、presses、dives）
- `results*.txt` = 每个版本的人工汇总（含结算屏数字与 [JUDGE] 计数）
- 截图在 `images/`

读证据时请记住：样本都很小（1–4 局），大脑有泊松噪声；accuracy / 评级 / 得分取结算屏照片，
判定分布取 MelonLoader 的 `[JUDGE]` 日志（两者对不上，见 README「诚实边界」）。
