# -*- coding: utf-8 -*-
"""SweepMind v17 pure-decision worker.

Identical to the v16 web worker except the V17 gate-off change: when the first
exact solve fails (ExactBelief returns probs=None on timeout/limit), the extended
budget is ALWAYS attempted before falling back to calibrated intuition. This
removes the calibrated-confidence gate that otherwise skipped escalation.

The worker receives only visible board state (no hidden mine array)."""
import sys, os, json, time, traceback
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
V16 = HERE  # self-contained: solver files live next to this worker
sys.path.insert(0, str(V16))
os.chdir(str(V16))
import sweep_solver as ss
from v11_belief import ExactBelief
from v12_latent import make_cloud
from v12_1_calibrator import calibrated_decision
from v17_policy import choose_guess_v17
from v5_engine import LEVELS, FIRST, order_safe
DEBUG = os.environ.get("V16_WORKER_DEBUG") == "1"
def dbg(msg):
    if DEBUG:
        sys.stderr.write("[v17worker %.1f] %s\n" % (time.perf_counter(), msg)); sys.stderr.flush()

def jcells(cells): return [[int(a), int(b)] for a,b in cells]
def decision_meta(belief, nodes, solve_s, policy_s, cloud_n=0, cloud_source="", eligible=0, forced_mines=0, forced_safe=0, escalated=False):
    return {"nodes": int(nodes), "solve_s": round(float(solve_s),5), "policy_s": round(float(policy_s),5),
            "cloud_n": int(cloud_n), "cloud_source": cloud_source, "eligible": int(eligible),
            "forced_mines": int(forced_mines), "forced_safe": int(forced_safe), "escalated": bool(escalated),
            "dp_used": bool(getattr(belief,"dp_used",False)),
            "dp_value": None if getattr(belief,"dp_value",None) is None else float(getattr(belief,"dp_value")),
            "dp_nodes": getattr(belief,"dp_nodes",None)}

