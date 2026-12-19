# V17 / R-2 熵 tie-break 消融报告（2026-12-19）

**结论：负结果。** 在 v16 标准 fixed corpus（expert_zero，1000 板，NF，paired）上，
把 pmin 平局改为「按 exact clue entropy 取最大」得 **505/1000 (50.5%)**，
基线 v16 为 **513/1000 (51.3%)**，**−0.8pp，McNemar 双侧 p=0.389**。
不显著变差，复现并放大了 v14 的负结果（`frontier_entropy` 77/200 vs 基线 83）。

## 1. 背景
- 上一轮建议的方向：DavidNHill README 的 “best option” 平局（选能翻出有用线索的格）= 用 `ExactBelief.clue_distribution().entropy` 做平局排序。
- 但 v14 已试过 `frontier_entropy`（200 虚拟 expert 种子）：77 vs 83，负。
- 本轮在 v16 设定（固定 1000 盘 corpus + anytime DP 已启用）下做**决定性复测**：n=1000 配对。

## 2. 设计（单变量，不碰 frozen v16 源码）
- 同一批 `deliverables/Minesweep_AI_v16_benchmark_1000/corpus/expert_zero.txt` 前 1000 板。
- 同一 frozen worker `v16_web_worker.py` + 同一 `v16_benchmark_pilot.play_board` 模拟器 + 同一 `cfg_v16_nf_expert.json`。
- 唯一改动（由脚本 `v16_web_work/v17_entropy_eval.py` 在 init 的 params 里）：
  `policy: baseline → route_entropy`，`free_tie_policy/frontier_tie_policy/mixed_tie_policy: entropy`。
- 语义：只有当 `choose_guess_v16` 的 anytime DP 没有给出动作，且存在 pmin 平局时，才在 pmin 集合内改选 `argmax clue_entropy`（不改变即时风险 pmin）。
- 跑法：4 chunk × 4 线程；无 error；1000/1000 paired。

## 3. 结果（expert_zero, NF, paired, n=1000）

| 指标 | v16 baseline | entropy arm | 差 |
|---|---:|---:|---:|
| 胜率 | 513/1000 = 51.3% | 505/1000 = 50.5% | −0.8pp |
| both win / base-only / ent-only / both loss | — | 476 / 37 / 29 / 458 | — |
| McNemar exact two-sided p | — | 0.389 | — |
| 总猜点 | 2808 | 2883 | +75 |
| DP 动作 | 927 | 925 | −2 |
| Intuition 动作 | 130 | 139 | +9 |
| 总离线耗时 s | 2657.7 | 4062.0 | +53% |
| error | 0 | 0 | — |

## 4. 成本副发现
- expert_safe 分支被迫中止：已完成的 21 板里有单局 144–158 s 的（基线 expert_safe 均值 2.4s），
  `clue_distribution().entropy` 在大 denom 状态做完整 DP 太贵；
  即使准确率有提升也不实用。后来 4-thread expert_zero 版共 ~1176s wall。

## 5. 解读 / 下一步
- R-2 方向（pure entropy tie-break）**判负**：不放宽 pmin、只换平局规则，没有可测收益。
- 与 DavidNHill 的 “best option” 不矛盾：它的平局是跟它的 heuristic/secondary-safety 复合的，不是纯 entropy。
- 建议改做 R-1（自由格/exterior 因子化，把 planner 覆盖率 19% 推上去）或 R-3（无猜 corpus + 逻辑闭环）。

## 6. 工件
- 运行：`v16_web_work/v17_entropy_eval.py`，日志 `v16_web_work/v17_entropy_run2.log`
- 原始：`v16_web_work/v17_entropy/entropy2_nf_expert_zero*.jsonl` (1000 行)
- 分析：`v16_web_work/v17_entropy/entropy2_analysis.json`
- 计划：`v16_web_work/v17_entropy/plan_entropy2.json`
- 中止的 safe 部分：`entropy_nf_expert_safe*.jsonl` (21 行, 不计入统计)
- 另：R-3 进展 — `rustup target add x86_64-pc-windows-gnullvm` 成功；用 rust-lld 链接通过 rustc 阶段但缺 Windows 系统 import libs（kernel32 等），zig cc 的 -l 搜索也失败，仍待解。