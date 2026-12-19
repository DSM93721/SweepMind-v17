# 50/50 规避实验（朴素版）——负结果 + 洞察（2026-12-19）

## 结果

官方 expert_rand_safe 1000 盘：`avoid_5050`（living>neutral>dead，window=0.0）**339 vs V17+C 360（−2.1pp，负）**。

## 根因（读源码后的纠正）

- 我的实现把『living』误当成『第三方 trouble 格』，并优先点它；
- DavidNHill 的 `preferLiving` 是**在 50/50 的两格里选 living 格**（点它若活则**必然**解除 50/50），
  而不是优先点第三方格。
- 关键：p 相等时，点 50/50 两格之一（若活→必解除）优于点第三方 trouble 格（若活→仅可能解除）。

## 结论

- 50/50 + 长尾风险是**正确的差距来源**（29% 状态有不可避 50/50），但要**忠实移植 DavidNHill 的 FiftyFiftyHelper + LongTermRiskHelper**（约数百行 Java 逻辑），
  而非我这种方向搞反的朴素启发式。
- 朴素版已用 `avoid_5050` 参数门控（默认关），不影响 V17 默认行为。

## 下一步（round 7+）

1. 忠实移植 `FiftyFiftyHelper`（不可避判定 + preferLiving 选两格之一）与 `LongTermRiskHelper`（influence5050s 概率惩罚）。
2. 在官方 expert_rand_safe 上配对测。