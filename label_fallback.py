"""Label on-policy fallback contexts with offline exact posteriors.

The player never sees these labels; they are training targets only. Contexts
that still exceed the generous offline budget keep y (true survival) but have
no soft label, so they are excluded from soft-label training.
"""
import argparse, gzip, json, pickle, time
from pathlib import Path
from multiprocessing import Pool
import numpy as np
import sweep_solver as ss
from exact_budget import exact_mine_probs


def work(item):
    sid, seed, s = item
    ss.set_spec(16, 30, 99)
    grid = np.array(s['grid'], dtype=np.int8)
    proven = set(map(tuple, s['proven']))
    mines = set(map(tuple, s['mine_cells']))
    cands = [tuple(c) for c in s['candidates']]
    try:
        probs, nodes = exact_mine_probs(grid, proven, limit=2_000_000, time_budget=4.0)
    except Exception:
        probs, nodes = None, -1
    if probs is None or any(q not in probs or probs[q] is None for q in cands):
        return {'sid': sid, 'seed': seed, 'label': None, 'n': len(cands)}
    p = np.array([probs[q] for q in cands], dtype=np.float32)
    y = np.array([q in mines for q in cands], dtype=np.float32)
    X = np.stack([ss.encode_features(grid, *q) for q in cands]).astype(np.float32)
    return {'sid': sid, 'seed': seed, 'label': {'X': X, 'p': p, 'y': y, 'nodes': int(nodes)}}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--in', dest='inp', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--limit-states', type=int, default=0)
    a = ap.parse_args()
    t0 = time.time()
    with gzip.open(a.inp, 'rb') as f:
        data = pickle.load(f)
    snaps = []
    for rec in data['records']:
        for s in rec.get('snapshots', []):
            snaps.append((rec['seed'], s))
    if a.limit_states:
        snaps = snaps[:a.limit_states]
    print('snapshots', len(snaps), flush=True)
    todo = [(i, seed, s) for i, (seed, s) in enumerate(snaps)]
    out = []; done = 0
    with Pool(a.workers) as pool:
        for r in pool.imap_unordered(work, todo, chunksize=1):
            done += 1; out.append(r)
            if done % 50 == 0:
                print('LABEL', done, '/', len(snaps), 'elapsed', round(time.time() - t0, 1), flush=True)
    out.sort(key=lambda r: r['sid'])
    lab = [(r['sid'], r['label']) for r in out if r['label'] is not None]
    print('labeled', len(lab), '/', len(out), 'rows', sum(len(r[1]['X']) for r in lab),
          'elapsed', round(time.time() - t0, 1), flush=True)
    np.savez_compressed(a.out, **{
        'X': np.concatenate([r[1]['X'] for r in lab]) if lab else np.zeros((0, 49), np.float32),
        'p': np.concatenate([r[1]['p'] for r in lab]) if lab else np.zeros(0, np.float32),
        'y': np.concatenate([r[1]['y'] for r in lab]) if lab else np.zeros(0, np.float32),
        'state': np.concatenate([np.full(len(r[1]['p']), i, np.int32) for i, r in enumerate(lab)]) if lab else np.zeros(0, np.int32),
    })
    meta = [{'sid': int(r[0]), 'n': int(len(r[1]['p']))} for r in lab]
    json.dump({'labeled': meta, 'unlabeled': [r['sid'] for r in out if r['label'] is None],
               'n_snapshots': len(snaps), 'states': [int(r[0]) for r in lab]}, open(a.out + '.meta.json', 'w'))
    print('SAVED', a.out)
