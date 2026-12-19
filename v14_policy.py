# -*- coding: utf-8 -*-
"""SweepMind v14 policies: exact-pmin ties broken by one-click lookahead.

All new scores compare only candidates that already attain the exact minimum
mine probability.  The immediate hazard pchosen==pmin is therefore unchanged.
The lookahead uses only the observed board and ExactBelief posterior; no mine
layout enters the decision.
"""
import math,time
import numpy as np
import sweep_solver as ss
from v13_policy import choose_guess_v13
from v11_policy import choose_guess_v11

def _zero_neighbor_count(grid,q):
    return sum(1 for y in ss.neighbors(*q) if grid[y]==-2)

def lookahead_scores(grid, belief, cells, mode="any"):
    """For each tied candidate compute E[f(next-closure safe set)|safe].

    For a revealed nonzero clue, add the clue to a copy of the board and run
    the inherited local/subset/global closure.  For a zero clue, ss.logic_state
    deliberately ignores zeros (they are normally auto-revealed); we account
    for its guaranteed safe neighbour frontier directly.  This is a cheap
    one-click lookahead, not a full board rollout.
    """
    out = []
    for q in cells:
        cd = belief.clue_distribution(q)
        known = int(cd.get("known_nb", 0))
        anyv = cntv = logv = 0.0
        for kv, pr in enumerate(cd["probs"]):
            if pr <= 1e-14: continue
            v = int(kv) + known
            if v == 0:
                n = _zero_neighbor_count(grid, q)
                # a zero also opens at least its own neighbours and keeps the game alive
                anyv += pr * 1.0; cntv += pr * n; logv += pr * math.log1p(n)
                continue
            g2 = grid.copy(); g2[q] = v
            safe, proven, cons = ss.logic_state(g2)
            if isinstance(cons, str): continue
            n = len(safe)
            if n: anyv += pr; cntv += pr * n; logv += pr * math.log1p(n)
        if mode == "any": s = anyv
        elif mode == "count": s = cntv
        elif mode == "log": s = logv
        elif mode == "blend": s = anyv + 0.01 * logv
        else: raise ValueError("unknown lookahead mode " + str(mode))
        out.append(s)
    return np.asarray(out, dtype=np.float64)

def _free_route_score(route, grid, cells, belief):
    """Tie-only score for routed rules.  Return None means keep baseline."""
    if route == "zexact":
        return np.array([float(belief.zero_prob_given_safe(q)) for q in cells], dtype=np.float64)
    if route in ("lowdeg", "highdeg"):
        d = np.array([sum(1 for y in ss.neighbors(*q) if grid[y] == -2) for q in cells], dtype=np.float64)
        return -d if route == "lowdeg" else d
    if route == "corner":
        R, C = ss.ROWS, ss.COLS
        score = np.array([-((q[0] == 0 or q[0] == R - 1) + (q[1] == 0 or q[1] == C - 1)) for q in cells], dtype=np.float64)
        return score
    if route == "entropy":
        return np.array([float(belief.clue_distribution(q)["entropy"]) for q in cells], dtype=np.float64)
    if route == "zexact_entropy":
        z = np.array([float(belief.zero_prob_given_safe(q)) for q in cells], dtype=np.float64)
        e = np.array([float(belief.clue_distribution(q)["entropy"]) for q in cells], dtype=np.float64)
        return z + 1e-6 * e
    return None

