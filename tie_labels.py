# -*- coding: utf-8 -*-
# Direction A: tie-cell outcome labels + features for supervised learning.
# For each board: replay to the FIRST guess, enumerate the pmin tie set (exact
# marginals), fork-replay every tie cell with the baseline continuation to get the
# true outcome label, and record cheap (ms-level) features per cell.
import sys, os, json, time, argparse, math
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'bench'))
sys.path.insert(0, str(HERE))
import bench
import numpy as np
import sweep_solver as ss
from v11_belief import ExactBelief, BeliefLimit
from v18_boxbel import BoxBelief
from v18_risk import influence_scan

def load_all(name):
    out = []
    for f in [name + '.jsonl', name + '.part1.jsonl', name + '.part2.jsonl', name + '.part3.jsonl']:
        p = HERE / 'bench' / 'runs' / f
        if p.exists():
            for line in p.read_text(encoding='utf-8').splitlines():
                if line.strip():
                    try:
                        out.append(json.loads(line))
                    except Exception:
                        pass
    return out

def replay_first_guess(b):
    sp = bench.SPECS['expert_safe']; level = bench.LEVEL['expert_safe']
    w = bench.Worker('nf', level, sp['rows'], sp['cols'], sp['mines'])
    try:
        rows, cols, mines = b['rows'], b['cols'], b['mines']
        target = rows * cols - mines
        mine = np.zeros((rows, cols), bool)
        for x, y in b['mine_points']:
            mine[y, x] = True
        grid = np.full((rows, cols), -2, dtype=np.int8)
        bench.flood_reveal(grid, mine, b['sy'], b['sx'])
        while True:
            if int((grid != -2).sum()) >= target:
                return None
            req = {'cmd': 'move', 'grid': grid.reshape(-1).tolist(), 'flagged': []}
            res = w.send(req)
            kind = res.get('kind')
            cells = [tuple(q) for q in (res.get('cells') or [])]
            if kind in ('guess', 'latent_intuition'):
                return grid.copy(), cells[0], res.get('pmin')
            if kind in ('logic_wave', 'exact_safe_wave'):
                for r, c in cells:
                    bench.flood_reveal(grid, mine, r, c)
            elif kind == 'win_confirm':
                return None
    finally:
        w.close()

def fork_replay(worker, b, start_grid, forced_cell):
    rows, cols, mines = b['rows'], b['cols'], b['mines']
    target = rows * cols - mines
    mine = np.zeros((rows, cols), bool)
    for x, y in b['mine_points']:
        mine[y, x] = True
    grid = start_grid.copy()
    r, c = forced_cell
    if mine[r, c]:
        return 'loss'
    bench.flood_reveal(grid, mine, r, c)
    while True:
        opened = int((grid != -2).sum())
        if opened >= target:
            return 'win'
        req = {'cmd': 'move', 'grid': grid.reshape(-1).tolist(), 'flagged': []}
        res = worker.send(req)
        kind = res.get('kind')
        cells = [tuple(q) for q in (res.get('cells') or [])]
        if kind in ('guess', 'latent_intuition'):
            rr, cc = cells[0]
            if mine[rr, cc]:
                return 'loss'
            bench.flood_reveal(grid, mine, rr, cc)
        elif kind in ('logic_wave', 'exact_safe_wave'):
            for rr, cc in cells:
                bench.flood_reveal(grid, mine, rr, cc)
        elif kind == 'flag_wave':
            pass
        elif kind == 'win_confirm':
            return 'win'
        else:
            return 'error_' + str(kind)

