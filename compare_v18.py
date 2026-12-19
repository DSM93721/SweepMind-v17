# -*- coding: utf-8 -*-
"""Paired comparison: v18 risk run vs stored V17+C baseline (same board ids).
McNemar exact (two-sided, binomial on discordant pairs), Wilson 95% CIs."""
import sys, os, json, math
from pathlib import Path
HERE = Path(__file__).resolve().parent

def load_jsonl(path):
    out = []
    with open(path, encoding='utf-8') as f:
        for line in f:
            if line.strip():
                out.append(json.loads(line))
    return out

def load_multi(name):
    runs = HERE / 'bench' / 'runs'
    rows = []
    for cand in [runs / (name + '.jsonl'), runs / (name + '.part1.jsonl'),
                 runs / (name + '.part2.jsonl'), runs / (name + '.part3.jsonl')]:
        if cand.exists():
            rows.extend(load_jsonl(cand))
    return rows

def wilson(w, n, z=1.959963984540054):
    if n == 0:
        return (0.0, 1.0)
    p = w / n
    den = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - m) / den, (c + m) / den)

def mcnemar(a, b):
    # a: pairs where baseline win & v18 loss; b: baseline loss & v18 win
    n = a + b
    if n == 0:
        return 1.0
    p = 0.0
    from math import comb
    for k in range(0, min(a, b) + 1):
        p += comb(n, k) * 0.5 ** n
    for k in range(max(a, b), n + 1):
        p += comb(n, k) * 0.5 ** n
    return p

def compare(corpus):
    base_rows = load_multi(f'nf_{corpus}')
    v18_rows = load_multi(f'nf_{corpus}_v18')
    bmap = {r['board_id']: r for r in base_rows}
    vmap = {r['board_id']: r for r in v18_rows}
    ids = sorted(set(bmap) & set(vmap))
    print(f'== {corpus}: baseline boards {len(bmap)}, v18 boards {len(vmap)}, paired {len(ids)}')
    if len(ids) < len(bmap):
        print('  WARNING: v18 run incomplete; baseline-only ids:', sorted(set(bmap) - set(vmap))[:10])
    bw = sum(1 for i in ids if bmap[i]['result'] == 'win')
    vw = sum(1 for i in ids if vmap[i]['result'] == 'win')
    flips_pos = [i for i in ids if bmap[i]['result'] == 'loss' and vmap[i]['result'] == 'win']
    flips_neg = [i for i in ids if bmap[i]['result'] == 'win' and vmap[i]['result'] == 'loss']
    errs = [i for i in ids if vmap[i]['result'] not in ('win', 'loss')]
    n = len(ids)
    print(f'   baseline wins {bw}/{n} ({bw/n:.4f})  Wilson {wilson(bw, n)}')
    print(f'   v18      wins {vw}/{n} ({vw/n:.4f})  Wilson {wilson(vw, n)}')
    print(f'   diff {vw-bw:+d} ({(vw-bw)/n*100:+.2f}pp)')
    print(f'   discordant: +{len(flips_pos)} / -{len(flips_neg)}  McNemar p={mcnemar(len(flips_neg), len(flips_pos)):.4f}')
    print(f'   v18 errors: {errs}')
    print('   positive flips (base loss -> v18 win):', flips_pos)
    print('   negative flips (base win -> v18 loss):', flips_neg)
    # guesses where v18 changed the choice (only visible when meta differs)
    changed = 0; same = 0
    for i in ids:
        bt = bmap[i].get('guess_trace') or []
        vt = vmap[i].get('guess_trace') or []
        for a, b in zip(bt, vt):
            if tuple(a.get('chosen', ())) != tuple(b.get('chosen', ())):
                changed += 1
            else:
                same += 1
    print(f'   guess-choice changes among common traces: {changed} changed / {same} same')
    return vw, bw, n

if __name__ == '__main__':
    for corpus in sys.argv[1:] or ['expert_safe']:
        compare(corpus)
