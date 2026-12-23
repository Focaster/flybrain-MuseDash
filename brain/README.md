# brain/

大脑模拟、输入编码、行为克隆读出层、闭环客户端、探针。

## 文件

| 文件 | 作用 |
|---|---|
| `malecns/brain.py` | 加载 MaleCNS 图并构造 LIF 全脑模型（`Brain.step(drive, n_steps)`）；`rewire_seed / rewire_mode` 用于消融 |
| `malecns/encoding.py` | 音符 → ALPN 刺激（每侧 4 组：tap / hold / rapid / release）；训练与闭环共用 |
| `malecns/decoder.py` | 读出层 `Decoder`（PCA 窗口 MLP）、`window_features` / `features_from_history`、`load_decoder` |
| `malecns/train_decoder.py` | 生成/仿真训练谱面 → PCA + MLP 读出层 → 保存 `decoder_model.pt` + `decoder_artifacts.npz` |
| `malecns/brain_clone_loop.py` | 闭环客户端：`--source=clone`（Godot）/ `--source=real`（Muse Dash adapter）；`--ablation=…` |
| `malecns/probe_types.py` / `probe_dynamics.py` | 早期编码（3 组、40 ms 脉冲）下的表示探针；结果在 `probe_types_result.txt` |
| `malecns/fetch.py` / `build_graph.py` | 下载 MaleCNS 数据并生成 `graph.parquet` / `neurons.parquet` |
| `malecns/decoder_model.pt` / `decoder_artifacts.npz` | 训练好的读出层 + PCA/阈值 |
| `malecns/train_decoder_result.txt` | 训练/评估的输出记录（主 decoder） |
| `tests/test_core.py` | CPU-only 单元测试（编码边界、特征因果性、模型加载） |

早期的实验（糖刺激校准、手写转向读出、离线动作解码、3D 查看看器等）已从当前树移除。
（v0.8–v0.12 的真游戏 bug 修复与 A/B 见 `docs/evidence/`。）

## 准备数据（一次性）

```bash
cd brain/malecns
python fetch.py          # body-annotations / connectome-weights / body-neurotransmitters（~1.06 GB）
python build_graph.py    # -> graph.parquet (~94 MB), neurons.parquet (~4 MB)
```

Eon Systems 的模型代码（GPL-2.0）不在本仓库里：

```bash
mkdir -p brain/eon
git clone https://github.com/philshiu/Drosophila_brain_model brain/eon/fly-brain-main
# brain.py 需要 brain/eon/fly-brain-main/code/run_pytorch.py
```

`Brain` 在初始化时读取 `malecns/` 下的 `graph.parquet`、`neurons.parquet`、
`body-neurotransmitters-male-cns-v1.0.feather`。闭环调用 `Brain(dt=2.0, gain=0.62, min_synapses=5)`。

## 运行闭环

```bash
# 终端 A：克隆版（先启动，等大脑连上后才开始计时）—— Godot 命令见仓库根 README

# 终端 B（仓库根目录）
python brain/malecns/brain_clone_loop.py                   # 连克隆版
python brain/malecns/brain_clone_loop.py --ablation=rewire_swap
python brain/malecns/brain_clone_loop.py --source=real     # 连真游戏 adapter
```

## 关键参数（供阅读代码时对照）

- 编码（`encoding.py`）：每侧 ALPN 343 个神经元分成 4 组（tap / hold / rapid / release）；
  tap = −320..0 ms 斜坡（峰值 340 Hz）；hold = 0..dur−100 ms 持续，并在 dur−100 ms 起给 release 组 64 ms 脉冲；
  rapid = 0..dur 的 20 ms 开 / 30 ms 关脉冲。
- 大脑：dt=2 ms；克隆版每帧 8/8/9 个子步（平均 16.67 ms）；真游戏按消息时钟差步进。
- 读出层（`decoder.py`）：DN 计数 → PCA(128) → 16 帧因果窗口 + 8 个一阶差分 → MLP(128) → ground/air/mash。
- 闭环控制（`brain_clone_loop.py` 顶部）：2 帧平滑；滞回按下 0.3 / 松开 0.2；双押对齐最多延后 air 2 帧；
  mash 头 → 50 ms 周期（20 ms 按下）。这些是在 tutorial 的闭环 trace 上调的；
  `decoder_artifacts.npz` 里的 `thresholds` 是训练时验证集上的记录，闭环客户端**不读取**。
- 训练：4 张随机生成的谱面（`random_1/2/4/5`），验证 `random_3`；tutorial 只在测试时使用。
  标签来自规则 bot（行为克隆）。

## 自检

```bash
python brain/tests/test_core.py -v     # 8 项，CPU-only，不需要数据或 GPU
```

## 录制与可视化

- `python brain/malecns/brain_clone_loop.py --record out.npz` 会把每帧的
  `t / drive / dn / prob / want / mash` 存下来（2429 帧约 263 KB）。
- 渲染：`python brain/tools/render_dashboard.py --record … --clone-log … --chart … --out-dir docs/visualization`。
  需要的 clone 日志就是 clone 的 stdout（`JUDGE` 行用于判定弹字与计数）。
- 仓库里 `docs/visualization/tutorial_record.npz` 与 `tutorial_clone_out.txt` 是一次通关
  （81.3%，57P/8G/12M）的原始录制，可直接重渲染。
- **全脑 3D 点云**：`--record-brain out.npy` 每帧存 `np.packbits(counts > 0)`（166,700 bit → 20,838 字节；
  2429 帧约 48 MB）。然后：

  ```bash
  python brain/tools/build_brain3d.py --record record.npz --brain-bits brain_bits.npy \
      --neurons brain/malecns/neurons.parquet --out-dir docs/visualization/brain3d
  python -m http.server 8000 -d docs/visualization/brain3d
  ```

  网页在 `docs/visualization/brain3d/`（原生 WebGL）：139,662 个有坐标的神经元 3D 点云，
  每 2 帧取 1（30 fps）× 139,662 bit 活动位图（gzip 4.3 MB）；详情见那里的 README。
  仓库里这一版数据来自一局 78.5% 的通关。
- **实时网页**：`python brain/malecns/brain_clone_loop.py --serve 8770` 会在闭环进程里
  起 `brain/tools/live_server.py`（SSE，30 Hz；每帧位图 ~23 KB base64）。浏览器打开
  `http://127.0.0.1:8770/?live=1` 就能看到随闭环实时刷新的 3D 点云与解码器概率。

## 补充对照（v0.6）

- `brain/tools/no_brain_baseline.py` → `decoder_model_nobrain.pt` / `decoder_artifacts_nobrain.npz`
  （8 个刺激通道的特征，不用脑）；闭环：`brain_clone_loop.py --source=clone --baseline=drive`。
- `train_decoder.py --rewire` → `decoder_model_rewire.pt` / `decoder_artifacts_rewire.npz`；
  闭环：`brain_clone_loop.py --ablation=rewire --decoder-tag=rewire`。
- 结果解读：`docs/evidence/controls.md`（无脑基线 85.9%、重训恢复 85.9% → 连接组不是必要的）。
