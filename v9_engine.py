"""SweepMind v9 virtual engine: v8 policy baseline + feedback/data hooks.

Policy defaults reproduce v8 exactly (exact posterior + degree tie-break for
expert, 0.2 s budget, arbiter opening).  Optional hooks:
  * fallback_paths: one or more SweepNet weights for exact-timeout states.
  * collect_states: return compact state snapshots for fallback decisions.
  * record_guesses: return per-guess context (grid, proven, candidate p values).
  * choose_guess_hook: optional in-process override for policy experiments.
"""
import time, numpy as np
import sweep_solver as ss
from exact_budget import exact_mine_probs
from v6_engine import (LEVELS, FIRST, reveal, board_from_seed, order_safe,
                       features_for_cell, choose_guess_v5)

_NETS = {}
def get_nets(paths=None):
    if paths is None:
        paths = ('sweepnet_v2a_weights.npz', 'sweepnet_v2_weights.npz')
    key = tuple(str(p) for p in paths)
    if key not in _NETS:
        from sweepnet_v3 import load_model
        import os
        base = os.path.dirname(os.path.abspath(__file__))
        _NETS[key] = [load_model(p if os.path.isabs(str(p)) else os.path.join(base, str(p))) for p in paths]
    return _NETS[key]

def play_one(seed, params=None, collect=False, collect_states=False, record_guesses=False,
             guess_hook=None, initial_state=None):
    params = params or {}
    level = params.get('level', 'expert')
    rows, cols, mines = LEVELS[level]
    ss.set_spec(rows, cols, mines)
    params.setdefault('mode', 'baseline')
    params.setdefault('time_budget', 1.5)
    if initial_state is None:
        grid, mine = board_from_seed(seed, params)
    else:
        grid = np.array(initial_state[0], dtype=np.int8, copy=True)
        mine = np.array(initial_state[1], dtype=bool, copy=True)
    moves = 1; safe_moves = 0; guesses = 0; guesses_ok = 0; fallback = 0
    decisions = []; snapshots = []; guess_states = []
    t0 = time.perf_counter(); budget = float(params.get('time_budget', 1.5))
    solver_calls = 0; solver_time = 0.0; solver_max = 0.0; solver_nodes = 0
    batch_calls = 0; guess_ps = []; result = 'unknown'; guess_clicks = 0
    while True:
        safe, proven, cons = ss.logic_state(grid)
        if isinstance(cons, str):
            result = 'contradiction'; break
        if safe:
            batch_calls += 1
            for q in order_safe(safe, grid):
                if grid[q] != -2: continue
                if mine[q]: result = 'contradiction'; break
                reveal(grid, mine, *q); moves += 1; safe_moves += 1
            if result == 'contradiction': break
            if int((grid != -2).sum()) == rows * cols - mines: result = 'win'; break
            continue
        cs = ss.candidates(grid, proven)
        if not cs:
            result = 'win'; break
        solver_calls += 1; st = time.perf_counter()
        try:
            probs, nodes = exact_mine_probs(grid, proven, time_budget=budget,
                                            limit=int(params.get('exact_limit', 400000)))
        except Exception:
            probs = None; nodes = -1
        dt = time.perf_counter() - st; solver_time += dt; solver_max = max(solver_max, dt); solver_nodes += max(0, nodes)
        if probs is None:
            fallback += 1
            nets = get_nets(params.get('fallback_paths'))
            pr = sum(n.predict_proba(grid, cs) for n in nets) / len(nets)
            k = int(np.argmax(1 - pr)); p = cs[k]; pmin = float(pr[k]); source = 'fallback'
            if collect_states:
                snapshots.append({'kind': 'fallback', 'grid': grid.tolist(), 'proven': sorted([list(q) for q in proven]),
                                  'chosen': [int(p[0]), int(p[1])], 'pred_p': [float(x) for x in pr],
                                  'candidates': [[int(a), int(b)] for a, b in cs],
                                  'mine_cells': [[int(a), int(b)] for a, b in np.argwhere(mine)]})
            if collect:
                decisions.append({'pmin': pmin, 'pchosen': pmin, 'chosen': p, 'kind': 'fail' if mine[p] else 'ok',
                                  'source': 'fallback', 'solve_s': dt, 'nodes': int(nodes)})
            if mine[p]: result = 'loss'; break
            moves += 1; reveal(grid, mine, *p)
            if int((grid != -2).sum()) == rows * cols - mines: result = 'win'; break
            continue
        else:
            if guess_hook is not None and min(probs.values()) > 1e-9:
                p, pmin = guess_hook(grid, probs, cs, params)
                source = 'guess_hook'
            else:
                p, pmin = choose_guess_v5(grid, probs, params)
            if pmin <= 1e-9:
                zs = [q for q in cs if probs[q] <= 1e-9]
                if not params.get('batch_exact', True): zs = [p]
                if not zs: zs = [p]
                batch_calls += 1; ok = True
                for q in zs:
                    if grid[q] != -2: continue
                    if mine[q]: ok = False; break
                    reveal(grid, mine, *q); moves += 1; safe_moves += 1
                if collect:
                    decisions.append({'pmin': 0.0, 'pchosen': 0.0, 'chosen': p, 'kind': 'safe', 'source': 'exact_safe',
                                      'nzero': len(zs), 'solve_s': dt, 'nodes': int(nodes)})
                if not ok: result = 'contradiction'; break
                if int((grid != -2).sum()) == rows * cols - mines: result = 'win'; break
                continue
            source = 'guess'; guesses += 1; guess_ps.append(float(pmin)); k = int(params.get('guess_batch_k', 1) or 1)
            if k > 1:
                chosen = sorted(cs, key=lambda q: (probs[q], q))[:min(k, len(cs))]; p = chosen[0]; source = 'guess_batch'
            else:
                chosen = [p]
            guess_clicks += len(chosen); anymine = any(mine[q] for q in chosen)
            # diagnostic: compare all candidates tied at the exact minimum
            pool = [q for q in cs if probs[q] <= probs[p] + 1e-12]
            if record_guesses:
                guess_states.append({'grid': grid.tolist(), 'proven': sorted([list(q) for q in proven]),
                                     'candidates': [[int(a), int(b)] for a, b in cs],
                                     'probs': [float(probs[q]) for q in cs], 'chosen': [int(p[0]), int(p[1])],
                                     'pool_n': len(pool), 'pool_safe_n': int(sum(1 for q in pool if not mine[q])),
                                     'survived': not anymine})
            if collect:
                decisions.append({'pmin': pmin, 'pchosen': probs[p], 'chosen': p, 'kind': 'fail' if anymine else 'ok',
                                  'source': source, 'ncells': len(chosen), 'solve_s': dt, 'nodes': int(nodes),
                                  'tie_n': len(pool), 'tie_safe_n': int(sum(1 for q in pool if not mine[q]))})
            if anymine: result = 'loss'; break
            guesses_ok += 1
            for q in chosen:
                if grid[q] != -2: continue
                reveal(grid, mine, *q); moves += 1; safe_moves += 1
            if int((grid != -2).sum()) == rows * cols - mines: result = 'win'; break
            continue
    out = {'seed': seed, 'level': level, 'result': result, 'moves': moves, 'safe_moves': safe_moves,
           'guesses': guesses, 'guesses_ok': guesses_ok, 'fallback': fallback,
           'duration': round(time.perf_counter() - t0, 3), 'solver_calls': solver_calls,
           'solver_s': round(solver_time, 4), 'solver_max_s': round(solver_max, 4),
           'solver_nodes': solver_nodes, 'batch_calls': batch_calls,
           'guess_pmin': guess_ps if collect else None, 'guess_clicks': guess_clicks,
           'decisions': decisions if collect else None}
    if collect_states: out['snapshots'] = snapshots
    if record_guesses:
        for gs in guess_states:
            gs['game_result'] = result
        out['guess_states'] = guess_states
    return out
