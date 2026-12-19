"""SweepMind v11 candidate policies: inherited exact marginals + explicit long-horizon information value.

All features depend only on the current pixels-derived board and exact posterior marginals.
No oracle/mine data enters the choice.  The inherited immediate-survival ordering is the special
case policy='baseline' (score = p).  Features are vectorised over candidates for low overhead.
"""
import math
import numpy as np
import sweep_solver as ss

OFFS = np.array([(dr, dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1) if dr or dc], dtype=np.int16)


def _entropy_np(x):
    x = np.clip(x, 1e-12, 1.0 - 1e-12)
    return -(x * np.log2(x) + (1.0 - x) * np.log2(1.0 - x))


def vector_features(grid, probs, cs):
    """Return feature arrays for all candidate tuples cs (row-major order as supplied)."""
    R, C = ss.ROWS, ss.COLS
    # Padded current board / posterior marginal arrays.  Hidden proven mines have p=1.
    H = np.zeros((R + 2, C + 2), np.int8)
    P = np.zeros((R + 2, C + 2), np.float64)
    g = np.asarray(grid)
    H[1:-1, 1:-1] = (g == -2)
    for (r, c), p in probs.items():
        if g[r, c] == -2:
            P[r + 1, c + 1] = float(p)
    # Any hidden cell absent from probs is a proven mine (candidates exclude proven mines).
    hm = H[1:-1, 1:-1].astype(bool)
    known = P[1:-1, 1:-1] == 0.0
    # Only hidden cells can be neighbor mines; absent hidden cells mean proven mines.
    have = np.zeros((R, C), bool)
    for r, c in cs:
        have[r, c] = True
    P[1:-1, 1:-1][hm & ~have & known] = 1.0
    n = len(cs)
    rs = np.fromiter((q[0] for q in cs), dtype=np.int32, count=n)
    cs_ = np.fromiter((q[1] for q in cs), dtype=np.int32, count=n)
    p = np.fromiter((float(probs[q]) for q in cs), dtype=np.float64, count=n)
    # Neighbour coordinates with padded-array offsets (+1,+1).
    nr = rs[:, None] + OFFS[None, :, 0] + 1
    nc = cs_[:, None] + OFFS[None, :, 1] + 1
    hid = H[nr, nc].astype(bool)
    neigh_p = P[nr, nc].astype(np.float64)
    safe_cond = np.maximum(1e-9, 1.0 - p)
    cond = np.where(hid, np.clip(neigh_p / safe_cond[:, None], 0.0, 1.0), 0.0)
    pzero = np.prod(1.0 - cond, axis=1)
    entropy = _entropy_np(cond).sum(axis=1)
    inb = ((nr >= 1) & (nr <= R) & (nc >= 1) & (nc <= C))
    deg = hid.sum(axis=1).astype(np.int32)
    adj = (inb & ~hid).sum(axis=1).astype(np.int32)
    edge = (rs == 0).astype(np.int32) + (rs == R - 1) + (cs_ == 0) + (cs_ == C - 1)
    safe_mass = np.where(hid, 1.0 - cond, 0.0).sum(axis=1)
    open_gain = pzero * deg
    return {'p': p, 'pzero': pzero, 'entropy': entropy, 'deg': deg, 'adj': adj,
            'edge': edge, 'safe_mass': safe_mass, 'open_gain': open_gain}


def candidate_features(grid, probs, q):
    """Dictionary view for one candidate (compatibility / diagnostics)."""
    f = vector_features(grid, {q: probs[q]}, [q])
    keys = list(f)
    return {k: float(f[k][0]) for k in keys}


def _info(feat, idx, kind, params):
    if kind == 'gain':
        return feat['open_gain'][idx]
    if kind == 'pzero':
        return feat['pzero'][idx]
    if kind == 'ent':
        return feat['entropy'][idx]
    if kind == 'deg':
        return feat['deg'][idx].astype(np.float64)
    if kind == 'mix':
        return feat['open_gain'][idx] + params.get('mix_entropy', 0.25) * feat['entropy'][idx]
    if kind == 'open':
        return feat['open_gain'][idx]
    return np.zeros(len(idx), dtype=np.float64)


