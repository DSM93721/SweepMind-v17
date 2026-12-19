# -*- coding: utf-8 -*-
'''Counterfactual regret analysis on the official expert_rand_safe corpus.

Phase A: replay every board (baseline worker) and record the FIRST guess state
         + diagnostics (denom, f0, component sizes, planner reachability, pmin).
Phase B: at each recorded state compute top-k alternative cells (exact marginals) and
         fork-replay the game with the alternative forced as the first move; the rest of
         the play uses the untouched baseline worker. Outcome = counterfactual win/loss.

Output: runs/counterfactual_safe.jsonl. Quantifies the addressable headroom of
a better first guess and mines the decisive-guess dataset for the next model.
'''
import sys, os, json, time, argparse
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'bench'))
import bench
import numpy as np
sys.path.insert(0, str(HERE))
import sweep_solver as ss
from v11_belief import ExactBelief, BeliefLimit

def play_until_first_guess(worker, b):
    # Play board b until the first guess; return (grid, guess_info) or (None, reason).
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
            return None, 'no_guess'
        req = {'cmd': 'move', 'grid': grid.reshape(-1).tolist(), 'flagged': []}
        res = worker.send(req)
        kind = res.get('kind')
        cells = [tuple(q) for q in (res.get('cells') or [])]
        if kind in ('guess', 'latent_intuition'):
            return grid.copy(), {'kind': kind, 'cell': cells[0], 'pmin': res.get('pmin'),
                                 'pchosen': res.get('pchosen'), 'denom': (res.get('meta') or {}).get('denom'),
                                 'mine': bool(mine[cells[0]])}
        if kind in ('logic_wave', 'exact_safe_wave'):
            for r, c in cells:
                bench.flood_reveal(grid, mine, r, c)
        elif kind == 'flag_wave':
            pass
        elif kind == 'win_confirm':
            return None, 'no_guess'
        else:
            return None, 'error_' + str(kind)

def fork_replay(worker, b, start_grid, forced_cell):
    # Continue the game from start_grid with forced_cell clicked first; return result.
    rows, cols, mines = b['rows'], b['cols'], b['mines']
    target = rows * cols - mines
    mine = np.zeros((rows, cols), bool)
    for x, y in b['mine_points']:
        mine[y, x] = True
    grid = start_grid.copy()
    # forced move
    r, c = forced_cell
    if mine[r, c]:
        return 'loss', 0
    bench.flood_reveal(grid, mine, r, c)
    guesses = 1
    while True:
        opened = int((grid != -2).sum())
        if opened >= target:
            return 'win', guesses
        req = {'cmd': 'move', 'grid': grid.reshape(-1).tolist(), 'flagged': []}
        res = worker.send(req)
        kind = res.get('kind')
        cells = [tuple(q) for q in (res.get('cells') or [])]
        if kind in ('guess', 'latent_intuition'):
            rr, cc = cells[0]
            guesses += 1
            if mine[rr, cc]:
                return 'loss', guesses
            bench.flood_reveal(grid, mine, rr, cc)
        elif kind in ('logic_wave', 'exact_safe_wave'):
            for rr, cc in cells:
                bench.flood_reveal(grid, mine, rr, cc)
        elif kind == 'flag_wave':
            pass
        elif kind == 'win_confirm':
            return 'win', guesses
        else:
            return 'error_' + str(kind), guesses

def state_diagnostics(grid, proven):
    ss.set_spec(16, 30, 99)
    try:
        belief = ExactBelief(grid, proven, limit=400000, deadline=time.monotonic() + 8)
    except (BeliefLimit, ValueError):
        return {'belief_ok': False}
    comp_sizes = sorted(len(c['vars']) for c in belief.comps)
    return {'belief_ok': True, 'denom': int(belief.denom), 'f0': int(belief.f0),
            'n_comps': len(belief.comps), 'comp_sizes': comp_sizes,
            'max_comp': max(comp_sizes) if comp_sizes else 0,
            'planner_reachable': int(belief.denom) <= 8192}

def alternatives_for(grid, proven, k=3):
    ss.set_spec(16, 30, 99)
    try:
        belief = ExactBelief(grid, proven, limit=400000, deadline=time.monotonic() + 8)
    except (BeliefLimit, ValueError):
        return None
    cs = ss.candidates(grid, proven)
    order = sorted(cs, key=lambda p: (float(belief.probs[p]), p[0], p[1]))
    return [(c, float(belief.probs[c])) for c in order[:k + 1]]

def process_board(name, b, base_result, do_fork):
    # One board: record first-guess state; fork top-k alternatives on losses.
    sp = bench.SPECS[name]; level = bench.LEVEL[name]
    w = bench.Worker('nf', level, sp['rows'], sp['cols'], sp['mines'])
    try:
        grid, info = play_until_first_guess(w, b)
        if grid is None:
            return {'board_id': b['id'], 'result': base_result, 'skip': info}
        safe, proven, cons = ss.logic_state(grid)
        diag = state_diagnostics(grid, proven)
        row = {'board_id': b['id'], 'result': base_result, 'guess_kind': info['kind'],
               'chosen': info['cell'], 'pmin': info['pmin'], 'pchosen': info['pchosen'],
               'diag': diag, 'alternatives': []}
        if do_fork and base_result == 'loss':
            alts = alternatives_for(grid, proven, k=3)
            if alts:
                for c, p in alts:
                    if c == info['cell']:
                        continue
                    res, guesses = fork_replay(w, b, grid, c)
                    row['alternatives'].append({'cell': c, 'p': p, 'result': res, 'guesses': guesses})
        return row
    finally:
        w.close()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--corpus', default='expert_safe')
    ap.add_argument('--boards', type=int, default=1000)
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--out', default=None)
    ap.add_argument('--no-fork', action='store_true')
    a = ap.parse_args()
    runs = HERE / 'bench' / 'runs'
    base_rows = []
    for f in ['nf_expert_safe.jsonl', 'nf_expert_safe.part1.jsonl', 'nf_expert_safe.part2.jsonl', 'nf_expert_safe.part3.jsonl']:
        p = runs / f
        if p.exists():
            for line in p.read_text(encoding='utf-8').splitlines():
                if line.strip():
                    try: base_rows.append(json.loads(line))
                    except Exception: pass
    base_map = {r['board_id']: r for r in base_rows}
    boards = bench.load_text_corpus(bench.CORPUS_DIR / (a.corpus + '.txt'))[:a.boards]
    outdir = Path(a.out) if a.out else runs
    outpath = outdir / ('counterfactual_' + a.corpus + '.jsonl')
    tasks = [(b, base_map.get(b['id'], {}).get('result', '?')) for b in boards]
    done = 0; t0 = time.perf_counter()
    with outpath.open('w', encoding='utf-8') as fout:
        with ThreadPoolExecutor(max_workers=a.workers) as ex:
            futs = [ex.submit(process_board, a.corpus, b, res, not a.no_fork) for b, res in tasks]
            for fu in as_completed(futs):
                row = fu.result()
                fout.write(json.dumps(row, separators=(',', ':')) + '\n'); fout.flush()
                done += 1
                if done % 25 == 0:
                    print(f'{done}/{len(tasks)} t={time.perf_counter()-t0:.0f}s', flush=True)
    print('COUNTERFACTUAL_DONE', flush=True)

if __name__ == '__main__':
    main()
