# Training archive — the learned parts of SweepMind V17

SweepMind V17 is mostly exact symbolic inference + search; its *learned* pieces are small:
two SweepNet MLPs, one flat-feature MLP, and two probability calibrators. This folder
contains the scripts, the exact training arrays, and the experiment metadata behind the
weights that ship at the repository root (trained 2026-12-16 → 12-17, UTC).

All `*.npz` arrays here are purely numeric (float32 / int32) — no strings, no paths, no
usernames, no timestamps. Metadata was scrubbed: absolute paths from the original machine
were removed (only relative names survive).

## What the repo root weights are (and where they were trained)

| weight (repo root) | architecture | trainer | data in this folder | metadata |
|---|---|---|---|---|
| `sweepnet_weights.npz` (v1) | 49→96→48→1 (9,505 params) | `scripts/train_sweepnet.py` | `data/hard_states_dataset.npz` (60,758×49) | `metadata/sweepnet_metadata.json` |
| `sweepnet_v2_weights.npz` | 49→128→96→1 (18,881) | `scripts/train_sweepnet_v2.py` | `data/v2_train.npz` (48,268×49) + `hard_states_dataset.npz`, val `data/v2_val.npz` (25,578×49) | `metadata/sweepnet_v2_metadata.json` |
| `sweepnet_v2a_weights.npz` | 49→128→96→1 (18,881) | `scripts/train_sweepnet_v2.py` | same as above | `metadata/sweepnet_v2a_metadata.json` |
| `sweepnet_v3_weights.npz` | 73→256→128→1 | `scripts/train_mlp_v3.py` (+ helpers in `train_sweepnet_v3.py`) | `data/fallback_v3_dataset.npz` (304,625 rows; X 49 + E 23) + `data/fallback_bp_v3.npz` (B 1) | `metadata/sweepnet_v3_final.meta.json` |
| `v12_1_calibrator.npz` | 29→32→16→1 | `scripts/train_v12_1_calibrator.py` | `data/v12_1_calib_dataset.npz` (504,180×29) | `metadata/v12_1_calibrator.npz.meta.json` |
| `v12_3_calibrator.npz` | 29→64→16→1 | `scripts/train_v12_3_calibrator.py` | `data/v12_1_calib_dataset.npz` + `data/v12_3_new_calib_dataset.npz` (1,084,887×29) | `metadata/v12_3_calibrator.npz.meta.json` |

Notes: `sweepnet_v3_weights.npz` is byte-identical to the v3c_flat_bp experiment
(sha256 prefix `734d565f06e37fc7`); its recorded run settings: feedback=state, seed=11,
features=73, best_epoch=12, elapsed 85.7 s. v12_3 was trained on old v12.1 dev data
(seeds 110000–110299) + 800 new virtual seeds (130000–130799); validation 110300–110400.

## Dataset shapes

- `hard_states_dataset.npz`: X (60758,49) float32, y (60758,)
- `v2_train.npz`: X (48268,49), y, p (soft exact posterior), game (int32)
- `v2_val.npz`: X (25578,49), y, p, game
- `fallback_v3_dataset.npz`: X (304625,49), E (304625,23), p, y, state (int32), seed (int32)
- `fallback_bp_v3.npz`: B (304625,1) — BP feature appended for the final 73-dim model
- `v12_1_calib_dataset.npz`: X (504180,29), p, seed, state
- `v12_3_new_calib_dataset.npz`: X (1084887,29), p, seed, state

## How to rerun (honest note)

The scripts are the originals; their relative paths still assume the historical version
directory layout (e.g. `train_v12_1_calibrator.py` reads `_work/v12_1_calib_dataset.npz`
next to itself; `train_v12_3_calibrator.py` reads `../Minesweep_AI_v12_1/_work/...` and
`_work/v12_3_new_calib_dataset.npz`; `train_mlp_v3.py` imports `train_sweepnet_v3.py`;
`train_v12_*.py` import `v12_1_calibrator.CalibNet` from the repo root). To rerun from this
archive: put the `data/*.npz` files where each script expects them (or edit the two path
constants) and put the repo root (for `v12_1_calibrator.py`) on `PYTHONPATH`.

v3 (the 73-feature model) was trained with `scripts/train_mlp_v3.py --data <fallback_v3_dataset.npz>
--extra <fallback_bp_v3.npz> --feedback state --seed 11` (see `metadata/sweepnet_v3_final.meta.json`
for the recorded best epoch / metrics).

## What is NOT here

- Weights themselves are at the repository root (unchanged; MIT).
- `scripts/exact_solver.py` (v1-era exact posterior helper) is included so `gen_v2_dataset.py` imports resolve against the repo's `sweep_solver.py`.
- Raw on-policy rollout pickles (`onpolicy_*.pkl.gz`, `v12_3_new_rollouts.pkl.gz`) and the
  v3 experiment matrix (v3a/v3b/v3c variants beyond the final v3c_flat_bp) are not included —
  they are large and only needed to rebuild the datasets from scratch.
- No personal data: datasets were derived from virtual self-play on fixed seeds.

## Licence

MIT, same as the repository. See the source reports for provenance (v15/v16/v17 reports and
`DEVELOPMENT_HISTORY.md`).
