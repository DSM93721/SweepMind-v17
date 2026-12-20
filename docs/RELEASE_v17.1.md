# Release v17.1 — frozen V17 + reproducibility fix + docs/CI refresh

> 中文说明在文末。

## What changed since v17.0

- Bundled the external official BoardHunter corpus (expert_rand_zero / expert_rand_safe, 1,000 boards each) so the comparison table is reproducible offline.
- Added QUICKSTART.md and requirements.txt.
- Added a static GitHub Pages replay demo (docs/demo/).
- Added a Windows CI smoke workflow (.github/workflows/smoke.yml) that verifies the planner DLL and runs a benchmark smoke.
- Corrected the comparison tables: bundled corpus vs external official corpus are now separated; fixed 511/1000 = 51.1% rounding.

## Reproduce

    python bench\verify_v17_runtime.py   # must print "Rust planner ready"
    python bench\bench.py --corpus expert_zero --boards 1000 --workers 4 --mode nf
    python bench\bench.py --corpus expert_safe --boards 1000 --workers 4 --mode nf

Full manual: QUICKSTART.md

## Results

Bundled corpus (bench/corpus/, 1,000 boards each): expert_zero 51.0% (510), expert_safe 35.6% (356).

External official corpus (expert_rand_*, now bundled): V17+C 51.1% (511) / 36.0% (360),
asciibits 49.3% (493) / 34.0% (340), DavidNHill 52.2% (522) / 38.3% (383).
Plain V17 on the official corpus is reproducible via bench.py --corpus expert_rand_*;
the V17+C variant baseline is referenced by compare_v18.py / counterfactual_analysis.py.

Fresh held-out validation (10,000 boards per set, planner restored): expert_safe 36.29%
(95% Wilson 35.35–37.24), expert_zero 50.45% (49.47–51.43); 0 errors.

## 中文说明

- **V17 干什么的**：靠精确概率 + anytime-POMDP 残局搜索 + 校准兜底来自动下标准扫雷。
- **修了一个隐蔽问题**：公开快照缺 `sweep_core.dll` 时，规划器会悄悄退回低配路径，成绩就不准了。现在 `bench.py` 开跑就检查，缺 DLL 直接报错。
- **两套题集分开看**：仓库自带题集和官方 BoardHunter 题集不能混着比（文档已分开写）；顺带修正了 511/1000 = 51.1% 的舍入。
- **新增**：QUICKSTART.md、requirements.txt、纯静态 GitHub Pages 回放 demo（docs/demo/）、Windows CI 冒烟流程。
- **成绩**：仓库自带题集 expert_zero 51.0%（510）、expert_safe 35.6%（356）；新抽 10,000 盘留出集 expert_safe 36.29%、expert_zero 50.45%，0 报错。

---

## 2026-12-20 更新：效率模式 + NF 1000 盘复跑 + 回放 demo 重做

### NF 同语料 1000 盘复跑（4 个 expert 语料 × 1000 盘，0 报错）

| 语料 | 这次复跑 | 已发布 |
|---|---:|---:|
| expert_zero | 514/1000 (51.4%) | 510 (51.0%) |
| expert_safe | 356/1000 (35.6%) | 356 (35.6%) |
| expert_rand_zero | 511/1000 (51.1%) | 511 (51.1%) |
| expert_rand_safe | 358/1000 (35.8%) | 360 (36.0%) |

和已发布记录对得上：差的那几盘是 ExactBelief 用实际耗时当 deadline 带来的抖动，都在 Wilson 区间内。基线复现，胜率没有变化。

### 新增可选的 efficiency_mode（默认关闭，不影响胜率）

- `v17_efficiency.py`：只动「能 100% 确定」阶段的效率策略，思路来自 DavidNHill 的 EfficiencyHelper（先插旗再 chord，再加「先点零区」的点击顺序）。
- `v17_web_worker.py` / `v17_player.py`：加 `efficiency_mode` 开关（`f_eff` / `nf_3bv`），默认关。
- `cfg_v17_f_eff_expert.json`：f_eff 配置。
- 离线跑 200 盘 expert_rand_safe：总动作数 129.4 → 107.8（−16.7%/盘），胜率不变（结构等价，确定性重跑 0 分歧）；但实际耗时没变快（求解器算力是大头，wave 数还变多了）。
- 报告：`reports/REPORT_v17.1_efficiency.md`、`reports/REPORT_v17.1_nf_1000.md`、`reports/RECORDS_v17.1_benchmark.md`、`FREEZE_v17.1_efficiency.json`

### 回放 demo 重做

- `docs/demo`：8 条 trace（7 胜 1 负），用 v17.1 worker 重录，标题也换成 v17.1：https://dsm93721.github.io/SweepMind-v17/demo/
