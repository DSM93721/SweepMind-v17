# -*- coding: utf-8 -*-
"""v15 scalable anytime belief-space planner.

v14 enumerated at most 256 worlds and ran a Python world-by-world expectimax.
v15 keeps the exact POMDP semantics but moves the search core to Rust:

* mine worlds are bit-packed and the transpose (cell -> worlds) is precomputed;
* state is compressed to (consistent world subset, hidden-cell mask), since the
  world subset already encodes every clue revealed so far;
* flood fills, observation grouping, memo, branch-and-bound and the safe-closure
  macro are native and iterative within one time/node budget;
* root candidates are evaluated one by one: the first completed action gives a
  certified win-probability lower bound, later actions only replace it on strict
  improvement, and pruning stops when even P(safe) cannot beat the incumbent;
* exact spatial symmetries are detected from the hidden mask and the world set
  and one representative per orbit is evaluated.  No heuristic action dedup is
  applied when the symmetry check fails.
"""
from __future__ import annotations
import time
import numpy as np

from v14_endgame import enumerate_world_masks
import v15_native

CELL_WORDS = 8
MASK64 = (1 << 64) - 1


def _pack_global_worlds(belief, grid, cap):
    """Reproduce v14's exact world list as global cell bitsets in uint64 words.

    The component enumerator is inherited (it was already sub-10 ms on the
    4k-8k probes).  The old per-mask Python bit loop cost 0.4-0.8 s; here the
    relative masks are converted with int.to_bytes + unpackbits + vectorised
    column scatter and packing.
    """
    got = enumerate_world_masks(belief, int(cap))
    if got is None:
        raise ValueError("world cap exceeded")
    cands, rel_masks = got
    R, C = grid.shape
    n = R * C
    ww = (n + 63) // 64
    if ww > CELL_WORDS:
        raise ValueError("board has more than 512 cells")
    nW = len(rel_masks)
    M = len(cands)
    worlds = np.zeros((nW, n), dtype=bool)
    if M:
        byte_len = (M + 7) // 8
        raw = b"".join(int(m).to_bytes(byte_len, "little") for m in rel_masks)
        cb = np.unpackbits(np.frombuffer(raw, dtype=np.uint8).reshape(nW, byte_len),
                           axis=1, bitorder="little")[:, :M].astype(bool)
        flat_cand = np.fromiter((int(r) * C + int(c) for r, c in cands),
                                dtype=np.int32, count=M)
        worlds[:, flat_cand] = cb
    if belief.proven:
        flat_prov = np.fromiter((int(r) * C + int(c) for r, c in belief.proven),
                                dtype=np.int32, count=len(belief.proven))
        worlds[:, flat_prov] = True
    packed = np.packbits(worlds, axis=1, bitorder="little")
    buf = np.zeros((nW, ww * 8), dtype=np.uint8)
    buf[:, :packed.shape[1]] = packed
    return np.ascontiguousarray(buf.view("<u8").reshape(nW, ww), dtype=np.uint64)

def hidden_words_from_grid(grid):
    R, C = grid.shape
    out = np.zeros(CELL_WORDS, dtype=np.uint64)
    for idx in np.flatnonzero(grid.ravel() == -2).tolist():
        out[idx >> 6] |= np.uint64(1) << np.uint64(idx & 63)
    return out


class AnytimeEndgamePlanner:
    """Exact (budgeted) POMDP search over the complete consistent-world set.

    Parameters
    ----------
    time_limit, node_limit, worlds_cap:
        Any-time budget.  Time is wall clock and includes native grouping cost.
        A cap above 256 is the point of v15; typical useful values are 4096-16384.
    """

    def __init__(self, belief, grid, time_limit=0.5, node_limit=100000,
                 worlds_cap=8192, use_native=True):
        self.belief = belief
        self.grid = np.asarray(grid, dtype=np.int8)
        self.R, self.C = self.grid.shape
        self.N = self.R * self.C
        self.mines = int(np.count_nonzero(self.grid == -2))  # placeholder, replaced by spec
        self.nW = int(belief.denom)
        self.world_cap = int(worlds_cap)
        self.time_limit = float(time_limit)
        self.node_limit = int(node_limit)
        self.use_native = bool(use_native)
        if self.nW > self.world_cap:
            raise ValueError("world cap exceeded: %d > %d" % (self.nW, self.world_cap))
        self.W = _pack_global_worlds(belief, self.grid, self.world_cap)
        self.hidden = hidden_words_from_grid(self.grid)
        # actual total mine count is the number of mines in any complete world.
        firstmask = 0
        ww = self.W.shape[1]
        for k in range(ww):
            firstmask |= int(self.W[0, k]) << (64 * k)
        self.mines_total = int(firstmask).bit_count()
        self.hidden_cells = np.flatnonzero(np.array(self.hidden)).tolist()  # debug helper
        self.last_result = None

    def solve(self):
        t0 = time.perf_counter()
        if self.use_native and v15_native.available():
            res = v15_native.solve(
                self.R, self.C, self.mines_total, self.W, self.hidden,
                self.time_limit * 1000.0, self.node_limit,
            )
            if res.get("action", -1) >= 0:
                a = int(res["action"])
                res["action_cell"] = a
                res["action"] = (a // self.C, a % self.C)
            else:
                res["action_cell"] = -1
                res["action"] = None
            res["backend"] = "rust"
            res["python_s"] = time.perf_counter() - t0
            self.last_result = res
            return res
        raise RuntimeError("native planner unavailable")


def solve_exact(belief, grid, time_limit=0.5, node_limit=100000, worlds_cap=8192):
    """Convenience wrapper used by tests.  Returns None when the state is out of cap."""
    if int(belief.denom) > int(worlds_cap):
        return None
    p = AnytimeEndgamePlanner(belief, grid, time_limit=time_limit,
                              node_limit=node_limit, worlds_cap=worlds_cap)
    return p.solve()