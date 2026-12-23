# brain3d — 果蝇全脑 3D 点云（网页实时版）

原生 WebGL 网页（无外部库/CDN）。139,662 个有 soma 坐标的神经元按真实位置画成 3D 点云，
按脑区着色；每一帧有 spike 的神经元被点亮（暖色，带 0.62 的余辉衰减）。
右侧是 30 fps 播放控制（播放/暂停、0.25–4×、时间轴）、活跃神经元数和解码器的 ground/air/mash 读数。

这次数据来自一局克隆版闭环：**78.5% · 57 Perfect / 6 Great / 15 Miss · HP 6.4 · score 9818**（见 `meta.json` 的 `result`）。

![preview](preview.png)

## 本地看

浏览器不允许 `file://` 下 fetch，需要起一个静态服务器：

```bash
python -m http.server 8000 -d docs/visualization/brain3d
# 打开 http://localhost:8000/
```

操作：拖动旋转 · 滚轮缩放 · 空格播放/暂停 · 时间轴 / 速度选择。
URL 参数：`?t=22.6&paused=1` 可以停在某一秒（方便截图）。

## 实时版（live，SSE）

给闭环进程加 `--serve PORT`，网页就会随闭环运行**实时刷新**（不是回放）：

```bash
# 照常先起 clone（或真游戏 adapter）
python brain/malecns/brain_clone_loop.py --source=clone --serve=8770
# 浏览器：http://127.0.0.1:8770/?live=1
```

- 服务端：`brain/tools/live_server.py`（stdlib ThreadingHTTPServer，绑 127.0.0.1）。
  静态的 `index.html / app.js / points.bin / regions.bin` 照常服务；`/live/meta` 给元数据；
  `/live` 是 `text/event-stream`。
- 闭环每 2 帧（30 Hz）把 `np.packbits(counts[pts] > 0, bitorder='little')`（17,458 字节）base64，
  发一条 SSE `{"t": ms, "prob":[g,a,m], "active": int, "bits": "..."}`（约 23 KB/帧）。
- 没有浏览器连接时不做 packbits；有连接时 busy 从约 6.0 升到 6.6 ms，60 fps 不变。
- live 模式下时间轴/速度隐藏，显示 `● LIVE`；3D 仍可拖动旋转/缩放。
- 闭环退出时服务器随进程关闭；刷新页面可重连（`onerror` 时浏览器会自动重试）。

![live preview](live_preview.png)

## 数据文件

| 文件 | 内容 |
|---|---|
| `points.bin` | int16 (139,662, 3) — 坐标 xyz = q / 32767（各轴以全体均值居中、所有轴同一比例） |
| `regions.bin` | uint8 (139,662) — 脑区分组索引：optic lobe / central brain / VNC / ascending-descending / other |
| `activity.bin.gz` | gzip 后 1215 帧 (30 fps) × ceil(139662/8)=17,458 字节：**本帧是否 ≥1 spike** 的位图（每字节 little-endian，第 p 位 = 点 p） |
| `meta.json` | `times`(ms) / `prob`(1215×3) / `want` / `active` / `regions` / `result` / `n_points` 等 |
| `record.npz` | 同一次运行的 `--record` 输出（t / drive / dn / prob / want / mash） |

## 怎么生成

一局带全脑活动的录制（`brain_clone_loop.py` 新增的 `--record-brain`，每帧存 `np.packbits(counts>0)`）：

```bash
python brain/malecns/brain_clone_loop.py --record record.npz --record-brain brain_bits.npy
python brain/tools/build_brain3d.py --record record.npz --brain-bits brain_bits.npy \
    --neurons brain/malecns/neurons.parquet --out-dir docs/visualization/brain3d
```

`build_brain3d.py` 会：只保留 166,700 神经元里有有限 (x,y,z) 的 139,662 个（84%）；
把坐标量化到 int16；把全脑位图重排到这些点上、每 2 帧取 1（30 fps）、打包成 little-endian 位图并 gzip；
同时写 `meta.json`（times、prob、want、active 计数、regions）。

## 注意

- 亮度是**活动展示**，不是因果证据；这一局的 78.5% 只是众多有随机性的一局（见根 README 的诚实边界）。
- 当前网页是**本地回放的实时播放**（30 fps，可暂停/拖动/改速），不是从 Python 闭环进程实时推流。
- 3D 里没有连线，只有点；没有做的：点击神经元看 trace、按类型筛选。
