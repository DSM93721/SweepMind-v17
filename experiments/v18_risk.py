# -*- coding: utf-8 -*-
"""V18: faithful port of DavidNHill's 50/50 + long-term-risk machinery.

Reference sources (ref_davidnhill/): FiftyFiftyHelper.java, LongTermRiskHelper.java,
ProbabilityEngineFast.java, SecondarySafetyEvaluator.java, Solver.java.

Components (all parameter-gated, default off):
  1. box-level probability lines per component  -> dead-location detection (PE deadLocations)
  2. unavoidable 50/50 detection (FiftyFiftyHelper port: links + chaining + preferLiving)
  3. 2-tile / 2x2-box 50/50 influence (LongTermRiskHelper port) using exact conditional
     world counts derived from ExactBelief
  4. v18 guess re-ranking: within the pmin window prefer pseudos, boost 50/50-influenced
     (living) tiles, defer dead tiles.
"""
import math, time
import sweep_solver as ss

# --- DavidNHill constants (SolverSettings / SecondarySafetyEvaluator) ---
SELECTION_THRESHOLD1 = 0.10   # safety threshold from best living safety
SELECTION_THRESHOLD2 = 0.20
WEIGHT1, WEIGHT2 = 4, 1       # blended safety weights
PROGRESS_CONTRIBUTION = 0.001
FIFTYFIFTY_INFLUENCE_SCALE = 0.9
FINAL_THRESHOLD = 0.025       # store influence only above this ratio
CORRECT_THRESHOLD = 0.000
HOTSPOT_ENABLER_SAFETY = 0.9
MIN_HOTSPOT_SAFETY_KEEP = 0.6

class BoxLimit(Exception):
    pass

def _adj(a, b):
    return max(abs(a[0]-b[0]), abs(a[1]-b[1])) == 1

def _conv(a, b):
    c = [0] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if x:
            for j, y in enumerate(b):
                if y:
                    c[i+j] += x * y
    return c

# ---------------------------------------------------------------------------
# 1. Boxes and box-level probability lines
# ---------------------------------------------------------------------------

def build_boxes(cells, cons):
    """Group cells by witness signature (set of constraint ids containing the cell).
    Cells with an empty signature are off-edge (not boxed). Returns (boxes, cell_box)."""
    sig = {}
    for ci, (U, n) in enumerate(cons):
        for p in U:
            sig.setdefault(p, []).append(ci)
    groups = {}
    for p in cells:
        s = tuple(sorted(sig.get(p, ())))
        if s:
            groups.setdefault(s, []).append(p)
    boxes = list(groups.values())
    cell_box = {}
    for bi, b in enumerate(boxes):
        for p in b:
            cell_box[p] = bi
    return boxes, cell_box

