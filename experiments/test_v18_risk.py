# -*- coding: utf-8 -*-
"""Unit + real-state tests for v18_risk.py (faithful DavidNHill port)."""
import os, sys, json, time, math
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sweep_solver as ss
from v11_belief import ExactBelief
import v18_risk as vr

def set_grid(rows, cols, mines, cells):
    ss.set_spec(rows, cols, mines)
    g = np.full((rows, cols), -2, dtype=np.int8)
    for (r, c), v in cells.items():
        g[r, c] = v
    return g

def t_unavoidable():
    # 3x3 board: witness (0,0)=1 over pair a=(0,1), b=(1,1); mines at (2,0),(2,1),(2,2)
    # block the only asymmetric neighbours of b. Pair has no asymmetric adjacent square
    # (Java semantics: revealed squares count too) -> unavoidable 50/50.
    cells = {}
    for p in [(0, 2), (1, 0), (1, 2)]:
        cells[p] = 0
    cells[(0, 0)] = 1
    hidden = [(0, 1), (1, 1), (2, 0), (2, 1), (2, 2)]
    g = set_grid(3, 3, 4, cells)
    safe, mines, cons = ss.logic_state(g)
    assert not isinstance(cons, str), 'contradiction'
    # (2,x) hold 3 mines by mine count (P=1) - Java passes these as extraMines (pe.getMines())
    extra = {(2, 0), (2, 1), (2, 2)}
    ff = vr.find_unavoidable_5050(g, cons, set(mines), dead=(), extra=extra)
    assert ff is not None and set(ff) == {(0, 1), (1, 1)}, ff
    # without the mine-count proof the same cells are trouble -> not unavoidable
    ff_none = vr.find_unavoidable_5050(g, cons, set(mines), dead=())
    assert ff_none is None, ff_none
    # resolvable variant: (2,0) hidden but not P=1 -> exclusive info for b
    cells2 = dict(cells)
    g2 = set_grid(3, 3, 3, cells2)
    safe2, mines2, cons2 = ss.logic_state(g2)
    assert (2, 0) not in mines2, mines2
    ff2 = vr.find_unavoidable_5050(g2, cons2, mines2, dead=())
    assert ff2 is None, ff2
    print('t_unavoidable OK')
def t_chain():
    # Chain smoke: links {a,x} (open at a via hidden t=(0,2)) and {x,b} (open at x via a).
    # a=(1,2), x=(2,2), b=(3,2); witnesses (1,1)=1 and (3,1)=1; extra free cell (5,5).
    cells = {}
    for r in range(6):
        for c in range(6):
            cells[(r, c)] = 0
    cells[(1, 1)] = 1; cells[(3, 1)] = 1
    for p in [(1, 2), (2, 2), (3, 2), (0, 2), (5, 5)]:
        del cells[p]
    g = set_grid(6, 6, 2, cells)
    safe, mines, cons = ss.logic_state(g)
    assert not isinstance(cons, str), 'contradiction'
    ff = vr.find_unavoidable_5050(g, cons, mines, dead=())
    print('t_chain result:', ff, 'cons:', [(sorted(U), n) for U, n in cons])
def t_box_lines_real():
    # 8x6, two independent witnesses (A over 3 cells, B over 3 cells) + 2 free cells, 3 mines
    cells = {}
    for r in range(8):
        for c in range(6):
            cells[(r, c)] = 0
    cells[(1, 2)] = 1; cells[(6, 2)] = 1
    for p in [(2, 1), (2, 2), (2, 3), (5, 1), (5, 2), (5, 3), (7, 4), (7, 5)]:
        del cells[p]
    g = set_grid(8, 6, 3, cells)
    safe, mines, cons = ss.logic_state(g)
    belief = ExactBelief(g, mines, limit=400000, deadline=time.monotonic() + 5)
    for ci, comp in enumerate(belief.comps):
        lc_cells = vr._comp_cons_cells(cons, comp)
        boxes, cell_box = vr.build_boxes(comp['vars'], lc_cells)
        lines = vr.box_lines(boxes, lc_cells, limit=20000, deadline=time.monotonic() + 5)
        assert lines is not None, 'box lines limit'
        hist = lines[1]
        cell_poly = comp['poly']
        m = len(comp['vars'])
        for k in range(m + 1):
            assert hist.get(k, 0) == cell_poly[k], (k, hist.get(k, 0), cell_poly[k])
    print('t_box_lines OK')

