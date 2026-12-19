# V18 里程碑：官方同款语料 apples-to-apples 基准（2026-12-19）

## 结果（expert_rand，各 1000 盘 NF，V17+C = R-1a C枚举 + gate-off）

| 题集 | V17+C | asciibits | DavidNHill | 对 DavidNHill |
|---|---:|---:|---:|---:|
| expert_rand_zero | **51.1%** (511) | 49.3% | 52.2% | −1.1pp (−11) |
| expert_rand_safe | **36.0%** (360) | 34.0% | 38.3% | −2.3pp (−23) |

语料：`corpus_generator.exe generate_random`（官方 BoardHunter 确定性种子），与公开 benchmark 同源。
0 error；intuition 1/2。

## 本轮其余结论

1. **R-1b 纠正**：真实活跃区世界数（frontier×boundary 子集）中位 183.5 万、最大 3.9e14 → 干净因子化比预期难；boundary-free 自身 2^35 爆炸。
2. **R-2 look2（secondary-safety 平局）**：expert_safe 352 vs 基线 350（ns）→ 中性/负，与 v14 一致；平局空间已基本穷尽。
3. **R-2 熵平局（前轮）**：505 vs 513 → 负。

## 现状

- V17+C 已 **#2**（两题集超 asciibits），距 DavidNHill 差 1.1/2.3pp。
- 已尝试 R-2 的三种平局（熵、secondary-safety、v14 look1/look2）均为中性/负；多步因子化难。
- **尚未达成『超过 DavidNHill』**。

## 待攻方向（round 6+）

- progress% 复合平局（flood_value_stats / mc_tie，尚未在官方语料上决定性测过）。
- anytime planner 的 cap/预算在官方语料上的消融（cap 8192→16384 是否覆盖更多边界状态）。
- 长线：boundary 层结构建模的惰性展开（研究级 R-1b）。