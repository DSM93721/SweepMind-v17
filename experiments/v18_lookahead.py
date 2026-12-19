# -*- coding: utf-8 -*-
"""V18 v2: one-step secondary-safety lookahead (SecondarySafetyEvaluator port).

Uses BoxBelief (box-level PE, validated exact-equivalent marginals) to run the
DavidNHill default GuessMethod: for each candidate, for every possible clue value
revealed by clicking it, run a conditioned PE and accumulate
    weight = secondarySafety * (1 + PROGRESS_CONTRIBUTION * progressProb)
where secondarySafety = sum_i P(i) * blendedSafety(after i) * 50/50 influence factor.
Selection: not deferred first, then weight desc, then expected clears desc.
"""
import time
import sweep_solver as ss
from v18_boxbel import BoxBelief, BoxLimit
from v18_risk import (SELECTION_THRESHOLD1, SELECTION_THRESHOLD2, PROGRESS_CONTRIBUTION,
                      FIFTYFIFTY_INFLUENCE_SCALE, FINAL_THRESHOLD)

OFF_EDGE_TOLERENCE = 0.95

def _influenced_tiles(ltr, pe, threshold):
    """LongTermRiskHelper.getInfluencedTiles(threshold): tiles with 50/50 influence
    whose adjusted safety tally beats the cutoff."""
    if not ltr:
        return []
    cutoff = threshold * pe.total
    out = []
    inf = {}
    for p, v in ltr['influence5050s'].items():
        inf[p] = inf.get(p, 0) + v
    for p, v in ltr['influenceEnablers'].items():
        inf[p] = inf.get(p, 0) + v
    for p, v in inf.items():
        if v <= 0 or p in pe.dead:
            continue
        mine_tally = pe.tally.get(p, pe.off_edge_tally)
        safety_tally = pe.total - mine_tally + v
        if safety_tally > cutoff:
            out.append(p)
    return out

def _meets_threshold(grid, start, threshold=8):
    "SpaceCounter.meetsThreshold port: connected hidden area (hopping revealed cells)."
    seen = {start}
    stack = [start]
    while stack:
        m = stack.pop()
        for q in ss.neighbors(*m):
            v = grid[q]
            if v == -2:
                if q not in seen:
                    seen.add(q); stack.append(q)
                    if len(seen) >= threshold:
                        return True
            elif v >= 0:
                for r in ss.neighbors(*q):
                    if grid[r] == -2 and r not in seen:
                        seen.add(r); stack.append(r)
                        if len(seen) >= threshold:
                            return True
    return len(seen) >= threshold

def _off_edge_candidates(pe, grid):
    """SecondarySafetyEvaluator.evaluateOffEdgeCandidates (simplified, faithful core)."""
    off = [p for p in pe.free if grid[p] == -2]
    if len(off) < 30:
        return list(off)
    out = set()
    for U, n in pe.cons:
        for p in U:
            r, c = p
            for dr, dc in ((2, 0), (-2, 0), (0, 2), (0, -2)):
                q = (r + dr, c + dc)
                if 0 <= q[0] < grid.shape[0] and 0 <= q[1] < grid.shape[1] and grid[q] == -2 and q in pe.free:
                    out.add(q)
    for p in off:
        adj = sum(1 for q in ss.neighbors(*p) if grid[q] == -2)
        if 1 < adj < 4:
            out.add(p)
    return list(out)

def _hotspot_safety(ltr, pe, loc):
    s = 1.0
    for h, t1, t2 in ltr.get('hotspots', ()):
        if loc is None or (loc != h and loc != t1 and loc != t2):
            s *= (1.0 + (1.0 - pe.get_safety(h))) * 0.5
    return s

def _is_hotspot_tile(ltr, loc):
    for h, t1, t2 in ltr.get('hotspots', ()):
        if loc in (h, t1, t2):
            return True
    return False