def box_lines(boxes, cons, limit=20000, deadline=None):
    """Enumerate feasible mines-per-box count vectors for one component.
    Returns (lines, hist) or None when the limit/deadline is exceeded.
    lines: list of (mvec tuple, multiplicity, total_mines); hist: dict k->count."""
    cell_box = {}
    for bi, b in enumerate(boxes):
        for p in b:
            cell_box[p] = bi
    bcons = {}
    for U, n in cons:
        ids = tuple(sorted({cell_box[p] for p in U if p in cell_box}))
        if not ids:
            continue
        if ids in bcons and bcons[ids] != n:
            return None
        bcons[ids] = n
    bcons = list(bcons.items())
    nb = len(boxes)
    sz = [len(b) for b in boxes]
    freq = {}
    for ids, n in bcons:
        for i in ids:
            freq[i] = freq.get(i, 0) + 1
    lines = []
    hist = {}
    nodes = [0]
    def propagate(a):
        changed = True
        while changed:
            changed = False
            for ids, need in bcons:
                ones = 0; un = []
                for i in ids:
                    v = a[i]
                    if v >= 0: ones += v
                    else: un.append(i)
                rem = need - ones
                hi = sum(sz[i] for i in un)
                if rem < 0 or rem > hi:
                    return False
                if rem == 0:
                    if un:
                        for i in un: a[i] = 0
                        changed = True
                elif rem == hi:
                    if un:
                        for i in un: a[i] = sz[i]
                        changed = True
        return True
    def dfs(a):
        nodes[0] += 1
        if nodes[0] > limit or (deadline is not None and time.monotonic() > deadline):
            raise BoxLimit()
        if not propagate(a):
            return
        best = None
        for ids, need in bcons:
            ones = 0; un = []
            for i in ids:
                v = a[i]
                if v >= 0: ones += v
                else: un.append(i)
            if un:
                rem = need - ones
                hi = sum(sz[i] for i in un)
                slack = min(rem, hi - rem)
                key = (slack, hi)
                if best is None or key < best[0]:
                    best = (key, ids, un)
        if best is None:
            un = [i for i in range(nb) if a[i] < 0]
            if un:
                # unconstrained boxes: materialise if small, else give up
                if len(un) > 12:
                    raise BoxLimit()
                base = tuple(0 if a[i] < 0 else a[i] for i in range(nb))
                spans = [range(sz[i] + 1) for i in un]
                for combo in _product(spans):
                    mv = list(base)
                    tot = sum(combo)
                    for j, i in enumerate(un):
                        mv[i] = combo[j]
                    tot += sum(mv)
                    mult = 1
                    for i, v in enumerate(mv):
                        mult *= math.comb(sz[i], v)
                    lines.append((tuple(mv), mult, tot))
                    hist[tot] = hist.get(tot, 0) + mult
                    if len(lines) > limit:
                        raise BoxLimit()
                return
            mv = tuple(a)
            tot = sum(mv)
            mult = 1
            for i, v in enumerate(mv):
                mult *= math.comb(sz[i], v)
            lines.append((mv, mult, tot))
            hist[tot] = hist.get(tot, 0) + mult
            return
        key, ids, un = best
        i = max(un, key=lambda x: (freq.get(x, 0), -sz[x]))
        for v in range(sz[i], -1, -1):
            a2 = a[:]; a2[i] = v
            dfs(a2)
    try:
        dfs([-1] * nb)
    except BoxLimit:
        return None
    return lines, hist

def _product(spans):
    if not spans:
        yield (); return
    for head in spans[0]:
        for tail in _product(spans[1:]):
            yield (head,) + tail

# ---------------------------------------------------------------------------
# 2. Dead-location detection (ProbabilityEngineFast.deadLocations) at box level
# ---------------------------------------------------------------------------

def find_dead(comp_cells, boxes, lines, grid, proven=()):
    """Dead tiles inside one component given its box-level lines.
    Returns a set of dead cells. Port of determineCandidateDeadLocations + the
    per-line check in ProbabilityEngineFast.process. A cell adjacent to any hidden
    square that is not in this component's boxes (off-edge or cross-edge) is alive,
    mirroring Java's getAdjacentBoxes -> null shortcut."""
    cell_box = {}
    for bi, b in enumerate(boxes):
        for p in b:
            cell_box[p] = bi
    sz = [len(b) for b in boxes]
    dead = set()
    for c in comp_cells:
        own = cell_box.get(c)
        if own is None:
            continue
        boundary = False
        for nb in ss.neighbors(*c):
            if grid[nb] == -2 and nb not in proven and nb not in cell_box:
                boundary = True
                break
        if boundary:
            continue
        adj_boxes = set()
        for p in ss.neighbors(*c):
            bi = cell_box.get(p)
            if bi is not None and p != c:
                adj_boxes.add(bi)
        adj_boxes.add(own)
        if len(adj_boxes) == 1 and own in adj_boxes and not _has_other(c, cell_box, boxes, own):
            dead.add(c)
            continue
        good = set(); bad = set()
        for bi in adj_boxes:
            alladj = True
            for p in boxes[bi]:
                if p != c and not _adj(p, c):
                    alladj = False
                    break
            if alladj:
                good.add(bi)
            else:
                bad.add(bi)
        if not good and not bad:
            dead.add(c)
            continue
        mine_count = 0
        okay = True
        first_tally = None
        for mv, mult, tot in lines:
            if mv[own] == sz[own]:
                mine_count += 1
                continue
            for bi in bad:
                req = sz[bi] - 1 if bi == own else sz[bi]
                if mv[bi] != 0 and mv[bi] != req:
                    okay = False
                    break
            if not okay:
                break
            tally = sum(mv[bi] for bi in good)
            if first_tally is None:
                first_tally = tally
            elif tally != first_tally:
                okay = False
                break
        if okay and mine_count < len(lines):
            dead.add(c)
    return dead

