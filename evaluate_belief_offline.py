"""Offline exact-belief feature evaluation on baseline guess states (diagnostic only)."""
import gzip, pickle, math, time, json
import numpy as np
import sweep_solver as ss
from v11_belief import ExactBelief, BeliefLimit
from v6_engine import board_from_seed, reveal, LEVELS

D = pickle.load(gzip.open('_work/v11_diag_baseline_dev.pkl.gz', 'rb'))
params = D['params']; rows = D['rows'][:100]
MINES = {}
for r in rows:
    _, MINES[r['seed']] = board_from_seed(r['seed'], params)
ROWS, COLS, _ = LEVELS['expert']; ss.set_spec(ROWS, COLS, 99)

def flood_count(grid, mine, q):
    if mine[q]: return 0, False
    g = grid.copy(); before = int((g >= 0).sum()); reveal(g, mine, *q)
    return int((g >= 0).sum()) - before, True

stats = {}; policy_names = ['baseline', 'z_max', 'zdeg_max', 'zdeg_min', 'ent_max', 'ent_min', 'z_plus_open', 'window_zdeg']

def add(name, n, safe, flood):
    s = stats.setdefault(name, [0, 0, 0]); s[0] += n; s[1] += safe; s[2] += flood

t0 = time.perf_counter(); nb = 0; nfail = 0
for r in rows:
    mine = MINES[r['seed']]
    for gi, gs in enumerate(r['guess_states']):
        g = np.array(gs['grid'], np.int8); proven = set(map(tuple, gs['proven']))
        cs = [tuple(q) for q in gs['candidates']]; ptrue = {tuple(c): p for c, p in zip(gs['candidates'], gs['probs'])}; pmin = min(ptrue.values())
        try:
            b = ExactBelief(g, proven, limit=400000, deadline=time.monotonic() + 2.5); nb += 1
        except Exception as ex:
            nfail += 1; continue
        z = {q: b.zero_prob_given_safe(q) for q in cs}
        # entropy is only needed when the pmin pool is not enormous
        pool = [q for q in cs if ptrue[q] <= pmin + 1e-12]
        ent = {}
        if len(pool) <= 80:
            for q in pool:
                ent[q] = b.clue_distribution(q)['entropy']
        baseline = tuple(gs['chosen'])
        def evaluate(name, q):
            # only count *exact pmin tie* comparisons for fairness here
            f, ok = flood_count(g, mine, q); add(name, 1, int(ok), f)
        evaluate('baseline', baseline)
        evaluate('z_max', min(cs, key=lambda q: (-z[q], q)))
        evaluate('zdeg_max', min(cs, key=lambda q: (-z[q] * sum(1 for y in ss.neighbors(*q) if g[y] == -2), q)))
        evaluate('zdeg_min', min(cs, key=lambda q: (z[q] * sum(1 for y in ss.neighbors(*q) if g[y] == -2), q)))
        if ent:
            evaluate('ent_max', min(pool, key=lambda q: (-ent[q], q)))
            evaluate('ent_min', min(pool, key=lambda q: (ent[q], q)))
        # window: among p <= pmin + .02, rank by z*deg
        cand2 = [q for q in cs if ptrue[q] <= pmin + .02 + 1e-15]
        evaluate('z_plus_open', min(cand2, key=lambda q: (ptrue[q] - 0.01 * z[q] * sum(1 for y in ss.neighbors(*q) if g[y] == -2), q)))
        evaluate('window_zdeg', min(cand2, key=lambda q: (-z[q] * sum(1 for y in ss.neighbors(*q) if g[y] == -2), q)))
print('beliefs ok', nb, 'fail', nfail, 'elapsed', round(time.perf_counter()-t0, 1))
for k, v in stats.items():
    print(k, 'n', v[0], 'safe', v[1], 'safe_rate', round(v[1] / v[0], 4), 'flood_sum', v[2], 'flood_rate', round(v[2] / v[0], 3))