def choose_guess_v14(grid, probs, params, belief=None):
    policy = str(params.get("policy", "baseline"))
    cs = list(probs)
    p = np.fromiter((float(probs[q]) for q in cs), dtype=np.float64, count=len(cs))
    pmin = float(p.min())
    idx = np.flatnonzero(p <= pmin + 1e-12)
    if len(idx) <= 1: return cs[int(idx[0])], pmin
    cells = [cs[int(i)] for i in idx]

    # v14 exact small-world endgame planner.  Only entered when the complete
    # consistent-world posterior is small enough to enumerate exhaustively.
    if params.get("endgame_dp", False) and belief is not None:
        try:
            cap = int(params.get("endgame_dp_max_worlds", 64))
            if int(belief.denom) <= cap:
                from v14_endgame import EndgameSolver, BudgetExceeded
                es = EndgameSolver(belief, grid, time_limit=float(params.get("endgame_dp_time", 0.35)), node_limit=int(params.get("endgame_dp_nodes", 30000)), worlds_cap=cap)
                sol = es.solve()
                if sol is not None:
                    belief.dp_used = True; belief.dp_value = float(sol["value"]); belief.dp_nodes = int(sol["nodes"])
                    return sol["action"], pmin
        except Exception:
            # Any cap/timeout/exception means the proven safe policy path remains available.
            pass

    # Routed tie policies: choose a tie-breaking rule only in the named tie class.
    # 'free' means every tied cell is outside the active constraint hypergraph;
    # 'frontier' means every tied cell is a constraint variable; 'mixed' otherwise.
    if policy.startswith("route_"):
        if belief is None: raise ValueError(policy + " requires ExactBelief")
        free = set(belief.free_set)
        tied_free = [q for q in cells if q in free]
        if len(tied_free) == len(cells): cls = "free"
        elif len(tied_free) == 0: cls = "frontier"
        else: cls = "mixed"
        route = params.get("free_tie_policy" if cls == "free" else "frontier_tie_policy" if cls == "frontier" else "mixed_tie_policy", "baseline")
        if route == "baseline": return choose_guess_v13(grid, probs, {**params, "policy": "baseline"}, belief=belief)
        if route == "zexact": return choose_guess_v11(grid, probs, {"policy": "tie_zexact"}, belief=belief)
        score = _free_route_score(route, grid, cells, belief)
        if score is None: return choose_guess_v13(grid, probs, {**params, "policy": "baseline"}, belief=belief)
        k = int(np.argmax(score - 1e-12 * np.arange(len(idx))))
        return cells[k], pmin

    if not (policy.startswith("look1_") or policy.startswith("look2_")):
        return choose_guess_v13(grid, probs, params, belief=belief)
    if belief is None: raise ValueError(policy + " requires ExactBelief")
    if len(idx) <= 1: return cs[int(idx[0])], pmin
    # Lookahead is a frontier-tie idea.  On off-frontier free-cell ties it is
    # routed separately (params['free_tie_policy']); default baseline.
    free = set(getattr(belief, 'free_set', ()))
    if all(q in free for q in cells) and params.get("free_tie_policy", "baseline") != "look":
        route = params.get("free_tie_policy", "baseline")
        if route == "baseline": return choose_guess_v13(grid, probs, {**params, "policy": "baseline"}, belief=belief)
        if route == "zexact": return choose_guess_v11(grid, probs, {"policy": "tie_zexact"}, belief=belief)
        score = _free_route_score(route, grid, cells, belief)
        if score is not None:
            k = int(np.argmax(score - 1e-12 * np.arange(len(idx))))
            return cells[k], pmin
    # cap work: evaluate at most K candidates; if tied pool is larger, use first K
    # in the inherited row-major order. Documented and fixed before holdout.
    K = int(params.get("look_topk", 24))
    ev_idx = idx[:K] if len(idx) > K else idx
    ev_cells = [cs[int(i)] for i in ev_idx]
    if policy.startswith("look2_"):
        score = secondary_scores(grid, belief, ev_cells, params)
    else:
        mode = policy.split("_", 1)[1]
        score = lookahead_scores(grid, belief, ev_cells, mode)
    k = int(np.argmax(score - 1e-12 * np.arange(len(ev_idx))))
    return cs[int(ev_idx[k])], pmin

def secondary_scores(grid, belief, cells, params):
    """One-move exact secondary safety for tied candidates.

    For each possible clue value after q is safe, reveal only that clue (for a
    nonzero value), rebuild the exact posterior and take the smallest remaining
    mine probability at the next decision.  This estimates the chance that the
    *next* required click survives.  A zero clue is recorded as certain next
    survival (it opens a guaranteed safe frontier) -- a documented optimistic
    approximation because its cascade clues are not enumerated here.
    """
    limit = int(params.get("look2_limit", 200000))
    tb = float(params.get("look2_budget", 0.15))
    zero_value = float(params.get("look2_zero_value", 1.0))
    out = []
    for q in cells:
        cd = belief.clue_distribution(q); known = int(cd.get("known_nb", 0))
        score = 0.0; norm = 0.0
        for kv, pr in enumerate(cd["probs"]):
            if pr <= 1e-12: continue
            total = int(kv) + known
            if total == 0:
                score += pr * zero_value; norm += pr; continue
            g2 = grid.copy(); g2[q] = total
            safe2, proven2, cons2 = ss.logic_state(g2)
            if isinstance(cons2, str): continue
            if safe2:
                ns = 1.0
            else:
                cs2 = ss.candidates(g2, proven2)
                if not cs2: ns = 1.0
                else:
                    try:
                        eb2 = ExactBelief(g2, proven2, limit=limit, deadline=time.monotonic() + tb)
                        pm2 = min(float(eb2.probs[z]) for z in cs2)
                        ns = 1.0 - pm2
                    except Exception:
                        # Neutral fallback: no evidence of an improved next click.
                        pm0 = min(float(belief.probs[z]) for z in belief.candidates)
                        ns = 1.0 - pm0
            score += pr * ns; norm += pr
        out.append(score / norm if norm > 0 else 0.0)
    return np.asarray(out, dtype=np.float64)