def _has_other(c, cell_box, boxes, own):
    for p in ss.neighbors(*c):
        if p in cell_box and cell_box[p] != own:
            return True
    return False

# ---------------------------------------------------------------------------
# 3. Unavoidable 50/50 detection (FiftyFiftyHelper port)
# ---------------------------------------------------------------------------

def prefer_living(tiles, dead):
    living = [t for t in tiles if t not in dead]
    return living if living else list(tiles)

def _no_trouble(trouble, area):
    for t in trouble:
        if t in area:
            continue
        cnt = sum(1 for p in area if _adj(t, p))
        if cnt % 2 != 0:
            return False
    return True

def find_unavoidable_5050(grid, cons, proven, dead=(), extra=()):
    """Port of FiftyFiftyHelper.findUnavoidable5050. Returns a list of cells
    (the unavoidable 50/50 area, living cells preferred) or None."""
    links = []
    for U, n in cons:
        if n == 1 and len(U) == 2:
            a, b = sorted(U)
            trouble = set()
            closed1 = True; closed2 = True
            for x in (a, b):
                other = b if x == a else a
                for y in ss.neighbors(*x):
                    if y == a or y == b:
                        continue
                    if y in proven or y in extra:
                        continue
                    # Java iterates ALL adjacent squares (revealed or hidden):
                    # any asymmetric neighbour is potential exclusive information.
                    if not _adj(y, other):
                        trouble.add(y)
                        if x == a:
                            closed1 = False
                        else:
                            closed2 = False
            if not trouble:
                return prefer_living([a, b], dead)
            links.append([a, b, closed1, closed2, trouble, False])
    for link in links:
        if link[5]:
            continue
        if not (link[2] != link[3]):
            continue
        open_tile = link[0] if not link[2] else link[1]
        area = [link[0], link[1]]
        link[5] = True
        extensions = 0
        while open_tile is not None:
            no_match = True
            for ext in links:
                if ext[5]:
                    continue
                if ext[0] == open_tile:
                    ext[5] = True; no_match = False; extensions += 1
                    link[4] |= ext[4]
                    area.append(ext[1])
                    if ext[3]:
                        if extensions % 2 == 0 and _no_trouble(link[4], area):
                            return prefer_living(area, dead)
                        open_tile = None
                    else:
                        open_tile = ext[1]
                    break
                if ext[1] == open_tile:
                    ext[5] = True; no_match = False; extensions += 1
                    link[4] |= ext[4]
                    area.append(ext[0])
                    if ext[2]:
                        if extensions % 2 == 0 and _no_trouble(link[4], area):
                            return prefer_living(area, dead)
                        open_tile = None
                    else:
                        open_tile = ext[0]
                    break
            if no_match:
                open_tile = None
    return None

# ---------------------------------------------------------------------------
# 4. Exact conditional world counts (ExactBelief + C enumeration)
# ---------------------------------------------------------------------------

def _comp_cons_cells(cons, comp):
    "Component-local constraints in cell space (for box building)."
    gs = set(comp['vars'])
    out = []
    for U, n in cons:
        it = iter(U)
        if next(it) in gs:
            out.append((tuple(p for p in U if p in gs), int(n)))
    return out

