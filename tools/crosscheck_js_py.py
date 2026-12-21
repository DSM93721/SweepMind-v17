# -*- coding: utf-8 -*-
"""Cross-check JS ExactBelief port vs Python v11_belief.ExactBelief on the same guess states."""
import json, sys, time
from pathlib import Path
import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
import sweep_solver as ss
from v11_belief import ExactBelief

rows, cols, mines = 16, 30, 99
ss.set_spec(rows, cols, mines)

states = json.loads((Path(__file__).parent / 'js_guess_states.json').read_text(encoding='utf-8'))
maxdiff = 0.0
worst = None
ncheck = 0
for k, st in enumerate(states):
    g = np.array(st['grid'], dtype=np.int8).reshape(rows, cols)
    safe, proven, cons = ss.logic_state(g)
    if isinstance(cons, str):
        print('py contradiction at', k); continue
    try:
        eb = ExactBelief(g, proven, limit=400000, deadline=time.monotonic() + 6.0)
    except Exception as e:
        print('py belief failed', k, repr(e)); continue
    js = {i: p for i, p in st['js_probs']}
    # compare over candidates
    cd = [q for q, p in eb.probs.items()]
    diffs = []
    for q in cd:
        idx = q[0] * cols + q[1]
        pj = js.get(idx)
        if pj is None:
            diffs.append((abs(1.0 - eb.probs[q]), 'missing')); continue
        d = abs(pj - eb.probs[q])
        diffs.append((d, idx))
    m = max(d for d, _ in diffs) if diffs else 0.0
    ncheck += 1
    if m > maxdiff:
        maxdiff = m; worst = (k, m, st.get('js_pmin'), st.get('js_exact'))
    # pmin comparison
    py_pmin = min(eb.probs[q] for q in cd)
    print(f'state {k}: py_cands={len(cd)} py_denom={eb.denom:.3e} py_pmin={py_pmin:.6g} js_pmin={st["js_pmin"]:.6g} maxdiff={m:.2e}')
print('checked', ncheck, 'maxdiff', maxdiff, 'worst', worst)
