# SweepMind — Minesweeper AI Solver (V17, frozen) · 扫雷 AI 求解器

> **English** — SweepMind V17 is a hybrid **Minesweeper** solver built on **exact-probability**
> inference, **constraint** closure, and a Rust **anytime-POMDP** endgame planner, verified against
> **Minesweeper Arbiter 0.52.3** (MIT). It is not a single neural network.

## Results

**Bundled corpus** (bench/corpus/, 1,000 boards each, reproducible offline):

| | expert_zero | expert_safe |
|---|---:|---:|
| V17 | 51.0% (510) | 35.6% (356) |

Beginner ~97.5%, intermediate ~88.1%, no-guess sets 100%.

**External official corpus** (expert_rand_*, BoardHunter, now bundled in bench/corpus/):

| | expert_rand_zero | expert_rand_safe |
|---|---:|---:|
| V17+C | 51.1% (511) | 36.0% (360) |
| asciibits | 49.3% (493) | 34.0% (340) |
| DavidNHill | 52.2% (522) | 38.3% (383) |

Chart: [assets/benchmark_comparison.svg](assets/benchmark_comparison.svg).

Quickstart / 操作手册: [QUICKSTART.md](QUICKSTART.md).

## Demo

Play a pre-recorded replay of the real solver: [docs/demo/index.html](docs/demo/index.html).
(GitHub Pages serves it at `/SweepMind-v17/demo/` after enabling Pages from the `docs/` folder.)

## Reproduce

```powershell
$py = "<python with numpy/pillow>"
& $py bench\bench.py --corpus expert_zero --boards 1000 --workers 4 --mode nf
& $py bench\bench.py --corpus expert_safe --boards 1000 --workers 4 --mode nf
& $py bench\bench.py --corpus expert_rand_zero --boards 1000 --workers 4 --mode nf
& $py bench\bench.py --corpus expert_rand_safe --boards 1000 --workers 4 --mode nf
& $py bench\verify_v17_runtime.py   # must print "Rust planner ready"
```

## Architecture

`sweep_solver` (logic) → `v11_belief` (exact probability) → `v14/v15` (anytime POMDP, Rust `sweep_core.dll`) → `v12_3_calibrator` + `sweepnet_v3` (fallback). See `ARCHITECTURE.md`.

---

一个在 **Minesweeper Arbiter 0.52.3** 上真机验证过的扫雷自动求解器。它不是单个神经网络，
而是「精确约束推理 + 精确后验概率 + Rust anytime-POMDP 残局规划 + 小 MLP 兜底」搭起来的混合系统。

## 结果

- 仓库自带的题集（bench/corpus/，各 1000 盘）：expert_zero 51.0%（510）、expert_safe 35.6%（356）；
  初级约 97.5%、中级约 88.1%、无猜题集（easy/hard_ng）100%。
- 和公开开源求解器对比，用另一套官方 BoardHunter 题集（expert_rand_*，已内置到 bench/corpus/）：
  V17+C 51.1%（511）/ 36.0%（360）、asciibits 49.3%（493）/ 34.0%（340）、DavidNHill 52.2%（522）/ 38.3%（383）。
  两套题集别混着比。
- 更进一步的「学习型」尝试（V18 移植、V19 深度-1 精确值、V20 权重自适应、V21 蒙特卡洛深值、
  V22 LLM 教师）都没超过这条基线；反事实审计显示，还能再学出来的上限约 +1.4pp。

## 目录结构

