# 一页速览：冻结连接组打音游（v1.8，2026-12-25）

> 只有两分钟？先看这一页。想听人话 → [story.md](story.md)；想看完整技术 → [README](../README.md)；想拍视频 → [video_plan.md](video_plan.md)。

## 一句话

我们用一颗果蝇的真实全脑接线图（MaleCNS v1.0：**166,700 个神经元、约 2,560 万条连接**）在 60 fps 的闭环里驱动两款音游，克隆版和真 Steam《Muse Dash》都通关过。**但它不是果蝇在打游戏。**

## 记三个事实

| 事实 | 数字（出处见下） |
|---|---|
| 真实连接组能实时在环 | 60 fps、每帧 8/8/9 步（2 ms/步）、约 10–12 ms/帧；克隆版 4/4 通关，真游戏萌新最高 **95.88 % S**、高手最高 **90.00 % S** |
| **不看大脑**的对照更好 | 克隆版无脑 85.9 %（脑 74.6–81.7 %）；真游戏无脑 **97.35 % S**；把接线打乱后**重训**读出层，成绩也回到 85.9 % |
| 想让连接组「学」也没有成功 | v1.1–v1.6 试了 KC→MBON、MBON→DN 两条三因子可塑性线、两种读出、单 DN 扫描、单通道最小闭环：全部阴性（0 次「学会」） |

**一句话结论**：这是一份关于「把真实大脑接进实时游戏」的诚实实验记录；赢的是我们训练过的读出层，不是这张接线图。

## 这条项目到底做了什么

1. **全脑实时**：LIF 模型跑完整 MaleCNS（166,700 个神经元），dt=2 ms；60 fps 时每帧要算 8/8/9 步。
2. **把游戏接上大脑**：把音符时间表翻译成 ALPN 8 路电刺激；读 1,314 个 DN 的计数 → PCA 128 → 16 帧窗口 → 小 MLP → 三个概率（地面 / 空中 / 连打）。
3. **两个游戏都做了**：自己写的 Godot 克隆版（实验台）+ MelonLoader mod + 虚拟 Xbox 手柄驱动真 Steam《Muse Dash》。
4. **认真做对照**：无脑基线、7 种消融、随机重连后重训、离线多 seed 复现、可塑性机制的 30-seed 条件反射检验。

## 最值得讲的反转

- 最初以为「打乱接线 → 成绩掉到 0 → 接线不可替代」。
- 但那时**没有重训读出层**。做了「无脑基线」和「重连后重训」两个对照之后：
  - 不看神经活动、只看 8 路输入 → 85.9 %，比脑在环还好；
  - 把接线打乱、但用同样的示范重新训练读出层 → 又回到 85.9 %。
- 所以能说的是「连接组可以 60 fps 在环」，**不能**说「必须靠这个连接组」或「果蝇在打」。

## 学习尝试（全部阴性）

| 阶段 | 试了什么 | 结果 |
|---|---|---|
| v1.1–v1.2 | KC→MBON 三因子可塑性；swap 反向任务 60 局（含探索/RPE） | 30.66 → 30.78 %，0/60 通关；没学会 |
| v1.3–v1.5 | 修复阈值泄漏；10 seeds × 10 新谱；MBON 读出、DN 读出 | 脑 90.68 % vs 无脑 96.93 %；DN 读出配对不优于对照 → KC→MBON 线停止 |
| v1.6 | 换靶点 MBON→DN（151 条边）；1,314 个单 DN 扫描；单通道→单 DN 最小闭环 | 全部阴性：operant 不优于 random，也没有单个 DN 过关 |

想看清全部数字：[stage1_mbon_dn_readout.md](evidence/stage1_mbon_dn_readout.md) · [learning.md](evidence/learning.md) · [replication_v13.md](evidence/replication_v13.md) · [stage1_readout.md](evidence/stage1_readout.md) · [stage1_dn_readout.md](evidence/stage1_dn_readout.md)

## 60 秒展示脚本（可直接照念）

1. **0–15 秒「它真的在玩」**：放绿色一条真 gameplay。字幕：166,700 个神经元、60 fps、没有摄像头。
2. **15–35 秒「但它不是唯一答案」**：同一首歌的无脑基线 97.35 % S > 脑在环 95.88 % S；重连后重训 85.9 %。
3. **35–55 秒「我们想让连接组学」**：三因子可塑性、30 seeds、60 局、单 DN、最小闭环；一次也没学会。

## 展示素材在哪

- **同一局真游戏 showcase**（v1.9，带原声）：[visualization/showcase/real_game_showcase.mp4](visualization/showcase/real_game_showcase.mp4) · [poster](visualization/showcase/real_game_showcase_poster.png)（Heart Message 高手 95.22 % S；屏幕 + 全脑 + 解码器 + 手柄 + WASAPI 原声）
- 仪表盘视频/静帧：[visualization/dashboard.mp4](visualization/dashboard.mp4) · [dashboard_still.png](visualization/dashboard_still.png)
- 3D 点云预览：[visualization/brain3d/preview.png](visualization/brain3d/preview.png)
- 真游戏结算屏：[images/real_game_easy_airlock.png](images/real_game_easy_airlock.png)（95.88 % S）· [images/real_game_hard_fixed.png](images/real_game_hard_fixed.png)（90.00 % S）
- 无脑基线：[images/real_game_easy_nobrain.png](images/real_game_easy_nobrain.png)（97.35 % S）
- 更多：[images/](images/) · [video_plan.md](video_plan.md)

## 别这么说

- ❌「果蝇学会了打游戏」 / ❌「接线图是不可替代的」
- ✅「我们把一个真实的、冻结的全脑连接组接进了 60 fps 闭环；它通关过；但无脑基线和重训对照说明，赢的是读出层。」
- ✅「我们试了几种生物可塑性规则，都没学会；这只否定我们试过的具体规则和预算。」

## 怎么复现

见 [README 的「快速开始」](../README.md) 与各 evidence 文档；数字与原始日志都在 [evidence/](evidence/) 下。
