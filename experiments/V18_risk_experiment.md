# V18 50/50 + 长尾风险忠实移植实验（round 1+）

日期：2026-12-19。目标：忠实移植 DavidNHill 的 FiftyFiftyHelper / LongTermRiskHelper 机制到 V17+C 基线，
在官方 expert_rand_safe / expert_rand_zero 固定棋盘配对基准上验证能否逼近/超过 DavidNHill（safe 360→383+、zero 511→522+）。

## 一、移植内容（v18_risk.py）

对照源码（ref_davidnhill/）：FiftyFiftyHelper.java、LongTermRiskHelper.java、ProbabilityEngineFast.java、
SecondarySafetyEvaluator.java、Solver.java、SolverSettings.java。

| 组件 | Java 来源 | 移植实现 | 验证 |
|---|---|---|---|
| 不可避 50/50 检测（含链接链） | FiftyFiftyHelper.findUnavoidable5050 | find_unavoidable_5050（preferLiving 两格择一） | 合成板测试 ✓ |
| 死格（deadLocations） | ProbabilityEngineFast.determineCandidateDeadLocations + 每 line 检查 | box 级概率 lines + find_dead（含 off-edge 边界豁免） | 合成板 ✓（50/50 对两格 dead，与 Java 一致） |
| 2 格 50/50 影响（influence5050s / enablers / pseudos / hotspots） | LongTermRiskHelper.checkFor2Tile5050 | influence_scan（ExactBelief 精确条件计数 count_config） | count_config 与边缘概率全等 ✓ |
| 2x2 box 50/50 | LongTermRiskHelper.checkForBox5050 | influence_scan box 段 | ✓（同机制） |
| 猜点选择（v1） | Solver 级联的平局近似 | v18_rerank：窗口内 pseudos 优先 + 影响加权（FIFTYFIFTY_INFLUENCE_SCALE=0.9）+ dead 后置 | 实机状态 0.09-0.14s |

## 二、基础设施（BoxBelief）

- BoxBelief（box 级概率引擎，v18_boxbel.py）：按 witness 签名分箱、逐分量枚举 mines-per-box 可行向量
  （lines）、自由格二项式池卷积，得到与 ExactBelief **逐格完全相等**的边缘概率（验证：board 0 首猜状态
  denom≈1.46e86，35ms 完成，ExactBelief 需秒级）。
- clear_with_value_fast：只重建受点击影响的组件（复用未变组件的 lines/poly），与全量重建在
  total/safety/blended/living_clears/dead 上完全一致（36 组 (cell,clue) 验证）。
- 一步前瞻（v18_lookahead.py）：SecondarySafetyEvaluator 忠实移植——对每个候选 × 每个可能 clue 值做
  条件 PE，weight = Σ P(i)·blended(i)·50/50 影响因子 × (1+0.001·progress)；选择：非 defer 优先、
  weight 降序、期望 clears 降序。hotspot 影响因子（乘积/比值）按 Java 原式。

## 三、已知偏差（诚实记录）

1. v1 只做 **pmin 窗口内重排**（v18_window=0 即只在精确平局内生效），不实现 SecondarySafetyEvaluator 的一步前瞻
   （那是 DavidNHill 默认 GuessMethod，代价是每候选 × 每 clue 值重跑 PE）。
2. pseudos 收集在 2-tile 全扫后返回（Java 在首个 pseudo 出现即返回）。
3. 已知死格不参与候选（同 Java），但候选窗口由 pmin 定义（Java 用 bestLivingSafety−0.10/0.20 的安全阈值）。
4. 前瞻在 budget 下是 anytime 的：CPU 竞争会截断 clue 循环 → 同一棋盘在不同负载下选择可能不同（配对统计
   仍成立，但这是本机噪声来源）。linkedTilesCount 用基线 living_clear_count 近似（Java 用 validatePosition）。

## 四、实验矩阵

| 实验 | 配置 | 语料 | 结果 | 结论 |
|---|---|---|---|---|
| E1 window=0（tie-only 重排） | cfg_v18_nf_expert.json | expert_rand_safe 1000 | **357 vs 356（+1, +0.10pp, McNemar p=1.000, 13/3900 猜点改变, 翻转 +2/−1）** | 中性：只在精确平局内重排，几乎不改变行为 |
| E2 一步前瞻（SecondarySafetyEvaluator 移植） | cfg_v18la_nf_expert.json | expert_rand_safe 1000 | 跑中（后台 job） | |
| E3 一步前瞻 | cfg_v18la_nf_expert.json | expert_rand_zero 1000 | 待跑 | |

基线（V17+C）：expert_rand_safe 360/1000、expert_rand_zero 511/1000（V18_milestone_official_benchmark.md，同 board_id 配对）。

## 五、E2 首次运行失效——关键 bug 记录（诚实）

- **bug**：worker 里 `rr, cc = q` 在 v18 覆盖块之前执行，响应的 `cells`/`chosen` 用旧 q →
  前瞻选中的格子从未真正落子；E2 首轮 247 盘实为“基线走法 + 前瞻开销”（0 翻转、1/1002 猜点差异即此因）。
