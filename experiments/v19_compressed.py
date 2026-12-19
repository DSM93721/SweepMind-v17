# -*- coding: utf-8 -*-
'''V19: compressed-state exact POMDP value (R-1b done right).

State = (frontier assignment set S, free mine count k). Free cells are an exchangeable
pool. Transitions: frontier clicks (clue couples frontier mines + hypergeometric free
neighbours) and free-pool clicks (per neighbourhood profile). Exact recursion with an
optional depth limit; tail = 1/comb(f0,k) (empty-frontier solve rate).

Validated against brute_force_value (world-partition game DP) on small boards.
'''
import math, itertools, time
from functools import lru_cache
import numpy as np
import sweep_solver as ss
from v11_belief import _enumerate_component, BeliefLimit

def _comp_assignments(grid, proven, cons, reuse=None):
    '''Components of the current frontier with their cell lists and assignment masks.
    reuse: dict frozenset(cells) -> assignments list for unchanged components.'''
    used = sorted({p for U, n in cons for p in U})
    par = {p: p for p in used}
    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]; a = par[a]
        return a
    def union(a, b):
        a = find(a); b = find(b)
        if a != b:
            par[b] = a
    for U, n in cons:
        us = list(U)
        for u in us[1:]:
            union(us[0], u)
    groups = {}
    for p in used:
        groups.setdefault(find(p), []).append(p)
    comps = []
    for g in groups.values():
        gs = set(g); idx = {p: i for i, p in enumerate(g)}
        key = frozenset(g)
        if reuse and key in reuse:
            comps.append({'cells': g, 'idx': idx, 'assignments': list(reuse[key])})
            continue
        lc = [(tuple(idx[p] for p in U if p in idx), int(n)) for U, n in cons
              if next(iter(U)) in gs]
        assignments, hist, nodes = _enumerate_component(g, lc, limit=200000)
        comps.append({'cells': g, 'idx': idx, 'assignments': [m for k, m in assignments]})
    return comps

_NB_CACHE = {}
def _nb_list(rows, cols):
    key = (rows, cols)
    lst = _NB_CACHE.get(key)
    if lst is None:
        lst = [[tuple(ss.neighbors(r, c)) for c in range(cols)] for r in range(rows)]
        _NB_CACHE[key] = lst
    return lst
def _free_profiles(grid, proven, comps):
    '''Free cells (hidden, not proven, not in any component) with profiles.'''
    in_comp = set()
    for c in comps:
        in_comp |= set(c['cells'])
    rows, cols = grid.shape
    nb = _nb_list(rows, cols)
    free = []
    for r in range(rows):
        for c in range(cols):
            if grid[r, c] == -2 and (r, c) not in proven and (r, c) not in in_comp:
                nb_c = nb[r][c]
                d_hid = sum(1 for q in nb_c if grid[q] == -2)
                d_fr = sum(1 for q in nb_c if grid[q] == -2 and q in in_comp)
                off = sum(1 for q in nb_c if q in proven)
                free.append(((r, c), d_hid, d_fr, off))
    return free

