# -*- coding: utf-8 -*-
"""V21 试点分析：P( V(赢格) > V(输格) ) 判别检验。"""
import json, math
from pathlib import Path
HERE = Path(__file__).resolve().parent
rows = [json.loads(l) for l in (HERE / 'bench' / 'runs' / 'v21_mc_pilot.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
ok = [r for r in rows if r.get('ok')]
err = [r for r in rows if not r.get('ok')]
print(f'rows={len(rows)} ok={len(ok)} err={len(err)}')
for e in err[:5]: print('  ERR', e.get('board_id'), e.get('error'), str(e.get('skip',''))[:80])
wins = 0; ties = 0; losses = 0; pairs = 0
gaps = []
for r in ok:
    mc = r['mc']; chosen = str(r['chosen'])
    vc = mc.get(chosen)
    if vc is None: continue
    for a in r.get('winning_alts', []):
        va = mc.get(str(a))
        if va is None: continue
        pairs += 1
        if va > vc: wins += 1
        elif va == vc: ties += 1
        else: losses += 1
        gaps.append(va - vc)
print(f'pairs={pairs}  alt>chosen: {wins}  tie: {ties}  alt<chosen: {losses}')
if pairs:
    print(f'P(alt>chosen) strict = {wins/pairs:.3f};  P(alt>=chosen) = {(wins+ties)/pairs:.3f}')
    print(f'mean gap (alt-chosen) = {sum(gaps)/len(gaps):+.4f}')
    # 二项单侧检验（strict wins vs losses，ties 剔除）
    n = wins + losses
    if n:
        from math import comb
        p = sum(comb(n, k) * 0.5**n for k in range(wins, n + 1))
        print(f'binomial one-sided p (wins>{losses}) = {p:.4f}  [n_non_tie={n}]')
# 每盘汇总：该盘至少一个赢格 MC 严格高于输格？
board_pos = board_neg = board_tie = 0
for r in ok:
    mc = r['mc']; vc = mc.get(str(r['chosen']))
    if vc is None: continue
    av = [mc.get(str(a)) for a in r.get('winning_alts', []) if mc.get(str(a)) is not None]
    if not av: continue
    if any(v > vc for v in av): board_pos += 1
    elif any(v < vc for v in av): board_neg += 1
    else: board_tie += 1
print(f'boards: pos={board_pos} neg={board_neg} tie={board_tie}')