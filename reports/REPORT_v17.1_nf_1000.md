# SweepMind V17.1 · NF 同语料 1000 局复跑 — 分析报告

日期：2026-12-20 ｜ 机器：本机（Windows，4 worker）｜ 模式：`--mode nf` ｜ 语料：仓库内置固定盘（bench/corpus/）

## 1. 总结

**V17.1 的 NF 胜率基线被完整复现，与已发布记录一致（在实际耗时 deadline 抖动内），0 error。**
本轮没有胜率进步（V17.1 = 已发布的 V17.1 冻结版，胜率逻辑未变）；唯一新增是**可选的 `efficiency_mode`**（f_eff：动作数 −15%，胜率严格不变，但实际耗时不提速）。

## 2. 本次复跑结果（4 个 expert 语料 × 1000 盘 = 4000 盘）

| 语料 | n | 胜 | 胜率 | Wilson 95% | 已发布 | 差 | err |
|---|---:|---:|---:|---|---:|---:|---:|
| expert_zero（内置） | 1000 | 514 | 51.4% | [48.3, 54.5] | 510 (51.0%) | +4 | 0 |
| expert_safe（内置） | 1000 | 356 | 35.6% | [32.7, 38.6] | 356 (35.6%) | 0 | 0 |
| expert_rand_zero（官方 BoardHunter） | 1000 | 511 | 51.1% | [48.0, 54.2] | 511 (51.1%) | 0 | 0 |
| expert_rand_safe（官方 BoardHunter） | 1000 | 358 | 35.8% | [32.9, 38.8] | 360 (36.0%) | −2 | 0 |

平均时长 / 平均猜点 / 平均 wave：expert_zero 2.07s / 2.73 / 37.8；expert_safe 2.13s / 3.92 / 28.1；expert_rand_zero 2.85s / 2.75 / 37.2；expert_rand_safe 1.85s / 4.13 / 28.9。

**核对说明**：完全一致的是 expert_safe（356=356）与 expert_rand_zero（511=511）；expert_zero +4、expert_rand_safe −2，属于 ExactBelief 使用实际耗时 deadline 带来的跑次间抖动（几盘胜负翻转），在 1000 盘 ±20 的 Wilson CI 内，不是回归或进步。

## 3. 世界前沿记录（同一 BoardHunter 官方语料，expert 30×16×99）

| 求解器 | expert_rand_zero | expert_rand_safe |
|---|---:|---:|
| **DavidNHill / JSMinesweeper** | **52.2% (522)** | **38.3% (383)** |
| **SweepMind V17.1（本次）** | 51.1% (511) | 35.8% (358) |
| asciibits/minesweeper_solver | 49.3% (493) | 34.0% (340) |
| jesper-olsen/minesweeper-rs | 44.8% (448) | 30.0% (300) |
| Starwort / Tatham / TinyAI | 14.4% / 13.9% / 5.0% | 3.0% / 3.0% / 1.0% |

（同语料公开记录来自 asciibits/minesweeper_benchmarks 的 docs/data.json；已由 community_test/REPORT.md 记录。）

其他口径（不可直接比）：TRIMS 2025 宣称 Expert 73.1%（首击/盘生成口径不同）；大森・井上 2012 为 49.4%；PAFG 45.6%；DQN 论文 93.3% 仅在 6×6×4 小盘。

**排名不变：SweepMind 仍是公开开源同语料第 2（DavidNHill 之后、asciibits 之前）。**

## 4. 与 V17.1 已发布记录的核对

- 内置语料：expert_zero 51.0% (510) → 本次 51.4% (514)；expert_safe 35.6% (356) → 本次 35.6% (356)。
- 官方语料：V17+C 51.1% (511) → 本次 51.1% (511)；V17+C 36.0% (360) → 本次 35.8% (358)。
- 说明：发布记录里的 V17+C 是“R-1a C 枚举 + gate-off”变体；本仓库快照复跑的是 plain V17（QUICKSTART §9 已说明两者差别）。差异量级与运行间抖动一致。

## 5. v17.1 整理结论

- **胜率维度**：基线复现成功，无退步也无提升；V17.1 仍是公开同语料 #2。
- **效率维度（本轮新增，可选）**：`v17_efficiency.py` + `efficiency_mode`（f_eff）——动作数比 NF 少约 15%（200 盘无头）、胜率严格不变；但**实际耗时不提速**（求解器算力主导，且多 wave 增加稳定等待）。
- **对照**：当前 F（全插旗+全 chord）动作数比 NF 多 32%，不是好选择；f_eff 是它的改进版。
- **发布建议**：可把 `efficiency_mode` 作为可选特性发布（胜率中性、动作效率 +15%、实际耗时中性）。

## 6. 文件

- `v17.1_benchmark/RECORDS.md` — 前沿记录 + 自身历史记录
- `v17.1_benchmark/runs/*.jsonl` — 4000 盘逐盘原始结果（nf_expert_*.jsonl）
- `v17.1_benchmark/analyze.py` / `verify_results.py` — 复算脚本
- 效率层：`sweepmind_clone_v171b/v17_efficiency.py`, `v17_web_worker.py`(+efficiency_mode), `v17_player.py`(+efficiency_mode), `cfg_v17_f_eff_expert.json`
- 效率层报告：`efficiency_work/REPORT.md`

