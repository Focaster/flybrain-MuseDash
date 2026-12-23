# v0.11（2026-12-21 23:22–23:24）：空中滞空规则（airborne）修复

## 规则（Muse Dash，wiki）

- 角色只能在地面起跳；**滞空约 0.46 s 内再按跳无效**（[萌娘百科 Muse Dash](https://mobile.moegirl.org.cn/index.php?title=Muse_Dash&diff=prev&oldid=5525051)）。
- 滞空时**按地面键会急降**回地面（[Muse Dash Wiki ルール](https://wikiwiki.jp/musedash/%E3%83%AB%E3%83%BC%E3%83%AB)）。
- 我们的控制器原本只按概率阈值出 want，从不知道角色是否滞空。

## 实现（`brain/malecns/brain_clone_loop.py`，只对 `--source=real`）

- 新常量 `AIRBORNE_MS = 460.0`；新状态 `airborne_until`、`dives` 计数。
- 在 chord alignment 之后、写 trace 之前：

```python
if real and not mash_on:
    if want[1] and not prev[1] and t < airborne_until:
        want[1] = False          # 滞空时跳是白按 → 这次不跳
        want[0] = True           # 改按地面：急降
        airborne_until = t
        dives += 1
    if want[1] and not prev[1]:
        airborne_until = t + AIRBORNE_MS   # 起跳 → 滞空 460 ms
    elif want[0] and not prev[0]:
        airborne_until = t                 # 地面键 → 落地（急降/落地）
```

- 下一帧 want[1] 若仍成立 → 重新跳（此时已落地，游戏会接受）。
- 只在 `not mash_on` 时算（mash 的 50 ms 方波不是“想跳”）。
- 克隆版没有这个规则 → 用 `real` 条件隔开，clone 的结果不受影响。
- `done:` 行加了 `dives=`（实际触发急降的次数）。

## 验证：高手 3★ 1 局（hard_airlock）

- **准确率 87.61 %，评级 A，最大连击 57，得分 72210**；结算屏 164 P / 27 G / 5 M；日志 188/79/3（270 判定）。
- **dives = 53** → 状态机确实在动（53 次「滞空中想跳 → 先急降」）。
- 与之前（v0.10，boss-mul 修后）高手 2 局 85.22 / 89.57（均值 87.40）相比：87.61 在同一波动带 → **1 局看不出整体变好/变坏**。
- 按 kind：tap air 17/17 Perfect（之前两局 14P3G、16P1G）；hold air 13P/32G/1M（差不多）；
  boss air 17P/4G（之前 20P/1G → 略差，噪声）。**没有显著改善的证据。**
- 局限：460 ms 来自 wiki（近似）；假设「1 帧急降」立刻落地；`airborne_until` 只在 non-mash 的起跳/地面键上维护，
  mash 期间/之后的滞空状态没建模；未做多局统计；只测了高手。
- 原始文件：`docs/evidence/real_game_20261221/hard_airlock_*`、`docs/images/real_game_hard_airlock.png`。

## 目前状态

v0.10 的 boss Mul、v0.11 的 airborne 规则都已改。仍没有：多轮统计（n 很小）、clone 的 airborne 规则（clone 没有）、判定窗口对比等。

## v0.12 收尾 A/B（2026-12-21 23:28–23:39）

with airborne：87.61 / 86.74（均 87.18，dives 53 / 45）
no airborne：85.22 / 89.57 / 88.48（均 87.76）
→ 无收益 → **默认关**；开关改为 `--airborne`（opt-in）。细节见 `wrapup_validation.md`。