def process_board(bid, boards, base_result, max_ties):
    b = boards[bid]
    out = replay_first_guess(b)
    if out is None:
        return None
    grid, base_cell, pmin_w = out
    ss.set_spec(16, 30, 99)
    safe, proven, cons = ss.logic_state(grid)
    try:
        belief = ExactBelief(grid, proven, limit=400000, deadline=time.monotonic() + 8)
    except (BeliefLimit, ValueError):
        return None
    probs = belief.probs
    cs = ss.candidates(grid, proven)
    pmin = min(float(probs[c]) for c in cs)
    ties = sorted([c for c in cs if float(probs[c]) <= pmin + 1e-12], key=lambda c: (c[0], c[1]))[:max_ties]
    if not ties:
        return None
    try:
        pe = BoxBelief(grid, proven, cons, limit=20000, deadline=time.monotonic() + 5)
    except Exception:
        pe = None
    try:
        ltr = influence_scan(belief, grid, cons, set(proven), pe.dead if pe else set(),
                             deadline=time.monotonic() + 1.5, probs=probs)
    except Exception:
        ltr = None
    in_comp = set()
    for comp in belief.comps:
        in_comp |= set(comp['vars'])
    f0 = belief.f0
    R = belief.R
    denom_log = math.log10(float(belief.denom)) if belief.denom else 0.0
    opened_frac = int((grid >= 0).sum()) / (16 * 30)
    rows = []
    sp = bench.SPECS['expert_safe']; level = bench.LEVEL['expert_safe']
    w = bench.Worker('nf', level, sp['rows'], sp['cols'], sp['mines'])
    try:
        for cell in ties:
            label = fork_replay(w, b, grid, cell)
            if label.startswith('error'):
                continue
            r, c = cell
            dh = sum(1 for q in ss.neighbors(r, c) if grid[q] == -2)
            dfr = sum(1 for q in ss.neighbors(r, c) if grid[q] == -2 and q in in_comp)
            off = sum(1 for q in ss.neighbors(r, c) if q in proven)
            inf = 0
            if ltr:
                inf = ltr['influence5050s'].get(cell, 0) + ltr['influenceEnablers'].get(cell, 0)
            rows.append({'board_id': bid, 'cell': cell, 'label': 1 if label == 'win' else 0,
                         'base_cell': base_cell, 'base_result': base_result,
                         'p': float(probs[cell]), 'p_delta': float(probs[cell]) - pmin,
                         'is_frontier': int(cell in in_comp), 'dh': dh, 'dfr': dfr, 'off': off,
                         'dead': int(cell in (pe.dead if pe else set())),
                         'influence': float(inf), 'f0': f0, 'R': R, 'n_ties': len(ties),
                         'denom_log': denom_log, 'opened_frac': opened_frac,
                         'blended': float(pe.blended) if pe else 0.0,
                         'pmin': float(pmin), 'cell_r': r, 'cell_c': c})
    finally:
        w.close()
    return rows

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--boards', type=int, default=400)
    ap.add_argument('--max_ties', type=int, default=6)
    ap.add_argument('--workers', type=int, default=4)
    a = ap.parse_args()
    base_rows = load_all('nf_expert_safe')
    bmap = {r['board_id']: r for r in base_rows}
    boards = bench.load_text_corpus(bench.CORPUS_DIR / 'expert_safe.txt')
    tasks = [(bid, boards[bid], bmap.get(bid, {}).get('result')) for bid in range(a.boards)]
    outpath = HERE / 'bench' / 'runs' / 'tie_labels.jsonl'
    done = 0; t0 = time.perf_counter()
    with outpath.open('w', encoding='utf-8') as fout:
        with ThreadPoolExecutor(max_workers=a.workers) as ex:
            futs = [ex.submit(process_board, bid, boards, res, a.max_ties) for bid, b, res in tasks]
            for fu in as_completed(futs):
                rows = fu.result()
                if rows:
                    for row in rows:
                        fout.write(json.dumps(row, separators=(',', ':')) + '\n')
                done += 1
                if done % 25 == 0:
                    print(f'{done}/{a.boards} t={time.perf_counter()-t0:.0f}s', flush=True)
    print('TIE_LABELS_DONE', flush=True)

if __name__ == '__main__':
    main()
