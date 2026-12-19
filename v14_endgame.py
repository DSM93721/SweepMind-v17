# -*- coding: utf-8 -*-
"""Exact small-posterior endgame planner for SweepMind v14.

When the number of consistent mine worlds is tiny, single-step greedy is not
optimal: two equal-risk tiles can lead to different chances of eventually
clearing the board.  This module enumerates all consistent worlds captured by
ExactBelief, then solves the finite POMDP exactly (uniform posterior over the
enumerated worlds, observations split the world set, actions are clicks on
hidden candidates).  It returns the win-probability-optimal first action.
Only observable board state and the exact posterior are used.
"""
import itertools, time
import numpy as np
import sweep_solver as ss
from v6_engine import reveal

class BudgetExceeded(Exception): pass

def enumerate_world_masks(belief, cap):
    if int(belief.denom) > int(cap): return None
    candidates = list(belief.candidates)
    pos = {q: i for i, q in enumerate(candidates)}
    acc = {0: [0]}
    for c in belief.comps:
        byk = {}
        for k, mask in c["assignments"]:
            gm = 0
            for bit, p in enumerate(c["vars"]):
                if (mask >> bit) & 1: gm |= 1 << pos[p]
            byk.setdefault(int(k), []).append(gm)
        new = {}
        for k0, lst in acc.items():
            for k1, ms in byk.items():
                new.setdefault(k0 + k1, []).extend(a | b for a in lst for b in ms)
        acc = new
    out = []
    for k, lst in acc.items():
        kf = int(belief.R) - int(k)
        if 0 <= kf <= belief.f0:
            for combo in itertools.combinations(belief.free, kf):
                bm = 0
                for p in combo: bm |= 1 << pos[p]
                for a in lst: out.append(a | bm)
    if len(out) != int(belief.denom): raise AssertionError("world count "+str(len(out))+" != denom "+str(belief.denom))
    return candidates, out

class EndgameSolver:
    def __init__(self, belief, grid, time_limit=1.0, node_limit=40000, worlds_cap=256):
        self.belief = belief; self.grid = np.asarray(grid, np.int8).copy()
        self.R, self.C = self.grid.shape; self.N = self.R * self.C
        got = enumerate_world_masks(belief, worlds_cap)
        if got is None: raise ValueError("world cap exceeded")
        self.cands, masks = got; self.nW = len(masks)
        self.W = np.zeros((self.nW, self.N), dtype=np.bool_)
        for wi, m in enumerate(masks):
            for j in range(len(self.cands)):
                if (m >> j) & 1:
                    pair = self.cands[j]; self.W[wi, pair[0] * self.C + pair[1]] = True
        # Proven mines are deterministic evidence and must be part of every world (v12.1 fix).
        for pr, pc in belief.proven: self.W[:, int(pr) * self.C + int(pc)] = True
        self.nb = []
        for j in range(self.N):
            r, c = divmod(j, self.C)
            self.nb.append(np.array([a * self.C + b for a, b in ss.neighbors(r, c)], dtype=np.int32))
        self.deadline = time.monotonic() + float(time_limit)
        self.node_limit = int(node_limit); self.nodes = 0; self.memo = {}

    def _terminal(self, g):
        return int((g >= 0).sum()) == self.N - ss.MINES

    def solve(self):
        idx = tuple(range(self.nW))
        v, a = self.value(idx, self.grid.copy())
        if a is None: return None
        return {"value": float(v), "action": (int(a // self.C), int(a % self.C)), "nodes": self.nodes}

    def value(self, idx, g):
        self.nodes += 1
        if self.nodes > self.node_limit or time.monotonic() > self.deadline: raise BudgetExceeded
        if self._terminal(g): return 1.0, None
        key = (idx, g.tobytes())
        hit = self.memo.get(key)
        if hit is not None: return hit
        ida = np.asarray(idx, dtype=np.int32)
        Ws = self.W[ida]
        hidden = np.flatnonzero(g.ravel() == -2)
        if len(hidden) == 0: return 1.0, None
        counts = Ws[:, hidden].sum(axis=0)
        n = len(idx)
        actions = [(int(hidden[j]), int(n - counts[j])) for j in range(len(hidden)) if counts[j] < n]
        if not actions: return 1.0, None
        actions.sort(key=lambda x: -x[1])
        best = -1.0; besta = None; safe_budget = n
        for pos, n_safe in actions:
            if n_safe / n <= best: break
            # worlds in this state where clicking pos is safe
            sw_rel = np.flatnonzero(~Ws[:, pos])
            sw_abs = np.asarray([idx[j] for j in sw_rel], dtype=np.int32)
            clue = self.W[np.ix_(sw_abs, self.nb[pos])].sum(axis=1)
            groups = {}
            # nonzero clue: observation is fully determined by clue value
            nz = clue > 0
            for cv in np.unique(clue[nz]):
                sel = sw_abs[np.flatnonzero(clue == cv)]
                g2 = g.copy(); g2.ravel()[pos] = int(cv)
                groups[g2.tobytes()] = (sel, g2)
            # zero: actual flood-fill observation can depend on the whole world
            for wi in sw_abs[clue == 0]:
                g2 = g.copy(); mine2 = self.W[wi].reshape(self.R, self.C)
                reveal(g2, mine2, int(pos // self.C), int(pos % self.C))
                k2 = g2.tobytes()
                if k2 in groups:
                    prev, gg = groups[k2]; groups[k2] = (np.concatenate([prev, [wi]]), gg)
                else: groups[k2] = (np.asarray([wi], dtype=np.int32), g2)
            total = 0.0; partial_rem = n_safe
            # process larger groups first for faster pruning
            for k2, (sel, g2) in sorted(groups.items(), key=lambda kv: -len(kv[1][0])):
                if (total + partial_rem / n) <= best: break
                val, _ = self.value(tuple(int(x) for x in sel), g2)
                total += val * len(sel) / n; partial_rem -= len(sel)
            if total > best + 1e-15:
                best = total; besta = pos
        self.memo[key] = (best, besta)
        return best, besta
