"""SweepMind v11 virtual engine: exact belief + long-horizon cascade/information policy.

The post-click observation model and rule set are inherited from v10.  v11 replaces the
marginal-only lookup at risky guesses with an exact posterior belief that can answer
'what will this guess open, and how much safer/richer is the next state?' via sampled
consistent worlds and full zero-cascade sizes.
"""
import time, numpy as np, zlib
import sweep_solver as ss
from v11_belief import ExactBelief, BeliefLimit
from v11_policy import choose_guess_v11
from v6_engine import (LEVELS, FIRST, reveal, board_from_seed, order_safe)
from v9_engine import get_nets


def _mc_seed(grid):
    return (zlib.crc32(np.asarray(grid, np.int8).tobytes()) ^ 0x9E3779B9) & 0xFFFFFFFF


def play_one(seed, params=None, collect=False, collect_states=False, record_guesses=False, initial_state=None):
    params = params or {}
    level = params.get('level', 'expert')
    rows, cols, mines = LEVELS[level]
    ss.set_spec(rows, cols, mines)
    params.setdefault('mode', 'baseline')
    params.setdefault('time_budget', 2.0)
    params.setdefault('policy', 'baseline')
    if initial_state is None:
        grid, mine = board_from_seed(seed, params)
    else:
        grid = np.array(initial_state[0], dtype=np.int8, copy=True)
        mine = np.array(initial_state[1], dtype=bool, copy=True)
    moves = 1; safe_moves = 0; guesses = 0; guesses_ok = 0; fallback = 0
    decisions = []; snapshots = []; guess_states = []
    t0 = time.perf_counter(); budget = float(params.get('time_budget', 2.0))
    solver_calls = 0; solver_time = 0.0; solver_max = 0.0; solver_nodes = 0
    policy_time = 0.0; belief_fail = 0
    batch_calls = 0; guess_ps = []; result = 'unknown'; guess_clicks = 0
    while True:
        safe, proven, cons = ss.logic_state(grid)
        if isinstance(cons, str): result = 'contradiction'; break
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
        if not cs: result = 'win'; break
        solver_calls += 1; st = time.perf_counter()
        belief = None; probs = None; nodes = -1
        try:
            belief = ExactBelief(grid, proven, limit=int(params.get('exact_limit', 400000)),
                                 deadline=time.monotonic() + budget)
            probs = belief.probs; nodes = belief.nodes
        except Exception:
            belief = None; probs = None; nodes = -1
            belief_fail += 1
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
                                  'source': 'fallback', 'solve_s': round(dt, 5), 'nodes': int(nodes)})
            if mine[p]: result = 'loss'; break
            moves += 1; reveal(grid, mine, *p)
            if int((grid != -2).sum()) == rows * cols - mines: result = 'win'; break
            continue
        # exact posterior available
        pmin = min(belief.probs[q] for q in cs)
        if pmin <= 1e-9:
            zs = [q for q in cs if belief.probs[q] <= 1e-9]
            if not params.get('batch_exact', True): zs = [min(cs, key=lambda q: (belief.probs[q], q))]
            if not zs: zs = [min(cs, key=lambda q: (belief.probs[q], q))]
            batch_calls += 1; ok = True
            for q in zs:
                if grid[q] != -2: continue
                if mine[q]: ok = False; break
                reveal(grid, mine, *q); moves += 1; safe_moves += 1
            if collect:
                decisions.append({'pmin': 0.0, 'pchosen': 0.0, 'chosen': zs[0], 'kind': 'safe', 'source': 'exact_safe',
                                  'nzero': len(zs), 'solve_s': round(dt, 5), 'nodes': int(nodes)})
            if not ok: result = 'contradiction'; break
            if int((grid != -2).sum()) == rows * cols - mines: result = 'win'; break
            continue
        pt = time.perf_counter()
        p, _ = choose_guess_v11(grid, belief.probs, params, belief=belief)
        policy_time += time.perf_counter() - pt
        source = 'guess'
        pool = [q for q in cs if belief.probs[q] <= belief.probs[p] + 1e-12]
        if record_guesses:
            guess_states.append({'grid': grid.tolist(), 'proven': sorted([list(q) for q in proven]),
                                 'candidates': [[int(a), int(b)] for a, b in cs],
                                 'probs': [float(belief.probs[q]) for q in cs], 'chosen': [int(p[0]), int(p[1])],
                                 'pool_n': len(pool), 'pool_safe_n': int(sum(1 for q in pool if not mine[q])),
                                 'survived': not bool(mine[p])})
        guesses += 1; guess_ps.append(float(belief.probs[p])); guess_clicks += 1
        anymine = bool(mine[p])
        if collect:
            decisions.append({'pmin': pmin, 'pchosen': belief.probs[p], 'chosen': p, 'kind': 'fail' if anymine else 'ok',
                              'source': source, 'solve_s': round(dt, 5), 'policy_s': round(policy_time, 5), 'nodes': int(nodes),
                              'tie_n': len(pool)})
        if anymine: result = 'loss'; break
        guesses_ok += 1; reveal(grid, mine, *p); moves += 1; safe_moves += 1
        if int((grid != -2).sum()) == rows * cols - mines: result = 'win'; break
    out = {'seed': seed, 'level': level, 'result': result, 'moves': moves, 'safe_moves': safe_moves,
           'guesses': guesses, 'guesses_ok': guesses_ok, 'fallback': fallback,
           'duration': round(time.perf_counter() - t0, 3), 'solver_calls': solver_calls,
           'solver_s': round(solver_time, 4), 'solver_max_s': round(solver_max, 4),
           'solver_nodes': solver_nodes, 'policy_s': round(policy_time, 4), 'batch_calls': batch_calls,
           'guess_pmin': guess_ps if collect else None, 'guess_clicks': guess_clicks,
           'decisions': decisions if collect else None}
    if collect_states: out['snapshots'] = snapshots
    if record_guesses:
        for gs in guess_states: gs['game_result'] = result
        out['guess_states'] = guess_states
    return out
