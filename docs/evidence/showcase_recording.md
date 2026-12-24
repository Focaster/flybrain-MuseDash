# v1.8（2026-12-25）：同一局真游戏 showcase（屏幕 + 全脑 + 解码器 + 手柄）

**这是展示素材，不是新实验结论。** v1.8 把 v0.12 配置的一次真 Muse Dash 对局
（Heart Message feat. Aoi Tokimori · 高手）的**屏幕画面与同一局的全部推理数据**按帧合成了一支片子：

- 左：真游戏画面（1920×1080 客户端区，60 fps 采集）；
- 右上：同一局 `--record-brain` 的点云（139,662 个有坐标的神经元，活跃者亮黄）；
- 下方四卡：8 路 ALPN 刺激、1,314 个 DN 的 spike 栅格、训练好的读出层概率、虚拟手柄收到的 A/↑ 按键。

这正是第一次把「展示视频里的游戏画面」和「把它打出来的大脑活动」做成**同一局、同一时间轴**。
之前只有克隆版的 `docs/visualization/dashboard.mp4` 或零散的真游戏结算截图。

## 这一局

| 项目 | 值 |
|---|---|
| 日期 / 配置 | 2026-12-25；`--source=real`，默认（连接组冻结，无 plasticity，`--airborne` 未开） |
| 曲目 / 难度 | Heart Message feat. Aoi Tokimori / 高手 3★ |
| 结算屏 | 准确率 **94.35 % S**，最大连击 **113**，得分 **84875**，PASS；屏上 164 P / 31 G / 1 M |
| MA `[JUDGE]` 日志 | 276 条：**190 P / 86 G / 0 M**（与屏上分布不能混用，见 [evidence/README.md](README.md) 的数字口径） |

这是追加的 showcase 局——只追加一局、不进入任何已有对照的均值或「最高分」宣称；
v0.1–v1.7 文档里的旧高手最高是 90.00 % S（v0.8），本局不改那些样本的均值或显著性结论。
本局分数比旧样本高，但 n=1，不能当作解码器/大脑变好的证据。

## 产物

| 文件 | 大小 | 行 / 列 |
|---|---:|---|
| [`docs/visualization/showcase/real_game_showcase.mp4`](../visualization/showcase/real_game_showcase.mp4) | 82,935,409 B | 2560×1440 · 30 fps · 3,624 帧 · 120.8 s · 无声 |
| [`docs/visualization/showcase/real_game_showcase_poster.png`](../visualization/showcase/real_game_showcase_poster.png) | 1,513,067 B | 取自成片第 900 帧（原游戏 40.2 s） |
| [`docs/visualization/showcase/real_game_record.npz`](../visualization/showcase/real_game_record.npz) | 902,221 B | 同一局的 `--record` 数组，见下 |

`record.npz`：`t (8657,)`、`drive (8657, 8)`、`dn (8657, 1314, int16)`、`prob (8657, 3)`、
`want (8657, 2)`、`mash (8657,)`。`t` 是 `time.monotonic()` 相对 loop 起点的毫秒：
开头约 5.8 s（前 348 帧）走游戏计时器，**不单调**；渲染器只用第 348 帧以后的单调段做对齐。
`brain_bits.npy`（180,394,694 B）是 `--record-brain` 的 `np.packbits(counts > 0)`（default big-endian，
每帧 20,838 字节，`np.unpackbits(row)[:166700]` 还原）——太大不入库；
`game.mp4`（原始屏幕采集 1920×1080 / 60 fps，150 s，382,301,128 B）也不入库。
要重渲染，需要这两份**未入库**原始文件与 `brain/malecns/neurons.parquet`（按 README 的 fetch 步骤恢复）。

## 对齐与复现

- 屏幕采集：ffmpeg `gdigrab` 取窗口客户区 `1920×1080`，60 fps。原始游戏时间轴上，从 **10.2 s**
  开始（音乐将要开始）裁到 **128.0 s**（结算屏出现、成就弹窗压暗画面之前），按 30 fps 取帧。
- 逐帧对齐：`brain_clone_loop.py` 的 `t` 相对 loop 起点；`time_offset=10.199`
  （由 `[CHART#1] tick=1.467` 与首尾 judge 时间反推），即 `视频时间 = t/1000 + 10.199`。
  渲染器在 `t[348:]` 上按二分找当前视频时间的 index，并显示原游戏时间。
- 结尾：128.0 s 帧里分数还滚到 75,868，所以另外把**结算完成、无弹窗的 1920×1080 截图**
  缩放盖在游戏槽 3 秒——成片 3,534 + 90 帧 = 3,624 帧，120.8 s。其它面板维持最后一帧记录。
- 复现（`--out` 必须写 scratch；Python 子进程对本仓库 docs 目录没有写权限，成片要再 `Copy-Item` 回去）：

```bash
python brain/tools/render_showcase.py \
  --record docs/visualization/showcase/real_game_record.npz \
  --brain-bits /path/to/brain_bits.npy \
  --neurons brain/malecns/neurons.parquet \
  --game-video /path/to/game.mp4 \
  --start 10.2 --end 128.0 --fps 30 --time-offset 10.199 --crf 22 \
  --out /tmp/real_game_showcase.mp4 \
  --outro-image /path/to/result_client.png --outro-seconds 3 \
  --run-label "同一局 · Heart Message feat. Aoi Tokimori · 高手 · 真游戏" \
  --score-label "94.35% S · 190 Perfect / 86 Great / 0 Miss"
```

初版 CRF17 为 131,582,454 B，超过 GitHub 的 100 MB 单文件限制；v1.8 最终入库的是
**CRF22、82,935,409 B** 的同一片（SHA-256 `68DF8DE9C586C4294C23373EFECBF1D316C59FC6971C601C06219F616F918FB4`），
抽帧检查字/图仍清晰。`ffprobe` 验证：3,624 帧、30 fps、120.8 s、2560×1440、无音轨。

**它不证明的**：这只是把已经发生的事情录下来了。它不是新的一批对照，不改 v1.1–v1.6
「学习全部阴性」、v1.3「无脑基线更好」、或既有 1–4 局样本的统计边界。
