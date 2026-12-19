# V17 gate-off 候选在 expert_zero / expert_safe 全量 1000 配对试验（2026-12-19）

**改动**：仅 params 补丁 —— `fast_accept_p=0.0, fast_accept_high_p=0.0`（ExactBelief 超时 probs=None 后必试 escalation），`extended_budget=8`（不变）。
冻结 v16 worker/engine/corpus/config 其余全部相同，同 board_id 配对。

## 结果

| 题集 | n | 基线胜 | gateoff 胜 | 差 | base_only | gateoff_only | McNemar p |
|---|---:|---:|---:|---:|---:|---:|---:|
| expert_zero | 1000 | 513 | 510 | −0.3pp | 7 | 4 | 0.549 |
| expert_safe | 1000 | 350 | 356 | +0.6pp | 0 | 6 | **0.031** |
| **合计** | 2000 | 863 | 866 | +0.15pp | 7 | 10 | 0.629 |

| 副指标 | zero 基线→gateoff | safe 基线→gateoff |
|---|---|---|
| intuition 动作 | 130 → **40** | 117 → **68** |
| 总猜点 | 2808 → 2737 | 3933 → 3923 |
| 总耗时 s | 2657.7 → 2777.8 (+4.5%) | 2371.3 → 2112.6 (−10.9%) |
| error | 0 | 0 |

## 解读
- **总合不显著**（+3/2000, p=0.63）。safe 上 +6（0 负翻转，McNemar p=.031）是名义显著，
  但两个题集都测了 → Bonferroni 修正后 ~.062，不能当确证；需要更大样本复核。
- zero 上 −3（7 vs 4）在噪声内。
- 副作用正面：intuition 回退大幅减少（130→40、117→68），safe 还更快。
- 无猜语料（上一轮）：gateoff8 把 hard_ng 199→200，easy 999→1000 需 extended_budget=120（#359 那一状态要 54.7s）。

## 建议
- gateoff8 是一个『基本免费、无副作用、名字上略正』的 v17 候选，可以进入更大队列（例如 4000-10000 盘）确认；
  但**不能**单凭 safe 的 p=.031 就宣称提分。
- 仍建议总方向 R-1 / 枚举加速：easy#359 的 54.7s 说明 ExactBelief 组件枚举是 v16 在无猜盘上的最后一个真瓶颈。

## 工件
- `v16_web_work/v17_gateoff_eval.py`（gateoff 消融入口）
- `v16_web_work/v17_gateoff/` : gateoff8_ez_*/gateoff8_es_* jsonl + `gateoff8_analysis.json` + `plan_*.json`
- 日志 `v17_gateoff_ez_full.log`、`v17_gateoff_es_full.log`、`v17_gateoff_ez100.log`