# SweepMind v17 研发报告（2026-12-19）

## 0. 一句话结论

**V17 = V16 求解器 + 一处『gate-off』修复**：当第一步 ExactBelief 精确后验在 1s 预算内失败（超时/超限）时，
不再用 calibrated 的置信门跳过 8s 扩展求解，而是**无条件再试一次扩展求解**，再退回校准 MLP。
这消除了一批本可精确解的“假回退”猜点（intuition 动作大幅下降），在无猜题集上把逻辑闭环补到 100%，
在随机题集上名义上 +0.15pp（合计 866 vs 863，n=2000，不显著）。

## 1. V17 相比 V16 的唯一算法改动

改动位置：`v17_engine.py`（无头引擎）与 `v17_web_worker.py`（决策 worker）的 escalation 分支。

```python
# v16:
#   if (not confident) and ext > 0:  escalate
# v17 (gate-off):
#   if ext > 0:  escalate   # 超时即必试，不再用 confident 短路
```

`confident` 由 `pbest <= fast_accept_p (0.12)` 判定；它的本意是“校准器说风险够低就快点猜”，
但实验证明在 ExactBelief 已超时的情况下这个门是有害的（见 §3）。

## 2. 研究历程（三次消融的净结论）

| # | 方向 | 结果 | 结论 |
|---|---|---|---|
| R-2 | pmin 平局改用 clue-entropy（信息价值）| expert_zero 505 vs 513（−0.8pp，p=.389）| 负，放弃 |
| R-3 | 补无猜题集并验证逻辑闭环 | 修复工具链、生成官方 BoardHunter 语料 | easy 99.9% / hard_ng 99.5% / dense 65.0% |
| gate-off | 超时后必试 escalation | no-guess 补齐 100%；expert_safe +6（p=.031，名义）| **采用** |

## 3. V17 结果（冻结 v16 基线 vs gate-off，同 board_id 配对）

### 3.1 随机题集（expert_zero / expert_safe，各 1000 盘 NF）

| 题集 | 基线胜 | V17 胜 | 差 | base_only | v17_only | McNemar p |
|---|---:|---:|---:|---:|---:|---:|
| expert_zero | 513 | 510 | −0.3pp | 7 | 4 | 0.549 |
| expert_safe | 350 | 356 | +0.6pp | 0 | 6 | 0.031 |
| 合计 | 863 | 866 | +0.15pp | 7 | 10 | 0.629 |

intuition 动作：zero 130→40；safe 117→68。耗时：zero +4.5%、safe −10.9%。0 error。

### 3.2 无猜题集（V17 gate-off + extended_budget=120）

| 题集 | n | V17 | asciibits | DavidNHill |
|---|---:|---:|---:|---:|
| expert_easy | 1000 | **100%** | 100% | 100% |
| expert_hard_ng | 200 | **100%** | 100% | 100% |
| expert_dense | 200 | 65.0% | 66.5% | 69.5% |

（expert_easy 的 #359 需要在 8s 扩展预算上放宽到 120s：其某一状态 ExactBelief 需 54.7s、248,619 节点才枚举完，
且 pmin=0 → 说明是纯时间预算问题，不是逻辑缺口。默认 V17 配置仍保持 extended_budget=8；
追求无猜 100% 时可把 expert 配置的 extended_budget 调成 120。）

## 4. 定位

- V16 已与公开强开源概率/CSP 求解器同一档次（expert_zero 51.3% 处 asciibits 49.3% 与 DavidNHill 52.2% 之间；safe 35.0% 处 34.0% 与 38.3% 之间）。
- V17 不改变这一档位，只做一次“免费、无副作用、名义略正”的正确性修复，并补上无猜逻辑闭环的完整证据。
- 真正还差 DavidNHill 的地方仍是大 denom 猜点质量（R-1：自由格/exterior 因子化），V17 未触及。

## 5. 文件与运行

```powershell
$py = '<DSH>\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
Set-Location <Minesweep_AI_v17>
# 无头虚拟评测（v17_engine）
& $py v17_eval.py --config cfg_v17_nf_expert.json --seeds 230000 230200 --workers 8 --out out.json
# 固定棋盘离线基准（自包含，可迁移）
& $py bench\bench.py --corpus expert_zero --boards 1000 --workers 4 --mode nf
& $py bench\bench.py --corpus expert_easy --boards 1000 --workers 4 --mode nf
```

核心新文件：`v17_policy.py`、`v17_engine.py`、`v17_eval.py`、`v17_web_worker.py`、`bench/bench.py`、`cfg_v17_*.json`。
其余为继承的 v16/v15/... 求解器与权重（未改动）。

## 6. 边界

1. expert_safe 的 +6（p=.031）是名义显著，两个题集都测 → Bonferroni 后约 .062，不作为提分声明；需更大样本复核。
2. gate-off 会让所有 ExactBelief 超时状态都跑满扩展预算；随机盘上耗时影响温和，但极端盘（如 easy#359）会到 55s 级。
3. 无猜题集为本地用官方 BoardHunter 定义重新生成（默认种子），不是作者原始 hunted 文件；sha256 见 bench/corpus。