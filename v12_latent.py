"""SweepMind v12 latent-state cloud: hidden cells as Schrodinger random variables.

A `LatentCloud` is a set of coherent hallucinated boards.  Revealed cells are the real
observation.  Each unopened cell is *not* labelled: every particle draws either a mine (9)
or a would-be clue number 0..8 from the posterior probability cloud.  The cloud is updated
only by conditioning those particles on cells that were actually opened; no real mine map
is used by policy code.  When an exact posterior is available its particles are exact
posterior samples; when forward enumeration exceeds its short intuition budget, a fast
mean-field (SweepNet-v3 + loopy BP) field proposes the hallucination cloud.
"""
import zlib
import numpy as np
import sweep_solver as ss
from v11_belief import ExactBelief
from bp_solver import bp_mine_probs
from v9_engine import get_nets

MINE_LABEL = 9


def _cell_arrays(cs):
    n = len(cs)
    return (np.fromiter((q[0] for q in cs), dtype=np.int32, count=n),
            np.fromiter((q[1] for q in cs), dtype=np.int32, count=n))


def world_ghosts(grid, worlds):
    """Turn each mine world into a full hallucinated board.

    Revealed cells stay real; hidden mines become label 9; hidden safe cells receive the
    hypothetical clue value (number of adjacent mines in that world).  Thus every particle
    is a coherent 'what the board would look like if this random world were true'.
    """
    g = np.asarray(grid, np.int8); R, C = g.shape; N = worlds.shape[0]
    cnt = np.zeros((N, R, C), np.int8)
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr == 0 and dc == 0: continue
            r0a, r0b = max(0, dr), min(R, R + dr); c0a, c0b = max(0, dc), min(C, C + dc)
            cnt[:, r0a:r0b, c0a:c0b] += worlds[:, r0a - dr:r0b - dr, c0a - dc:c0b - dc].astype(np.int8)
    ghost = cnt.copy(); ghost[worlds] = MINE_LABEL
    # revealed cells are observed facts and override the hypothetical full-board labels
    vis = (g >= 0)
    ghost[:, vis] = g[vis].astype(np.int8)
    return ghost


class LatentCloud:
    def __init__(self, grid, candidates, mine_probs=None, belief=None, n=64, seed=0):
        self.grid = np.asarray(grid, np.int8).copy(); self.candidates = [tuple(q) for q in candidates]
        self.n = int(n); self.seed = int(seed); self.rng = np.random.default_rng(self.seed)
        if belief is not None:
            self.worlds = belief.sample_worlds(self.n, self.rng); self.source = 'exact_posterior_particles'
        else:
            R, C = self.grid.shape
            q = np.zeros((R, C), np.float64)
            q[self.grid == -2] = 1.0  # hidden proven mines default 1
            for c, p in (mine_probs or {}).items(): q[c] = float(p)
            self.worlds = (self.rng.random((self.n, R, C)) < q[None, :, :]); self.source = 'meanfield_field_particles'
        self.ghosts = world_ghosts(self.grid, self.worlds)
        self.mine_prob = self.worlds.mean(axis=0)
        self._cell_cache = {}

    def filter_to_observations(self, observed_grid):
        """Condition only on genuinely revealed cells (forward observation update)."""
        g = np.asarray(observed_grid, np.int8); vis = g >= 0
        ok = np.all(self.ghosts[:, vis] == g[vis][None, :], axis=1)
        self.worlds = self.worlds[ok]; self.ghosts = self.ghosts[ok]; self.n = len(self.worlds)
        self.mine_prob = self.worlds.mean(axis=0) if self.n else np.zeros(self.grid.shape)
        self._cell_cache = {}
        return self.n

    def cell_stats(self, q):
        q = tuple(q)
        if q in self._cell_cache: return self._cell_cache[q]
        r, c = q; g = self.grid; ghost = self.ghosts
        hid = [(rr, cc) for rr, cc in ss.neighbors(r, c) if g[rr, cc] == -2 and (rr, cc) != q]
        n = self.n
        if n == 0:
            out = {'p_mine_cloud': 0.5, 'p_zero_cond': 0.0, 'deg': len(hid), 'eopen_local': 1.0,
                   'ghost_entropy': 0.0, 'ghost_clue_hist': [0]*9}; self._cell_cache[q] = out; return out
        pm = float(self.worlds[:, r, c].mean()); pz_uncond = float((ghost[:, r, c] == 0).mean())
        pz = min(1.0, pz_uncond / max(1e-9, 1.0 - pm)); deg = len(hid)
        # local forward open estimate from the simulated ghost clue: 0 label opens 1+deg immediately
        eopen = float(1.0 + pz * deg)
        vals = ghost[:, r, c]; cnt = np.bincount(vals.astype(np.int64), minlength=10)[:10]
        probs = cnt / max(1, n); entropy = float(-(probs[probs > 0] * np.log2(probs[probs > 0])).sum())
        out = {'p_mine_cloud': pm, 'p_zero_cond': pz, 'deg': deg, 'eopen_local': eopen,
               'ghost_entropy': entropy, 'ghost_clue_hist': [int(x) for x in cnt[:10]]}
        self._cell_cache[q] = out; return out

    def features(self, q):
        s = self.cell_stats(q); s['zdeg'] = s['p_zero_cond'] * s['deg']; s['zopen'] = s['p_zero_cond'] * (1.0 + s['deg'])
        return s


