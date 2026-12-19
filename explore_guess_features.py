"""Exploratory oracle feature analysis of baseline guess states (dev only)."""
import gzip, pickle, math, json
from collections import Counter, defaultdict
import numpy as np
import sweep_solver as ss
from v6_engine import board_from_seed, reveal, LEVELS

D = pickle.load(gzip.open('_work/v11_diag_baseline_dev.pkl.gz', 'rb'))
params = D['params']; rows = D['rows']; ROWS, COLS, MINES = LEVELS['expert']; ss.set_spec(ROWS, COLS, MINES)
MINE = {}
for r in rows:
    _, m = board_from_seed(r['seed'], params)
    MINE[r['seed']] = m

def features(grid, probs, q):
    r, c = q; hidden = [(rr, cc) for rr, cc in ss.neighbors(r,c) if grid[rr,cc] == -2]
    rev = [(rr,cc) for rr,cc in ss.neighbors(r,c) if grid[rr,cc] >= 0]
    deg = len(hidden); adj = len(rev)
    # probability no hidden neighbour is mine under independent marginals, conditional q safe
    neigh_p = [probs.get(x, 0.0) for x in hidden]
    pzero_iid = math.prod(max(0.0, 1.0 - min(1.0, p / max(1e-9, 1.0 - probs[q]))) for p in neigh_p) if probs[q] < 1 else 0.0
    safe_mass = sum(1.0 - probs.get(x, 0.0) for x in hidden)
    # uncertainty: binary entropy local neighbourhood
    ent = sum(-p*math.log2(max(p,1e-12)) - (1-p)*math.log2(max(1-p,1e-12)) for p in neigh_p)
    edge = int(r in (0, ROWS-1)) + int(c in (0, COLS-1))
    return {'p': probs[q], 'deg': deg, 'adj': adj, 'pzero_iid': pzero_iid, 'safe_mass': safe_mass, 'ent': ent, 'edge': edge,
            'row': r, 'col': c}

def flood_size(grid0, mine, q):
    g = grid0.copy(); r, c = q
    if mine[r, c]: return 0, None
    before = int((g >= 0).sum()); reveal(g, mine, r, c)
    return int((g >= 0).sum()) - before, int(sum(mine[x] for x in ss.neighbors(r,c)))

stats = Counter(); bins = defaultdict(list); group_stats = defaultdict(lambda: defaultdict(Counter))
examples = []
for row in rows:
    seed = row['seed']; mine = MINE[seed]
    for gi, gs in enumerate(row['guess_states']):
        grid = np.array(gs['grid'], np.int8); probs = {tuple(c): p for c, p in zip(gs['candidates'], gs['probs'])}
        cs = [tuple(q) for q in gs['candidates']]; pmin = min(probs.values())
        pool = [q for q in cs if probs[q] <= pmin + 1e-12]
        chosen = tuple(gs['chosen']); surv = gs['survived']
        fs = {q: flood_size(grid, mine, q) for q in cs}
        poolfs = {q: fs[q] for q in pool}
        # labels: baseline alive, oracle any tie alive, oracle among all cs any alive
        stats['guesses'] += 1; stats['ties_pool_gt1'] += len(pool) > 1
        stats['ties_have_safe'] += (len(pool) > 1 and any(poolfs[q][0] > 0 for q in pool))
        stats['ties_baseline_alive'] += (len(pool) > 1 and surv)
        stats['ties_oracle_best_could_alive'] += (len(pool) > 1 and any(poolfs[q][0] > 0 for q in pool))
        stats['ties_both'] += (len(pool) > 1 and surv and any(poolfs[q][0] > 0 for q in pool))
        # only tie states where baseline safe, compare flood info
        if len(pool) > 1 and surv:
            bestflood = max(poolfs[q][0] for q in pool)
            if bestflood > poolfs[chosen][0]: stats['ties_survived_suboptimal_flood'] += 1
        if len(pool) > 1 and not surv:
            stats['ties_died'] += 1
            if any(poolfs[q][0] > 0 for q in pool): stats['ties_died_alt_safe'] += 1
            if any(poolfs[q][0] > poolfs[chosen][0] and poolfs[q][0] > 0 for q in pool): stats['ties_died_alt_safe_more_flood'] += 1
        # evaluate simple ranking policies on tie pool: top by feature among tied; ties -> row-major minimal index
        feat = {q: features(grid, probs, q) for q in pool}
        def pick(key):
            return min(pool, key=lambda q: key(feat[q], q))
        policies = {
            'baseline': chosen,
            'corner_dist': max(pool, key=lambda q: abs(q[0]-(ROWS-1)/2)/((ROWS-1)/2)+abs(q[1]-(COLS-1)/2)/((COLS-1)/2)),
            'center': min(pool, key=lambda q: abs(q[0]-(ROWS-1)/2)/((ROWS-1)/2)+abs(q[1]-(COLS-1)/2)/((COLS-1)/2)),
            'deg_max': max(pool, key=lambda q: (feat[q]['deg'], -q[0], -q[1])),
            'deg_min': min(pool, key=lambda q: (feat[q]['deg'], q)),
            'adj_max': max(pool, key=lambda q: (feat[q]['adj'], -q[0], -q[1])),
            'pzero_iid_max': max(pool, key=lambda q: feat[q]['pzero_iid']),
            'pzero_iid_min': min(pool, key=lambda q: feat[q]['pzero_iid']),
            'ent_max': max(pool, key=lambda q: feat[q]['ent']),
            'ent_min': min(pool, key=lambda q: feat[q]['ent']),
            'edge_max': max(pool, key=lambda q: feat[q]['edge']),
            'edge_min': min(pool, key=lambda q: feat[q]['edge']),
            'safe_mass_max': max(pool, key=lambda q: feat[q]['safe_mass']),
            'safe_mass_min': min(pool, key=lambda q: feat[q]['safe_mass']),
            'rowmax_colmax': max(pool, key=lambda q: q),
            'rowmin_colmax': min(pool, key=lambda q: (q[0], -q[1])),
            'rowmax_colmin': min(pool, key=lambda q: (-q[0], q[1])),
        }
        for name, q in policies.items():
            group_stats[len(pool) == 1][name]['n'] += 1
            group_stats[len(pool) == 1][name]['safe'] += poolfs[q][0] > 0
            group_stats[len(pool) == 1][name]['flood_sum'] += poolfs[q][0]
out = {'stats': dict(stats), 'policy': {}}
for grp in [True, False]:
    out['policy']['pool1' if grp else 'pool_multi'] = {k: dict(v) for k, v in group_stats[grp].items()}
open('_work/guess_feature_explore.json', 'w', encoding='utf-8').write(json.dumps(out, indent=2, ensure_ascii=False))
print('saved')
