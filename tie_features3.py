# -*- coding: utf-8 -*-
# Local p-texture features for tie cells (cheap: one ExactBelief per board).
# For each tie cell: statistics of the p values of its hidden neighbours +
# the state-level pmin tie structure. Merged with the label rows.
import sys, os, json, time, argparse
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'bench'))
sys.path.insert(0, str(HERE))
import bench
import numpy as np
import sweep_solver as ss
from v11_belief import ExactBelief, BeliefLimit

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
                return grid.copy()
            if kind in ('logic_wave', 'exact_safe_wave'):
                for r, c in cells:
                    bench.flood_reveal(grid, mine, r, c)
            elif kind == 'win_confirm':
                return None
    finally:
        w.close()

def process(bid, boards, tie_cells):
    grid = replay_first_guess(boards[bid])
    if grid is None:
        return None
    ss.set_spec(16, 30, 99)
    safe, proven, cons = ss.logic_state(grid)
    try:
        belief = ExactBelief(grid, proven, limit=400000, deadline=time.monotonic() + 8)
    except (BeliefLimit, ValueError):
        return None
    probs = belief.probs
    out = {}
    for cell in tie_cells:
        r, c = cell
        ps = [float(probs[q]) for q in ss.neighbors(r, c) if grid[q] == -2 and q in probs]
        if ps:
            out[cell] = {'mean_p_nb': float(np.mean(ps)), 'min_p_nb': float(min(ps)),
                         'max_p_nb': float(max(ps)), 'n_safe_nb': sum(1 for x in ps if x < 0.1),
                         'n_risky_nb': sum(1 for x in ps if x > 0.5), 'n_pn': len(ps)}
        else:
            out[cell] = {'mean_p_nb': 0.0, 'min_p_nb': 0.0, 'max_p_nb': 0.0,
                         'n_safe_nb': 0, 'n_risky_nb': 0, 'n_pn': 0}
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--boards', type=int, default=0)
    a = ap.parse_args()
    labels = []
    for line in (HERE / 'bench' / 'runs' / 'tie_labels.jsonl').read_text(encoding='utf-8').splitlines():
        if line.strip():
            labels.append(json.loads(line))
    board_cells = {}
    for r in labels:
        board_cells.setdefault(r['board_id'], []).append(tuple(r['cell']))
    boards = bench.load_text_corpus(bench.CORPUS_DIR / 'expert_safe.txt')
    bids = sorted(board_cells.keys())[:a.boards] if a.boards else sorted(board_cells.keys())
    results = {}
    done = 0; t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(process, bid, boards, board_cells[bid]): bid for bid in bids}
        for fu in as_completed(futs):
            bid = futs[fu]; done += 1
            res = fu.result()
            if res is not None:
                results[bid] = res
            if done % 50 == 0:
                print(f'{done}/{len(bids)} t={time.perf_counter()-t0:.0f}s', flush=True)
    outpath = HERE / 'bench' / 'runs' / 'tie_texture.jsonl'
    with outpath.open('w', encoding='utf-8') as f:
        for bid, d in results.items():
            for cell, feats in d.items():
                f.write(json.dumps({'board_id': bid, 'cell': cell, **feats}, separators=(',', ':')) + '\n')
    print('TEXTURE_DONE', flush=True)

if __name__ == '__main__':
    main()
