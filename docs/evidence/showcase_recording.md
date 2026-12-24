# v1.9（2026-12-25）：带原声的同一局真游戏 showcase（屏幕 + 全脑 + 解码器 + 手柄）

**这是展示素材，不是新实验结论。** v1.8 的成片只抓了屏幕（`ffmpeg gdigrab`）并输出 `-an`，
所以没有声音。v1.9 用相同配置又录了一局（Heart Message feat. Aoi Tokimori · 高手），
同时用 WASAPI loopback 录下系统默认扬声器的输出，把**这一局的原声**和同一局的
`--record` / `--record-brain` 数据按帧合成了同一支片子：

- 左：真游戏画面（1920×1080 客户端区，60 fps 采集）；
- 右上：同一局 `--record-brain` 的点云（139,662 个有坐标的神经元，活跃者亮黄）；
- 下方四卡：8 路 ALPN 刺激、1,314 个 DN 的 spike 栅格、训练好的读出层概率、虚拟手柄收到的 A/↑ 按键；
- 音轨：同一局的游戏音乐与音效（48 kHz 立体声 AAC，192 kbit/s）。

## 这一局

| 项目 | 值 |
|---|---|
| 日期 / 配置 | 2026-12-25；`--source=real`，默认（连接组冻结，无 plasticity，`--airborne` 未开） |
| 曲目 / 难度 | Heart Message feat. Aoi Tokimori / 高手 3★ |
| 结算屏 | 准确率 **95.22 % S**，最大连击 **57**，得分 **75350**，PASS；屏上 174 P / 16 G / 6 M |
| `[JUDGE]` 日志 | 270 条：**200 P / 66 G / 4 M**（与屏上分布不能混用，见 [evidence/README.md](README.md) 的数字口径） |

这是追加的 showcase 局——只追加一局、不进入任何已有对照的均值或「最高分」宣称；
v0.1–v1.7 文档里的旧高手最高是 90.00 % S（v0.8），本局不改那些样本的均值或显著性结论。
本局分数比旧样本高，但 n=1，不能当作解码器/大脑变好的证据。

v1.8 的无声局（94.35 % S、84875 分、连击 113）仍保存在 tag `v1.8`；当前 `main`
的 showcase 与对应证据全部是上面这一局 v1.9。

## 产物

| 文件 | 大小 | 说明 |
|---|---:|---|
| [`docs/visualization/showcase/real_game_showcase.mp4`](../visualization/showcase/real_game_showcase.mp4) | 87,062,711 B | 2560×1440 · 30 fps · 3,706 帧 · 123.533 s · H.264 + AAC 48 kHz 立体声 |
| [`docs/visualization/showcase/real_game_showcase_poster.png`](../visualization/showcase/real_game_showcase_poster.png) | 789,376 B | 成片 20.0 s 的 2560×1440 静帧（原游戏 20.0 s，6 combo 时的实战帧） |
| [`docs/visualization/showcase/real_game_record.npz`](../visualization/showcase/real_game_record.npz) | 931,152 B | 同一局的 `--record` 数组，8,925 帧 |

SHA-256：

| 文件 | SHA-256 |
|---|---|
| `real_game_showcase.mp4` | `6707E0AEBA736B0EBB194C7B1438767B481BEC73F45B4EB67008CCA80F7A29A3` |
| `real_game_showcase_poster.png` | `AD577B872CA72A8E4786B2605C41AF6655A92A0506622FCC87CB2EBB2EF6C8D6` |
| `real_game_record.npz` | `0268005C6E336BDCFBF537B8FC77650BD0EE56C8A51091882078103C2B45338F` |

同一局还有四份原始落盘（在 `.tmp/v19/real_v19_audio/`，太大，**未入库**）：

- `game.mp4` — 408,671,269 B，1920×1080 / 60 fps / 150 s 的屏幕采集；
- `audio.wav` — 28,800,044 B，48 kHz 立体声 16-bit PCM，7,200,000 帧 / 150 s（另附 `audio.wav.json` 的起止时间、峰值、RMS）；
- `brain_bits.npy` — 185,979,278 B，`--record-brain` 的 `np.packbits(counts > 0)`（默认 big-endian，每帧 20,838 字节，`np.unpackbits(row)[:166700]` 还原 166,700 个神经元）；
- `brain_out.txt`、`adapter_out.txt` — 该局 stdout。