def _comp_local_cons(cons, comp):
    gs = set(comp['vars']); idx = comp['idx']
    lc = []
    for U, n in cons:
        it = iter(U)
        if next(it) in gs:
            lc.append((tuple(idx[p] for p in U if p in idx), int(n)))
    return lc

_fp_cache = {}

def _filtered_poly(belief, cons, ci, pm, ps, limit=200000):
    key = (ci, frozenset(pm), frozenset(ps))
    if key in _fp_cache:
        return _fp_cache[key]
    comp = belief.comps[ci]
    lc = _comp_local_cons(cons, comp)
    m = len(comp['vars'])
    for b in pm:
        lc.append(((b,), 1))
    for b in ps:
        lc.append(((b,), 0))
    import v11_belief
    try:
        assignments, hist, nodes = v11_belief._enumerate_component(comp['vars'], lc, limit=limit)
    except v11_belief.BeliefLimit:
        return None
    poly = [0] * (m + 1)
    for k, mask in assignments:
        poly[k] += 1
    if len(_fp_cache) > 256:
        _fp_cache.clear()
    _fp_cache[key] = poly
    return poly

def count_config(belief, cons, mines, safe, limit=200000):
    """Exact number of worlds where all `mines` are mines and all `safe` are safe.
    Returns an int, or None when an enumeration hits its limit."""
    mines = set(mines); safe = set(safe) - mines
    if mines & safe:
        return 0
    touched = {}
    free_m = 0; free_s = 0
    for p in mines:
        ci = belief.var_comp.get(p)
        if ci is None:
            if p not in belief.free_set:
                return 0
            free_m += 1
        else:
            touched.setdefault(ci, [[], []])[0].append(belief.var_bit[p])
    for p in safe:
        ci = belief.var_comp.get(p)
        if ci is None:
            if p not in belief.free_set:
                return 0
            free_s += 1
        else:
            touched.setdefault(ci, [[], []])[1].append(belief.var_bit[p])
    polys = []
    for ci, c in enumerate(belief.comps):
        if ci in touched:
            pm, ps = touched[ci]
            poly = _filtered_poly(belief, cons, ci, pm, ps, limit=limit)
            if poly is None:
                return None
            polys.append(poly)
        else:
            polys.append(c['poly'])
    f0 = belief.f0 - free_m - free_s
    if f0 < 0:
        return 0
    R = belief.R - free_m
    total = [math.comb(f0, k) for k in range(f0 + 1)]
    for p in polys:
        total = _conv(total, p)
    return total[R] if 0 <= R < len(total) else 0

# ---------------------------------------------------------------------------
# 5. 2-tile / 2x2-box 50/50 influence (LongTermRiskHelper port)
# ---------------------------------------------------------------------------

