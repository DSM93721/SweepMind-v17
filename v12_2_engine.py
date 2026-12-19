"""SweepMind v12.1 virtual engine: evidence-clamped Schrodinger cloud + learned calibrated intuition.

Exact posterior within the short budget still uses v11 tie_zdeg.  On timeout the raw field
is calibrated by the learned IntuitionCalibrator; obvious-mine cells (calibrated prob above
threshold) are pinned out of latent uncertainty and out of the action set, the ghost cloud is
rebuilt with those hard clampings, and the click minimises the learned probability.
"""
import time, numpy as np
import sweep_solver as ss
from v11_belief import ExactBelief
from v11_policy import choose_guess_v11
from v12_latent import make_cloud, select_intuition
from v12_1_calibrator import calibrated_decision
from v6_engine import (LEVELS, FIRST, reveal, board_from_seed, order_safe)
from v9_engine import get_nets


def play_one(seed, params=None, collect=False, collect_states=False, record_guesses=False, initial_state=None):
    params = params or {}
    level = params.get('level', 'expert'); rows, cols, mines = LEVELS[level]; ss.set_spec(rows, cols, mines)
    params.setdefault('mode', 'baseline'); params.setdefault('time_budget', 0.5); params.setdefault('policy', 'tie_zdeg')
    params.setdefault('fallback_policy', 'cloud')
    if initial_state is None: grid, mine = board_from_seed(seed, params)
    else:
        grid = np.array(initial_state[0], dtype=np.int8, copy=True); mine = np.array(initial_state[1], dtype=bool, copy=True)
    moves = 1; safe_moves = 0; guesses = 0; guesses_ok = 0; fallback = 0
    decisions = []; snapshots = []; guess_states = []
    t0 = time.perf_counter(); budget = float(params.get('time_budget', 0.5))
    solver_calls = 0; solver_time = 0.0; solver_max = 0.0; solver_nodes = 0
    policy_time = 0.0; intuition_calls = 0; intuition_time = 0.0; escalated_count = 0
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
        solver_calls += 1; st = time.perf_counter(); belief = None; probs = None; nodes = -1
        try:
            belief = ExactBelief(grid, proven, limit=int(params.get('exact_limit', 400000)),
                                 deadline=time.monotonic() + budget)
            probs = belief.probs; nodes = belief.nodes
        except Exception:
            belief = None; probs = None; nodes = -1
        dt = time.perf_counter() - st; solver_time += dt; solver_max = max(solver_max, dt); solver_nodes += max(0, nodes)
        if probs is None:
            # System-1 intuition: clarify with learned calibrated p_hat first.
            forced_mines = 0; forced_safe = 0; p_hat = None
            pt = time.perf_counter()
            if params.get('fallback_policy', 'cloud') == 'sweep_argmin':
                nets = get_nets(params.get('intuition_paths', params.get('fallback_paths'))); pr = sum(n.predict_proba(grid, cs, tta=False) for n in nets) / len(nets)
                k = int(np.argmax(1 - pr)); p = cs[k]; pest = float(pr[k]); source = 'fallback'; cloud_n = 0; eligible = 0
                cloud = None; q = None
            else:
                cloud0, q0, field = make_cloud(grid, proven, cs, params, belief=None)
                if params.get('fallback_policy', 'calibrated') == 'cloud_raw':
                    p, pest, eligible = select_intuition(grid, q0, cloud0, params); cloud = cloud0
                else:
                    p, pest, eligible, forced_mines, forced_safe, cloud, q_final, p_hat = calibrated_decision(grid, proven, cons, cs, q0, cloud0, params)
                source = 'latent_intuition'; cloud_n = cloud.n
            itime = time.perf_counter() - pt; policy_time += itime; intuition_time += itime
            # v12.2 from JS minesweeper / GCP feedback: only use the fast-approximation click
            # when the learned probabilities are confident; otherwise invest an extended exact
            # probability search instead of gambling on an ambiguous fast field.
            confident = False
            if p_hat is not None:
                ps = np.sort(p_hat); pbest = float(ps[0]); gap = float(ps[1]-ps[0]) if len(ps)>1 else 1.0
                confident = (pbest <= float(params.get('fast_accept_p', 0.10))) or (pbest <= float(params.get('fast_accept_high_p', 0.25)) and gap >= float(params.get('fast_accept_gap', 0.10)))
            ext = float(params.get('extended_budget', 0.0))
            if (not confident) and ext > budget:
                escalated_count += 1; st2 = time.perf_counter()
                try:
                    belief = ExactBelief(grid, proven, limit=int(params.get('exact_limit', 400000)), deadline=time.monotonic() + ext)
                    probs = belief.probs; nodes = belief.nodes
                except Exception:
                    belief = None; probs = None
                dt2 = time.perf_counter() - st2; solver_time += dt2; solver_max = max(solver_max, dt2); solver_nodes += max(0, nodes)
            if probs is None:
                fallback += 1; intuition_calls += 1
                guesses += 1; guess_ps.append(float(pest)); guess_clicks += 1; anymine = bool(mine[p])
                if record_guesses:
                    guess_states.append({'grid': grid.tolist(), 'proven': sorted([list(q2) for q2 in proven]),
                                         'candidates': [[int(a), int(b)] for a, b in cs], 'probs': None,
                                         'chosen': [int(p[0]), int(p[1])], 'pool_n': 0, 'pool_safe_n': 0,
                                         'survived': not anymine, 'source': source, 'p_est': float(pest), 'cloud_n': int(cloud_n)})
                if collect:
                    decisions.append({'source': source, 'chosen': p, 'kind': 'fail' if anymine else 'ok', 'pest': round(pest, 6),
                                      'solve_s': round(dt, 5), 'policy_s': round(itime, 5), 'exact_ok': False,
                                      'cloud_n': int(cloud_n), 'eligible': int(eligible), 'nodes': int(nodes),
                                      'forced_mines': int(forced_mines), 'forced_safe': int(forced_safe), 'escalated': False})
                if anymine: result = 'loss'; break
                guesses_ok += 1; reveal(grid, mine, *p); moves += 1; safe_moves += 1
                if int((grid != -2).sum()) == rows * cols - mines: result = 'win'; break
                continue
            # escalated exact solve succeeded: fall through to the exact path below
        # exact posterior available within the short budget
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
                                  'nzero': len(zs), 'solve_s': round(dt, 5), 'nodes': int(nodes), 'exact_ok': True})
            if not ok: result = 'contradiction'; break
            if int((grid != -2).sum()) == rows * cols - mines: result = 'win'; break
            continue
        pt = time.perf_counter(); p, _ = choose_guess_v11(grid, belief.probs, params, belief=belief); ptime = time.perf_counter() - pt; policy_time += ptime
        source = 'guess'; guesses += 1; guess_ps.append(float(belief.probs[p])); guess_clicks += 1; anymine = bool(mine[p])
        pool = [q for q in cs if belief.probs[q] <= belief.probs[p] + 1e-12]
        if record_guesses:
            guess_states.append({'grid': grid.tolist(), 'proven': sorted([list(q2) for q2 in proven]),
                                 'candidates': [[int(a), int(b)] for a, b in cs],
                                 'probs': [float(belief.probs[q]) for q in cs], 'chosen': [int(p[0]), int(p[1])],
                                 'pool_n': len(pool), 'pool_safe_n': int(sum(1 for q in pool if not mine[q])),
                                 'survived': not anymine, 'source': source, 'p_est': float(belief.probs[p]), 'cloud_n': 0})
        if collect:
            decisions.append({'pmin': pmin, 'pchosen': float(belief.probs[p]), 'chosen': p, 'kind': 'fail' if anymine else 'ok',
                              'source': source, 'solve_s': round(dt, 5), 'policy_s': round(ptime, 5),
                              'nodes': int(nodes), 'tie_n': len(pool), 'exact_ok': True})
        if anymine: result = 'loss'; break
        guesses_ok += 1; reveal(grid, mine, *p); moves += 1; safe_moves += 1
        if int((grid != -2).sum()) == rows * cols - mines: result = 'win'; break
    out = {'seed': seed, 'level': level, 'result': result, 'moves': moves, 'safe_moves': safe_moves,
           'guesses': guesses, 'guesses_ok': guesses_ok, 'fallback': fallback, 'intuition_calls': intuition_calls, 'escalated': escalated_count,
           'duration': round(time.perf_counter() - t0, 3), 'solver_calls': solver_calls,
           'solver_s': round(solver_time, 4), 'solver_max_s': round(solver_max, 4), 'solver_nodes': solver_nodes,
           'policy_s': round(policy_time, 4), 'intuition_s': round(intuition_time, 4), 'batch_calls': batch_calls,
           'guess_pmin': guess_ps if collect else None, 'guess_clicks': guess_clicks,
           'decisions': decisions if collect else None}
    if record_guesses:
        for gs in guess_states: gs['game_result'] = result
        out['guess_states'] = guess_states
    return out