`record.npz`：`t (8925,)`、`drive (8925, 8)`、`dn (8925, 1314, int16)`、`prob (8925, 3)`、
`want (8925, 2)`、`mash (8925,)`。`t` 是适配器 Clock 送来的游戏时间
（`timeFromMusicStart`，毫秒），**不是 loop 本地的 `time.monotonic()`**：上一版文档把它写成相对
loop 起点是错的。本局前 604 帧（index 0–603）计时器有重置/大跳（96 个 `dt <= 0`），
从 **index 604** 起单调（22.0 → 133,573.9 ms，中位步长 15.5 ms）；渲染器只在 `t[604:]` 上做二分。
本局 `want` 的两列非零数 513 / 863，`mash` 522。

## 对齐与复现

- 屏幕采集：ffmpeg `gdigrab` 取窗口客户区 `1920×1080`，60 fps，150 s。
- 逐帧对齐：**`视频时间 = record.t/1000 + 9.459`**。由 `[CHART#1] tick=1.467` 与首判
  `[JUDGE] 00:43:39.446` 反推：39.446 − 28.520324（`game.mp4` CreationTime）− 1.467 = 9.459；
  `#3` tick=2.448 同式得 9.458，一致。渲染器在 `t[604:]` 上按二分找当前视频时间的 index，
  并显示原游戏时间。
- 成片裁剪：**9.459 → 130.0 s**（120.541 s，30 fps → 3,616 帧）。127 s 时分数还在滚动，
  129 s 是完整、无弹窗的结算（95.22 % S / 75350 / 连击 57）；再盖 3 秒 / 90 帧真实结算截图
  → **3,706 帧 / 123.533 s**。其它面板保持最后一帧记录。

### 原声怎么来的

- 用 `soundcard` 0.4.6 的 WASAPI loopback 打开默认扬声器
  （扬声器 (Realtek(R) Audio)）的 loopback 麦克风，在整局（含选歌/结算）录 150.000 s：
  **48 kHz 立体声，7,200,000 帧，peak 0.98749，RMS 0.26655**。
- 音频起点比视频起点晚 **0.407723 s**（`audio.wav` 的 `start_epoch` − `game.mp4` 的
  CreationTime），所以取音轨的 **9.051277 s** 起（= 9.459 − 0.4077）、与画面同长 123.533 s。
- 第一次直接 mux 后有 32 个样本被削顶（11.86 M 样本中），重做时加 `volume=-0.8dB`
  （不是响度归一化，只是留 headroom）：解码后 peak 32,353、0 个 clipped、RMS 0.2573。
- 交到播放器的是 **AAC 192 kbit/s / 48 kHz / stereo**；`ffprobe` 的两个流是
  H.264 2560×1440 30 fps 3,706 帧 + AAC 48 kHz stereo 5,792 帧，成片时长 123.533 s。

复现（`--out` 必须写 scratch——Python 子进程对本仓库 docs 目录没有写权限，成片要再
`Copy-Item` 回去）：

```bash
python brain/tools/render_showcase.py \
  --record docs/visualization/showcase/real_game_record.npz \
  --brain-bits /path/to/brain_bits.npy \
  --neurons brain/malecns/neurons.parquet \
  --game-video /path/to/game.mp4 \
  --start 9.459 --end 130.0 --fps 30 --time-offset 9.459 --crf 22 \
  --out /tmp/showcase_body.mp4 \
  --outro-image /path/to/v19_res_129.png --outro-seconds 3 \
  --run-label "同一局 · Heart Message feat. Aoi Tokimori · 高手 · 真游戏" \
  --score-label "95.22% S · 200 Perfect / 66 Great / 4 Miss"

ffmpeg -i /tmp/showcase_body.mp4 -ss 9.051277 -i /path/to/audio.wav \
  -map 0:v:0 -map 1:a:0 -c:v copy \
  -af "volume=-0.8dB" -c:a aac -b:a 192k -ar 48000 -ac 2 \
  -t 123.533333 -movflags +faststart /tmp/real_game_showcase.mp4
```

成片抽帧验证：首帧（原游戏 9.5 s）是音符刚开始的画面，尾帧（130.0 s）是完整结算；
音轨在 1.5 s 处起 RMS 明显大于 0.02（对应 t=1.467 的首个判定音）。

**它不证明的**：这只是把已经发生的事情录下来了。它不是新的一批对照，不改 v1.1–v1.6
「学习全部阴性」、v1.3「无脑基线更好」、或既有 1–4 局样本的统计边界。