def decide(req, params, spec):
    level = spec["level"]; rows, cols, mines = int(spec["rows"]), int(spec["cols"]), int(spec["mines"]); target_safe = rows*cols - mines
    ss.set_spec(rows, cols, mines)
    g = np.asarray(req["grid"], dtype=np.int8).reshape(rows, cols)
    if g.shape != (rows, cols): raise ValueError("shape mismatch %r vs %r" % (g.shape, (rows, cols)))
    flagged = set(tuple(q) for q in req.get("flagged", []))
    flag_mode = bool(params.get("flag_mode", False)); chord_enabled = bool(params.get("chord_enabled", False))
    solve_budget = float(params.get("time_budget", 1.0)); ext = float(params.get("extended_budget", 0.0))
    opened = int((g >= 0).sum())
    if opened >= target_safe: return {"kind": "win_confirm", "meta": {"opened": opened, "target_safe": target_safe}}
    safe, proven, cons = ss.logic_state(g)
    if isinstance(cons, str): return {"kind": "contradiction", "meta": {"detail": cons}}
    # v17.1 efficiency layer (opt-in, default off).  Win rate is unchanged by construction:
    # these branches only re-encode the same provably-safe/proven cells as flag+chord vs click.
    eff_mode = params.get("efficiency_mode")
    if eff_mode == "f_eff":
        from v17_efficiency import best_chord, order_safe_3bv
        best = best_chord(g, proven, flagged)
        if best is not None:
            net, r, c, mf, sh = best
            if mf:
                return {"kind": "flag_wave", "cells": jcells(mf), "meta": {"proven": len(proven), "efficiency": "f_eff"}}
            return {"kind": "chord_wave", "cells": jcells([(r, c)]), "targets": len(sh), "meta": {"efficiency": "f_eff"}}
        if safe:
            return {"kind": "logic_wave", "cells": jcells(order_safe_3bv(safe, proven, g)), "meta": {"efficiency": "f_eff"}}
    elif eff_mode == "nf_3bv":
        from v17_efficiency import order_safe_3bv
        if safe:
            return {"kind": "logic_wave", "cells": jcells(order_safe_3bv(safe, proven, g)), "meta": {"efficiency": "nf_3bv"}}
    if flag_mode:
        todo = [q for q in sorted(proven) if q not in flagged]
        if todo: return {"kind": "flag_wave", "cells": jcells(todo), "meta": {"proven": len(proven)}}
    if safe and flag_mode and chord_enabled:
        chord_cells = []
        for rr in range(rows):
            for cc in range(cols):
                vv = int(g[rr,cc])
                if vv > 0:
                    hid = [(ar,ac) for ar,ac in ss.neighbors(rr,cc) if g[ar,ac] == -2]
                    if hid and sum(1 for q in hid if q in flagged) == vv:
                        rem = [q for q in hid if q not in flagged]
                        if rem: chord_cells.append((rr,cc,rem))
        if chord_cells:
            return {"kind": "chord_wave", "cells": jcells([(r,c) for r,c,_ in chord_cells]), "targets": int(sum(len(x[2]) for x in chord_cells)), "meta": {"safe_remaining": len(safe)}}
    if safe:
        cells = order_safe(safe, g)
        return {"kind": "logic_wave", "cells": jcells(cells), "meta": {"safe_remaining": len(safe)}}
    cs = ss.candidates(g, proven)
    if not cs:
        return {"kind": "none", "meta": {"detail": "no candidates and not won", "opened": opened, "target_safe": target_safe}}
    st = time.perf_counter(); belief = None; probs = None; nodes = -1
    try:
        belief = ExactBelief(g, proven, limit=400000, deadline=time.monotonic()+solve_budget)
        probs = belief.probs; nodes = belief.nodes
    except Exception:
        belief = None; probs = None
    solve_s = time.perf_counter() - st
    if probs is None:
        pt = time.perf_counter()
        cloud0, q0, cloud_source = make_cloud(g, proven, cs, params, belief=None)
        pcell, pest, neligible, forced_mines, forced_safe, cloud, q_final, p_hat = calibrated_decision(g, proven, cons, cs, q0, cloud0, params)
        policy_s = time.perf_counter() - pt
        escalated = False
        # V17 gate-off: always escalate after the fast exact solve failed.
        if ext > solve_budget:
            escalated = True; st2 = time.perf_counter()
            try:
                belief = ExactBelief(g, proven, limit=400000, deadline=time.monotonic()+ext)
                probs = belief.probs; nodes = belief.nodes
            except Exception:
                belief = None; probs = None
            solve_s += time.perf_counter() - st2
        if probs is None:
            rr,cc = pcell
            meta = decision_meta(belief, nodes, solve_s, policy_s, cloud_n=cloud.n, cloud_source=cloud_source, eligible=neligible, forced_mines=forced_mines, forced_safe=forced_safe, escalated=escalated)
            meta.update({"pmin": float(pest), "pchosen": float(pest)})
            return {"kind":"latent_intuition", "cells": [[int(rr),int(cc)]], "chosen":[int(rr),int(cc)], "pmin":float(pest), "pchosen":float(pest), "meta":meta}
    if probs is not None:
        pmin = float(min(probs[q] for q in cs))
        if pmin <= 1e-9:
            cells = [(a,b) for a,b in cs if probs[a,b] <= 1e-9]
            return {"kind": "exact_safe_wave", "cells": jcells(cells), "meta": decision_meta(belief, nodes, solve_s, 0.0)}
        pt = time.perf_counter()
        q, pmin2 = choose_guess_v17(g, probs, params, belief=belief)
        policy_s = time.perf_counter() - pt
        # V18: 50/50 avoidance within a small pmin window (living > neutral > dead).
        if params.get("avoid_5050", False):
            from v18_5050 import find_unavoidable_5050
            _dead, _living = find_unavoidable_5050(g, cons, set(proven))
            _wnd = float(params.get("avoid_5050_window", 0.0))
            _pmin = float(min(probs[x] for x in cs))
            _cand = [x for x in cs if float(probs[x]) <= _pmin + _wnd + 1e-12]
            _groups = ([x for x in _cand if x in _living],
                       [x for x in _cand if x not in _dead and x not in _living],
                       [x for x in _cand if x in _dead])
            for _grp in _groups:
                if _grp:
                    q = min(_grp, key=lambda x: (float(probs[x]), x[0], x[1]))
                    break
        meta = decision_meta(belief, nodes, solve_s, policy_s)
        meta.update({"pmin": float(pmin), "pchosen": float(probs[q]), "denom": int(getattr(belief,"denom",0) or 0)})
        # V18: faithful DavidNHill port (dead tiles / pseudos / 50-50 influence).
        if params.get("v18_risk", False):
            from v18_risk import v18_rerank
            _bd = float(params.get("v18_risk_budget", 2.0))
            _r = v18_rerank(g, probs, belief, cons, set(proven), params,
                            deadline=time.monotonic() + _bd)
            if _r is not None and _r[0] is not None:
                q = _r[0]
                meta.update(_r[1])
                meta.update({"pchosen": float(probs[q])})
        # V18 v2: one-step secondary-safety lookahead (DavidNHill default guess method).
        if params.get("v18_lookahead", False):
            try:
                from v18_boxbel import BoxBelief
                from v18_risk import influence_scan
                from v18_lookahead import choose_v18_lookahead
                _bd0 = float(params.get("v18_la_pe_budget", 6.0))
                _pe2 = BoxBelief(g, set(proven), cons, limit=20000, deadline=time.monotonic() + _bd0)
                _ltr = None
                if not params.get("v18_la_no_influence", False):
                    _ltr = influence_scan(belief, g, cons, set(proven), _pe2.dead,
                                          deadline=time.monotonic() + float(params.get("v18_la_ltr_budget", 2.0)),
                                          probs=probs)
                _q2, _m2 = choose_v18_lookahead(g, _pe2, _ltr, params,
                                                deadline=time.monotonic() + float(params.get("v18_la_budget", 8.0)))
                if _q2 is not None:
                    q = _q2
                    meta.update(_m2)
                    meta.update({"pchosen": float(probs[q])})
            except Exception:
                if DEBUG:
                    raise
        rr, cc = q
        return {"kind":"guess", "cells":[[int(rr),int(cc)]], "chosen":[int(rr),int(cc)], "pmin":float(pmin), "pchosen":float(probs[q]), "meta":meta}
    raise RuntimeError("unreachable")

def main():
    params = None; spec = None
    for line in sys.stdin:
        line = line.strip()
        if not line: continue
        try:
            req = json.loads(line); cmd = req.get("cmd")
            if cmd == "init":
                params = req["params"]; spec = {"level": req["level"], "rows": int(req["rows"]), "cols": int(req["cols"]), "mines": int(req["mines"])}; r,c,m = spec["rows"], spec["cols"], spec["mines"]; ss.set_spec(r,c,m)
                out = {"ok": True, "level": spec["level"], "rows": r, "cols": c, "mines": m}
            elif cmd == "move":
                st = time.perf_counter(); out = decide(req, params, spec); out["worker_s"] = round(time.perf_counter()-st, 5); out["ok"] = True
            elif cmd == "quit":
                out = {"ok": True, "bye": True}
            else:
                out = {"ok": False, "error": "unknown cmd"}
        except Exception as ex:
            out = {"ok": False, "error": repr(ex), "trace": traceback.format_exc()}
        sys.stdout.write(json.dumps(out, ensure_ascii=True, separators=(",",":")) + "\n"); sys.stdout.flush()
        if req.get("cmd") == "quit": break

if __name__ == "__main__":
    main()