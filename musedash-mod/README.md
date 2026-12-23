# musedash-mod/

真 Muse Dash 的读数 mod 与桥接脚本。**游戏素材不在此仓库**，需要你自己拥有 Muse Dash。

## 组成部分

| 文件 | 作用 |
|---|---|
| `ReadNotesMod/ReadNotesMod.cs` | MelonLoader mod：Harmony patch `StageBattleComponent.LoadMusicData`、`BattleEnemyManager.CreateBattleEnemy`、`BattleEnemyManager.SetPlayResult`，在 `127.0.0.1:8766` 发 JSON 行（chart / note / judge / clock / stage_end） |
| `ReadNotesMod/ReadNotesMod.csproj` | .NET 6 工程；默认 `MelonLoaderDir` 是一个示例路径，可用 `dotnet build -c Release -p:MelonLoaderDir="<游戏>\MelonLoader"` 覆盖 |
| `prebuilt/ReadNotesMod.dll` | 当时编译的一份（可直接放进 `Mods/`；是否适用于你的版本自负） |
| `HelloMod/` | 最小的 MelonLoader 测试 mod |
| `adapter.py` | 只读：连 8766 打印音符流 |
| `input_bot.py` | 脚本 bot：按谱面时间用虚拟 Xbox 手柄按键 |
| `brain_adapter.py` | 把 mod 的音符流转成大脑客户端要的 state（8765 端口），并把动作变成虚拟手柄按键 |
| `inspect_asm.py` / `find_method.py` / `find_field.py` | 逆向 IL2CPP 汇编时的一次性小工具（dnfile） |

## 调制过的游戏版本

- Muse Dash **6.9.0**（Steam，Unity 2019.4.41f1，IL2CPP）
- MelonLoader **0.7.3**（需要 Cpp2IL 预置，见下）
- 运行方式：游戏是客户端，mod 监听 `8766`；`brain_adapter.py` 连 mod、并监听 `8765` 等大脑客户端连入。

## 编译 mod

需要 .NET 6 SDK 和游戏目录里的 `MelonLoader/Il2CppAssemblies/Assembly-CSharp.dll` 等。

```bash
dotnet build ReadNotesMod.csproj -c Release -p:MelonLoaderDir="<游戏目录>\MelonLoader"
# 把 bin/Release/net6.0/ReadNotesMod.dll 放进 <游戏目录>/Mods/
```

首次使用 MelonLoader 需要它自己用 Cpp2IL 生成 Il2CppAssemblies；这一步在当时的手动放置下完成（MelonLoader 0.7.3 + Cpp2IL 2022.1.0-pre-release.21）。

## 真游戏闭环怎么跑

1. 游戏启动（**窗口模式**：全屏且在前台时鼠标注入不可用），进入曲目/难度选择面板。
2. `python brain_adapter.py --trigger=start.trig --timeout=480`
   - 它连 8766，监听 8765；`--trigger` 指定的文件出现时，用自己的虚拟手柄按一次 **A** 开曲。
3. `python ..\brain\malecns\brain_clone_loop.py --source=real`（连 adapter 的 8765）。
4. 大脑客户端连上后创建 `start.trig`（或提前准备好并触发）。
5. 歌曲结束后 mod 发 `stage_end`，adapter 退出。

注意点（当时踩过的坑）：
- **蓝色 Music 音符（`cfg_type=7`）是触碰型、自动收集**，adapter 会跳过它们，不能当作要按的音符；
- 选歌/开局用**虚拟 Xbox 手柄**（`vgamepad` + ViGEmBus）——当时本会话里鼠标注入不可用（游戏在前台时 `SetCursorPos` 返回 0），手柄可以；
- adapter 会忽略在收到新的 `chart` 事件之前的残留 note/judge/stage_end（mod 的发送队列不清空）；
- `--trigger` 用文件触发是为了保证 brain 客户端已经连上（否则 adapter 先按 A，游戏不会等大脑）。

2026-12-21 修过三个真游戏相关 bug（细节：[../docs/evidence/](../docs/evidence/)）：

- **v0.8 时长**：`long_ptick` 不是结束时间（≈ hit−1.075 s）。hold 的 100 ms 子音符按
  `lp_start … lp_end` 合并（dur = 尾 − 头）；rapid 的 `dur = lp_cnt × 50 ms`（推断）。
  消息里还带着 `lp_start / lp_end / lp_cnt / dt`。
- **v0.10 boss 连打**：mod 的 `isBossNote` 把 `isMul` 覆盖成了 "boss" → adapter 改看消息原生的 `mul` 字段，按 rapid 驱动。
- **v0.11–12 空中滞空**：Muse Dash 起跳后约 0.46 s 内不能再跳（地面键可急降）。实现了状态机，但 A/B 没收益 →
  `--airborne` 默认关。

## 现状（v0.12）

- 真 Muse Dash · Heart Message：萌新 1★（最高 95.88 % S）与高手 3★（最高 90.00 % S）都通关过。
- 真游戏无脑基线 97.35 % S（比脑在环好）；真游戏消融 swap 26.76 % D，randdecoder / rewire 中途失败。
- 判定窗口未与克隆版核对。
- 数字与边界：见 [../README.md](../README.md)、[../docs/evidence/](../docs/evidence/)。