def choose_guess_v11(grid, probs, params, features_fn=None, belief=None):
    """Return (cell, pmin); pmin is always the inherited exact minimum marginal.

    The `mc_*` policies use the exact posterior belief to sample consistent worlds and score
    each candidate by its expected zero-cascade (long-horizon information/progress), trading
    a bounded amount of immediate risk for reducing future guessing.
    """
    cs = list(probs)
    p = np.fromiter((float(probs[q]) for q in cs), dtype=np.float64, count=len(cs))
    pmin = float(p.min())
    policy = params.get('policy', 'baseline')
    if len(cs) == 1: return cs[0], pmin
    if policy.startswith('mc_'):
        if belief is None: raise ValueError('mc policy requires ExactBelief')
        import zlib
        st = belief.flood_value_stats(cs, n=int(params.get('mc_n', 64)),
                                      seed=((zlib.crc32(np.asarray(grid, np.int8).tobytes()) ^ 0x51ED270B) & 0xFFFFFFFF))
        metric = params.get('mc_metric', 'elog')
        if metric == 'eopen': info = st['eopen']
        elif metric == 'elog': info = st['elog']
        elif metric == 'pbig': info = st['pbig']
        elif metric == 'mix': info = st['elog'] + float(params.get('mix_pbig', 2.0)) * st['pbig']
        else: raise ValueError('unknown mc_metric ' + str(metric))
        w = float(params.get('window', 0.0))
        if policy == 'mc_tie': idx = np.flatnonzero(p <= pmin + 1e-12)
        elif w > 0: idx = np.flatnonzero(p <= pmin + w + 1e-15)
        else: idx = np.arange(len(cs))
        beta = float(params.get('beta', 0.0))
        if policy in ('mc_tie', 'mc_max', 'mc_window'):
            # inside the allowed set: information first, then survival probability, then row-major
            k = idx[int(np.argmax(info[idx] - 0.002 * p[idx] - 1e-12 * np.arange(len(idx))))]
        elif policy in ('mc_rr', 'mc_window_rr'):
            rank = p[idx] - beta * info[idx]
            k = idx[int(np.argmin(rank + 1e-12 * np.arange(len(idx))))]
        elif policy == 'mc_log':
            rank = -np.log(np.maximum(1e-12, 1.0 - p[idx])) - beta * info[idx]
            k = idx[int(np.argmin(rank + 1e-12 * np.arange(len(idx))))]
        elif policy == 'mc_ratio':
            rank = p[idx] / np.maximum(1e-6, info[idx])
            k = idx[int(np.argmin(rank + 1e-12 * np.arange(len(idx))))]
        else:
            raise ValueError('unknown policy ' + str(policy))
        return cs[k], pmin
    if policy == 'baseline':
        i = int(np.argmin(p)); return cs[i], pmin
    if policy in ('tie_zexact', 'tie_zdeg', 'tie_zd0'):
        if belief is None: raise ValueError('exact zero policy requires ExactBelief')
        idx = np.flatnonzero(p <= pmin + 1e-12)
        z = np.array([belief.zero_prob_given_safe(cs[i]) for i in idx], dtype=np.float64)
        deg = np.array([sum(1 for y in ss.neighbors(*cs[i]) if grid[y] == -2) for i in idx], dtype=np.float64)
        if policy == 'tie_zexact': info = z
        elif policy == 'tie_zdeg': info = z * deg
        else: info = z * (1.0 + deg) * (1.0 + deg)
        k = idx[int(np.argmax(info - 1e-12 * np.arange(len(idx))))]
        return cs[k], pmin
    if policy == 'tie_info':
        idx = np.flatnonzero(p <= pmin + 1e-12)
    elif policy == 'window_info':
        idx = np.flatnonzero(p <= pmin + float(params.get('window', 0.02)) + 1e-15)
    elif policy in ('risk_return', 'risk_return_relative'):
        idx = np.arange(len(cs))
    else:
        raise ValueError('unknown policy ' + str(policy))
    feat = vector_features(grid, probs, cs)
    info = np.asarray(_info(feat, idx, params.get('info', 'open_gain'), params), dtype=np.float64)
    if policy == 'tie_info':
        # Highest information value among exact-probability ties; row-major fallback.
        k = idx[int(np.argmax(info - 1e-12 * np.arange(len(idx))))]
    elif policy == 'window_info':
        # Highest info within a risk window, then lowest p, then row-major.
        k = idx[int(np.argmax(info - 1e-12 * np.arange(len(idx))))]
    elif policy == 'risk_return':
        beta = float(params.get('beta', 0.01))
        rank = feat['p'][idx] - beta * info
        k = idx[int(np.argmin(rank + 1e-12 * np.arange(len(idx))))]
    elif policy == 'risk_return_relative':
        beta = float(params.get('beta', 0.01))
        rank = -np.log(np.maximum(1e-12, 1.0 - feat['p'][idx])) - beta * info
        k = idx[int(np.argmin(rank + 1e-12 * np.arange(len(idx))))]
    return cs[k], pmin
