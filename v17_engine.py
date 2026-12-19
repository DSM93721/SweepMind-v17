# -*- coding: utf-8 -*-
"""SweepMind v13 virtual engine.

Starts from the frozen v12.4 adaptive exact/calibrated controller and adds an
exact-pmin tie-policy research hook and richer per-decision telemetry.  Spec,
board generation, reveal semantics and the proof-carrying exact solver are
inherited unchanged.
"""
import time, numpy as np
import sweep_solver as ss
from v11_belief import ExactBelief
from v11_policy import choose_guess_v11
from v17_policy import choose_guess_v17 as choose_guess_v15
from v12_latent import make_cloud, select_intuition
from v12_1_calibrator import calibrated_decision
from v12_4_pace import classify_race, choose_rush_exact
from v6_engine import (LEVELS, FIRST, reveal, board_from_seed, order_safe)
from v9_engine import get_nets

def play_one(seed, params=None, collect=False, collect_states=False, record_guesses=False, initial_state=None):
    params = params or {}
    level = params.get('level', 'expert'); rows, cols, mines = LEVELS[level]; ss.set_spec(rows, cols, mines)
    params.setdefault('mode', 'baseline'); params.setdefault('time_budget', 1.0); params.setdefault('policy', 'tie_zdeg')
    params.setdefault('fallback_policy', 'calibrated')
    if initial_state is None: grid, mine = board_from_seed(seed, params)
    else:
        grid = np.array(initial_state[0], dtype=np.int8, copy=True); mine = np.array(initial_state[1], dtype=bool, copy=True)
    moves = 1; safe_moves = 0; guesses = 0; guesses_ok = 0; fallback = 0
    decisions = []; snapshots = []; guess_states = []
    t0 = time.perf_counter(); base_budget = float(params.get('time_budget', 1.0))
    solver_calls = 0; solver_time = 0.0; solver_max = 0.0; solver_nodes = 0
    policy_time = 0.0; intuition_calls = 0; intuition_time = 0.0; escalated_count = 0
    race_mode = None; race_info = {}; race_games = 0; rush_guesses = 0; rush_intuition = 0
    batch_calls = 0; guess_ps = []; result = 'unknown'; guess_clicks = 0; dp_calls=0
    planner_calls = 0; planner_exact = 0; planner_budget = 0; planner_time = 0.0; rollout_calls = 0; rollout_sampled_exact = 0; rollout_budget = 0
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
        attempt_budget = float(params.get('rush_fast_budget', 0.30)) if race_mode else base_budget
        try:
            belief = ExactBelief(grid, proven, limit=int(params.get('exact_limit', 400000)), deadline=time.monotonic() + attempt_budget)
            probs = belief.probs; nodes = belief.nodes
        except Exception:
            belief = None; probs = None; nodes = -1
        dt = time.perf_counter() - st; solver_time += dt; solver_max = max(solver_max, dt); solver_nodes += max(0, nodes)
        # Once per game, at the first risky exact state, classify speedrun-ability from posterior 3BV.
        if probs is not None and race_mode is None and params.get('pace_enabled', False):
            if min(belief.probs[q] for q in cs) > 1e-9:
                race_mode, race_info = classify_race(level, belief, time.perf_counter() - t0, params)
                if race_mode: race_games += 1
        if probs is None:
            forced_mines = 0; forced_safe = 0; p_hat = None
            pt = time.perf_counter()
            if params.get('fallback_policy', 'cloud') == 'sweep_argmin':
                nets = get_nets(params.get('intuition_paths', params.get('fallback_paths'))); pr = sum(n.predict_proba(grid, cs, tta=False) for n in nets) / len(nets)
                k = int(np.argmax(1 - pr)); p = cs[k]; pest = float(pr[k]); source = 'fallback'; cloud_n = 0; eligible = 0; cloud = None
            else:
                cloud0, q0, field = make_cloud(grid, proven, cs, params, belief=None)
                if params.get('fallback_policy', 'calibrated') == 'cloud_raw':
                    p, pest, eligible = select_intuition(grid, q0, cloud0, params); cloud = cloud0
                else:
                    p, pest, eligible, forced_mines, forced_safe, cloud, q_final, p_hat = calibrated_decision(grid, proven, cons, cs, q0, cloud0, params)
                source = 'latent_intuition'; cloud_n = cloud.n
            itime = time.perf_counter() - pt; policy_time += itime; intuition_time += itime
            confident = False
            if p_hat is not None:
                ps = np.sort(p_hat); pbest = float(ps[0]); gap = float(ps[1]-ps[0]) if len(ps)>1 else 1.0
                confident = (pbest <= float(params.get('fast_accept_p', 0.12))) or (pbest <= float(params.get('fast_accept_high_p', 0.30)) and gap >= float(params.get('fast_accept_gap', 0.08)))
            # Rush mode: accept the calibrated fast click immediately (no extended exact wait).
            ext = 0.0 if race_mode else float(params.get('extended_budget', 0.0))
            if (not race_mode) and ext > 0:  # V17: always escalate after exact-solve failure (gate-off)
                escalated_count += 1; st2 = time.perf_counter()
                try:
                    belief = ExactBelief(grid, proven, limit=int(params.get('exact_limit', 400000)), deadline=time.monotonic() + ext)
                    probs = belief.probs; nodes = belief.nodes
                except Exception:
                    belief = None; probs = None
                dt2 = time.perf_counter() - st2; solver_time += dt2; solver_max = max(solver_max, dt2); solver_nodes += max(0, nodes)
            if probs is None:
                fallback += 1; intuition_calls += 1
                if race_mode: rush_intuition += 1
                guesses += 1; guess_ps.append(float(pest)); guess_clicks += 1; anymine = bool(mine[p])
                if record_guesses:
                    guess_states.append({'grid': grid.tolist(), 'proven': sorted([list(q2) for q2 in proven]), 'candidates': [[int(a),int(b)] for a,b in cs], 'probs': None,
                                         'chosen': [int(p[0]),int(p[1])], 'pool_n': 0, 'pool_safe_n': 0, 'survived': not anymine, 'source': source, 'p_est': float(pest), 'cloud_n': int(cloud_n)})
                if collect:
                    decisions.append({'source': source, 'chosen': p, 'kind': 'fail' if anymine else 'ok', 'pest': round(pest, 6), 'solve_s': round(dt, 5), 'policy_s': round(itime, 5), 'exact_ok': False, 'cloud_n': int(cloud_n), 'eligible': int(eligible), 'nodes': int(nodes), 'forced_mines': int(forced_mines), 'forced_safe': int(forced_safe), 'escalated': False, 'race_mode': race_mode, 'race_info': race_info})
                if anymine: result = 'loss'; break
                guesses_ok += 1; reveal(grid, mine, *p); moves += 1; safe_moves += 1
                if int((grid != -2).sum()) == rows * cols - mines: result = 'win'; break
                continue
        # exact posterior available
        pmin = min(belief.probs[q] for q in cs)
        if pmin <= 1e-9:
            zs = [q for q in cs if belief.probs[q] <= 1e-9]
            batch_calls += 1; ok = True
            for q in zs:
                if grid[q] != -2: continue
                if mine[q]: ok = False; break
                reveal(grid, mine, *q); moves += 1; safe_moves += 1
            if collect:
                decisions.append({'pmin': 0.0, 'pchosen': 0.0, 'chosen': zs[0], 'kind': 'safe', 'source': 'exact_safe', 'nzero': len(zs), 'solve_s': round(dt, 5), 'nodes': int(nodes), 'exact_ok': True, 'race_mode': race_mode})
            if not ok: result = 'contradiction'; break
            if int((grid != -2).sum()) == rows * cols - mines: result = 'win'; break
            continue
        pt = time.perf_counter()
        if race_mode and float(params.get('rush_risk_window', 0.02)) > 0:
            p = choose_rush_exact(grid, belief, cs, pmin, params); rush_guesses += 1
        else:
            p, _ = choose_guess_v15(grid, belief.probs, params, belief=belief)
            _pin = getattr(belief, 'planner_info', None)
            if _pin is not None:
                planner_calls += 1
                planner_time += float(_pin.get('elapsed_ms', 0.0)) / 1000.0
                if _pin.get('backend') == 'posterior_sampling':
                    rollout_calls += 1
                    rollout_sampled_exact += int(bool(_pin.get('exact', 0)))
                    rollout_budget += int(int(_pin.get('status', 0)) == 1)
                else:
                    planner_exact += int(bool(_pin.get('exact', 0)))
                    planner_budget += int(int(_pin.get('status', 0)) == 1)
            dp_calls += int(bool(getattr(belief,'dp_used',False)))
        ptime = time.perf_counter() - pt; policy_time += ptime
        source = 'guess'; guesses += 1; guess_ps.append(float(belief.probs[p])); guess_clicks += 1; anymine = bool(mine[p])
        pool = [q for q in cs if belief.probs[q] <= belief.probs[p] + 1e-12]
        if record_guesses:
            guess_states.append({'grid': grid.tolist(), 'proven': sorted([list(q2) for q2 in proven]), 'candidates': [[int(a),int(b)] for a,b in cs], 'probs': [float(belief.probs[q]) for q in cs], 'chosen': [int(p[0]),int(p[1])], 'pool_n': len(pool), 'pool_safe_n': int(sum(1 for q in pool if not mine[q])), 'survived': not anymine, 'source': source, 'p_est': float(belief.probs[p]), 'cloud_n': 0, 'denom': int(belief.denom), 'used_n': len(belief.used), 'free_n': int(belief.f0), 'hidden_n': int((grid==-2).sum()), 'dp_used': bool(getattr(belief,'dp_used',False)), 'dp_value': getattr(belief,'dp_value',None), 'dp_nodes': getattr(belief,'dp_nodes',None), 'planner_exact': (bool(getattr(belief,'planner_info',{}).get('exact',0)) if getattr(belief,'planner_info',None) else None), 'planner_status': (getattr(belief,'planner_info',{}).get('status') if getattr(belief,'planner_info',None) else None)})
        if collect:
            decisions.append({'pmin': pmin, 'pchosen': float(belief.probs[p]), 'chosen': p, 'kind': 'fail' if anymine else 'ok', 'source': source, 'policy': str(params.get('policy', 'tie_zdeg')), 'solve_s': round(dt, 5), 'policy_s': round(ptime, 5), 'nodes': int(nodes), 'tie_n': len(pool), 'exact_ok': True, 'race_mode': race_mode, 'race_info': race_info, 'dp_used': bool(getattr(belief,'dp_used',False)), 'dp_value': getattr(belief,'dp_value',None), 'planner_backend': (getattr(belief,'planner_info',{}).get('backend') if getattr(belief,'planner_info',None) else None), 'planner_exact': (bool(getattr(belief,'planner_info',{}).get('exact',0)) if getattr(belief,'planner_info',None) else None), 'planner_status': (getattr(belief,'planner_info',{}).get('status') if getattr(belief,'planner_info',None) else None), 'planner_safe_prob': (getattr(belief,'planner_info',{}).get('safe_prob') if getattr(belief,'planner_info',None) else None)})
        if anymine: result = 'loss'; break
        guesses_ok += 1; reveal(grid, mine, *p); moves += 1; safe_moves += 1
        if int((grid != -2).sum()) == rows * cols - mines: result = 'win'; break
    out = {'schema': 'v14_result/1', 'seed': seed, 'level': level, 'policy': str(params.get('policy', 'tie_zdeg')), 'first': list(params.get('first', FIRST[level])), 'result': result, 'moves': moves, 'safe_moves': safe_moves, 'guesses': guesses, 'guesses_ok': guesses_ok,
           'fallback': fallback, 'intuition_calls': intuition_calls, 'escalated': escalated_count, 'race_mode': race_mode, 'race_games': race_games,
           'rush_guesses': rush_guesses, 'rush_intuition': rush_intuition, 'race_info': race_info,
           'duration': round(time.perf_counter()-t0, 3), 'solver_calls': solver_calls, 'solver_s': round(solver_time, 4), 'solver_max_s': round(solver_max, 4),
           'solver_nodes': solver_nodes, 'policy_s': round(policy_time, 4), 'intuition_s': round(intuition_time, 4), 'batch_calls': batch_calls, 'dp_used_count': dp_calls, 'planner_calls': planner_calls, 'planner_exact': planner_exact, 'planner_budget': planner_budget, 'planner_time': round(planner_time, 4), 'rollout_calls': rollout_calls, 'rollout_sampled_exact': rollout_sampled_exact, 'rollout_budget': rollout_budget,
           'guess_pmin': guess_ps if collect else None, 'guess_clicks': guess_clicks, 'decisions': decisions if collect else None}
    if record_guesses:
        for gs in guess_states: gs['game_result'] = result
        out['guess_states'] = guess_states
    return out