def fused_field(grid, proven, candidates, params=None):
    """Fast approximate posterior field q for the hallucination cloud.

    SweepNet-v3 is the inherited learned fallback; loopy BP supplies an independent
    constraint-side estimate.  The default blend 0.75/0.25 was better than either member
    alone on held-out diagnostic states.  Output probabilities are *never treated as exact*:
    they only seed the ghost board cloud when short exact enumeration did not finish.
    """
    params = params or {}
    cs = list(candidates)
    if not cs: return {}, np.zeros(0)
    nets = get_nets(params.get('intuition_paths', params.get('fallback_paths')))
    sw = sum(n.predict_proba(grid, cs, tta=False) for n in nets) / len(nets)
    w = float(params.get('field_sweep_weight', 0.75))
    if w >= 0.999:
        b = np.zeros(len(cs), dtype=np.float64)  # BP is optional; pure inherited SweepNet field avoids BP stall
    else:
        bp = bp_mine_probs(grid, proven, iters=int(params.get('bp_iters', 30)), damping=float(params.get('bp_damping', 0.5)))
        b = np.array([float(bp.get(q, 0.25)) for q in cs], dtype=np.float64)
    q = np.clip(w * np.asarray(sw, dtype=np.float64) + (1.0 - w) * b, 1e-6, 1.0 - 1e-6)
    return {c: float(v) for c, v in zip(cs, q)}, q


def cloud_seed(grid):
    return (zlib.crc32(np.asarray(grid, np.int8).tobytes()) ^ 0xA17E2026) & 0xFFFFFFFF


def make_cloud(grid, proven, candidates, params=None, belief=None):
    """Build or refresh the hidden-state cloud; exact belief is preferred when available."""
    params = params or {}
    if belief is not None:
        cloud = LatentCloud(grid, candidates, belief=belief, n=int(params.get('cloud_n', 64)), seed=cloud_seed(grid))
        return cloud, np.array([belief.probs[q] for q in candidates], dtype=np.float64), 'exact_belief'
    probs, q = fused_field(grid, proven, candidates, params)
    cloud = LatentCloud(grid, candidates, mine_probs=probs, n=int(params.get('cloud_n', 64)), seed=cloud_seed(grid))
    return cloud, q, 'intuition_field'


def select_intuition(grid, q, cloud, params):
    """Fast probability-flow click from the hallucination cloud (no exact enumeration).

    q is the fused field (0..1 mine probability).  Immediate risk is primary.  Only cells
    within `intuition_window` of the best q are eligible for ghost-information tie-break;
    the returned candidate is thus intuition-driven but cannot stray far from the best
    field risk.  With window 0 this is pure min-q probability flow.
    """
    cs = cloud.candidates; p = np.asarray(q, dtype=np.float64); qmin = float(p.min())
    win = float(params.get('intuition_window', 0.0)); beta = float(params.get('intuition_beta', 0.0))
    idx = np.flatnonzero(p <= qmin + win + 1e-15)
    if len(idx) == 1 or (win <= 0 and beta == 0): k = int(np.argmin(p))
    else:
        # Score uses the ghost-cloud conditional zero probability times hidden degree.
        info = np.array([cloud.features(cs[i])['zdeg'] for i in idx], dtype=np.float64)
        rank = p[idx] - beta * info
        k = int(idx[int(np.argmin(rank + 1e-12 * np.arange(len(idx))))])
    return cs[k], float(p[k]), len(idx)
