# visualization/

> **先看 v1.9 真游戏 showcase（带原声）**：[`showcase/real_game_showcase.mp4`](showcase/real_game_showcase.mp4)
> ——同一局真 Muse Dash（Heart Message 高手，95.22 % S）的屏幕 + 全脑 + 解码器 + 手柄 + 原声，
> 2560×1440 / 30 fps / 123.5 s / 48 kHz 立体声；说明见 [../evidence/showcase_recording.md](../evidence/showcase_recording.md)。
> 下面先是更早的 v0.3 克隆版 tutorial dashboard。

一局克隆版闭环（tutorial loop）的录制与 dashboard。这次运行：

`RESULT {"accuracy":81.3,"chart":"tutorial loop","failed":false,"great":8,"hp":34.4,"max_combo":14,"miss":12,"perfect":57,"reason":"cleared","score":10209}`

| 文件 | 内容 |
|---|---|
| `tutorial_record.npz` | `brain_clone_loop.py --record` 的输出：`t` (2429,)、`drive` (2429, 8)、`dn` (2429, 1314, int16)、`prob` (2429, 3)、`want` (2429, 2)、`mash` (2429,) |
| `tutorial_clone_out.txt` | 该局 clone 的 stdout（`JUDGE` / `EVENT` / `RESULT` 行） |
| `dashboard.mp4` | 1600×900，30 fps，40.5 s（无声） |
| `dashboard_preview.gif` | 12–20 s，800×450，10 fps（README 里嵌入的那张） |
| `dashboard_still.png` | t = 22.6 s 的静帧 |

重新生成（约 2.5 分钟）：

```bash
python brain/tools/render_dashboard.py \
  --record docs/visualization/tutorial_record.npz \
  --clone-log docs/visualization/tutorial_clone_out.txt \
  --chart clone/charts/tutorial_easy.json \
  --out-dir docs/visualization --still-time 22.6
```

## 四个面板

- **左 — 音符/判定**：两条轨道，橙 = ground、蓝 = air；块的位置 = 命中时刻（`HOLD`/`RAPID` 是长块/斜线块）。
  白线 = 判定线（`now`）；有按下的那一帧会亮出轨道色竖带，最近 420 ms 的判定显示 PERFECT / GREAT / MISS。
- **右上 — ALPN 刺激**：8 个通道（ground / air × tap / hold / rapid / release）该帧的刺激频率（0–340 Hz）。
- **右中 — DN 放电**：1,314 个下行神经元里活动最强的 80 个（按全记录均值排序）的尖峰栅格，过去 1.5 s。
- **右下 — 解码器**：训练出的读出层对 DN 活动的三个输出（ground / air / mash），过去 1.5 s；
  虚线 = 按下的滞回阈值 0.3，点线 = mash 阈值 0.5（显示用，定义在 `brain_clone_loop.py` 顶部）。

## 录制命令

```bash
# 终端 1：clone（大脑模式）
Godot_v4.7.2-stable_win64_console.exe --headless --path clone --quit-after 12000 -- --brain --headless-run > clone_out.txt
# 终端 2：闭环客户端，记录每帧
python brain/malecns/brain_clone_loop.py --record record.npz
```

另见 [`brain3d/README.md`](brain3d/README.md)：139,662 个 soma 坐标 + 全脑活动位图的
**3D 点云网页**（原生 WebGL，30 fps 播放/暂停/时间轴/速度）。
它也有 **live 版**：`python brain/malecns/brain_clone_loop.py --serve 8770`，打开
`http://127.0.0.1:8770/?live=1`（SSE，30 Hz 实时推送）。

## 真游戏 showcase（v1.9，带原声）

| 文件 | 内容 |
|---|---|
| [`showcase/real_game_showcase.mp4`](showcase/real_game_showcase.mp4) | 2560×1440，30 fps，123.5 s，AAC 48 kHz 立体声原声，87.1 MB（CRF22） |
| [`showcase/real_game_showcase_poster.png`](showcase/real_game_showcase_poster.png) | 原游戏 20.0 s（6 combo）的 2560×1440 静帧 |
| [`showcase/real_game_record.npz`](showcase/real_game_record.npz) | 同一局的 `--record`：`t / drive / dn / prob / want / mash`（8,925 帧） |

版式：左上真游戏（1920×1080 客户端区 60 fps 采集 → 1232×693 槽位）；右上全脑 3D 点云
（139,662 个有坐标的神经元，亮黄 = 该帧有 spike，来自 `--record-brain` 的 166,700 位位图）；
下方四卡 = ALPN 8 路刺激 / 1,314 DN 的 80 行 spike 栅格 / 读出层 3 概率 / 虚拟手柄状态。
对齐：`视频时间 = record.t/1000 + 9.459`，裁 9.459–130.0 s（3,616 帧），再盖 3 秒真实结算截图
（90 帧）→ 3,706 帧。音轨是同一局来自默认扬声器的 WASAPI loopback 录音（48 kHz 立体声，
150 s，起点比画面晚 0.4077 s），裁好后以 AAC 192 kbit/s 混入；成片 123.533 s。
v1.8 的无声版（94.35 % S）留在 tag `v1.8`。原始 `game.mp4`、`brain_bits.npy` 与 `audio.wav`
太大未入库，重渲染命令和细节见 [../evidence/showcase_recording.md](../evidence/showcase_recording.md)。

```bash
python brain/tools/render_showcase.py --help
```