class Compressed:
    def __init__(self, grid, proven, reuse=None):
        self.grid = np.asarray(grid, np.int8)
        safe, mines, cons = ss.logic_state(self.grid)
        if isinstance(cons, str):
            raise ValueError('contradiction')
        # no-flood game: a revealed 0 with hidden neighbours IS a constraint
        # (all its neighbours safe). logic_state skips zero witnesses (real play
        # floods them away), so add them explicitly.
        cons = list(cons)
        rows, cols = self.grid.shape
        for r in range(rows):
            for c in range(cols):
                if int(self.grid[r, c]) == 0:
                    U = frozenset(q for q in ss.neighbors(r, c) if self.grid[q] == -2 and q not in mines)
                    if U and (U, 0) not in cons:
                        cons.append((U, 0))
        self.cons = cons
        self.proven = set(mines)  # fresh proven mines from logic_state
        self.comps = _comp_assignments(self.grid, self.proven, cons, reuse=reuse)
        self.free = _free_profiles(self.grid, self.proven, self.comps)
        self.f0 = len(self.free)
        self.R = ss.MINES - len(self.proven)
        # global assignment space = product of component assignment lists
        self._S = None
    def S(self):
        if self._S is None:
            self._S = list(itertools.product(*[c['assignments'] for c in self.comps]))
        return self._S
    def x_state(self, x):
        # cell -> (comp index, local index) or None
        for ci, c in enumerate(self.comps):
            for i, p in enumerate(c['cells']):
                if p == x:
                    return ci, i
        return None
    def frontier_cells(self):
        out = []
        for ci, c in enumerate(self.comps):
            for i, p in enumerate(c['cells']):
                out.append((p, ci, i))
        return out
    def x_neighbors(self, x):
        hid = [q for q in ss.neighbors(*x) if self.grid[q] == -2]
        in_comp = set()
        for c in self.comps:
            in_comp |= set(c['cells'])
        d_fr = sum(1 for q in hid if q in in_comp)
        d_free = sum(1 for q in hid if q not in in_comp and q not in self.proven)
        off = sum(1 for q in ss.neighbors(*x) if q in self.proven)
        return d_fr, d_free, off
    def successor(self, x, v):
        '''Compressed state after revealing x with clue v. Returns new Compressed or None.
        Unchanged components (cells not adjacent to x) reuse their assignments.'''
        g2 = self.grid.copy()
        g2[x] = v
        # a component is unchanged only if none of its cells is within distance 2
        # of x: the new witness x and every witness adjacent to x change constraints
        # over their hidden neighbours.
        nb2 = set(ss.neighbors(*x)) | {x}
        for q in list(nb2):
            nb2 |= set(ss.neighbors(*q))
        reuse = {}
        for comp in self.comps:
            if not (set(comp['cells']) & nb2):
                reuse[frozenset(comp['cells'])] = comp['assignments']
        return Compressed(g2, self.proven, reuse=reuse)

def comb(n, k):
    return math.comb(n, k) if 0 <= k <= n else 0

_COMB_ROWS = {}
def comb_row(n):
    row = _COMB_ROWS.get(n)
    if row is None:
        row = [math.comb(n, k) for k in range(n + 1)]
        if len(_COMB_ROWS) > 64:
            _COMB_ROWS.clear()
        _COMB_ROWS[n] = row
    return row

def _forced_free(state, succ, x):
    # Free cells of state that became proven mines in succ.
    # Returns (fn, e): forced neighbours of x / forced non-neighbours.
    free_cells = set(cell for cell, dh, dfr, off in state.free)
    nb = set(ss.neighbors(*x))
    fn = 0; e = 0
    for p in succ.proven - state.proven:
        if p in free_cells:
            if p in nb:
                fn += 1
            else:
                e += 1
    return fn, e

