# v17.1 NF 同语料基准 — 记录与结果

日期：2026-12-20 ｜ 语料：bench/corpus/ 内置固定盘（各 1000 盘，SHA256 可查）

## 一、世界前沿记录（同一 BoardHunter 语料，expert 30x16x99）

| 求解器 | expert_rand_zero | expert_rand_safe | 口径 |
|---|---:|---:|---|
| **DavidNHill / JSMinesweeper**（Java） | **52.2% (522)** | **38.3% (383)** | BoardHunter 固定语料，作者自报 classic 40% / modern 53% |
| **SweepMind V17+C**（本仓库） | 51.1% (511) | 36.0% (360) | 同语料，NF |
| asciibits/minesweeper_solver（Rust） | 49.3% (493) | 34.0% (340) | 同语料 |
| jesper-olsen/minesweeper-rs（Rust） | 44.8% (448) | 30.0% (300) | 同语料 |
| Starwort/minesweeprs（Rust，mrgriscom 移植） | 14.4% | 3.0% | 同语料 |
| Simon Tatham mines.c（C） | 13.9% | 3.0% | 同语料 |
| TinyAI deterministic（C++） | 5.0% | 1.0% | 同语料 |

注：DavidNHill README 自报「expert 40% traditional / 53% modern(3x3 zero start)」，与 benchmark 作者跑出的 52.2/38.3 一致。

## 二、其他前沿（口径不同，不可直接比，仅定位水平带）

| 工作 | 方法 | Expert 胜率 | 备注 |
|---|---|---:|---|
| TRIMS 2025（Springer） | 三阶段：约束传播+概率+信息价值 | 73.1% | 首击/盘生成口径未公开，非 3x3 或单格保安全可比口径 |
| 大森・井上 2012（GI 研究会） | 可能模式完全枚举 | 49.4% | 16x30x99 标准盘 |
| PAFG 论文 | 模式/概率启发 | 45.6% | 表格数据 |
| AAAI-W 2017 | 启发+准最优 | 39.6~40.1% | 首击规则不同 |
| gamescomputersplay / henrlly | CSP | ~38.6% / 38.0% | |
| Wang & Lei 2025（DQN/CNN） | 强化学习 | 93.3% | 仅 6x6x4 小盘，与 Expert 无关 |
| SCL 课程学习 2026-11 | 分阶段课程 RL | — | 新出现，未见 Expert 同口径数字 |

## 三、SweepMind 自身历史记录（本地）

- 内置语料：expert_zero 51.0% (510)、expert_safe 35.6% (356)；初级 ~97.5%、中级 ~88.1%、无猜 100%。
- 官方外部语料：expert_rand_zero 51.1% (511)、expert_rand_safe 36.0% (360)。
- 20k 新盘复核：expert_safe 36.29%、expert_zero 50.45%（v17_validation_20261220/）。
- V18–V22 六条「学习型」路线全部未超基线；反事实审计可学 headroom 仅 ~+1.4pp（REPORT_v21.md）。

## 四、本次复跑结果（2026-12-20，bench.py NF，1000 盘×4 语料，0 error）

| 语料 | 本次 | 已发布 | 差 |
|---|---:|---:|---:|
| expert_zero | 514 (51.4%) | 510 (51.0%) | +4 |
| expert_safe | 356 (35.6%) | 356 (35.6%) | 0 |
| expert_rand_zero | 511 (51.1%) | 511 (51.1%) | 0 |
| expert_rand_safe | 358 (35.8%) | 360 (36.0%) | −2 |

结论：基线复现一致（差值为墙钟 deadline 的盘级抖动）；无胜率进步。详见 REPORT.md。
