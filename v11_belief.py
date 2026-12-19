"""Exact posterior belief over mine configurations consistent with a revealed board.

This is the v11 long-horizon module.  It decomposes frontier constraints into independent
components, enumerates every satisfying assignment (bounded by the inherited solver limits),
and supports exact conditional queries such as P(x is a zero | x is safe), the distribution
of the clue revealed by a guess, and posterior world sampling for deterministic rollouts.
"""
import math, time
import numpy as np
import sweep_solver as ss

V18_DISABLE_C = False  # set True to force the pure-Python reference path (for regression testing)


class BeliefLimit(Exception):
    pass


def _conv(a, b):
    c = [0] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if x:
            for j, y in enumerate(b):
                if y:
                    c[i + j] += x * y
    return c


def _enumerate_component(g, lc, limit=400000, deadline=None):
    """Enumerate assignments of component variables g satisfying local constraints lc."""
    m = len(g); limit = int(limit); nodes = 0
    # V18 fast path: C bitset enumeration (exact-equivalent, ~100x faster).
    if not V18_DISABLE_C:
        try:
            from v18_enum import enum_component_c
            r = enum_component_c(m, lc, limit)
            if r is not None:
                return r
        except BeliefLimit:
            raise
        except Exception:
            pass
    freq = {}
    for vs, need in lc:
        for i in vs:
            freq[i] = freq.get(i, 0) + 1
    assignments = []  # (mine_count, mask)
    hist = {}
    def propagate(a):
        changed = True
        while changed:
            changed = False
            for vs, need in lc:
                ones = 0; un = []
                for i in vs:
                    v = a[i]
                    if v == 1: ones += 1
                    elif v < 0: un.append(i)
                rem = need - ones; L = len(un)
                if rem < 0 or rem > L: return False
                if L and (rem == 0 or rem == L):
                    val = 1 if rem == L else 0
                    for i in un: a[i] = val
                    changed = True
        return True
    def dfs(a):
        nonlocal nodes
        nodes += 1
        if nodes > limit or (deadline is not None and time.monotonic() > deadline):
            raise BeliefLimit()
        if not propagate(a): return
        best = None
        for vs, need in lc:
            ones = 0; un = []
            for i in vs:
                v = a[i]
                if v == 1: ones += 1
                elif v < 0: un.append(i)
            if un:
                rem = need - ones; slack = min(rem, len(un) - rem); key = (slack, len(un))
                if best is None or key < best[0]: best = (key, un)
        if best is None:
            ones = sum(1 for x in a if x == 1)
            un = [i for i, x in enumerate(a) if x < 0]
            if not un:
                mask = 0
                for i, x in enumerate(a):
                    if x == 1: mask |= (1 << i)
                assignments.append((ones, mask)); hist[ones] = hist.get(ones, 0) + 1
            else:
                # Original solver counted these combinations combinatorially. Materialise them
                # only when the number is tractable; otherwise let the caller fall back.
                if len(un) > 18: raise BeliefLimit()
                base = 0
                for i, x in enumerate(a):
                    if x == 1: base |= (1 << i)
                for sub in range(1 << len(un)):
                    t = sub.bit_count(); mask = base
                    for j, i in enumerate(un):
                        if (sub >> j) & 1: mask |= (1 << i)
                    assignments.append((ones + t, mask)); hist[ones + t] = hist.get(ones + t, 0) + 1
            return
        v = max(best[1], key=lambda i: freq.get(i, 0))
        a1 = a.copy(); a1[v] = 1; dfs(a1)
        a0 = a.copy(); a0[v] = 0; dfs(a0)
    dfs([-1] * m)
    return assignments, hist, nodes


