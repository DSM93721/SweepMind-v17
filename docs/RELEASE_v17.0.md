# Release v17.0 — frozen V17 + reproducibility fix

> 中文摘要见文末。

## What is in this release

- Frozen V17 decision stack (exact-probability + anytime-POMDP + calibrated fallback).
- **Reproducibility fix**: ship the frozen `native/target/release/sweep_core.dll` and make `bench/bench.py` fail fast when the planner is missing.
- New `bench/verify_v17_runtime.py` smoke check.

## Reproduce the benchmark

```powershell
python bench\verify_v17_runtime.py   # must print "Rust planner ready"
python bench\bench.py --corpus expert_zero --boards 1000 --workers 4 --mode nf
python bench\bench.py --corpus expert_safe --boards 1000 --workers 4 --mode nf
```

## Results

Bundled corpus (bench/corpus/, 1,000 boards each): expert_zero 51.0% (510), expert_safe 35.6% (356).

External official corpus (expert_rand_*, NOT bundled): V17+C 51.1% (511) / 36.0% (360),
asciibits 49.3% (493) / 34.0% (340), DavidNHill 52.2% (522) / 38.3% (383).

Fresh held-out validation (10,000 boards per set, planner restored): expert_safe 36.29%
(95% Wilson 35.35–37.24), expert_zero 50.45% (49.47–51.43); 0 errors.

## 中文摘要

- 冻结 V17：精确概率 + anytime-POMDP 残局规划 + 校准兜底。
- 修复公开快照缺失 `sweep_core.dll` 导致规划器静默回退的可复现性缺陷。
- 同源 1,000 盘：expert_zero 51.0%、expert_safe 35.6%；新 10,000 盘留出集区间见上。