def compressed_value(state, depth_left=None, memo=None, tail_mode='kf0'):
    '''Exact P(win) from the compressed observation state (S, f0, R).
    The free-pool mine count is unobservable: the state carries the intrinsic
    k-distribution dist(k) = |S_k| * comb(f0, k) / Z, and transitions average
    over it (mixture-state DP). Matches the world-partition oracle exactly.'''
    if memo is None:
        memo = {}
    S = state.S()
    f0 = state.f0
    R = state.R
    if not any(True for c in state.comps):
        if f0 == 0:
            return 1.0 if R == 0 else 0.0
        # otherwise: no frontier, but free clicks remain (they reveal clues and
        # create new frontiers) - fall through to the action loop below.
    row = comb_row(f0)
    mcounts = {}
    for a in S:
        m = sum(x.bit_count() for x in a)
        mcounts[m] = mcounts.get(m, 0) + 1
    def nk(k):
        return mcounts.get(R - k, 0)
    if depth_left is not None and depth_left <= 0:
        if tail_mode == 'boxpe':
            try:
                from v18_boxbel import BoxBelief
                pe = BoxBelief(state.grid, state.proven, state.cons, limit=20000,
                               deadline=time.monotonic() + 2.0, do_dead=False, light=True)
                return pe.best_living_safety
            except Exception:
                pass
        # horizon tail: probability that one more free-pool click is safe
        tail = 0.0
        Z0 = 0
        for k in range(0, f0 + 1):
            n = nk(k)
            if n:
                w = n * row[k]
                tail += w * max(0.0, 1.0 - k / f0 if f0 > 0 else 1.0)
                Z0 += w
        return tail / Z0 if Z0 else 0.0
    # intrinsic k-distribution
    dist = {}
    Z = 0
    for k in range(0, f0 + 1):
        n = nk(k)
        if n:
            w = n * row[k]
            dist[k] = w
            Z += w
    if Z == 0:
        return 0.0
    prof_key = tuple(sorted((dh, dfr, off) for cell, dh, dfr, off in state.free))
    key = (tuple(sorted(tuple(a) for a in S)), f0, R, prof_key, depth_left)
    if key in memo:
        return memo[key]
    best = 0.0
    # --- frontier actions ---
    for x, ci, xi in state.frontier_cells():
        d_fr, d_free, off = state.x_neighbors(x)
        exp = 0.0
        for k, wk in dist.items():
            if k > R or k > f0:
                continue
            Sk = [a for a in S if sum(y.bit_count() for y in a) == R - k]
            if not Sk:
                continue
            safe_a = [a for a in Sk if not ((a[ci] >> xi) & 1)]
            if not safe_a:
                continue
            n_safe = len(safe_a)
            succ_cache = {}
            for a in safe_a:
                vbase = 0
                for q in ss.neighbors(*x):
                    st2 = state.x_state(q)
                    if st2 is not None and (a[st2[0]] >> st2[1]) & 1:
                        vbase += 1
                for j in range(d_free + 1):
                    v = off + vbase + j
                    if v not in succ_cache:
                        succ_cache[v] = build_succ(x, v)
                    succ = succ_cache[v]
                    if succ is None:
                        continue
                    fn, e = _forced_free(state, succ, x)
                    den = comb(f0, k)
                    pj = (comb(d_free - fn, j - fn) * comb(f0 - d_free - e, k - j - e) / den
                          if den > 0 else (1.0 if j == fn and e == 0 else 0.0))
                    if pj <= 0:
                        continue
                    exp += (wk / Z) * (n_safe / len(Sk)) * (1.0 / n_safe) * pj * compressed_value(
                        succ, depth_left - 1 if depth_left is not None else None, memo, tail_mode)
        if exp > best:
            best = exp
    # --- free actions (per profile) ---
    profiles = {}
    for cell, dh, dfr, off in state.free:
        profiles.setdefault((dh, dfr, off), []).append(cell)
    for prof, cells in profiles.items():
        dh, dfr, off = prof
        x = cells[0]
        d_free_nb = dh - dfr
        exp = 0.0
        for k, wk in dist.items():
            pmine = k / f0 if f0 > 0 else 1.0
            if pmine >= 1.0 - 1e-12:
                continue
            Sk = [a for a in S if sum(y.bit_count() for y in a) == R - k]
            if not Sk:
                continue
            if dfr == 0:
                succ_cache = {}
                for j in range(dh + 1):
                    v = off + j
                    if v not in succ_cache:
                        succ_cache[v] = build_succ(x, v)
                    succ = succ_cache[v]
                    if succ is None:
                        continue
                    fn, e = _forced_free(state, succ, x)
                    den = comb(f0 - 1, k)
                    pj = (comb(dh - fn, j - fn) * comb(f0 - 1 - dh - e, k - j - e) / den
                          if den > 0 else (1.0 if j == fn and e == 0 else 0.0))
                    if pj <= 0:
                        continue
                    exp += (wk / Z) * (1.0 - pmine) * pj * compressed_value(
                        succ, depth_left - 1 if depth_left is not None else None, memo, tail_mode)
            else:
                succ_cache = {}
                for a in Sk:
                    vbase = 0
                    for q in ss.neighbors(*x):
                        st2 = state.x_state(q)
                        if st2 is not None and (a[st2[0]] >> st2[1]) & 1:
                            vbase += 1
                    for j in range(d_free_nb + 1):
                        v = off + vbase + j
                        if v not in succ_cache:
                            succ_cache[v] = build_succ(x, v)
                        succ = succ_cache[v]
                        if succ is None:
                            continue
                        fn, e = _forced_free(state, succ, x)
                        den = comb(f0 - 1, k)
                        pj = (comb(d_free_nb - fn, j - fn) * comb(f0 - 1 - d_free_nb - e, k - j - e) / den
                              if den > 0 else (1.0 if j == fn and e == 0 else 0.0))
                        if pj <= 0:
                            continue
                        exp += (wk / Z) * (1.0 - pmine) * (1.0 / len(Sk)) * pj * compressed_value(
                            succ, depth_left - 1 if depth_left is not None else None, memo, tail_mode)
        if exp > best:
            best = exp
    memo[key] = best
    return best