- **修复**：`rr, cc = q` 移到所有 v18 覆盖之后；探针验证 board 0 首猜 = [11,16]（与进程内前瞻一致）。
- **顺带升级**：BoxBelief light 模式（条件状态跳过死格）+ 每箱局部直方图复用 + SpaceCounter 空间剪枝；
  前瞻单步耗时下降约 35%。
- 重跑 E2b（tag la2，1000 盘，后台）。

## 六、E2 首次运行中期观察（无效运行，约 247/1000 盘）

- 前瞻在几乎每个精确可解猜点都激活；74 个基线胜局中仅 1 个猜点被改变（因走子失效，该数据不代表前瞻）。
- 无效运行已废弃；结论以 E2b（la2）为准。

## 七、E2b（修复后前瞻）——决定性负结果（189/1000 后中止）

- 修复 stale rr,cc 后，前瞻真正落子：189 盘中 429/449 个猜点改变（与基线排序差异巨大）。
- **结果：+33/−35 双向翻转，63 vs 65 胜（净 −2）**。前瞻的“权重”排序与基线 v14/v15 平局逻辑
  在大量状态上不同，但胜率等价——忠实移植的 SecondarySafetyEvaluator（含 50/50 影响、hotspot
  乘积因子、progress 平局、SpaceCounter 剪枝）在 expert_rand_safe 上**没有提升**。
- 推论：DavidNHill 的 2.3pp 差距并非来自该机制单独作用；可能来自未移植组件
  （BFDA 精确求解、EfficiencyHelper/pace、domination 逻辑）或各组件叠加。
- 后续：E2c 消融（去掉 50/50 影响因子，纯 secondary-safety 前瞻）定位噪声来源；
  若仍中性 → 转向 progressContribution=0.052 变体或承认需要更深组件。

## 八、E2c/E2d——前瞻方向彻底穷尽（决定性负证据）

| 实验 | 配置 | 结果 | 结论 |
|---|---|---|---|
| E2c（纯 secondary-safety，无 50/50 影响） | cfg_v18la_abl | 142 盘 +22/−24，净 −2 | 双向churn，中止 |
| E2d（**pmin 平局窗口内**前瞻，window=0） | cfg_v18la_w0 | **1000 盘 339 vs 356（−17，−1.7pp，+135/−152，McNemar p=0.345）** | **平局内重排也是噪声**，负 |

**结论**：前瞻权重（secondary-safety/progress/50-50 影响）在 expert_rand_safe 上与真实胜负有近乎零相关——
即反事实分析证明的“平局格换格可翻盘”空间存在（29.7% 负局），但**判别哪个平局格更优需要真正的
子博弈价值，而非一步启发式权重**。下一步杠杆：V19 压缩状态精确 DP（本轮已建核并在 3x3 上与
世界分块神谕 44/44 全等）。

## 九、E3——V19 压缩状态精确规划器（首个非启发式信号）

- **核心**（v19_compressed.py）：状态=(frontier 赋值集 S, 自由格雷数 k 的**本征分布**)，自由格按画像聚合、
  超几何转移（含强制格条件化），逐 (x,v) 后继枚举 + 组件复用。与「世界分块 DP」神谕在 3x3 上 **44/44 精确全等**。
- **首个实盘证据**：board 3 首猜状态，深度 1 即选中反事实分析确认的**胜格 (10,16)**（基线选 (9,16) 负）；
  深度 1 每猜 ~12.7s（组件复用 + comb 行缓存后）。
- **E3 协议**：只在每盘**首猜**用 V19 覆盖（反事实证明 29.7% 负局的头room 就在首猜平局），其余走基线。
- **20 盘 pilot**：+1/−1（board 4 L→W ✓、board 7 W→L ✗），首猜改变 12/20。
- **1000 盘全量跑（后台，~300/1000 时点）**：+23/−26 对称 churn、净 −3，V19 覆盖约 80% 盘（其余超工作量上限回退基线）；
  深度-1 无过滤覆盖 ≈ 零和。已备好 E3b（富数据：每盘记录 V19 值/基线格值/选格）与置信过滤蒸馏脚本，
  E3 完成后启动。

## 十、结论

- **E1（窗口内平局重排：dead 后置 / pseudos / 50-50 影响加权，window=0）中性**：+1 局（357 vs 356），McNemar p=1.0。
  原因：v14/v15 的平局逻辑已高度调优，精确 pmin 平局中可供 50-50 知识重排的机会极少（13/3900 猜点）。
- **决定性差距只能在“接受更高即时风险换取进展”的阈值+前瞻路径上体现**（DavidNHill 默认
  GuessMethod=SECONDARY_SAFETY_PROGRESS，安全阈值 0.10/0.20），即 E2。
- BoxBelief（box 级概率引擎）已实现并通过与 ExactBelief 逐格边缘概率**完全相等**的验证，
  在 denom≈10^86 的真实状态上 35ms 内完成（ExactBelief 需数秒）——这是前瞻可行的关键。
