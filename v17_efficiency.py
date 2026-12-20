# -*- coding: utf-8 -*-
"""SweepMind v17.1 efficiency/speed layer (deterministic action planning).

Ported from DavidNHill/JSMinesweeper ``EfficiencyHelper`` (MIT), adapted to SweepMind's
exact ``(safe, proven)`` closure.  The deterministic phase only ever touches provably-safe
cells and provable mines, so win rate is identical to the frozen v17.1 policy by
construction; this layer only changes HOW those cells are acted on (click vs flag+chord)
and therefore the total number of mouse actions (the speed/efficiency axis).

Two ideas are borrowed:
  1. flag-then-chord efficiency (DavidNHill ``EfficiencyHelper.process``): chord a number
     when it reveals >=2 safe cells, instead of clicking them one by one; flag mines lazily.
  2. zero-first NF ordering (DavidNHill ``processImprovedNF``): click provable zeros first
     so their floods reveal neighbouring safe cells for free (exact 3BV click count).
"""
import sweep_solver as ss


def order_safe_3bv(safe, proven, g):
    """Order provably-safe cells so that provable zeros come first (exact 3BV clicks)."""
    safe_set = set(safe); proven_set = set(proven)
    def certain_zero(q):
        for nb in ss.neighbors(*q):
            if nb in proven_set: return False
            if g[nb] == -2 and nb not in safe_set: return False
        return True
    zeros = [q for q in sorted(safe) if certain_zero(q)]
    others = [q for q in sorted(safe) if not certain_zero(q)]
    return zeros + others


def chord_candidates(g, proven, flagged):
    """Revealed numbers whose every mine is proven.
    Returns ``(net, r, c, mines_to_flag, safe_hidden)``; net = len(safe_hidden)-1."""
    proven_set = set(proven)
    out = []
    for r in range(g.shape[0]):
        for c in range(g.shape[1]):
            v = int(g[r, c])
            if v <= 0: continue
            neigh = list(ss.neighbors(r, c))
            proven_n = [q for q in neigh if q in proven_set]
            if len(proven_n) != v: continue
            hidden = [q for q in neigh if g[q] == -2]
            safe_hidden = [q for q in hidden if q not in proven_set]
            mines_to_flag = [q for q in proven_n if q not in flagged]
            if not safe_hidden: continue
            out.append((len(safe_hidden) - 1, r, c, mines_to_flag, safe_hidden))
    return out


def best_chord(g, proven, flagged):
    """Greedy best beneficial chord (net > 0), or None."""
    best = None
    for cand in chord_candidates(g, proven, flagged):
        if cand[0] > 0 and (best is None or cand[0] > best[0]):
            best = cand
    return best


def plan_deterministic(mode, g, safe, proven, flagged):
    """Return a list of waves ``[(kind, cells), ...]`` or None.
    kind: 'click' (left) / 'flag' (right) / 'chord' (middle)."""
    from v5_engine import order_safe
    if mode in ('nf',):
        return [('click', order_safe(safe, g))] if safe else None
    if mode == 'nf_3bv':
        return [('click', order_safe_3bv(safe, proven, g))] if safe else None
    if mode == 'f':
        todo = [q for q in sorted(proven) if q not in flagged]
        if todo: return [('flag', todo)]
        ch = chord_candidates(g, proven, flagged)
        if ch: return [('chord', [(c[1], c[2]) for c in ch])]
        return [('click', order_safe(safe, g))] if safe else None
    if mode == 'f_eff':
        best = best_chord(g, proven, flagged)
        if best is not None:
            net, r, c, mf, sh = best
            waves = []
            if mf: waves.append(('flag', mf))
            waves.append(('chord', [(r, c)]))
            return waves
        return [('click', order_safe_3bv(safe, proven, g))] if safe else None
    if mode == 'f_eff_batched':
        w = plan_f_eff_batched(g, safe, proven, flagged)
        return w if w is not None else ([('click', order_safe_3bv(safe, proven, g))] if safe else None)
    raise ValueError('unknown efficiency mode: ' + repr(mode))

def plan_f_eff_batched(g, safe, proven, flagged):
    """Batched flag-then-chord: all independent beneficial chords in one flag+chord round.

    The live player pays a quiet-settle per wave, so DavidNHill's one-chord-per-call
    greedy (f_eff) is click-efficient but wave-heavy.  This variant greedily selects a
    set of non-overlapping beneficial chords and emits them as a single flag wave plus a
    single chord wave, keeping the same click economy with far fewer round-trips."""
    sim_flagged = set(flagged)
    claimed = set()
    picks = []
    while True:
        best = None
        for net, r, c, mf, sh in chord_candidates(g, proven, sim_flagged):
            if net <= 0:
                continue
            fresh = [q for q in sh if q not in claimed]
            if not fresh:
                continue
            key = (len(fresh), net, -r, -c)
            if best is None or key > best[0]:
                best = (key, r, c, mf, sh)
        if best is None:
            break
        _, r, c, mf, sh = best
        picks.append((r, c, mf, sh))
        for q in mf: sim_flagged.add(q)
        for q in sh: claimed.add(q)
    if not picks:
        return None
    flag_all = []
    for r, c, mf, sh in picks:
        for q in mf:
            if q not in flag_all: flag_all.append(q)
    chord_all = [(r, c) for r, c, mf, sh in picks]
    waves = []
    if flag_all: waves.append(('flag', flag_all))
    waves.append(('chord', chord_all))
    return waves

