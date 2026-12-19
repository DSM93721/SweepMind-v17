# -*- coding: utf-8 -*-
'''E3: V19 compressed-state planner applied at the FIRST guess of each board;
the rest of the play uses the untouched baseline worker. Paired vs nf_expert_safe.'''
import sys, os, json, time, argparse
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'bench'))
sys.path.insert(0, str(HERE))
import bench
import numpy as np
import sweep_solver as ss
from v19_compressed import v19_choose

def play_board(worker, name, b, params):
    sp = bench.SPECS[name]; rows, cols, mines = b['rows'], b['cols'], b['mines']
    target = rows * cols - mines
    mine = np.zeros((rows, cols), bool)
    for x, y in b['mine_points']:
        mine[y, x] = True
    grid = np.full((rows, cols), -2, dtype=np.int8)
    bench.flood_reveal(grid, mine, b['sy'], b['sx'])
    guesses = 0; first_v19 = False; first_v19_meta = None; first_changed = False
    baseline_first = None; v19_first = None
    while True:
        opened = int((grid != -2).sum())
        if opened >= target:
            return {'board_id': b['id'], 'result': 'win', 'guesses': guesses,
                    'v19_used': first_v19, 'v19_meta': first_v19_meta,
                    'changed': first_changed, 'base_first': baseline_first, 'v19_first': v19_first}
        req = {'cmd': 'move', 'grid': grid.reshape(-1).tolist(), 'flagged': []}
        res = worker.send(req)
        kind = res.get('kind')
        cells = [tuple(q) for q in (res.get('cells') or [])]
        if kind in ('guess', 'latent_intuition'):
            guesses += 1
            if guesses == 1:
                baseline_first = cells[0]
                ss.set_spec(rows, cols, mines)
                safe, proven, cons = ss.logic_state(grid)
                p2 = dict(params)
                p2['v19_eval_cells'] = [baseline_first]
                t0 = time.perf_counter()
                q, meta = v19_choose(grid, set(proven), p2,
                                     deadline=time.monotonic() + float(params.get('v19_budget', 15.0)))
                if q is not None:
                    first_v19 = True
                    first_v19_meta = meta
                    first_v19_meta['v19_wall'] = round(time.perf_counter() - t0, 3)
                    first_v19_meta['pmin'] = res.get('pmin')
                    first_v19_meta['base_value'] = (meta.get('v19_extra_vals') or {}).get(baseline_first)
                    v19_first = q
                    if q != cells[0]:
                        first_changed = True
                        cells = [q]
            r, c = cells[0]
            if mine[r, c]:
                return {'board_id': b['id'], 'result': 'loss', 'guesses': guesses,
                        'v19_used': first_v19, 'v19_meta': first_v19_meta,
                        'changed': first_changed, 'base_first': baseline_first, 'v19_first': v19_first}
            bench.flood_reveal(grid, mine, r, c)
        elif kind in ('logic_wave', 'exact_safe_wave'):
            for r, c in cells:
                bench.flood_reveal(grid, mine, r, c)
        elif kind == 'flag_wave':
            pass
        elif kind == 'win_confirm':
            return {'board_id': b['id'], 'result': 'win', 'guesses': guesses,
                    'v19_used': first_v19, 'v19_meta': first_v19_meta,
                    'changed': first_changed, 'base_first': baseline_first, 'v19_first': v19_first}
        else:
            return {'board_id': b['id'], 'result': 'error_' + str(kind), 'guesses': guesses}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--corpus', default='expert_safe')
    ap.add_argument('--boards', type=int, default=1000)
    ap.add_argument('--workers', type=int, default=4)
    a = ap.parse_args()
    params = {'v19_depth': 1, 'v19_budget': 15.0, 'v19_cap': 60, 'v19_skip_boundary': True,
              'v19_max_work': 300, 'v19_max_builds': 300}
    boards = bench.load_text_corpus(bench.CORPUS_DIR / (a.corpus + '.txt'))[:a.boards]
    outpath = HERE / 'bench' / 'runs' / ('nf_expert_safe_v19.jsonl')
    done = 0; t0 = time.perf_counter()
    with outpath.open('w', encoding='utf-8') as fout:
        with ThreadPoolExecutor(max_workers=a.workers) as ex:
            def run_task(b):
                sp = bench.SPECS[a.corpus]; level = bench.LEVEL[a.corpus]
                w = bench.Worker('nf', level, sp['rows'], sp['cols'], sp['mines'])
                try:
                    return play_board(w, a.corpus, b, params)
                finally:
                    w.close()
            futs = [ex.submit(run_task, b) for b in boards]
            for fu in as_completed(futs):
                row = fu.result()
                fout.write(json.dumps(row, separators=(',', ':')) + '\n'); fout.flush()
                done += 1
                if done % 10 == 0:
                    print(f'{done}/{len(boards)} t={time.perf_counter()-t0:.0f}s', flush=True)
    print('E3_DONE', flush=True)

if __name__ == '__main__':
    main()