```
.
├─ v17_engine.py / v17_policy.py / v17_eval.py / v17_player.py / v17_web_worker.py  # V17 入口
├─ sweep_solver.py                    # 单点规则 + 子集消去 + 全局雷数闭包（逻辑层）
├─ v11_belief.py                      # ExactBelief 精确后验（信念层）
├─ v14_policy.py / v14_endgame.py     # 小世界精确 POMDP 残局
├─ v15_planner.py / v15_native.py     # Rust anytime belief-space planner（决策层）
├─ v12_1_calibrator.py / v12_3_calibrator.py / sweepnet_v3.py  # 概率校准 / 兜底网络
├─ v5_engine.py / v6_vision.py / arb_vision.py / arbiter_player.py  # 感知层 + Arbiter 实机驱动
├─ native/                            # Rust 枚举核心（sweep_enum.dll）
├─ bench/bench.py + bench/corpus/     # 自包含离线固定棋盘基准
├─ cfg_v17_nf_*.json / cfg_v17_f_*.json
├─ reports/                           # 各版本研发报告（开发过程）
└─ experiments/                       # v18–v22 实验代码（已证伪路线，供复现）
```

## 快速运行

```powershell
$py = '<python3.12 with numpy/pillow>'
Set-Location <本目录>

# 离线固定棋盘基准（自包含，可迁移）
& $py bench\bench.py --corpus expert_zero  --boards 1000 --workers 4 --mode nf
& $py bench\bench.py --corpus expert_safe  --boards 1000 --workers 4 --mode nf
& $py bench\bench.py --corpus expert_easy  --boards 1000 --workers 4 --mode nf
& $py bench\bench.py --corpus expert_rand_zero --boards 1000 --workers 4 --mode nf
& $py bench\bench.py --corpus expert_rand_safe --boards 1000 --workers 4 --mode nf

# 离线虚拟评测
& $py v17_eval.py --config cfg_v17_nf_expert.json --seeds 230000 230200 --workers 8 --out out.json

# 实机 Arbiter 播放（需本机运行 Minesweeper Arbiter 0.52.3，窗口类 TMain）
& $py v17_player.py --run-dir live_out --config cfg_v17_nf_expert.json --plan "expert:20"

# 先检查 Rust anytime 规划器 DLL 是否真的可用
& $py bench\verify_v17_runtime.py
```

> **复现前置条件（2026-12-20 复核发现）：** 快照必须包含
> `native/target/release/sweep_core.dll`（420,911 字节；`FREEZE_v17.json` 中 SHA-256 为
> `4f6b77325bb4fde835450aa657864d8fadae0f024a4983e5e39a19f648d11c24`）。
> 公开快照 7003cb4 缺此文件时，`v15_native.available()` 为 False，规划器会静默回退；
> 现在 `bench.py` 会在开跑前报错，只有显式传入
> `--allow-fallback-without-planner` 才会允许该消融运行。

## 已知限制

- 只支持标准 8 邻域矩形扫雷（≤512 格；8×8 / 16×16 / 16×30 和自定义小盘）。
- 可能盘面数超过 8192 的状态不做精确最优，退回「贪心选最低概率 + 校准 MLP」；专家盘约 79% 的猜点落在这个范围。
- 专家盘大 denom 的猜点仍是瓶颈；深度 ≥2 的精确价值在本机算力下跑不动。
- 剩余可提升空间约 +1.4pp（14 个有结构的平局盘），其余输盘多数是信息论上无解的 50/50。

详见 reports/ 目录内各 REPORT_*.md。

## V17.1 复跑与可选效率层（2026-12-20）

- NF 1000 盘复跑（4 个 expert 题集，0 报错）：expert_zero 514 (51.4%)、expert_safe 356 (35.6%)、expert_rand_zero 511 (51.1%)、expert_rand_safe 358 (35.8%)；和已发布记录一致（差几盘是实际耗时抖动）。见 reports/REPORT_v17.1_nf_1000.md。
- 新增可选 `efficiency_mode`（默认关）：`f_eff` 来自 DavidNHill 的 flag-then-chord（v17_efficiency.py）。离线 200 盘 expert_rand_safe：总动作 129.4 → 107.8（每盘 −16.7%），胜率不变；但实际耗时没变快。见 reports/REPORT_v17.1_efficiency.md。
