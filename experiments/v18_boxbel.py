# -*- coding: utf-8 -*-
"""V18: box-level probability engine (DavidNHill ProbabilityEngineFast equivalent).

Cells are grouped into boxes by witness signature; feasible mines-per-box count
vectors (lines) are enumerated per constraint component; the global mine count is
coupled through polynomial convolution with the off-edge pool. Per-cell tallies
are exact integers and must equal ExactBelief marginals (asserted in tests).
"""
import math, time
import numpy as np
import sweep_solver as ss
from v18_risk import build_boxes, box_lines, find_dead, _conv

WEIGHT1, WEIGHT2 = 4, 1

class BoxLimit(Exception):
    pass

class BoxBelief:
    def __init__(self, grid, proven=(), cons=None, limit=20000, deadline=None, do_dead=True,
                 comp_reuse=None, light=False):
        self.grid = np.asarray(grid, np.int8)
        self.proven = set(proven)
        if cons is None:
            cons = ss.logic_state(self.grid)[2]
        if isinstance(cons, str):
            raise ValueError('contradiction')
        self.cons = cons
        candidates = ss.candidates(self.grid, self.proven)
        self.candidates = candidates
        self.boxes, self.cell_box = build_boxes(candidates, cons)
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
        self.comps = []
        for g in groups.values():
            gs = set(g)
            lc_cells = [(tuple(p for p in U if p in gs), int(n))
                        for U, n in cons if next(iter(U)) in gs]
            comp_boxes = [b for b in self.boxes if b and b[0] in gs]
            key = tuple(sorted(g))
            entry = comp_reuse.get(key) if comp_reuse else None
            if entry is not None:
                poly_r, lines_r, boxes_r, lc_r, hists_r = entry
                norm_new = frozenset((frozenset(U), n) for U, n in lc_cells)
                norm_old = frozenset((frozenset(U), n) for U, n in lc_r)
                if norm_new == norm_old:
                    self.comps.append({'vars': g, 'boxes': comp_boxes, 'lines': lines_r,
                                       'poly': poly_r, 'lc_cells': lc_cells,
                                       'boxes_hist': hists_r})
                    continue
            res = box_lines(comp_boxes, lc_cells, limit=limit, deadline=deadline)
            if res is None:
                raise BoxLimit()
            lines, hist = res
            m = len(g)
            poly = [hist.get(k, 0) for k in range(m + 1)]
            sz2 = [len(b) for b in comp_boxes]
            boxes_hist = []
            for bi in range(len(comp_boxes)):
                bh = {}
                for mv, mult, tot in lines:
                    mm = mv[bi]
                    if mm:
                        bh[tot] = bh.get(tot, 0) + mult * mm // sz2[bi]
                boxes_hist.append(bh)
            self.comps.append({'vars': g, 'boxes': comp_boxes, 'lines': lines, 'poly': poly,
                               'lc_cells': lc_cells, 'boxes_hist': boxes_hist})
        self.free = [p for p in candidates if p not in self.cell_box]
        self.f0 = len(self.free)
        comps_poly = [1]
        for c in self.comps:
            comps_poly = _conv(comps_poly, c['poly'])
        self.comps_poly = comps_poly
        freepoly = [math.comb(self.f0, k) for k in range(self.f0 + 1)]
        self.freepoly = freepoly
        self.total_poly = _conv(comps_poly, freepoly)
        self.R = ss.MINES - len(self.proven)
        if not (0 <= self.R < len(self.total_poly)) or self.total_poly[self.R] == 0:
            raise ValueError('zero posterior mass')
        self.total = self.total_poly[self.R]
        # exact per-cell mine tallies
        self.tally = {}
        for ci, comp in enumerate(self.comps):
            others = self._others_poly(ci)
            for bi, b in enumerate(comp['boxes']):
                num = 0
                for tot, w in comp['boxes_hist'][bi].items():
                    k = self.R - tot
                    num += w * (others[k] if 0 <= k < len(others) else 0)
                for p in b:
                    self.tally[p] = num
        numfree = 0
        for k, w in enumerate(comps_poly):
            j = self.R - k - 1
            if 0 <= j < self.f0:
                numfree += w * math.comb(self.f0 - 1, j)
        self.off_edge_tally = numfree
        self.off_edge_safety = 1.0 - numfree / self.total
        for p in self.free:
            self.tally[p] = numfree
        self.safety = {p: 1.0 - t / self.total for p, t in self.tally.items()}
        # dead locations
        self.dead = set()
        if do_dead and not light:
            for comp in self.comps:
                if len(comp['lines']) <= 4000:
                    self.dead |= find_dead(comp['vars'], comp['boxes'], comp['lines'], self.grid, self.proven)
        # aggregates (Java process() tail)
        safest1 = self.off_edge_safety; safest2 = self.off_edge_safety
        safest_tile = None
        self.best_safety = self.off_edge_safety
        self.off_edge_best = True
        box_safeties = []
        for ci, comp in enumerate(self.comps):
            for bi, b in enumerate(comp['boxes']):
                t = self.tally[b[0]]
                saf = 1.0 - t / self.total
                box_safeties.append((saf, b))
        box_safeties.sort(key=lambda x: -x[0])
        for saf, b in box_safeties:
            any_living = any(q not in self.dead for q in b)
            if saf > safest2:
                if any_living or saf >= 1.0 - 1e-12:
                    if saf >= self.best_safety:
                        self.off_edge_best = False
                        self.best_safety = saf
                if any_living:
                    if saf > safest1:
                        safest2 = safest1; safest1 = saf; safest_tile = b[0]
                    else:
                        safest2 = saf
        self.best_living_safety = safest1
        self.blended = (WEIGHT1 * safest1 + WEIGHT2 * safest2) / (WEIGHT1 + WEIGHT2)
        self.single_safest_tile = safest_tile if safest1 > safest2 else None
        # certainties
        self.mines = [p for p, t in self.tally.items() if t == self.total]
        self.safes = [p for p, t in self.tally.items() if t == 0]
        if light:
            self.living_clear_count = len(self.safes)
        else:
            self.living_clear_count = sum(1 for p in self.safes if p not in self.dead)
        self.found_certainty = abs(self.best_safety - 1.0) < 1e-12

    def _others_poly(self, skip_ci):
        out = [1]
        for j, c in enumerate(self.comps):
            if j != skip_ci:
                out = _conv(out, c['poly'])
        return _conv(out, self.freepoly)

    def get_safety(self, p):
        return self.safety.get(p, self.off_edge_safety)

    def best_candidates(self, thr1=0.10, thr2=0.20, exclude_dead=True):
        """Port of ProbabilityEngineFast.getBestCandidates."""
        if abs(self.best_safety - 1.0) < 1e-12:
            test = self.best_safety; test2 = self.best_safety
        else:
            test = self.best_living_safety - thr1
            test2 = self.best_living_safety - thr2
        best = []
        box_safeties = []
        for ci, comp in enumerate(self.comps):
            for bi, b in enumerate(comp['boxes']):
                saf = self.safety[b[0]]
                box_safeties.append((saf, b))
        box_safeties.sort(key=lambda x: -x[0])
        for saf, b in box_safeties:
            if saf >= test or (len(best) < 2 and saf >= test2):
                test = min(test, saf)
                for p in b:
                    is_dead = p in self.dead
                    if not is_dead or not exclude_dead or saf >= 1.0 - 1e-12:
                        adj = sum(1 for q in ss.neighbors(*p) if self.grid[q] == -2)
                        best.append((saf, adj, p))
            else:
                break
        best.sort(key=lambda x: (-x[0], x[1], x[2]))
        return best

    def clear_with_value(self, cell, clue):
        """BoxBelief for the position after clicking `cell` and observing `clue`."""
        g2 = self.grid.copy()
        g2[cell] = clue
        return BoxBelief(g2, self.proven, limit=20000, deadline=time.monotonic() + 5.0, do_dead=True)

    def clear_with_value_fast(self, cell, clue):
        """Faster clear_with_value: reuse unchanged components' lines/polys.
        Returns the same content as clear_with_value (validated in tests)."""
        g2 = self.grid.copy()
        g2[cell] = clue
        cons2 = ss.logic_state(g2)[2]
        if isinstance(cons2, str):
            raise ValueError('contradiction')
        reuse = {}
        for comp in self.comps:
            reuse[tuple(sorted(comp['vars']))] = (comp['poly'], comp['lines'], comp['boxes'],
                                                  comp['lc_cells'], comp['boxes_hist'])
        return BoxBelief(g2, self.proven, cons2, limit=20000,
                         deadline=time.monotonic() + 5.0, do_dead=False,
                         comp_reuse=reuse, light=True)
