# -*- coding: utf-8 -*-
# Enrich tie labels with per-cell value maps: V19 depth-1 values (collected during
# the single argmax pass) and the v18 secondary-safety weights.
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
from v18_boxbel import BoxBelief
from v18_risk import influence_scan
from v18_lookahead import choose_v18_lookahead
from v19_compressed import v19_choose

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

def enrich(bid, boards, tie_cells):
    b = boards[bid]
    grid = replay_first_guess(b)
    if grid is None:
        return None
    ss.set_spec(16, 30, 99)
    safe, proven, cons = ss.logic_state(grid)
    belief = None
    pv = {'v19_depth': 1, 'v19_budget': 15.0, 'v19_cap': 60, 'v19_skip_boundary': True,
          'v19_max_work': 300, 'v19_max_builds': 200, 'v19_collect': True}
    q, meta = v19_choose(grid, set(proven), pv, deadline=time.monotonic() + 25.0)
    values = (meta or {}).get('v19_values') or {}
    try:
        pe = BoxBelief(grid, set(proven), cons, limit=20000, deadline=time.monotonic() + 5)
    except Exception:
        pe = None
    weights = {}
    try:
        if pe is not None:
            q2, meta2 = choose_v18_lookahead(grid, pe, None,
                    {'v18_la_candidates': 30, 'v18_la_budget': 6.0, 'v18_collect': True},
                    deadline=time.monotonic() + 8.0)
            weights = (meta2 or {}).get('v18_weights') or {}
    except Exception:
        pass
    in_comp = set()
    for U, n in cons:
        in_comp |= set(U)
    out = {}
    for cell in tie_cells:
        r, c = cell
        nb = [q for q in ss.neighbors(r, c) if grid[q] == -2]
        dh = len(nb)
        dfr = sum(1 for q in nb if q in in_comp)
        off = sum(1 for q in ss.neighbors(r, c) if q in proven)
        prof = (dh, dfr, off)
        v = values.get(cell)
        if v is None and prof is not None:
            v = values.get(('free', prof))
        out[cell] = {'v19_value': v, 'la_weight': weights.get(cell)}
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
    # resume: skip boards already enriched in the output file
    done_ids = set()
    outp = HERE / 'bench' / 'runs' / 'tie_features_v2.jsonl'
    if outp.exists():
        for line in outp.read_text(encoding='utf-8').splitlines():
            if line.strip():
                try:
                    done_ids.add(json.loads(line)['board_id'])
                except Exception:
                    pass
    if done_ids:
        bids = [b for b in bids if b not in done_ids]
        print('resume: skipping', len(done_ids), 'done boards;', len(bids), 'remaining', flush=True)
    print('boards to enrich:', len(bids), flush=True)
    outpath = HERE / 'bench' / 'runs' / 'tie_features_v2.jsonl'
    done = 0; t0 = time.perf_counter()
    results = {}
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(enrich, bid, boards, board_cells[bid]): bid for bid in bids}
        for fu in as_completed(futs):
            bid = futs[fu]
            done += 1
            res = fu.result()
            if res is not None:
                results[bid] = res
            if done % 25 == 0:
                print(f'{done}/{len(bids)} t={time.perf_counter()-t0:.0f}s', flush=True)
    with outpath.open('a', encoding='utf-8') as fout:
        for r in labels:
            feats = (results.get(r['board_id']) or {}).get(tuple(r['cell']))
            if feats:
                r['v19_value'] = feats['v19_value']
                r['la_weight'] = feats['la_weight']
                fout.write(json.dumps(r, separators=(',', ':')) + '\n')
    print('ENRICH_DONE', flush=True)

if __name__ == '__main__':
    main()
