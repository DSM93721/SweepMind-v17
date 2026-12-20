# Release v17.1 — frozen V17 + reproducibility fix + docs/CI refresh

> 中文摘要见文末。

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

## 中文摘要

- 冻结 V17：精确概率 + anytime-POMDP 残局规划 + 校准兜底。
- 修复公开快照缺失 sweep_core.dll 导致规划器静默回退的问题；bench.py 缺 DLL 会 fail-fast。
- 内置语料与官方外部语料已分开列；新增 QUICKSTART.md、requirements.txt、GitHub Pages 回放 demo、Windows CI 冒烟。
- 同源内置语料：expert_zero 51.0%（510）、expert_safe 35.6%（356）；新 10,000 盘留出集区间见上。
