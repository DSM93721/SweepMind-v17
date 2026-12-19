# R-1b 实施方案 v1（2026-12-19 更新）

## 已量化的三组关键数字（120 个专家猜点状态）

1. 75%（90/120）状态 denom>8192；其中 99% 的 frontier 世界数 ≤8192。
2. 自由格分解：total free 中位数 462；**boundary-free（邻接 frontier）中位数 16、最大 35**；deep-free 中位数 450。
3. **活跃区世界数**（枚举 frontier+boundary-free、池化 deep-free）：

| 上限 | 覆盖率（大 denom 状态）|
|---:|---:|
| 8192 | 82% |
| 16384 | 90% |
| 65536 | **97%** |
| 262144 | 99% |

中位数 476，最大 542,916。

## 结论：正确切法

- **活跃区 = frontier 分量 ∪ boundary-free 格**（boundary-free 的雷态影响 frontier 格点开观测，必须显式枚举）。
- **deep-free 格**（不邻接任何 frontier）是真正可交换的『深部池』，只按雷数池化，不逐格实例化。
- 这比 round3 的『纯 frontier』更正确：纯 frontier 会错掉 boundary-free 对观测的影响。

## 实施方案

1. 新增 `enumerate_active_worlds(belief, cap)`：枚举 分量赋值 × boundary-free 雷子集（约束总雷数 R、deep-free 池容量），产出『活跃区世界掩码』。
2. deep-free 池：不出现在世界掩码里（不实例化）；作为 planner 之外的动作，由 pmin/进度启发处理。
3. 世界上限提到 65536（覆盖 97%），Rust `sweep_solve` 或 Python 移植版承担多步 expectimax。
4. 活跃区清空后，剩余 deep-free 池的残局价值用解析/启发近似（或继续递归进入新活跃区）。

## 依赖

- 枚举内核：已有 C `sweep_enum.dll`（R-1a），扩展一个『boundary-free 组合 + 池化』枚举即可。
- 规划器：优先 Python 原型（v14_endgame 改造），验证 win-rate 后再决定是否移植 Rust（需重装 Rust 工具链）。

## 下一步（round 5 起）

- 实现 `enumerate_active_worlds` + Python 活跃区 anytime 规划器原型；
- 在 big-denom 状态上验证动作选择与 win-rate 影响；
- 目标：expert_safe 35.6% → >38.3%（DavidNHill），expert_zero 51.5% → >52.2%。