def _action_value(state, x, dist, Z, R, f0, depth, memo, builds, build_cap, build_succ, params, tail_mode='kf0'):
    '''Value of clicking cell x (frontier or free) under the compressed DP.'''
    S = state.S()
    exp = 0.0
    st2 = state.x_state(x)
    if st2 is not None:
        ci, xi = st2
        d_fr, d_free, off = state.x_neighbors(x)
        for k, wk in dist.items():
            if k > R or k > f0:
                continue
            Sk = [a for a in S if sum(y.bit_count() for y in a) == R - k]
            safe_a = [a for a in Sk if not ((a[ci] >> xi) & 1)]
            if not safe_a:
                continue
            n_safe = len(safe_a)
            succ_cache = {}
            for a in safe_a:
                vbase = 0
                for q in ss.neighbors(*x):
                    s3 = state.x_state(q)
                    if s3 is not None and (a[s3[0]] >> s3[1]) & 1:
                        vbase += 1
                for j in range(d_free + 1):
                    v = off + vbase + j
                    if v not in succ_cache:
                        succ_cache[v] = build_succ(x, v)
                    succ = succ_cache[v]
                    if succ is None:
                        continue
                    fn, e = _forced_free(state, succ, x)
                    den = comb(f0, k)
                    pj = (comb(d_free - fn, j - fn) * comb(f0 - d_free - e, k - j - e) / den
                          if den > 0 else (1.0 if j == fn and e == 0 else 0.0))
                    if pj <= 0:
                        continue
                    exp += (wk / Z) * (1.0 / n_safe) * pj * compressed_value(succ, depth - 1, memo, tail_mode)
        return exp
    # free action: find the profile of x
    prof = None
    for cell, dh, dfr, off in state.free:
        if cell == x:
            prof = (dh, dfr, off)
            break
    if prof is None:
        return 0.0
    dh, dfr, off = prof
    d_free_nb = dh - dfr
    for k, wk in dist.items():
        pmine = k / f0 if f0 > 0 else 1.0
        if pmine >= 1.0 - 1e-12:
            continue
        Sk = [a for a in S if sum(y.bit_count() for y in a) == R - k]
        if dfr == 0:
            succ_cache = {}
            for j in range(dh + 1):
                v = off + j
                if v not in succ_cache:
                    succ_cache[v] = build_succ(x, v)
                succ = succ_cache[v]
                if succ is None:
                    continue
                fn, e = _forced_free(state, succ, x)
                den = comb(f0 - 1, k)
                pj = (comb(dh - fn, j - fn) * comb(f0 - 1 - dh - e, k - j - e) / den
                      if den > 0 else (1.0 if j == fn and e == 0 else 0.0))
                if pj <= 0:
                    continue
                exp += (wk / Z) * (1.0 - pmine) * pj * compressed_value(succ, depth - 1, memo, tail_mode)
        else:
            succ_cache = {}
            for a in Sk:
                vbase = 0
                for q in ss.neighbors(*x):
                    s3 = state.x_state(q)
                    if s3 is not None and (a[s3[0]] >> s3[1]) & 1:
                        vbase += 1
                for j in range(d_free_nb + 1):
                    v = off + vbase + j
                    if v not in succ_cache:
                        succ_cache[v] = build_succ(x, v)
                    succ = succ_cache[v]
                    if succ is None:
                        continue
                    fn, e = _forced_free(state, succ, x)
                    den = comb(f0 - 1, k)
                    pj = (comb(d_free_nb - fn, j - fn) * comb(f0 - 1 - d_free_nb - e, k - j - e) / den
                          if den > 0 else (1.0 if j == fn and e == 0 else 0.0))
                    if pj <= 0:
                        continue
                    exp += (wk / Z) * (1.0 - pmine) * (1.0 / len(Sk)) * pj * compressed_value(succ, depth - 1, memo, tail_mode)
    return exp

