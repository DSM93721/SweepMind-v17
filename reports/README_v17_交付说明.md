# Minesweep_AI_v17 交付说明

日期：2026-12-19（Asia/Shanghai）。基线：`Minesweep_AI_v16`（未修改）。

## 这是什么

V17 = V16 求解器 + **gate-off** 修复。求解器、权重、约束闭包、ExactBelief、Rust anytime POMDP、
tie 规则、F/NF 动作层全部继承 v16，**唯一算法改动**是：ExactBelief 第一步精确后验失败（超时/超限）后，
无条件再试扩展预算（不再被 calibrated 置信门跳过）。详见 `REPORT_v17.md`。

## 目录

```
Minesweep_AI_v17/
├─ v17_policy.py / v17_engine.py / v17_eval.py / v17_web_worker.py   # V17 入口（含 gate-off）
├─ cfg_v17_nf_*.json / cfg_v17_f_*.json                              # V17 配置
├─ sweep_solver.py, v11_belief.py, v14_policy.py, v15_planner.py, ... # 继承的求解器（未改）
├─ *.npz                                                            # 权重/校准器
├─ native/                                                          # Rust 残局规划器 (sweep_core.dll) + 源码
├─ bench/bench.py                                                   # 自包含离线固定棋盘基准（可迁移）
├─ bench/corpus/                                                    # 7 套固定题集（4 随机 + 3 无猜）
├─ bench/reports/                                                   # 各消融报告
├─ REPORT_v17.md                                                    # 研发报告
└─ README_v17_交付说明.md
```

## 快速运行

```powershell
$py = '<DSH>\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
Set-Location <Minesweep_AI_v17>
# 无头虚拟评测
& $py v17_eval.py --config cfg_v17_nf_expert.json --seeds 230000 230200 --workers 8 --out out.json
# 固定棋盘离线基准（bench.py 自包含，任意位置可运行）
& $py bench\bench.py --corpus expert_zero --boards 1000 --workers 4 --mode nf
& $py bench\bench.py --corpus expert_easy --boards 1000 --workers 4 --mode nf
```

## 与 v16 的差异（仅两处）

1. `v17_engine.py`：`if (not confident) and ext > 0` → `if ext > 0`（gate-off）。
2. `v17_web_worker.py`：同上，并把求解器路径改为相对自身（可迁移）。

其余 `v17_policy.py` 只是 `choose_guess_v15` 的别名；`v17_eval.py` 只改 import。

## 结果摘要（同 board_id 配对，冻结 v16 基线）

| 题集 | v16 | v17 | 差 |
|---|---:|---:|---:|
| expert_zero (1000) | 513 | 510 | −0.3pp |
| expert_safe (1000) | 350 | 356 | +0.6pp (p=.031 名义) |
| expert_easy (1000) | 999 | 1000 | +0.1pp（ext=120 时）|
| expert_hard_ng (200) | 199 | 200 | +0.5pp |
| expert_dense (200) | 130 | 130 | 0（未重测 ext=8）|

## 诚实边界

V17 不宣称胜率突破；gate-off 是正确性/覆盖面修复，随机盘净效应不显著。
主要提升是消除了可精确解状态的假回退，并把无猜逻辑闭环补成 100%（需 ext=120 覆盖一个 55s 的极端状态）。