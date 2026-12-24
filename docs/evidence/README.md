# evidence/ — 原始日志与实验记录

这个目录保存「凭什么这么说」的材料。文档版本按时间排序：

- `controls.md` — v0.6：无脑基线 / 重连后重训
- `real_game.md` — v0.7：真游戏复跑、真游戏消融、高手 3★ 的 hold/rapid/boss
- `duration_fix.md` — v0.8：hold/rapid 时长修复 + 真游戏无脑基线
- `boss_mul_fix.md` — v0.10：boss Mul 连打修复（附 idx 混用的勘误）
- `airborne_fix.md` — v0.11：空中滞空状态机
- `wrapup_validation.md` — v0.12：airborne A/B、easy 修后补跑
- `learning.md` — v1.1–v1.2：KC→MBON 三因子可塑性（Stage1 机制，Stage2 clone 负结果；v1.2 30 局曲线 + 探索/RPE；原始日志 `learning/stage2/` 与 `learning/curve30/`）
- `replication_v13.md` — v1.3：无阈值泄漏的 10-seed × 10 新 held-out 谱离线复现（`learning/replicate_eval.json`）+ Stage1 30 seeds 置信区间（`learning/stage1_conditioning_30.json`）
- `stage1_readout.md` — v1.4：Stage1.5 离线读出检验（30 seeds 的 97 维 MBON vector → 平衡留一对最近质心；`learning/stage1_readout_raw.json` / `stage1_readout_summary.json`）
- `stage1_dn_readout.md` — v1.5：Stage1.6 DN 读出检验（30 seeds 的 1,314 维 DN vector → 平衡留一对最近质心；paired 不优于对照，**阴性**；`learning/stage1_dn_raw.json.gz` / `stage1_dn_summary.json`）
- `stage1_mbon_dn_readout.md` — v1.6：换靶点 MBON→DN（151 条边）30 seeds 读出、1,314 个单 DN 扫描、单通道→单 DN 最小闭环（**全部阴性**；`learning/stage1_mbon_dn_*`、`learning/stage1_reflex.json`）
- `showcase_recording.md` — v1.9：带原声的同一局真游戏 showcase 录制（高手 95.22 % S；屏幕 + `--record-brain` 全脑 + 解码器/刺激/手柄逐帧合成 + WASAPI loopback 音轨；**展示局，不是新实验**）
- `real_game_20261221/` — 2026-12-21 真游戏实验的原始 stdout 与汇总

**v1.7 清理**：删除 164 个 0 字节的 `brain_err.txt` / `godot_err.txt`（空 stderr 占位），补入被 `*.log` 规则漏掉的 `learning/stage1_conditioning.log`，并修正文档笔误与 lint；没有改动任何实验数据或数字。

**v1.8–v1.9 展示**：`../visualization/showcase/` 是同一局真游戏 showcase（成片 + poster + `real_game_record.npz`）。
v1.8 是无声版（94.35 % S，留在 tag v1.8）；v1.9 重录为带原声版（95.22 % S，AAC 立体声）。
它们只追加了展示局，不改任何已有均值或统计结论；详见 [`showcase_recording.md`](showcase_recording.md)。

## real_game_20261221/ 文件命名

| 名字 | 是什么 |
|---|---|
| `real1..3` | v0.7 萌新 1★ 的 3 局复跑 |
| `swap`, `randdecoder`, `rewire` | v0.7 真游戏消融 |
| `hard` | v0.7 高手 3★ 的一局 |
| `hard_extra` | 发现 `lp_start/lp_end/lp_cnt` 字段的排查局（修前） |
| `hard_fixed`, `easy_fixed` | v0.8 修时长后各 1 局 |
| `easy_nobrain` | v0.8 真游戏无脑基线（萌新） |
| `hard_fixed2/3`, `easy_fixed2/3` | v0.9 修后重复（每档 3 局） |
| `hard_bosmul`, `hard_bosmul2` | v0.10 boss-mul 修后 2 局 |
| `hard_airlock` | v0.11 airborne 开后 1 局 |
| `hard_airlock2`, `hard_noair`, `easy_airlock` | v0.12 收尾验证（airborne A/B + easy） |

每个 run 通常有两份文字日志（`<run>_adapter.txt` 与 `<run>_brain.txt`）：
adapter 的 log 里有 note 的 kind/lane/hit/dur/long_ptick 与每 5 秒的计数；
brain 的 log 里有 `frames/fps/busy/presses/last_t/dives`。`results_v*.txt` 是人工汇总，
逐版本的总结见各自的 md 文档。

## 数字口径

- **准确率 / 评级 / 得分 / 最大连击**：来自游戏结算屏截图（`images/real_game_*.png`）。
- **P / G / M 分布**：来自 MelonLoader `Latest.log` 的 `[JUDGE]` 行；用 `[CHART]` 事件时间切窗。
  结算屏显示的 P/G/M 与日志计数**对不上**（总数常是 133 等），原因不明 → 两边分开引用。
- 「判定结束约 119 s」= `[CHART]` 到最后一个 `[JUDGE]`；「190.7 s」是 chart→stage_end 墙钟。
- 每次真游戏的 `[JUDGE]` 行数不等于音符数（hold 的每个 tick 也会各有一条），所以只用来做分布与相对比较。

## 复现这些日志

真游戏需要：Muse Dash 6.9.0 + MelonLoader 0.7.3 + `musedash-mod/ReadNotesMod` 编译后的 dll，
`brain_adapter.py` + `brain_clone_loop.py --source=real`。见根 README 的「真 Muse Dash」。
克隆版的对照（v0.6）日志在根 `docs/evidence/` 下：
`no_brain_result.txt`、`rewire_retrain_result.txt`、`closedloop_results.txt`。