class ExactBelief:
    def __init__(self, grid, proven=None, limit=400000, deadline=None):
        self.grid = np.asarray(grid, np.int8)
        self.proven = set(proven or ())
        self.candidates = ss.candidates(self.grid, self.proven)
        self.candset = set(self.candidates)
        cons = ss.logic_state(self.grid)[2]
        if isinstance(cons, str): raise ValueError('contradiction')
        used = sorted({p for U, n in cons for p in U})
        par = {p: p for p in used}
        def find(a):
            while par[a] != a:
                par[a] = par[par[a]]; a = par[a]
            return a
        def union(a, b):
            a = find(a); b = find(b)
            if a != b: par[b] = a
        for U, n in cons:
            us = list(U)
            for u in us[1:]: union(us[0], u)
        groups = {}
        for p in used: groups.setdefault(find(p), []).append(p)
        self.comps = []; self.var_comp = {}; self.var_bit = {}
        self.nodes = 0
        for ci, g in enumerate(groups.values()):
            gs = set(g); idx = {p: i for i, p in enumerate(g)}
            lc = []
            for U, n in cons:
                if next(iter(U)) in gs:
                    lc.append((tuple(idx[p] for p in U if p in idx), int(n)))
            assignments, hist, nd = _enumerate_component(g, lc, limit=limit, deadline=deadline)
            self.nodes += nd
            byk = {}
            for k, mask in assignments: byk.setdefault(k, []).append(mask)
            self.comps.append({'vars': g, 'idx': idx, 'assignments': assignments, 'hist': hist, 'byk': byk,
                               'poly': [hist.get(k, 0) for k in range(len(g) + 1)]})
            for i, p in enumerate(g):
                self.var_comp[p] = ci; self.var_bit[p] = i
        self.used = set(used)
        self.free = [p for p in self.candidates if p not in self.used]
        self.free_set = set(self.free); self.f0 = len(self.free)
        self.comps_poly = [1]
        for c in self.comps: self.comps_poly = _conv(self.comps_poly, c['poly'])
        self.freepoly = [math.comb(self.f0, k) for k in range(self.f0 + 1)]
        self.total_poly = _conv(self.comps_poly, self.freepoly)
        self.R = ss.MINES - len(self.proven)
        self.denom = self.total_poly[self.R] if 0 <= self.R < len(self.total_poly) else 0
        if self.denom == 0: raise ValueError('zero posterior mass')
        # Fast path for an all-free neighbourhood: precompute P(q specified free cells are safe).
        self.free_only_safe_prob = {}
        for q in range(1, 11):
            if q > self.f0: break
            num = 0
            for k, w in enumerate(self.comps_poly):
                j = self.R - k
                if w and 0 <= j <= self.f0 - q:
                    num += w * math.comb(self.f0 - q, j)
            self.free_only_safe_prob[q] = num / self.denom
        self._zero_cache = {}
        self._clue_cache = {}
        # exact marginals from the same assignments (for consistency checks and local queries)
        self.probs = {}
        for ci, c in enumerate(self.comps):
            other = self._others_poly(ci)
            for bit, p in enumerate(c['vars']):
                num = 0
                for k, mask in c['assignments']:
                    if (mask >> bit) & 1:
                        num += other[self.R - k] if 0 <= self.R - k < len(other) else 0
                self.probs[p] = num / self.denom
        numfree = 0
        for k, w in enumerate(self.comps_poly):
            if 0 <= self.R - k - 1 < self.f0:
                numfree += w * math.comb(self.f0 - 1, self.R - k - 1)
        pfree = numfree / self.denom
        for p in self.free: self.probs[p] = pfree

    def _others_poly(self, skip_ci):
        out = [1]
        for j, c in enumerate(self.comps):
            if j != skip_ci: out = _conv(out, c['poly'])
        return _conv(out, self.freepoly)

    def _coef(self, poly, k):
        return poly[k] if 0 <= k < len(poly) else 0

    def event_all_safe(self, zeros):
        """Exact P(all cells in zeros are non-mines).  zeros must be hidden candidates."""
        zeros = set(zeros)
        if not zeros: return 1.0
        if not zeros.issubset(self.candset): return 0.0
        fixed_by_comp = {}
        for p in zeros:
            ci = self.var_comp.get(p)
            if ci is not None: fixed_by_comp.setdefault(ci, []).append(self.var_bit[p])
        qfree = sum(1 for p in zeros if p in self.free_set)
        if qfree > self.f0: return 0.0
        poly = [1]
        for ci, c in enumerate(self.comps):
            bits = fixed_by_comp.get(ci)
            if bits:
                fixmask = 0
                for b in bits: fixmask |= (1 << b)
                hist = {}
                for k, mask in c['assignments']:
                    if mask & fixmask == 0: hist[k] = hist.get(k, 0) + 1
                if not hist: return 0.0
                cp = [hist.get(k, 0) for k in range(len(c['vars']) + 1)]
            else:
                cp = c['poly']
            poly = _conv(poly, cp)
        freepoly = [math.comb(self.f0 - qfree, k) for k in range(self.f0 - qfree + 1)]
        poly = _conv(poly, freepoly)
        return self._coef(poly, self.R) / self.denom

    def zero_prob_given_safe(self, x):
        """P(all hidden neighbours of x are safe | x safe), exact for the enumerated belief."""
        x = tuple(x)
        if x in self._zero_cache: return self._zero_cache[x]
        if x not in self.candset: return 0.0
        hidden_nb = [y for y in ss.neighbors(*x) if self.grid[y] == -2]
        if any(y not in self.candset for y in hidden_nb):  # proven/known mine neighbour
            self._zero_cache[x] = 0.0; return 0.0
        qz = 1 + len(hidden_nb)
        if x in self.free_set and all(y in self.free_set for y in hidden_nb) and qz in self.free_only_safe_prob:
            p = self.free_only_safe_prob[qz] / max(1e-300, 1.0 - self.probs[x])
        else:
            p = self.event_all_safe([x] + hidden_nb) / max(1e-300, 1.0 - self.probs[x])
        self._zero_cache[x] = p
        return p

    def clue_distribution(self, x):
        """Distribution of variable neighbour mines revealed by clicking x, conditional on x safe.

        Returns dict with `entropy` (bits), `probs` list length 9 for variable neighbours
        (known proven neighbouring mines add a constant and do not change entropy).
        """
        x = tuple(x)
        if x in self._clue_cache: return self._clue_cache[x]
        if x not in self.candset: raise KeyError(x)
        hidden_nb = [y for y in ss.neighbors(*x) if self.grid[y] == -2 and y != x]
        var_nb = [y for y in hidden_nb if y in self.candset]
        known_nb = len(hidden_nb) - len(var_nb)
        # DP over (total mines, variable neighbour mines)
        dp = {(0, 0): 1}
        free_nb = 0; free_count_nb = 0
        for ci, c in enumerate(self.comps):
            x_in = (x in c['idx']); xbit = c['idx'].get(x, -1)
            nb_bits = [c['idx'][y] for y in var_nb if y in c['idx']]
            nimask = 0
            for b in nb_bits: nimask |= (1 << b)
            if not x_in and not nimask:
                # untouched: distribution only at neighbour count 0 = component histogram
                loc = {(k, 0): w for k, w in enumerate(c['poly']) if w}
            else:
                loc = {}
                for k, mask in c['assignments']:
                    if x_in and ((mask >> xbit) & 1): continue
                    s = (mask & nimask).bit_count()
                    loc[(k, s)] = loc.get((k, s), 0) + 1
            ndp = {}
            for (k0, s0), w0 in dp.items():
                for (k1, s1), w1 in loc.items():
                    key = (k0 + k1, s0 + s1); ndp[key] = ndp.get(key, 0) + w0 * w1
            dp = ndp
        # Free cells: x if free is fixed safe; free neighbour mines count hypergeometrically.
        qx = 1 if x in self.free_set else 0
        f_rem = self.f0 - qx
        nf = sum(1 for y in var_nb if y in self.free_set)
        free_dist = {}
        for s in range(0, min(nf, self.R) + 1):
            for r in range(s, f_rem + 1):
                if r - s <= f_rem - nf:
                    free_dist[(r, s)] = math.comb(nf, s) * math.comb(f_rem - nf, r - s)
        ndp = {}
        for (k0, s0), w0 in dp.items():
            for (k1, s1), w1 in free_dist.items():
                if k0 + k1 == self.R:
                    key = (k0 + k1, s0 + s1); ndp[key] = ndp.get(key, 0) + w0 * w1
        dp = ndp
        total = sum(dp.values())
        if total == 0: raise ValueError('no configurations with x safe')
        probs = [0.0] * 9
        for (k, s), w in dp.items():
            probs[s] += w / total
        ent = 0.0
        for p in probs:
            if p > 1e-15: ent -= p * math.log2(p)
        out = {'entropy': ent, 'probs': probs, 'known_nb': known_nb, 'total': total}
        self._clue_cache[x] = out
        return out

    def flood_value_stats(self, candidates, n=96, seed=0):
        """Monte-Carlo long-horizon value of clicking each candidate.

        For each sampled consistent mine world we compute the *complete immediate zero cascade*
        size for every hidden cell (component of zero cells plus its opening closure).  This
        captures the huge tail (one guess can open hundreds of cells) that local neighbour
        counts miss.  Stats are conditional on the candidate being safe:
          eopen  = E[cells opened immediately | safe]
          elog   = E[log1p(cells opened) | safe]
          pbig   = P(cells opened >= 20 | safe)
        Estimates use exact (1-p) as denominator when available to reduce Monte-Carlo noise.
        """
        cs = [tuple(q) for q in candidates]
        rng = np.random.default_rng(seed)
        worlds = self.sample_worlds(n, rng)
        R, C = ss.ROWS, ss.COLS
        g = self.grid
        hidden = (g == -2)
        rows = np.fromiter((q[0] for q in cs), dtype=np.int32, count=len(cs))
        cols = np.fromiter((q[1] for q in cs), dtype=np.int32, count=len(cs))
        sum_open = np.zeros(len(cs), dtype=np.float64)
        sum_log = np.zeros(len(cs), dtype=np.float64)
        sum_big = np.zeros(len(cs), dtype=np.float64)
        sum_safe = 0
        offs = [(dr, dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1) if dr or dc]
        for w in range(n):
            W = worlds[w]
            # neighbour mine counts (padded shifts)
            cnt = np.zeros((R, C), np.int16)
            for dr, dc in offs:
                r0a, r0b = max(0, dr), min(R, R + dr)
                c0a, c0b = max(0, dc), min(C, C + dc)
                cnt[r0a:r0b, c0a:c0b] += W[r0a - dr:r0b - dr, c0a - dc:c0b - dc]
            zero = hidden & (~W) & (cnt == 0)
            fs = np.ones((R, C), dtype=np.float32); fs[W] = 0.0
            # label 8-connected zero components; all their hidden neighbours are also opened
            zseen = np.zeros((R, C), bool)
            zr, zc = np.nonzero(zero)
            for rr, cc in zip(zr.tolist(), zc.tolist()):
                if zseen[rr, cc]: continue
                comp = [(rr, cc)]; zseen[rr, cc] = True; qi = 0
                while qi < len(comp):
                    ar, ac = comp[qi]; qi += 1
                    for dr, dc in offs:
                        br, bc = ar + dr, ac + dc
                        if 0 <= br < R and 0 <= bc < C and zero[br, bc] and not zseen[br, bc]:
                            zseen[br, bc] = True; comp.append((br, bc))
                closure = set(comp)
                for ar, ac in comp:
                    for dr, dc in offs:
                        br, bc = ar + dr, ac + dc
                        if 0 <= br < R and 0 <= bc < C and hidden[br, bc]: closure.add((br, bc))
                size = float(len(closure))
                for ar, ac in comp: fs[ar, ac] = size
            vals = fs[rows, cols].astype(np.float64)
            safe = ~W[rows, cols]
            if safe.any():
                sum_open[safe] += vals[safe]
                sum_log[safe] += np.log1p(vals[safe])
                sum_big[safe] += (vals[safe] >= 20)
                sum_safe += int(safe.sum())
        denom = np.maximum(1e-12, n * (1.0 - np.array([self.probs.get(q, 0.5) for q in cs], dtype=np.float64)))
        return {'eopen': sum_open / denom, 'elog': sum_log / denom, 'pbig': sum_big / denom,
                'safe_sample_n': sum_safe, 'n': n}

    def sample_worlds(self, n, rng):
        """Draw n exact uniform posterior mine configurations as bool arrays."""
        ncomp = len(self.comps)
        # suffix[ci][r] = weighted number of ways using components ci.. and free cells
        suffix = [None] * (ncomp + 1)
        suffix[ncomp] = self.freepoly[:]
        for ci in range(ncomp - 1, -1, -1):
            suffix[ci] = _conv(self.comps[ci]['poly'], suffix[ci + 1])
        worlds = np.zeros((n, ss.ROWS, ss.COLS), bool)
        for wi in range(n):
            rem = self.R
            for ci, c in enumerate(self.comps):
                hist = c['hist']; ks = list(hist)
                weights = np.array([hist[k] * (suffix[ci + 1][rem - k] if 0 <= rem - k < len(suffix[ci + 1]) else 0)
                                    for k in ks], dtype=np.float64)
                tot = weights.sum()
                if tot <= 0: raise ValueError('sampling dead end')
                kk = ks[int(rng.choice(len(ks), p=weights / tot))]
                masks = c['byk'][kk]
                mask = masks[int(rng.integers(len(masks)))]
                for bit, p in enumerate(c['vars']):
                    if (mask >> bit) & 1: worlds[wi, p[0], p[1]] = True
                rem -= kk
            if rem < 0 or rem > self.f0: raise ValueError('free sampling invalid')
            if rem:
                idx = rng.choice(self.f0, size=rem, replace=False)
                for j in idx:
                    r, c = self.free[int(j)]; worlds[wi, r, c] = True
        # v12.1 fix: proven mines are deterministic evidence, not uncertain candidates.
        # v12's sampler forgot them (total mines/world was MINES-len(proven), and the cloud
        # showed 0 mine probability for cells already proved to be mines).
        for r, c in self.proven:
            worlds[:, r, c] = True
        return worlds