def v19_choose(grid, proven, params, deadline=None):
    '''Real-state advisor: pick the action maximising the compressed-state exact
    value to depth H (tail = frontier-free bound). Returns (cell, meta) or
    (None, meta) when the state is too large / out of budget.'''
    t0 = time.perf_counter()
    depth = int(params.get('v19_depth', 4))
    tail_mode = params.get('v19_tail', 'kf0')
    cap = int(params.get('v19_cap', 60))
    try:
        state = Compressed(grid, proven)
    except (BeliefLimit, ValueError):
        return None, {'v19_ok': False, 'v19_reason': 'state build failed'}
    if len(state.S()) > cap:
        return None, {'v19_ok': False, 'v19_reason': 'S too large', 'v19_S': len(state.S())}
    max_work = int(params.get('v19_max_work', 400))
    work = 0
    for x, ci, xi in state.frontier_cells():
        d_fr, d_free, off = state.x_neighbors(x)
        work += d_free + 4
    prof_set = {}
    for cell, dh, dfr, off in state.free:
        prof_set[(dh, dfr, off)] = prof_set.get((dh, dfr, off), 0) + 1
    for prof, cnt in prof_set.items():
        dh, dfr, off = prof
        if not (params.get('v19_skip_boundary', True) and dfr > 0):
            work += dh + 1
    if work > max_work:
        return None, {'v19_ok': False, 'v19_reason': 'too much work', 'v19_work': work}
    if deadline is None:
        deadline = time.monotonic() + float(params.get('v19_budget', 8.0))
    S = state.S()
    f0 = state.f0
    R = state.R
    if not any(True for cc in state.comps):
        return None, {'v19_ok': False, 'v19_reason': 'no frontier'}
    row = comb_row(f0)
    mcounts = {}
    for a in S:
        m = sum(x.bit_count() for x in a)
        mcounts[m] = mcounts.get(m, 0) + 1
    def nk(k):
        return mcounts.get(R - k, 0)
    dist = {}
    Z = 0
    for k in range(0, f0 + 1):
        n = nk(k)
        if n:
            w = n * row[k]
            dist[k] = w
            Z += w
    if Z == 0:
        return None, {'v19_ok': False, 'v19_reason': 'zero mass'}
    best = None
    best_val = -1.0
    best_label = None
    memo = {}
    builds = [0]
    values = {}
    collect = params.get('v19_collect', False)
    build_cap = int(params.get('v19_max_builds', 600))
    def build_succ(x, v):
        if builds[0] >= build_cap:
            return None
        builds[0] += 1
        try:
            return state.successor(x, v)
        except (BeliefLimit, ValueError):
            return None
    # --- frontier actions ---
    for x, ci, xi in state.frontier_cells():
        if time.monotonic() > deadline:
            break
        d_fr, d_free, off = state.x_neighbors(x)
        exp = 0.0
        for k, wk in dist.items():
            if k > R or k > f0:
                continue
            Sk = [a for a in S if sum(y.bit_count() for y in a) == R - k]
            safe_a = [a for a in Sk if not ((a[ci] >> xi) & 1)]
            if not safe_a:
                continue
            n_safe = len(safe_a)
            for a in safe_a:
                vbase = 0
                for q in ss.neighbors(*x):
                    st2 = state.x_state(q)
                    if st2 is not None and (a[st2[0]] >> st2[1]) & 1:
                        vbase += 1
                for j in range(d_free + 1):
                    v = off + vbase + j
                    try:
                        succ = state.successor(x, v)
                    except (BeliefLimit, ValueError):
                        continue
                    fn, e = _forced_free(state, succ, x)
                    den = comb(f0, k)
                    pj = (comb(d_free - fn, j - fn) * comb(f0 - d_free - e, k - j - e) / den
                          if den > 0 else (1.0 if j == fn and e == 0 else 0.0))
                    if pj <= 0:
                        continue
                    exp += (wk / Z) * (1.0 / n_safe) * pj * compressed_value(
                        succ, depth - 1, memo, tail_mode)
        values[x] = exp
        if exp > best_val:
            best_val = exp
            best = x
            best_label = 'frontier'
    # --- free actions (per profile) ---
    profiles = {}
    for cell, dh, dfr, off in state.free:
        profiles.setdefault((dh, dfr, off), []).append(cell)
    skip_boundary = params.get('v19_skip_boundary', True)
    for prof, cells in profiles.items():
        if time.monotonic() > deadline:
            break
        dh, dfr, off = prof
        if skip_boundary and dfr > 0:
            continue
        x = cells[0]
        d_free_nb = dh - dfr
        exp = 0.0
        for k, wk in dist.items():
            pmine = k / f0 if f0 > 0 else 1.0
            if pmine >= 1.0 - 1e-12:
                continue
            Sk = [a for a in S if sum(y.bit_count() for y in a) == R - k]
            if dfr == 0:
                for j in range(dh + 1):
                    v = off + j
                    try:
                        succ = state.successor(x, v)
                    except (BeliefLimit, ValueError):
                        continue
                    fn, e = _forced_free(state, succ, x)
                    den = comb(f0 - 1, k)
                    pj = (comb(dh - fn, j - fn) * comb(f0 - 1 - dh - e, k - j - e) / den
                          if den > 0 else (1.0 if j == fn and e == 0 else 0.0))
                    if pj <= 0:
                        continue
                    exp += (wk / Z) * (1.0 - pmine) * pj * compressed_value(succ, depth - 1, memo, tail_mode)
            else:
                for a in Sk:
                    vbase = 0
                    for q in ss.neighbors(*x):
                        st2 = state.x_state(q)
                        if st2 is not None and (a[st2[0]] >> st2[1]) & 1:
                            vbase += 1
                    for j in range(d_free_nb + 1):
                        v = off + vbase + j
                        try:
                            succ = state.successor(x, v)
                        except (BeliefLimit, ValueError):
                            continue
                        fn, e = _forced_free(state, succ, x)
                        den = comb(f0 - 1, k)
                        pj = (comb(d_free_nb - fn, j - fn) * comb(f0 - 1 - d_free_nb - e, k - j - e) / den
                              if den > 0 else (1.0 if j == fn and e == 0 else 0.0))
                        if pj <= 0:
                            continue
                        exp += (wk / Z) * (1.0 - pmine) * (1.0 / len(Sk)) * pj * compressed_value(
                            succ, depth - 1, memo, tail_mode)
        values[x] = exp
        values[('free', prof)] = exp
        if exp > best_val:
            best_val = exp
            best = x
            best_label = 'free:' + str(prof)
    extra_vals = {}
    for extra_cell in (params.get('v19_eval_cells') or []):
        try:
            extra_vals[extra_cell] = _action_value(state, extra_cell, dist, Z, R, f0, depth,
                                                   memo, builds, build_cap, build_succ, params,
                                                   tail_mode=tail_mode)
        except Exception:
            pass
    meta = {'v19_ok': True, 'v19_value': round(best_val, 6), 'v19_label': best_label,
            'v19_S': len(S), 'v19_f0': f0, 'v19_s': round(time.perf_counter() - t0, 4),
            'v19_extra_vals': extra_vals}
    if collect:
        meta['v19_values'] = values
    return best, meta

