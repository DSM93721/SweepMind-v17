# -*- coding: utf-8 -*-
"""Exact-posterior particle planner for states beyond the exact-world cap.

The v14 policy falls back to immediate-p heuristics when denom exceeds its cap.
v15 instead draws K uniform complete worlds from ExactBelief.sample_worlds
(exact posterior sampling), packs the samples as a bit-level particle belief and
asks the same Rust anytime POMDP solver to rank actions on that sampled belief.
This is a sampling-based rollout/value estimate over a particle belief (not a
fully developed UCT POMCP tree); the result is accepted only if its exact
posterior mine probability stays within a configurable risk tolerance.
"""
from __future__ import annotations
import zlib
import numpy as np
import sweep_solver as ss
import v15_native


def _conv(a, b):
    c = [0] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if x:
            for j, y in enumerate(b):
                if y:
                    c[i + j] += x * y
    return c


def fast_sample_worlds(belief, n, rng):
    """Vectorised exact uniform posterior sampler (same law as sample_worlds).

    The inherited sample_worlds is correct but calls rng.choice(..., replace=False)
    once per sample: that dominates the rollout budget for huge posteriors.  This
    version samples component mine counts per distinct remaining total, applies
    the chosen assignment masks in bulk, and uses argpartition(random keys) for
    the hypergeometric free cells.
    """
    n = int(n)
    R, C = ss.ROWS, ss.COLS
    ncomp = len(belief.comps)
    suffix = [None] * (ncomp + 1)
    suffix[ncomp] = belief.freepoly[:]
    for ci in range(ncomp - 1, -1, -1):
        suffix[ci] = _conv(belief.comps[ci]['poly'], suffix[ci + 1])
    worlds = np.zeros((n, R, C), dtype=bool)
    rem = np.full(n, int(belief.R), dtype=np.int64)
    for ci, comp in enumerate(belief.comps):
        hist = comp['hist']
        ks = np.array(sorted(hist.keys()), dtype=np.int64)
        nxt = suffix[ci + 1]
        for rv in np.unique(rem).tolist():
            idx = np.flatnonzero(rem == rv)
            w = np.zeros(len(ks), dtype=np.float64)
            for j, k in enumerate(ks.tolist()):
                kr = int(rv) - int(k)
                if 0 <= kr < len(nxt):
                    w[j] = hist[int(k)] * nxt[kr]
            tot = float(w.sum())
            if tot <= 0:
                raise ValueError('sampling dead end')
            ck = ks[rng.choice(len(ks), size=len(idx), p=w / tot)]
            rem[idx] = int(rv) - ck
            for kk in np.unique(ck).tolist():
                jj = idx[ck == kk]
                masks = comp['byk'][int(kk)]
                sel = [masks[int(z)] for z in rng.integers(0, len(masks), size=len(jj))]
                for bit, pair in enumerate(comp['vars']):
                    vals = np.fromiter(((int(m) >> bit) & 1 for m in sel), dtype=bool, count=len(sel))
                    worlds[jj, int(pair[0]), int(pair[1])] = vals
    f0 = int(belief.f0)
    if f0 > 0:
        free_r = np.array([p[0] for p in belief.free], dtype=np.int32)
        free_c = np.array([p[1] for p in belief.free], dtype=np.int32)
        keys = rng.random((n, f0))
        for k in np.unique(rem).tolist():
            k = int(k)
            if k <= 0:
                continue
            idx = np.flatnonzero(rem == k)
            if k >= f0:
                for i in idx.tolist():
                    worlds[i, free_r, free_c] = True
            else:
                part = np.argpartition(keys[idx], k - 1, axis=1)[:, :k]
                for ai, i in enumerate(idx.tolist()):
                    worlds[i, free_r[part[ai]], free_c[part[ai]]] = True
    for r, c in belief.proven:
        worlds[:, int(r), int(c)] = True
    if not np.all(worlds.reshape(n, -1).sum(axis=1) == int(ss.MINES)):
        raise AssertionError('fast_sample_worlds produced a wrong mine total')
    return worlds



def pack_worlds_bool(worlds):
    """Pack bool worlds (K,R,C) into uint64 (K, ceil(N/64)) little-endian bits."""
    K = worlds.shape[0]
    flat = np.asarray(worlds, dtype=np.uint8).reshape(K, -1)
    n = flat.shape[1]
    ww = (n + 63) // 64
    packed = np.packbits(flat, axis=1, bitorder='little')
    buf = np.zeros((K, ww * 8), dtype=np.uint8)
    buf[:, :packed.shape[1]] = packed
    arr = buf.view('<u8').reshape(K, ww).astype(np.uint64)
    return np.ascontiguousarray(arr, dtype=np.uint64)


def _state_seed(grid, seed):
    return (int(seed) ^ int(zlib.crc32(np.asarray(grid, np.int8).tobytes()))) & 0xffffffff


def posterior_sample_solve(belief, grid, particles=128, time_limit=0.2,
                           node_limit=30000, seed=0):
    """Draw exact posterior samples and solve the resulting finite particle POMDP.

    Returns the native result dict (with action as (r,c) and action_cell), or
    None if the native library is unavailable or sampling fails.
    """
    if not v15_native.available():
        return None
    K = int(particles)
    if K <= 0:
        return None
    R, C = grid.shape
    rng = np.random.default_rng(_state_seed(grid, seed))
    worlds = fast_sample_worlds(belief, K, rng)
    bits = pack_worlds_bool(worlds)
    # hidden words: all currently unrevealed cells
    hw = np.zeros(8, dtype=np.uint64)
    for idx in np.flatnonzero(np.asarray(grid).ravel() == -2).tolist():
        hw[idx >> 6] |= np.uint64(1) << np.uint64(idx & 63)
    res = v15_native.solve(R, C, int(ss.MINES), bits, hw, float(time_limit) * 1000.0, int(node_limit))
    a = int(res.get("action", -1))
    if a < 0:
        return None
    res["action_cell"] = a
    res["action"] = (a // C, a % C)
    res["backend"] = "posterior_sampling"
    res["particles"] = K
    return res