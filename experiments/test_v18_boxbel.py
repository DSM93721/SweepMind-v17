# -*- coding: utf-8 -*-
"""Validation tests for v18_boxbel.py against ExactBelief (real states) + synthetic."""
import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import sweep_solver as ss
from v11_belief import ExactBelief
from v18_boxbel import BoxBelief
from v18_risk import count_config

def synthetic():
    cells = {}
    for r in range(8):
        for c in range(6):
            cells[(r, c)] = 0
    cells[(1, 2)] = 1; cells[(6, 2)] = 1
    for p in [(2, 1), (2, 2), (2, 3), (5, 1), (5, 2), (5, 3), (7, 4), (7, 5)]:
        del cells[p]
    ss.set_spec(8, 6, 3)
    g = np.full((8, 6), -2, dtype=np.int8)
    for (r, c), v in cells.items():
        g[r, c] = v
    safe, mines, cons = ss.logic_state(g)
    bb = BoxBelief(g, mines, cons)
    bel = ExactBelief(g, mines, limit=400000, deadline=time.monotonic() + 5)
    assert bb.total == int(bel.denom), (bb.total, bel.denom)
    for p, pr in bel.probs.items():
        if p in bb.safety:
            assert abs(bb.safety[p] - (1.0 - pr)) < 1e-12, (p, bb.safety[p], pr)
    print('synthetic boxbel OK  total', bb.total)

def real_state(board_id=0):
    import test_v18_risk as T
    snaps = T.real_state_snapshot('expert_safe', board_id)
    for bid, grid, res in snaps:
        ss.set_spec(16, 30, 99)
        safe, mines, cons = ss.logic_state(grid)
        t0 = time.perf_counter()
        bb = BoxBelief(grid, mines, cons, limit=20000, deadline=time.monotonic() + 10)
        tb = time.perf_counter() - t0
        bel = ExactBelief(grid, mines, limit=400000, deadline=time.monotonic() + 8)
        assert bb.total == int(bel.denom), (bb.total, int(bel.denom))
        worst = 0.0
        for p, pr in bel.probs.items():
            if p in bb.safety:
                d = abs(bb.safety[p] - (1.0 - pr))
                worst = max(worst, d)
        print('board', bid, 'boxbel_s', round(tb, 3), 'total', bb.total, 'safety max diff', worst)
        assert worst < 1e-9
        # clue partition: sum of clear_with_value totals == total
        if False:
            tot = 0
            for i in range(0, 9):
                try:
                    c2 = bb.clear_with_value((10, 10), i)
                    tot += c2.total
                except Exception:
                    pass
    print('real state boxbel OK')

if __name__ == '__main__':
    synthetic()
    real_state(0)
    print('BOXBEL TESTS DONE')