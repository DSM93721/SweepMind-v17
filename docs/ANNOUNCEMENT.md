# SweepMind V17: an exact-probability + anytime-POMDP Minesweeper solver

*A short release note — English first, 中文摘要 below.*

SweepMind V17 is a hybrid Minesweeper solver: deterministic **constraint closure**,
**exact-probability** posterior inference, and a Rust **anytime-POMDP** endgame planner, with a
calibrated fallback when the state is too large. It is verified against Minesweeper Arbiter 0.52.3
(MIT).

On the same 1,000-board corpus it sits between the two strongest public solvers:

- expert_zero: V17 **51.0%**, asciibits 49.3%, DavidNHill 52.2%
- expert_safe: V17 **35.6%**, asciibits 34.0%, DavidNHill 38.3%
- beginner ~97.5%, intermediate ~88.1%, no-guess sets 100%

A fresh 10,000-board held-out validation (planner restored) gives 95% Wilson intervals:
expert_safe 36.29% [35.35, 37.24], expert_zero 50.45% [49.47, 51.43], with 0 errors.

Chart: `assets/benchmark_comparison.svg`. Code:
https://github.com/DSM93721/SweepMind-v17

🎮 **Play in browser (zero install):** https://dsm93721.github.io/SweepMind-v17/play/ — a full
Minesweeper engine with SweepMind hints / auto-play, **exact per-cell mine probabilities**, live
plain-language metrics (safe cells, consistent worlds, pmin, 3BV…) and step-by-step review
(prev/next, arrow keys). Replay demo: https://dsm93721.github.io/SweepMind-v17/demo/

---

## 中文摘要

SweepMind V17 是混合扫雷求解器：确定性约束闭包 + 精确概率推理 + Rust anytime-POMDP 残局规划
+ 校准兜底，并在 Minesweeper Arbiter 0.52.3 上实机验证（MIT）。同源 1,000 盘成绩位于两个最强公开
求解器之间（expert_zero 51.0% / expert_safe 35.6%）；新 10,000 盘留出集给出 95% Wilson 区间
(safe 36.29% [35.35, 37.24]，zero 50.45% [49.47, 51.43]，0 错误)。仓库：
https://github.com/DSM93721/SweepMind-v17

🎮 **在线试玩**：https://dsm93721.github.io/SweepMind-v17/play/ —— 浏览器里零安装的扫雷引擎
（SweepMind 提示 / 自动通关、每格精确踩雷概率、实时数值 + 白话解释、上一步/下一步复盘）；
回放 demo：https://dsm93721.github.io/SweepMind-v17/demo/
