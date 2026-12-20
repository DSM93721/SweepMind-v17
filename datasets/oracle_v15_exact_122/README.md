# Oracle v15 exact-value dataset — 122 states (denom ≤ 256)

Small **state → optimal win probability** dataset computed by the exact anytime-POMDP planner
of SweepMind V15/V17. It is intended as a tiny, auditable oracle set for testing value-learning /
distillation ideas (e.g. "can a network predict the exact POMDP value of a Minesweeper belief state?").

## Files

- `oracle_v15_exact_122.jsonl` — 122 lines, one JSON object per state.
- `verify.py` — dependency-free sanity checks (`python verify.py`).

## Fields

| field | meaning |
|---|---|
| `id` | `s{seed}_g{guess_index}` |
| `seed` | Expert board seed from the v14 probe run (seeds 220000–220199) |
| `guess_index` | index of this guess state within that board |
| `denom` | number of consistent mine layouts (2 … 246) |
| `rows`, `cols`, `mines` | 16, 30, 99 |
| `grid` | 480 ints, row-major: `-2` = hidden, `0..8` = revealed clue |
| `n_candidates` | number of hidden candidate cells at this state |
| `value` | exact optimal win probability from this belief state |
| `best_action` | `[row, col]` — an optimal first click |
| `v15_nodes`, `v15_elapsed_ms` | planner cost of the reference run |

## Provenance (what the numbers mean)

- Built by joining `v15_equivalence.json` (122 rows: `seed`, `gi`, `den`, exact value/action)
  with the state grids in `probe_expert_v14_denom_220000_220200.json` (from v14 baseline guesses).
- All 122 values were **exact**: the V14 Python POMDP and the V15 Rust planner agree on the 92
  states both solved (max abs diff 1.1e-16), and V15 solved the other 30. See
  `reports/README_v15_交付说明.md` / v15 report assets for the audit.
- Solver settings for the reference value: cap 256 worlds, time limit 5 s, node limit 300000,
  `sweep_core.dll` version 15001 (see v15 `messages`/settings). `value` is the optimal POMDP value:
  `V(S,H) = max_a Σ_o P(o|a) V(S_o,H_o)` with terminal win = 1.

## Caveats — please read

- These 122 states are **not a representative sample**: they are the denom ≤ 256 guess states reached
  by the v14 baseline on 200 development seeds (220000–220199). They are biased toward early /
  small-world guess points.
- 148 of the 772 guess states in this probe have `denom ≤ 8192`; only these 122 have denom ≤ 256 and
  a proven-exact value. Larger states include `exact=0` budget-incumbent values and are not included.
- A value is "optimal from this belief state assuming uniform prior over consistent worlds" — not a
  guarantee about a real game with hidden information beyond the state.

## Privacy / licence

- Synthetic Minesweeper boards only. No paths, usernames, session IDs, timestamps or user data.
- Licence: MIT (same as this repository). Credit: SweepMind V17, https://github.com/DSM93721/SweepMind-v17
- Generated 2026-12-20 from local v15/v14 audit files; sha256 below.

`oracle_v15_exact_122.jsonl` sha256: `0e8ba7a12f9443ced7ce0bc81fcada14540c2bf3bbb43942845455254d76536c`