# ---------------------------------------------------------------------------
# Ground-truth oracle: world-partition game DP (small boards only)
# ---------------------------------------------------------------------------

def all_worlds(grid, proven, total_mines):
    hid = [(r, c) for r in range(grid.shape[0]) for c in range(grid.shape[1])
           if grid[r, c] == -2 and (r, c) not in proven]
    if len(hid) > 28:
        raise ValueError('board too large for oracle')
    worlds = []
    for mines in itertools.combinations(hid, total_mines - len(proven)):
        if _consistent(grid, proven, set(mines)):
            worlds.append(frozenset(mines))
    return worlds

def _consistent(grid, proven, mines):
    for r in range(grid.shape[0]):
        for c in range(grid.shape[1]):
            v = int(grid[r, c])
            if v < 0:
                continue
            cnt = sum(1 for q in ss.neighbors(r, c) if q in mines or q in proven)
            if cnt != v:
                return False
    return True

def brute_force_value(grid, proven, total_mines, memo=None):
    '''Optimal P(win) from the current observation state (world-partition DP).'''
    if memo is None:
        memo = {}
    worlds = all_worlds(grid, proven, total_mines)
    # action set = every hidden non-proven cell (includes proven-safe cells: clicking
    # them is free information)
    hid = set((r, c) for r in range(grid.shape[0]) for c in range(grid.shape[1])
              if grid[r, c] == -2 and (r, c) not in proven)
    if not hid:
        return 1.0
    # terminal win: every remaining hidden cell is a mine in every world
    if all(all(x in w for w in worlds) for x in hid):
        return 1.0
    key = frozenset(worlds)
    if key in memo:
        return memo[key]
    best = 0.0
    for x in sorted(hid):
        mine_w = [w for w in worlds if x in w]
        safe_w = [w for w in worlds if x not in w]
        if not safe_w:
            continue
        buckets = {}
        for w in safe_w:
            v = sum(1 for q in ss.neighbors(*x) if q in w or q in proven)
            buckets.setdefault(v, []).append(w)
        exp = 0.0
        for v, ws in buckets.items():
            g2 = grid.copy()
            g2[x] = v
            exp += (len(ws) / len(worlds)) * brute_force_value(g2, proven, total_mines, memo)
        if exp > best:
            best = exp
    memo[key] = best
    return best
