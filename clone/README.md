# clone/ — two-lane rhythm game (Godot 4.7)

A Muse Dash–style two-lane rhythm game built as a sandbox for the fly-brain
closed loop; the real-game adapter uses the same message protocol.

## 运行

用 Godot 4.7 打开 `project.godot` 按 F5，或从仓库根目录无头运行：

```bash
# 首次先让 Godot 生成类缓存（`.godot/` 被 gitignore）
Godot_v4.7.2-stable_win64_console.exe --headless --path clone --editor --quit-after 120

# 规则 bot 自动打完一整首
Godot_v4.7.2-stable_win64_console.exe --headless --path clone --quit-after 9000 -- --bot --headless-run
```

`--` 之后的参数：

| 参数 | 作用 |
|---|---|
| `--bot` | 规则 bot 代替键盘 |
| `--brain` | 等大脑客户端连上 8765，用它的 press/release 代替键盘（连上前时钟冻结） |
| `--port=` | 大脑端口（默认 8765） |
| `--headless-run` | 结束后打印一行 JSON 并退出 |
| `--chart=res://charts/xxx.json` | 指定谱面 |
| `--replay=<path>` | 记录所有输入事件 |
| `--offset=±ms` | 手动校准音画偏移 |

## 操作

| 键 | 作用 |
|---|---|
| `D`（按住） | 空中轨道；按住会让角色飞起，松开落地 |
| `K` | 地面轨道 |

飞行时打不到地面音符；地面陷阱要飞起来躲。

## 文件

| 文件 | 作用 |
|---|---|
| `scripts/note_data.gd` | 一条音符的纯数据 |
| `scripts/song_chart.gd` | 谱面解析 |
| `scripts/judge.gd` | 判定（无节点依赖，可无头测试）：PERFECT ±45 ms、GREAT ±90 ms、hold 松手宽限 60 ms 等 |
| `scripts/play_state.gd` | 计分 / 连击 / 血量 / Fever / 准确率（HP 100，Miss −6…） |
| `scripts/note_source.gd` | 只暴露“屏幕上可见”的音符 + 审计 |
| `scripts/game.gd` | 主场景：时钟、音频、输入、绘制、bot、大脑桥 |
| `scripts/brain_link.gd` | 大脑桥（TCP 服务器，8765） |
| `tests/test_core.gd` | 33 项无头检查 |

**克隆版规则与真 Muse Dash 不同**（血量/伤害/准确率/判定窗口都是自定的），
它只是实验台；详见 `../docs/closed_loop_report.md` 的“诚实边界”。

## 谱面格式

```jsonc
{
  "title": "tutorial loop", "bpm": 120.0, "offset_ms": 0.0,
  "difficulty": "easy", "scroll_ms": 1300.0,
  "audio": "res://audio/tutorial.wav",
  "notes": [
    {"t": 3000, "lane": "ground", "kind": "tap"},
    {"t": 3500, "lane": "air",    "kind": "hold", "dur": 480}
  ]
}
```

`kind`：`tap | hold | rapid | trap | gear`。
音轨 `audio/tutorial.wav` 是程序生成的（40 秒、120 BPM），不含第三方素材。

## 防偷看保证

`NoteSource` 是唯一能读谱面的入口：时间单调、游标只前进、每帧记录可见 id，
`verify_audit()` 逐帧校验没有音符提前暴露。

## 验证

```bash
# 单元检查
Godot_v4.7.2-stable_win64_console.exe --headless --path clone --script res://tests/test_core.gd --quit-after 300

# 规则 bot 整首通关
Godot_v4.7.2-stable_win64_console.exe --headless --path clone --quit-after 9000 -- --bot --headless-run
```

期望输出（当前 tutorial 谱面）：

```
checks=33  failures=0
RESULT {"accuracy":100.0,"chart":"tutorial loop","failed":false,"great":0,"hp":100.0,"max_combo":75,"miss":0,"perfect":75,"reason":"cleared","score":15378}
```

## 接大脑（闭环）

游戏是 TCP 服务器（8765），大脑客户端是 `brain/malecns/brain_clone_loop.py`：

```
游戏 ──每物理帧──▶ {"t": 毫秒, "notes": [{id, lane, kind, hit_at, duration, hits}]}
游戏 ◀──动作────── {"events": [{lane, action}]}    （clone；真游戏 adapter 可带 "at" 时间戳）
```

```bash
# 终端 1：克隆版进入大脑模式（等大脑连上才开始计时）
Godot_v4.7.2-stable_win64_console.exe --headless --path clone --quit-after 12000 -- --brain --headless-run
# 终端 2（仓库根目录）：
python brain/malecns/brain_clone_loop.py
# 消融：加 --ablation=swap|rewire|rewire_swap|randdecoder|silence|shuf_time|swap_out
```

编码、读出层与全部结果数字在 `../brain/README.md` 与 `../docs/closed_loop_report.md`，此处不重复。
