# -*- coding: utf-8 -*-
"""Risk-neutral exact-tie and experimental guess-ranking policies for v13.

Every policy here operates *inside* the exact minimum-mine-probability set unless
its name explicitly contains ``window``.  Thus a tie experiment cannot increase
the immediate hazard on this guess.  The functions only use the observed grid,
the exact posterior belief and public parameters (no hidden mine map).
"""
import zlib
import numpy as np
import sweep_solver as ss
from v11_policy import choose_guess_v11


def _exact_clue_entropy(belief, cell, grid, probs):
    """Uncertainty of the number shown after a safe click, conditional on safe."""
    try:
        return float(belief.clue_distribution(cell)['entropy'])
    except Exception:
        # Fall back to an independent-neighbour approximation only if a clue query
        # is unavailable for a candidate.
        p_safe = max(1e-9, 1.0 - float(probs[cell]))
        ps = []
        for y in ss.neighbors(*cell):
            if grid[y] == -2:
                py = float(probs.get(y, 1.0))
                ps.append(min(1.0, max(0.0, py / p_safe)))
        out = np.array([1.0])
        for q in ps:
            out = np.convolve(out, [1.0 - q, q])
        v = out[out > 1e-15]
        return float(-(v * np.log2(v)).sum())


def choose_guess_v13(grid, probs, params, belief=None):
    """Return ``(cell, pmin)`` with v13 exact-tie variants.

    Inherited policies are delegated unchanged.  For the new variants the returned
    cell always belongs to the exact pmin set, so ``pchosen == pmin`` continues
    to hold in the audit telemetry.
    """
    cs = list(probs)
    p = np.fromiter((float(probs[q]) for q in cs), dtype=np.float64, count=len(cs))
    pmin = float(p.min())
    policy = str(params.get('policy', 'tie_zdeg'))
    if len(cs) == 1:
        return cs[0], pmin
    new_policies = {
        'tie_zdeg2', 'tie_zdeg3', 'tie_entropy', 'tie_zdeg_ent',
        'tie_z_entropy', 'tie_deg', 'tie_center', 'tie_corner',
        'tie_rand', 'tie_agreement', 'tie_wdeg', 'tie_zdeg_adj',
    }
    if policy not in new_policies:
        return choose_guess_v11(grid, probs, params, belief=belief)
    if belief is None:
        raise ValueError(policy + ' requires ExactBelief')
    idx = np.flatnonzero(p <= pmin + 1e-12)
    if len(idx) == 1:
        return cs[int(idx[0])], pmin
    cells = [cs[int(i)] for i in idx]
    deg = np.array([sum(1 for y in ss.neighbors(*q) if grid[y] == -2)
                    for q in cells], dtype=np.float64)
    R, C = ss.ROWS, ss.COLS
    center = np.array([(1.0 - abs(q[0] - (R - 1) / 2.0) / max(1.0, (R - 1) / 2.0)
                        - abs(q[1] - (C - 1) / 2.0) / max(1.0, (C - 1) / 2.0))
                       for q in cells], dtype=np.float64)
    if policy == 'tie_deg':
        score = deg
    elif policy == 'tie_center':
        score = center
    elif policy == 'tie_corner':
        score = -center
    elif policy == 'tie_rand':
        # Deterministic pseudo-random ordering is a control for accidental
        # row-major bias, not a proposed improvement.
        salt = int(params.get('tie_seed', 0)) & 0xFFFFFFFF
        score = np.array([zlib.crc32((str(q) + ':' + str(salt)).encode()) & 0xFFFFFFFF
                          for q in cells], dtype=np.float64)
    else:
        z = np.array([float(belief.zero_prob_given_safe(q)) for q in cells],
                     dtype=np.float64)
        if policy == 'tie_zdeg2':
            score = z * (1.0 + deg) ** 2
        elif policy == 'tie_zdeg3':
            score = z * (1.0 + deg) ** 3
        elif policy == 'tie_entropy':
            score = np.array([_exact_clue_entropy(belief, q, grid, probs)
                              for q in cells], dtype=np.float64)
        elif policy == 'tie_zdeg_ent':
            ent = np.array([_exact_clue_entropy(belief, q, grid, probs)
                            for q in cells], dtype=np.float64)
            lam = float(params.get('tie_entropy_weight', 0.25))
            score = z * deg + lam * ent
        elif policy == 'tie_z_entropy':
            ent = np.array([_exact_clue_entropy(belief, q, grid, probs)
                            for q in cells], dtype=np.float64)
            lam = float(params.get('tie_entropy_weight', 0.25))
            score = z + lam * ent
        elif policy == 'tie_agreement':
            # Primary: expected zero-cascade potential. Secondary: clue entropy.
            # Ties between equally good zero makers are resolved by information.
            ent = np.array([_exact_clue_entropy(belief, q, grid, probs)
                            for q in cells], dtype=np.float64)
            score = z * deg + 1e-7 * ent
        elif policy == 'tie_wdeg':
            w = float(params.get('tie_deg_power', 1.0))
            score = z * (1.0 + deg) ** w
        elif policy == 'tie_zdeg_adj':
            adj = np.array([sum(1 for y in ss.neighbors(*q) if grid[y] >= 0)
                            for q in cells], dtype=np.float64)
            score = z * deg + 1e-7 * adj
        else:
            raise ValueError(policy)
    k = int(np.argmax(score - 1e-12 * np.arange(len(idx))))
    return cs[int(idx[k])], pmin
