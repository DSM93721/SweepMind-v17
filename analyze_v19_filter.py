# -*- coding: utf-8 -*-
'''Confidence-filter policy distillation on E3b data.

Policy(gap): at the first guess, override the baseline with V19 only when
v19_used and (v19_value - baseline_cell_value) > gap. Sweeps gap thresholds and
reports win counts + McNemar vs the stored baseline (fixed-board paired).
'''
import sys, os, json, math
from pathlib import Path
HERE = Path(__file__).resolve().parent

def load(path):
    rows = []
    if path.exists():
        for line in path.read_text(encoding='utf-8').splitlines():
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
    return rows

def wilson(w, n):
    z = 1.959963984540054
    if n == 0:
        return (0.0, 1.0)
    p = w / n
    den = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - m) / den, (c + m) / den)

def mcnemar(a, b):
    n = a + b
    if n == 0:
        return 1.0
    p = 0.0
    for k in range(0, min(a, b) + 1):
        p += math.exp(math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1) - n * math.log(2))
    for k in range(max(a, b), n + 1):
        p += math.exp(math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1) - n * math.log(2))
    return p

def main():
    runs = HERE / 'bench' / 'runs'
    base_rows = []
    for f in ['nf_expert_safe.jsonl', 'nf_expert_safe.part1.jsonl', 'nf_expert_safe.part2.jsonl', 'nf_expert_safe.part3.jsonl']:
        base_rows.extend(load(runs / f))
    bmap = {r['board_id']: r for r in base_rows}
    vrows = load(runs / 'nf_expert_safe_v19.jsonl')
    print(f'boards: v19 {len(vrows)}, baseline {len(bmap)}')
    print('gap  overrides  wins(base)  wins(filter)  +pos -neg  McNemar')
    for gap in [0.0, 0.001, 0.002, 0.005, 0.01, 0.02, 0.03, 0.05, 0.1, 0.2]:
        wins = 0; pos = 0; neg = 0; overrides = 0; n = 0
        for r in vrows:
            b = bmap.get(r['board_id'])
            if not b:
                continue
            n += 1
            meta = r.get('v19_meta') or {}
            base_val = meta.get('base_value')
            v19_val = meta.get('v19_value')
            override = bool(r.get('v19_used') and base_val is not None
                             and v19_val is not None and (v19_val - base_val) > gap)
            if override:
                overrides += 1
            res = r['result'] if override else b['result']
            if res == 'win':
                wins += 1
            if b['result'] == 'win' and res == 'loss':
                neg += 1
            if b['result'] == 'loss' and res == 'win':
                pos += 1
        bw = sum(1 for r in vrows if bmap.get(r['board_id'], {}).get('result') == 'win' and bmap.get(r['board_id']))
        p = mcnemar(neg, pos)
        print(f'{gap:.3f}  {overrides:5d}  {bw:4d}  {wins:4d}  +{pos:3d} -{neg:3d}  {p:.4f}')

if __name__ == '__main__':
    main()
