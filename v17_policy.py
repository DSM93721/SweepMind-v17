# -*- coding: utf-8 -*-
"""SweepMind v15 policy: v14 tie logic plus anytime exact and sampled planners.

Unlike v14, the new exact planner is attempted for EVERY exact risky state whose
consistent-world count is inside the cap, not only when several actions tie at
pmin.  Its value-aware choice may therefore take a slightly higher immediate
risk when the exact continuation is better.  Beyond the cap, an exact-posterior
particle belief is solved by the same native core (sampling-based rollout).
Failures/out-of-budget cases fall through to the complete v14 policy unchanged.
"""
import numpy as np

from v14_policy import choose_guess_v14


def _attach(belief, sol):
    belief.dp_used = True
    belief.dp_value = float(sol.get("value", 0.0))
    belief.dp_nodes = int(sol.get("nodes", 0))
    belief.planner_info = sol


def _run_anytime(grid, belief, params):
    cap = int(params.get("anytime_worlds_cap", params.get("endgame_dp_max_worlds", 8192)))
    if int(belief.denom) > cap:
        return None
    from v15_planner import AnytimeEndgamePlanner
    es = AnytimeEndgamePlanner(
        belief, grid,
        time_limit=float(params.get("anytime_time", params.get("endgame_dp_time", 0.5))),
        node_limit=int(params.get("anytime_nodes", params.get("endgame_dp_nodes", 100000))),
        worlds_cap=cap,
    )
    sol = es.solve()
    if sol is None or sol.get("action") is None:
        return None
    # A budget-stopped root has only a partial/lower-bound incumbent.  By default
    # we do not commit it: safe fallback to the frozen v14 policy was better on
    # development seeds.  Setting anytime_commit_budget_incumbent=true exposes
    # the raw anytime incumbent for experiments.
    if not sol.get("exact", 0) and not params.get("anytime_commit_budget_incumbent", False):
        belief.planner_rejected = sol
        return None
    _attach(belief, sol)
    return tuple(sol["action"])


def _run_rollout(grid, belief, params, pmin):
    cap = int(params.get("anytime_worlds_cap", 8192))
    if int(belief.denom) <= cap:
        return None
    from v15_rollout import posterior_sample_solve
    sol = posterior_sample_solve(
        belief, grid,
        particles=int(params.get("rollout_particles", 128)),
        time_limit=float(params.get("rollout_time", 0.2)),
        node_limit=int(params.get("rollout_nodes", 30000)),
        seed=int(params.get("rollout_seed", 0)),
    )
    if sol is None or sol.get("action") is None:
        return None
    a = tuple(sol["action"])
    # Guard against Monte-Carlo optimism: only accept a sampled choice whose
    # exact marginal risk is within the configured tolerance of exact pmin.
    tol = float(params.get("rollout_risk_tol", 0.0))
    if float(belief.probs.get(a, 1.0)) > pmin + tol + 1e-12:
        return None
    _attach(belief, sol)
    return a


def choose_guess_v15(grid, probs, params, belief=None):
    policy = str(params.get("policy", "baseline"))
    cs = list(probs)
    p = np.fromiter((float(probs[q]) for q in cs), dtype=np.float64, count=len(cs))
    pmin = float(p.min())
    idx = np.flatnonzero(p <= pmin + 1e-12)
    if len(idx) == 0:
        return cs[int(np.argmin(p))], pmin
    base = cs[int(idx[0])] if len(idx) == 1 else None

    if params.get("anytime_dp", False) and belief is not None:
        try:
            a = _run_anytime(grid, belief, params)
            if a is not None:
                return a, pmin
        except Exception:
            if params.get("anytime_debug", False):
                raise

    if params.get("anytime_rollout", False) and belief is not None:
        try:
            a = _run_rollout(grid, belief, params, pmin)
            if a is not None:
                return a, pmin
        except Exception:
            if params.get("anytime_debug", False):
                raise

    if base is not None:
        return base, pmin
    return choose_guess_v14(grid, probs, params, belief=belief)


# Backwards-friendly short alias.
choose_guess = choose_guess_v15
choose_guess_v17 = choose_guess_v15
