# SweepMind V17.1 · NF 同语料 1000 盘复跑 — 分析报告

日期：2026-12-20 ｜ 机器：本机（Windows，4 worker）｜ 模式：`--mode nf` ｜ 题集：仓库内置固定盘（bench/corpus/）

## 总结

**V17.1 的 NF 胜率基线完整复现出来了，和已发布记录对得上（差几盘是时间上限的抖动），0 报错。**
这轮没有胜率提升（V17.1 就是已发布的冻结版，胜率逻辑没动）；唯一新增是可选的 `efficiency_mode`（f_eff：动作数 −15%，胜率严格不变，但实际耗时没变快）。

## 1. 本次复跑结果（4 个 expert 题集 × 1000 盘 = 4000 盘）

| 题集 | n | 胜 | 胜率 | Wilson 95% | 已发布 | 差 | 报错 |
|---|---:|---:|---:|---|---:|---:|---:|
| expert_zero（内置） | 1000 | 514 | 51.4% | [48.3, 54.5] | 510 (51.0%) | +4 | 0 |
| expert_safe（内置） | 1000 | 356 | 35.6% | [32.7, 38.6] | 356 (35.6%) | 0 | 0 |
| expert_rand_zero（官方 BoardHunter） | 1000 | 511 | 51.1% | [48.0, 54.2] | 511 (51.1%) | 0 | 0 |
| expert_rand_safe（官方 BoardHunter） | 1000 | 358 | 35.8% | [32.9, 38.8] | 360 (36.0%) | −2 | 0 |

平均时长 / 平均猜点 / 平均动作轮：expert_zero 2.07s / 2.73 / 37.8；expert_safe 2.13s / 3.92 / 28.1；expert_rand_zero 2.85s / 2.75 / 37.2；expert_rand_safe 1.85s / 4.13 / 28.9。

**核对**：expert_safe（356=356）和 expert_rand_zero（511=511）完全一致；expert_zero +4、expert_rand_safe −2，属于 ExactBelief 用「时间上限」带来的跑次间抖动（几盘输赢翻转），在 1000 盘 ±20 的 Wilson 区间内，不是退步也不是提升。

## 2. 世界前沿记录（同一 BoardHunter 官方题集，expert 30×16×99）

| 求解器 | expert_rand_zero | expert_rand_safe |
|---|---:|---:|
| **DavidNHill / JSMinesweeper** | **52.2% (522)** | **38.3% (383)** |
| **SweepMind V17.1（本次）** | 51.1% (511) | 35.8% (358) |
| asciibits/minesweeper_solver | 49.3% (493) | 34.0% (340) |
| jesper-olsen/minesweeper-rs | 44.8% (448) | 30.0% (300) |
| Starwort / Tatham / TinyAI | 14.4% / 13.9% / 5.0% | 3.0% / 3.0% / 1.0% |

（同题集的公开记录来自 asciibits/minesweeper_benchmarks 的 docs/data.json，community_test/REPORT.md 里也有。）

其它口径（不能直接比）：TRIMS 2025 说 Expert 73.1%（首击/盘生成口径不一样）；大森・井上 2012 是 49.4%；PAFG 45.6%；DQN 论文 93.3% 只是在 6×6×4 的小盘上。

**排名不变：SweepMind 仍是公开开源同题集里的第 2（DavidNHill 之后、asciibits 之前）。**

## 3. 和 V17.1 已发布记录核对

- 内置题集：expert_zero 51.0% (510) → 这次 51.4% (514)；expert_safe 35.6% (356) → 这次 35.6% (356)。
- 官方题集：V17+C 51.1% (511) → 这次 51.1% (511)；V17+C 36.0% (360) → 这次 35.8% (358)。
- 说明：发布记录里的 V17+C 是「R-1a C 枚举 + gate-off」这个变体；本仓库快照复跑的是 plain V17（QUICKSTART §9 讲过两者差别）。差异量级和跑次间抖动一致。

## 4. 结论

- **胜率**：基线复现成功，没退步也没提升；V17.1 仍是公开同题集第 2。
- **效率（本轮新增，可选）**：`v17_efficiency.py` + `efficiency_mode`（f_eff）——动作数比 NF 少约 15%（离线 200 盘），胜率严格不变；但实际耗时没变快（求解器算力主导，动作轮也变多了）。
- **对照**：现在的 F（全插旗 + 全 chord）动作数比 NF 多 32%，不是好选择；f_eff 就是它的改进版。
- **发布建议**：可以把 `efficiency_mode` 作为可选特性发布（说明清楚：胜率中性、动作效率 +15%、实际耗时中性）。

## 5. 文件

- `v17.1_benchmark/RECORDS.md` — 前沿记录 + 自身历史记录
- `v17.1_benchmark/runs/*.jsonl` — 4000 盘逐盘原始结果（nf_expert_*.jsonl）
- `v17.1_benchmark/analyze.py` / `verify_results.py` — 复算脚本
- 效率层：`v17_efficiency.py`、`v17_web_worker.py`、`v17_player.py`（+efficiency_mode）、`cfg_v17_f_eff_expert.json`
- 效率层报告：`efficiency_work/REPORT.md`
