# -*- coding: utf-8 -*-
'''Targeted gap analysis on the boards where V19 first-guess flipped the outcome.
Replays each flipped board to its first-guess state and computes V19 values of the
baseline cell and the V19 cell. Answers: does the value gap predict flip direction?'''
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

def first_guess_state(b):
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
                return grid.copy(), cells[0]
            if kind in ('logic_wave', 'exact_safe_wave'):
                for r, c in cells:
                    bench.flood_reveal(grid, mine, r, c)
            elif kind == 'win_confirm':
                return None
    finally:
        w.close()

def process(bid, boards):
    b = boards[bid]
    out = first_guess_state(b)
    if out is None:
        return None
    grid, base_cell = out
    ss.set_spec(16, 30, 99)
    safe, proven, cons = ss.logic_state(grid)
    params = {'v19_depth': 1, 'v19_budget': 25.0, 'v19_cap': 60, 'v19_skip_boundary': True,
              'v19_max_work': 300, 'v19_max_builds': 300, 'v19_eval_cells': [base_cell],
              'v19_tail': os.environ.get('V19_TAIL', 'kf0')}
    t0 = time.perf_counter()
    q, meta = v19_choose(grid, set(proven), params, deadline=time.monotonic() + 20.0)
    wall = time.perf_counter() - t0
    if q is None or not meta.get('v19_ok'):
        return {'board_id': bid, 'ok': False, 'reason': meta.get('v19_reason') if meta else 'none'}
    base_val = (meta.get('v19_extra_vals') or {}).get(base_cell)
    return {'board_id': bid, 'ok': True, 'base_cell': base_cell, 'v19_cell': q,
            'v19_value': meta.get('v19_value'), 'base_value': base_val,
            'gap': (meta.get('v19_value') or 0) - (base_val or 0), 'wall': round(wall, 2)}

def main():
    base_rows = load_all('nf_expert_safe')
    v19_rows = load_all('nf_expert_safe_v19')
    bmap = {r['board_id']: r for r in base_rows}
    vmap = {r['board_id']: r for r in v19_rows}
    flipped = []
    for bid, v in vmap.items():
        b = bmap.get(bid)
        if b and b['result'] != v['result'] and v.get('v19_used'):
            flipped.append((bid, b['result'], v['result']))
    print('flipped boards:', len(flipped), flush=True)
    boards = bench.load_text_corpus(bench.CORPUS_DIR / 'expert_safe.txt')
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(process, bid, boards) for bid, _, _ in flipped]
        rows = [fu.result() for fu in as_completed(futs)]
    outpath = HERE / 'bench' / 'runs' / ('v19_flip_gaps_' + os.environ.get('V19_TAIL', 'kf0') + '.jsonl')
    dir_map = {bid: (a, b) for bid, a, b in flipped}
    with outpath.open('w', encoding='utf-8') as f:
        for row in rows:
            if row:
                row['base_result'], row['v19_result'] = dir_map[row['board_id']]
                f.write(json.dumps(row, separators=(',', ':')) + '\n')
    print('GAP_ANALYSIS_DONE', flush=True)

if __name__ == '__main__':
    main()