def evaluate_tile(grid, pe, ltr, x, base_hs, params=None, deadline=None, link_clears=None):
    """Port of doFullEvaluateTile. Returns dict or None on failure."""
    total = pe.total
    safety = pe.get_safety(x)
    mine_tally = pe.tally.get(x, pe.off_edge_tally)
    safety_tally = total - mine_tally
    no_inf = params.get('v18_la_no_influence', False)
    if no_inf or not ltr:
        fifty_inf = 1.0
        hot_tile = False
    else:
        influence = ltr['influence5050s'].get(x, 0) + ltr['influenceEnablers'].get(x, 0)
        influence = min(influence, min(mine_tally, safety_tally))
        fifty_inf = ((safety_tally + FIFTYFIFTY_INFLUENCE_SCALE * influence) / safety_tally
                     if safety_tally > 0 else 1.0)
        hot_tile = _is_hotspot_tile(ltr, x)
    prune_fif = (1.0 if hot_tile else fifty_inf) / base_hs
    hidden_nb = [q for q in ss.neighbors(*x) if grid[q] == -2]
    min_mines = sum(1 for q in hidden_nb if q in pe.proven)
    max_mines = min_mines + sum(1 for q in hidden_nb if q not in pe.proven)
    secondary = 0.0; progress = 0.0; clears_exp = 0.0; valid = 0
    max_value = 0.0
    for i in range(min_mines, max_mines + 1):
        if deadline is not None and time.monotonic() > deadline:
            break
        try:
            counter = pe.clear_with_value_fast(x, i)
        except (BoxLimit, ValueError):
            continue
        sol = counter.total
        if sol == 0:
            continue
        valid += 1
        prob = sol / total
        hs = 1.0 if (no_inf or not ltr) else _hotspot_safety(ltr, counter, x)
        new_fif = (1.0 if hot_tile else fifty_inf) * hs / base_hs
        clears = counter.living_clear_count
        secondary += prob * counter.blended * new_fif
        if link_clears is not None and clears > link_clears:
            progress += prob
        clears_exp += clears * prob
        max_value = max(max_value, prob)
    weight = secondary * (1.0 + PROGRESS_CONTRIBUTION * progress)
    return {'cell': x, 'safety': safety, 'weight': weight, 'clears': clears_exp,
            'valid': valid, 'defer': valid == 1, 'max_value': max_value}

def choose_v18_lookahead(grid, pe, ltr, params, deadline=None):
    """Full cascade (Solver.java guess path): pseudos -> candidates + influenced +
    off-edge -> secondary-safety evaluation -> best weight. Returns (cell, meta)."""
    t0 = time.perf_counter()
    base_hs = _hotspot_safety(ltr, pe, None) if ltr else 1.0
    pseudos = list(dict.fromkeys(ltr.get('pseudos', []))) if ltr else []
    if pseudos:
        cands = pseudos
        source = 'pseudos'
    else:
        cands = None
        # Solver.java: when the LTR sweep finds no pseudo, try the extended PseudoHelper.
        if params.get('v18_pseudo', False):
            try:
                from v18_pseudo import find_pseudo_5050
                extra = set(pe.mines)
                cands = find_pseudo_5050(grid, pe.cons, pe.proven, pe.dead, pe=pe, extra=extra)
                if cands:
                    pseudos = cands
            except Exception:
                cands = None
            if cands:
                source = 'pseudo_helper'
            else:
                cands = None
        if cands is None:
            cands = [c for _, _, c in pe.best_candidates(SELECTION_THRESHOLD1, SELECTION_THRESHOLD2, True)]
            if ltr:
                thr = pe.best_living_safety - SELECTION_THRESHOLD1
                for p in _influenced_tiles(ltr, pe, thr):
                    if p not in cands:
                        cands.append(p)
            if pe.off_edge_safety > pe.best_safety * OFF_EDGE_TOLERENCE and not pe.found_certainty:
                for p in _off_edge_candidates(pe, grid):
                    if p not in cands:
                        cands.append(p)
            source = 'candidates'
    if not cands:
        return None, {'v18_lookahead': True, 'v18_la_source': source, 'v18_la_n': 0}
    # v18_la_window: restrict to the pmin window (ties) - the counterfactual analysis
    # showed nearly all recoverable losses sit on exact pmin ties.
    win = params.get('v18_la_window')
    if win is not None:
        win = float(win)
        pmin = min(1.0 - pe.get_safety(x) for x in cands)
        cands = [x for x in cands if 1.0 - pe.get_safety(x) <= pmin + win + 1e-12]
    cap = int(params.get('v18_la_candidates', 30))
    if source != 'pseudos' and params.get('v18_la_space', True):
        not_deferred = [x for x in cands if _meets_threshold(grid, x, 8)]
        if not_deferred:
            cands = not_deferred
    if len(cands) > cap:
        cands = cands[:cap]
    link_clears = pe.living_clear_count
    budget = float(params.get('v18_la_budget', 6.0))
    per = budget / max(1, len(cands))
    results = []
    for x in cands:
        if deadline is not None and time.monotonic() > deadline:
            break
        r = evaluate_tile(grid, pe, ltr, x, base_hs, params=params,
                          deadline=time.monotonic() + min(per, 2.0), link_clears=link_clears)
        if r is not None:
            results.append(r)
    if not results:
        return None, {'v18_lookahead': True, 'v18_la_source': source, 'v18_la_n': 0}
    results.sort(key=lambda r: (r['defer'], -r['weight'], -r['clears'],
                                -r['safety'], r['cell'][0], r['cell'][1]))
    best = results[0]
    meta = {'v18_lookahead': True, 'v18_la_source': source, 'v18_la_n': len(results),
            'v18_la_cands': len(cands), 'v18_la_weight': round(best['weight'], 6),
            'v18_la_s': round(time.perf_counter() - t0, 4)}
    if params.get('v18_collect', False):
        meta['v18_weights'] = {r['cell']: r['weight'] for r in results}
    return best['cell'], meta