def t_count_config():
    cells = {}
    for r in range(8):
        for c in range(6):
            cells[(r, c)] = 0
    cells[(1, 2)] = 1; cells[(6, 2)] = 1
    for p in [(2, 1), (2, 2), (2, 3), (5, 1), (5, 2), (5, 3), (7, 4), (7, 5)]:
        del cells[p]
    g = set_grid(8, 6, 3, cells)
    safe, mines, cons = ss.logic_state(g)
    belief = ExactBelief(g, mines, limit=400000, deadline=time.monotonic() + 5)
    total = int(belief.denom)
    assert vr.count_config(belief, cons, [], []) == total
    for t in list(belief.probs)[:4]:
        cm = vr.count_config(belief, cons, [t], [])
        assert cm is not None and abs(cm / total - belief.probs[t]) < 1e-12, (t, cm, total, belief.probs[t])
    # pair decomposition for adjacent cells
    a, b = (2, 1), (2, 2)
    if a in belief.probs and b in belief.probs:
        s = 0
        for mm in ([], [a], [b], [a, b]):
            s += vr.count_config(belief, cons, mm, [x for x in (a, b) if x not in mm])
        assert s == total, (s, total)
    print('t_count_config OK')

def t_dead_synthetic():
    # single witness 1 over a pair -> both cells dead (no info beyond the pair)
    cells = {}
    for r in range(5):
        for c in range(5):
            cells[(r, c)] = 0
    cells[(2, 2)] = 1
    for p in [(2, 1), (2, 3)]:
        del cells[p]
    g = set_grid(5, 5, 1, cells)
    safe, mines, cons = ss.logic_state(g)
    belief = ExactBelief(g, mines, limit=400000, deadline=time.monotonic() + 5)
    dead = set()
    for ci, comp in enumerate(belief.comps):
        lc_cells = vr._comp_cons_cells(cons, comp)
        boxes, cell_box = vr.build_boxes(comp['vars'], lc_cells)
        lines = vr.box_lines(boxes, lc_cells, limit=20000, deadline=time.monotonic() + 5)
        assert lines is not None
        dead |= vr.find_dead(comp['vars'], boxes, lines[0], g)
    print('t_dead_synthetic dead:', dead)

def real_state_snapshot(corpus_name, board_id, max_boards=1):
    """Replay official corpus boards with the baseline worker; snapshot first guess states."""
    from pathlib import Path
    sys.path.insert(0, os.path.join(HERE, 'bench'))
    import bench
    boards = bench.load_text_corpus(Path(HERE) / 'bench' / 'corpus' / (corpus_name + '.txt'))
    level = bench.LEVEL[corpus_name]; sp = bench.SPECS[corpus_name]
    w = bench.Worker('nf', level, sp['rows'], sp['cols'], sp['mines'])
    snaps = []
    try:
        for b in boards[:max_boards]:
            if b['id'] != board_id:
                continue
            rows, cols, mines = b['rows'], b['cols'], b['mines']
            target = rows * cols - mines
            mine = np.zeros((rows, cols), bool)
            for x, y in b['mine_points']:
                mine[y, x] = True
            grid = np.full((rows, cols), -2, dtype=np.int8)
            bench.flood_reveal(grid, mine, b['sy'], b['sx'])
            while True:
                opened = int((grid != -2).sum())
                if opened >= target:
                    break
                req = {'cmd': 'move', 'grid': grid.reshape(-1).tolist(), 'flagged': []}
                res = w.send(req)
                kind = res.get('kind')
                cells = [tuple(q) for q in (res.get('cells') or [])]
                if kind in ('guess', 'latent_intuition'):
                    snaps.append((b['id'], grid.copy(), res))
                    break
                if kind == 'logic_wave' or kind == 'exact_safe_wave':
                    for r, c in cells:
                        bench.flood_reveal(grid, mine, r, c)
                elif kind == 'flag_wave':
                    pass
                elif kind == 'win_confirm':
                    break
                else:
                    raise RuntimeError('unexpected kind ' + str(kind))
            if len(snaps) >= 3:
                break
    finally:
        w.close()
    return snaps

def t_real_state(corpus_name='expert_safe', board_id=0):
    snaps = real_state_snapshot(corpus_name, board_id)
    print('snapshots:', len(snaps))
    from v11_belief import BeliefLimit
    for bid, grid, res in snaps:
        ss.set_spec(16, 30, 99)
        safe, mines, cons = ss.logic_state(grid)
        try:
            belief = ExactBelief(grid, mines, limit=400000, deadline=time.monotonic() + 8)
        except BeliefLimit:
            print('board', bid, 'belief limit, skip')
            continue
        probs = belief.probs
        t0 = time.perf_counter()
        r = vr.v18_rerank(grid, probs, belief, cons, mines, {'v18_window': 0.0},
                          deadline=time.monotonic() + 2.0)
        dt = time.perf_counter() - t0
        print('board', bid, 'res', r, 'risk_s', round(dt, 3), 'chosen0', res.get('chosen'))

if __name__ == '__main__':
    t_unavoidable()
    t_chain()
    t_box_lines_real()
    t_count_config()
    t_dead_synthetic()
    t_real_state('expert_safe', 0)
    print('ALL TESTS DONE')
