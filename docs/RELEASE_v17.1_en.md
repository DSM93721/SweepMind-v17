# Release v17.1 — frozen V17 + reproducibility fix + docs/CI refresh

> 🎮 **Play in browser**: <https://dsm93721.github.io/SweepMind-v17/play/> (English: <https://dsm93721.github.io/SweepMind-v17/play/index_en.html>) · 📺 **Replay demo**: <https://dsm93721.github.io/SweepMind-v17/demo/> · 🏠 **Landing**: <https://dsm93721.github.io/SweepMind-v17/>
>
> 中文版：[RELEASE_v17.1.md](RELEASE_v17.1.md)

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

## Summary (中文说明)

- **What V17 does**: plays standard Minesweeper automatically via exact probability + anytime-POMDP endgame search + a calibrated fallback.
- **A subtle bug fixed**: when the public snapshot was missing `sweep_core.dll`, the planner silently fell back to a lower-grade path and the score was wrong. `bench.py` now checks at start-up and fails loudly if the DLL is missing.
- **Two corpora, reported separately**: the bundled corpus and the official BoardHunter corpus must not be mixed (the docs now separate them); also fixed the 511/1000 = 51.1% rounding.
- **New**: QUICKSTART.md, requirements.txt, a purely static GitHub Pages replay demo (docs/demo/), a Windows CI smoke workflow.
- **Results**: bundled corpus expert_zero 51.0% (510), expert_safe 35.6% (356); fresh 10,000-board held-out sets expert_safe 36.29%, expert_zero 50.45%, 0 errors.

---

## 2026-12-20 update — efficiency mode + NF 1,000-board re-run + replay demo rebuilt

### NF re-run on the same corpora (4 expert corpora × 1,000 boards, 0 errors)

| corpus | this re-run | published |
|---|---:|---:|
| expert_zero | 514/1000 (51.4%) | 510 (51.0%) |
| expert_safe | 356/1000 (35.6%) | 356 (35.6%) |
| expert_rand_zero | 511/1000 (51.1%) | 511 (51.1%) |
| expert_rand_safe | 358/1000 (35.8%) | 360 (36.0%) |

Consistent with the published record: the few-board differences come from ExactBelief using a wall-clock cut-off as its stopping condition, and are all within the Wilson interval. Baseline reproduced; win rate unchanged.

### New optional efficiency_mode (off by default, does not affect win rate)

- `v17_efficiency.py`: changes only the "100% certain" phase — inspired by DavidNHill's EfficiencyHelper (flag first then chord, plus a "click zero regions first" ordering).
- `v17_web_worker.py` / `v17_player.py`: new `efficiency_mode` switch (`f_eff` / `nf_3bv`); off by default.
- `cfg_v17_f_eff_expert.json`: f_eff config.
- Offline 200-board expert_rand_safe run: total actions 129.4 → 107.8 (−16.7% per board), win rate unchanged (structurally equivalent; deterministic re-run, 0 disagreements); no wall-clock speedup (solver compute dominates, and action rounds increased).
- Reports: `reports/REPORT_v17.1_efficiency.md`, `reports/REPORT_v17.1_nf_1000.md`, `reports/RECORDS_v17.1_benchmark.md`, `FREEZE_v17.1_efficiency.json`

### Replay demo rebuilt

- `docs/demo`: 8 traces (7 wins, 1 loss), re-recorded with the v17.1 worker and re-titled v17.1: https://dsm93721.github.io/SweepMind-v17/demo/

---

## 2026-12-21 update — playable Minesweeper engine (`docs/play/`): live metrics + plain-language explanations + prev/next review

**Play (GitHub Pages, zero install): <https://dsm93721.github.io/SweepMind-v17/play/>**
English page: <https://dsm93721.github.io/SweepMind-v17/play/index_en.html>
Or open `docs/play/index.html` locally (core in `docs/play/sweepmind.js`; pure front-end, zero dependencies, no backend).
**⬇ Offline package**: `SweepMind-Play-v17.1.zip` — [release asset](https://github.com/DSM93721/SweepMind-v17/releases/download/v17.1/SweepMind-Play-v17.1.zip) · [Pages mirror](https://dsm93721.github.io/SweepMind-v17/download/SweepMind-Play-v17.1.zip) — unzip and double-click `index.html`; works offline; 100% client-side, no network requests (privacy-scanned: no local paths / usernames / emails / tokens).

### What it is

A complete, out-of-the-box **Minesweeper game engine + SweepMind core solver** in the browser:

- 🎮 **Play yourself**: left-click reveal / right-click flag / middle-click or click a number to chord; three levels (Beginner 9×9 · 10 mines, Intermediate 16×16 · 40 mines, Expert 30×16 · 99 mines); first-click mode "3×3 safe zone" or "first cell only".
- 💡 **Hint**: highlights SweepMind's best move (safe cells → open them all; otherwise the minimum-pmin cell).
- 🤖 **Auto-play**: SweepMind clears the board step by step, with adjustable speed and an action log.
- 🧮 **Exact mine probability on every cell**: with "Show odds %" on, every hidden cell shows its percentage (green → red heat); hovering shows "Row r, col c · mine probability 8.3% (among 2.3×10¹² consistent worlds)".
- 📊 **Live metrics panel + plain-language explanations**: revealed / target, mines left, safe cells, proven mines, consistent worlds (denom), best-cell mine probability (pmin), 3BV, decision type, inference time (ms) — **each with a one-line human explanation** (e.g. "Consistent worlds = total number of mine placements consistent with every revealed number; bigger = less certain"; "pmin = mine probability of the safest cell, 0% = certainly safe, 100% = certainly a mine").
- 🧠 **"SweepMind's move" narrative** + glossary: e.g. "Logic → found 3 safe cells", "No safe cell → guess (4, 12): mine probability 8.3%; among all 2.3×10¹² consistent worlds, 8.3% have a mine in this cell".
- ↩️ **Review (prev / next)**: every action saves a snapshot; `◀ Back` / `Next ▶` / `⏭ Latest` (arrow keys ← →) step through the history; every action-log entry is tagged "Step N"; **the timer freezes at that step during review**, and resumes from the snapshot's time when returning to the latest step (review time is not counted).
- 🏠 **Landing page**: <https://dsm93721.github.io/SweepMind-v17/> is now a two-entry landing page (🎮 Play / 📺 Replay); the `docs/demo/` replay page also got plain-language term explanations and a play link.
- 🌐 **English version**: <https://dsm93721.github.io/SweepMind-v17/play/index_en.html> (language switch link in the header).

### Solver scope (honest boundary)

`docs/play/sweepmind.js` is a **JS port** of the v17 core: `sweep_solver.logic_state` (single-point + subset elimination + global mine count) + `v11_belief.ExactBelief` (constraint connected-component enumeration + free-cell binomial convolution → exact per-cell marginals) + pmin minimum-probability guessing.
It does **not** include the Rust anytime-POMDP planner or the calibrated MLP fallback (those are what the full v17 solver adds on top) — so it is a playable, explainable, probability-exact core demo, not a replacement for full v17.

### Validation

- **Per-state cross-check**: JS `ExactBelief` vs Python `v11_belief.ExactBelief` on 25 guess states (denom up to ~1e104): max absolute per-cell probability difference **4.16e-16**.
- **Auto-play n=200** (random first click, NF, no efficiency mode): beginner zero **98.0%**, intermediate zero **84.0%**, expert safe **36.0%**, expert zero **54.0%**; fallback ~0 per board.
- Scripts: `tools/test_play_solver.js`, `tools/crosscheck_js_py.py`.
