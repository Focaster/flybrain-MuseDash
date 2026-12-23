# v0.10（2026-12-21 23:10–23:17）：Boss Mul（boss 连打）修复

## 现象 / 根因

普通的 `rapid`（cfg 8 Mul）在 v0.8 修完时长之后表现很好，但 boss 的连打完全不同。

mod 里：

```csharp
string kind = md.isMul ? "rapid" : md.isLongPressType ? "hold" : "tap";
if (md.isBossNote) kind = "boss";      // isBossNote 覆盖了 isMul
```

→ boss 连打到了 adapter 变成 `kind="boss"`：

- v0.8 的时长只在 `kind == "rapid"` 时设 → boss 的 `_dur = 0`；
- `drive_channels()` 的 kind 不在 TYPES → fallback 到 tap 通道 → 只给一次 −320..0 ms 斜坡，
  没有 20on/30off 的连打脉冲，也就不会进 mash 状态。

**修法（只改 adapter，不动 mod）**：note JSON 里本来就有 `"mul": true/false`（md.isMul 单独发的）。

- 时长：`if kind == "rapid" or (kind == "boss" and msg.get("mul")): dur = lp_cnt * 50`
- `build_vis()`：非 hold 的 `if n.get("mul"): kind = "rapid"`（之后 sustained / 送 brain 的 kind 都是 rapid）。

## 验证（高手 3★，修后 2 局）

| run | 准确率 | 评级 | 连击 | 得分 | 日志 P/G/M | 结算屏 P/G/M | idx268 | idx276 |
|---|---|---|---|---|---|---|---|---|
| hard_bosmul | 85.22 % | A | 92 | 75540 | 177/90/2 (269) | 154/38/5 | **4** | **4** |
| hard_bosmul2 | 89.57 % | A | 60 | 73090 | 196/75/4 (275) | 170/20/6 | **4** | **4** |

修前（按 chart 窗口重新核对；同是高手）：hard_fixed2 idx268=4、276=3；hard_fixed3 268=1、276=3
（hard_fixed 首局在 21:51 那次 session，日志已被重启覆盖）。
**修后 4 次 boss-mul 判定全是 4（Perfect）。**

easy 谱面也有一个 boss-mul：easy 的 idx268 是 **BossMul2**（和 hard 的 268 不是同一个音符）；
easy_fixed2 / easy_fixed3 里它都是 1（Miss）。→ 这个 bug 也影响了 easy 的 3 局，easy 修后还没重跑。

### 勘误（上一轮聊天里说错了）

上一轮我说「4 局 hard 的 idx268 = 1,1,4,1；276 = 3,3,3,3」——这是**对整份 log 全局 grep idx 的**，
把 easy 的 268/276（与 hard 不是同一个音符）也算了进来。按 chart 窗口重算的真实值见上。
（easy 的 idx276 是 hold，与 boss 无关。）

### 总体分数

修后 2 局：85.22、89.57 → 均值 87.40；v0.9 修后（boss-mul 未修）3 局均值 89.42。
2 局的个体波动本来就大（v0.9 3 局 88.48–90.00），**不能据此说整体变差/变好**；
可确认的是目标指标：两个 boss-mul 音符由「miss / great」变成了 Perfect。

## 仍然没做

- 空中音符的滞空规则（见聊天）：**未改**。
- easy 修 boss-mul 后未重跑；整体仍只有一首歌两个难度；n 很小。
- 原始日志/截图：`docs/evidence/real_game_20261221/hard_bosmul_*`、`hard_bosmul2_*`；
  `docs/images/real_game_hard_bosmul.png`、`real_game_hard_bosmul2.png`。
