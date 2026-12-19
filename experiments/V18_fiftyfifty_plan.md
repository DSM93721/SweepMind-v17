# 关键发现：DavidNHill 的差距来源 = 50/50 检测 + 长尾风险（2026-12-19）

## 结论

直接读 DavidNHill/Minesweeper 源码后确认，其 38.3%（expert_rand_safe）的领先来自我们**没有**的组件：

| 组件 | 作用 |
|---|---|
| `FiftyFiftyHelper` | 检测『2 格 witness 需 1 雷且邻格无法提供信息』的**不可避 50/50**，返回『living』格 |
| `PseudoHelper` | 链式/伪 50/50 检测 |
| `LongTermRiskHelper` | 算每格的 `influence5050s` = 受 50/50 影响的解数 → 识别『点了会造出 50/50』的高风险格 |
| `ProgressEvaluator`/`SecondarySafetyEvaluator` | 进度/次级安全（我们已测，中性） |

**核心思想**：一个格即时风险低，但点它可能『制造一个强制 50/50 死局』；应规避这样的格，选『living』格（仍能被后续信息解开）。
这是**多步价值的一种针对性实现**，比完整因子化更可行。

## 我们的平局空间已穷尽（本轮 + 前轮）

| 平局 | 结果（官方 expert_rand_safe）|
|---|---|
| baseline（V17+C）| **360 (36.0%)** |
| 熵平局（route_entropy）| 343 (34.3%) |
| secondary-safety（look2）| 352 (35.2%) |
| progress% 风险窗口（mc_window elog 0.02）| 343 (34.3%) |

→ 全部中性/负；差距不在平局。

## 实现计划（round 6+）：50/50 规避

1. **2-tile 50/50 检测**：扫约束，找『need==1 且 unassigned==2』的 witness；判断是否『不可避』（两格各自的邻格里没有能提供排他信息的非雷格）。
2. **长尾风险**：对每个候选格，估计『点它后形成不可避 50/50 的概率』，用作风险惩罚。
3. **动作选择**：在 pmin 附近窗口内，优先『living』格（能解除 50/50 的格），规避『enabler』格。
4. 先做 2-tile 版本（最简、最常见），在官方 expert_rand_safe 上配对测，目标 360 → >383。

参考源码（已拉取）：`FiftyFiftyHelper.java`、`PseudoHelper.java`、`LongTermRiskHelper.java`、`ProbabilityEngineFast.java`。