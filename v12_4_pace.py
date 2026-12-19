# -*- coding: utf-8 -*-
"""v12.4 pace-aware meta-controller: 3BV complexity cloud + elapsed-time weights.

3BV (BBBV) is the minimum number of left clicks needed to clear a board under NF:
(number of 8-connected zero regions) + (non-zero safe cells not adjacent to any zero).
Low 3BV boards are speedrun-friendly; high 3BV boards are not.  From the current exact
posterior we sample complete consistent mine worlds (the same Schrodinger cloud), compute
total 3BV on each and take the median.  A board is classified `rush` when its predicted
3BV is in the easiest quartile of its level AND the elapsed time is below the level time
gate; otherwise `safe`.  Only observable run time and latent-world statistics are used.
"""
import numpy as np
import sweep_solver as ss

LEVEL_Q25 = {'beginner': 14.0, 'intermediate': 56.0, 'expert': 162.0}
LEVEL_TIME_GATE = {'beginner': 2.5, 'intermediate': 7.5, 'expert': 22.0}

def three_bv(mine):
    """Exact 3BV for one complete mine layout (numpy bool M, shape HxW)."""
    mine = np.asarray(mine, bool); R, C = mine.shape
    cnt = np.zeros((R, C), np.int16)
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr == 0 and dc == 0: continue
            r0a, r0b = max(0, dr), min(R, R + dr); c0a, c0b = max(0, dc), min(C, C + dc)
            cnt[r0a:r0b, c0a:c0b] += mine[r0a - dr:r0b - dr, c0a - dc:c0b - dc]
    safe = ~mine; zero = safe & (cnt == 0); seen = np.zeros((R, C), bool); comps = 0
    for rr, cc in zip(*np.nonzero(zero)):
        if seen[rr, cc]: continue
        comps += 1; seen[rr, cc] = True; stack = [(rr, cc)]
        while stack:
            r, c = stack.pop()
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    if dr == 0 and dc == 0: continue
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < R and 0 <= nc < C and zero[nr, nc] and not seen[nr, nc]:
                        seen[nr, nc] = True; stack.append((nr, nc))
    covered = zero.copy()
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr == 0 and dc == 0: continue
            r0a, r0b = max(0, dr), min(R, R + dr); c0a, c0b = max(0, dc), min(C, C + dc)
            covered[r0a:r0b, c0a:c0b] |= zero[r0a - dr:r0b - dr, c0a - dc:c0b - dc]
    return int(comps + int((safe & ~covered).sum()))

_CACHE = {}
def pace_estimate(level, belief, n=16, seed=0):
    """Median/quartiles of hallucinated-world 3BV from exact posterior samples."""
    key = (id(belief), int(n), int(seed))
    if key in _CACHE: return _CACHE[key]
    rng = np.random.default_rng(seed)
    worlds = belief.sample_worlds(int(n), rng)
    vals = np.array([three_bv(w) for w in worlds], dtype=np.float64)
    out = {'bv_median': float(np.median(vals)), 'bv_mean': float(vals.mean()), 'bv_p25': float(np.quantile(vals, .25)), 'bv_q': threshold_for(level), 'bv_n': int(n)}
    if len(_CACHE) > 32: _CACHE.clear()
    _CACHE[key] = out; return out

def threshold_for(level): return float(LEVEL_Q25.get(level, 162.0))
def time_gate_for(level): return float(LEVEL_TIME_GATE.get(level, 22.0))

def classify_race(level, belief, elapsed_s, params=None):
    params = params or {}; est = pace_estimate(level, belief, int(params.get('pace_samples', 16)), int(params.get('pace_seed', 0)))
    q = float(params.get('pace_threshold', threshold_for(level))); gate = float(params.get('pace_time_gate', time_gate_for(level)))
    race = bool(est['bv_median'] <= q and elapsed_s <= gate)
    est.update({'elapsed_s': elapsed_s, 'threshold': q, 'time_gate': gate, 'raceable': race})
    return race, est

def choose_rush_exact(grid, belief, cs, pmin, params):
    """Speedrun-biased exact choice: allow a small risk premium for zero/information progress."""
    tol = float(params.get('rush_risk_window', 0.02))
    pool = [q for q in cs if belief.probs[q] <= pmin + tol + 1e-12]
    if len(pool) <= 1: return min(cs, key=lambda q: (belief.probs[q], q))
    best = None
    for q in pool:
        r, c = q; deg = sum(1 for y in ss.neighbors(r, c) if grid[y] == -2)
        z = float(belief.zero_prob_given_safe(q))
        score = z * deg
        key = (-score, belief.probs[q], q)
        if best is None or key < best[0]: best = (key, q)
    return best[1]