def influence_scan(belief, grid, cons, proven, dead, deadline=None, budget=None, probs=None):
    """Port of LongTermRiskHelper.findInfluence (2-tile + 2x2 box checks).
    Returns dict with keys: influence5050s, influenceEnablers, pseudos, hotspots,
    possible5050s, scanned, skipped_limit. Uses exact conditional counts."""
    total = int(belief.denom)
    R = int(belief.R)
    mines_known = set(proven)
    for p, pr in (probs or {}).items():
        if pr >= 1.0 - 1e-9:
            mines_known.add(p)
    rows, cols = grid.shape
    inf5050 = {}; infEnablers = {}; pseudos = []; hotspots = []; poss = []
    scanned = 0; skipped_limit = 0
    min_hotspot_safety = 1.0
    t0 = time.monotonic()
    def over_budget():
        return deadline is not None and time.monotonic() > deadline
    # ---- 2-tile horizontal / vertical ----
    pairs = []
    for i in range(rows):
        for j in range(cols - 1):
            pairs.append(((i, j), (i, j + 1)))
    for i in range(rows - 1):
        for j in range(cols):
            pairs.append(((i, j), (i + 1, j)))
    for t1, t2 in pairs:
        if over_budget():
            break
        if grid[t1] != -2 or grid[t2] != -2:
            continue
        if t1 in mines_known or t2 in mines_known:
            continue
        if t1[0] == t2[0]:
            outer = [(t1[0]-1, t1[1]-1), (t1[0]-1, t1[1]), (t1[0]-1, t1[1]+1),
                     (t2[0]+1, t2[1]-1), (t2[0]+1, t2[1]), (t2[0]+1, t2[1]+1)]
        else:
            outer = [(t1[0]-1, t1[1]-1), (t1[0], t1[1]-1), (t1[0]+1, t1[1]-1),
                     (t2[0]-1, t2[1]+1), (t2[0], t2[1]+1), (t2[0]+1, t2[1]+1)]
        missing = []
        ok = True
        for p in outer:
            r, c = p
            if r < 0 or r >= rows or c < 0 or c >= cols:
                continue
            if grid[p] >= 0:
                ok = False
                break
            if p in mines_known:
                continue
            missing.append(p)
        if not ok:
            continue
        if len(missing) + 1 > 2 or len(missing) + 1 > R:
            continue
        scanned += 1
        influence = count_config(belief, cons, missing + [t1], [t2])
        if influence is None:
            skipped_limit += 1
            continue
        if influence == 0:
            continue
        ratio = influence / total
        if ratio < CORRECT_THRESHOLD:
            continue
        # pseudo check: influence == mine tally (all mine-worlds of the tile are this 50/50)
        for t in (t1, t2):
            mine_tally = int(round(probs[t] * total)) if probs is not None else None
            if mine_tally is not None and influence == mine_tally and t not in dead:
                pseudos.append(t)
        # hotspot (only during the full sweep, missing == 1)
        if len(missing) == 1:
            box_tally = int(round(probs[t1] * total)) if probs is not None else None
            if box_tally is not None and abs(2 * box_tally - total) <= 2:
                enabler = missing[0]
                safety = 1.0 - float(probs[enabler])
                ltr_safety = 0.5 + 0.5 * safety
                min_hotspot_safety = min(min_hotspot_safety, safety)
                if safety < HOTSPOT_ENABLER_SAFETY:
                    hotspots.append((enabler, t1, t2))
        if ratio > FINAL_THRESHOLD:
            inf5050[t1] = inf5050.get(t1, 0) + influence
            inf5050[t2] = inf5050.get(t2, 0) + influence
            for e in missing:
                infEnablers[e] = infEnablers.get(e, 0) + influence
            poss.append((ratio, list(missing), (t1, t2)))
    if pseudos:
        if min_hotspot_safety > MIN_HOTSPOT_SAFETY_KEEP:
            hotspots = []
        return {'influence5050s': inf5050, 'influenceEnablers': infEnablers, 'pseudos': pseudos,
                'hotspots': hotspots, 'possible5050s': poss, 'scanned': scanned,
                'skipped_limit': skipped_limit}
    # ---- 2x2 box 50/50 ----
    for i in range(rows - 1):
        for j in range(cols - 1):
            if over_budget():
                break
            t1, t2, t3, t4 = (i, j), (i, j + 1), (i + 1, j), (i + 1, j + 1)
            if any(grid[t] != -2 or t in mines_known for t in (t1, t2, t3, t4)):
                continue
            corners = [(i - 1, j - 1), (i + 2, j - 1), (i - 1, j + 2), (i + 2, j + 2)]
            missing = []
            ok = True
            for p in corners:
                r, c = p
                if r < 0 or r >= rows or c < 0 or c >= cols:
                    continue
                if grid[p] >= 0:
                    ok = False
                    break
                if p in mines_known:
                    continue
                missing.append(p)
            if not ok:
                continue
            if len(missing) + 2 > 3 or len(missing) + 2 > R:
                continue
            scanned += 1
            influence = count_config(belief, cons, missing + [t1, t4], [t2, t3])
            if influence is None:
                skipped_limit += 1
                continue
            if influence == 0:
                continue
            ratio = influence / total
            if ratio < CORRECT_THRESHOLD:
                continue
            for t in (t1, t2, t3, t4):
                mine_tally = int(round(probs[t] * total)) if probs is not None else None
                if mine_tally is not None and influence == mine_tally and t not in dead:
                    pseudos.append(t)
            if ratio > FINAL_THRESHOLD:
                for t in (t1, t2, t3, t4):
                    inf5050[t] = inf5050.get(t, 0) + influence
                for e in missing:
                    infEnablers[e] = infEnablers.get(e, 0) + influence
                poss.append((ratio, list(missing), (t1, t2, t3, t4)))
    if min_hotspot_safety > MIN_HOTSPOT_SAFETY_KEEP:
        hotspots = []
    return {'influence5050s': inf5050, 'influenceEnablers': infEnablers, 'pseudos': pseudos,
            'hotspots': hotspots, 'possible5050s': poss, 'scanned': scanned,
            'skipped_limit': skipped_limit}

# ---------------------------------------------------------------------------
# 6. v18 guess re-ranking
# ---------------------------------------------------------------------------

def v18_rerank(grid, probs, belief, cons, proven, params, deadline=None):
    """Re-rank the guess within the pmin window using dead tiles, pseudos and
    50/50 influence. Returns (cell, meta) or None when disabled/unavailable."""
    t0 = time.perf_counter()
    cs = list(probs.keys())
    pmin = min(float(probs[c]) for c in cs)
    window = float(params.get('v18_window', 0.0))
    inwin = [c for c in cs if float(probs[c]) <= pmin + window + 1e-12]
    # --- dead locations (box-level lines per component) ---
    dead = set()
    comp_lines = {}
    if deadline is None or time.monotonic() < deadline:
        for ci, comp in enumerate(belief.comps):
            gs = comp['vars']
            lc_cells = _comp_cons_cells(cons, comp)
            boxes, cell_box = build_boxes(gs, lc_cells)
            lines = box_lines(boxes, lc_cells, limit=20000, deadline=deadline)
            if lines is not None and len(lines[0]) <= 4000:
                comp_lines[ci] = (boxes, lines[0])
                dead |= find_dead(gs, boxes, lines[0], grid, proven=set(proven))
    # --- 50/50 influence ---
    scan = influence_scan(belief, grid, cons, proven, dead, deadline=deadline, probs=probs)
    pseudos = scan['pseudos']
    inf = scan['influence5050s']; infE = scan['influenceEnablers']
    total = int(belief.denom)
    # --- choose ---
    living = [c for c in inwin if c not in dead]
    if not living:
        living = list(inwin)
    pool = [c for c in living if c in set(pseudos)] or living
    best = None; best_key = None
    for c in pool:
        p = float(probs[c])
        safety = 1.0 - p
        safety_tally = int(round(safety * total))
        influence = inf.get(c, 0) + infE.get(c, 0)
        mine_tally = total - safety_tally
        influence = min(influence, min(mine_tally, safety_tally)) if influence else 0
        mult = (safety_tally + FIFTYFIFTY_INFLUENCE_SCALE * influence) / safety_tally if safety_tally > 0 else 1.0
        weight = safety * mult
        key = (-weight, p, c[0], c[1])
        if best_key is None or key < best_key:
            best_key = key; best = c
    meta = {'v18_risk': True, 'v18_window': window, 'v18_dead': len(dead),
            'v18_pseudos': len(pseudos), 'v18_influenced': sum(1 for c in inf if inf[c] > 0),
            'v18_scanned': scan['scanned'], 'v18_skip_limit': scan['skipped_limit'],
            'v18_s': round(time.perf_counter() - t0, 4)}
    return best, meta
