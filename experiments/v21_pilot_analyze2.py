import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
cf = [json.loads(l) for l in (HERE/'bench'/'runs'/'counterfactual_expert_safe.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
byid = {r['board_id']: r for r in cf}
rows = [json.loads(l) for l in (HERE/'bench'/'runs'/'v21_mc_pilot.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
ok = [r for r in rows if r.get('ok')]
strict_w = strict_l = strict_t = 0
loose_w = loose_l = loose_t = 0
for r in ok:
    cfrow = byid.get(r['board_id'])
    if cfrow is None: continue
    pmin = cfrow.get('pmin')
    altp = {str(a['cell']): a.get('p') for a in cfrow.get('alternatives', [])}
    mc = r['mc']; vc = mc.get(str(r['chosen']))
    if vc is None: continue
    for a in r.get('winning_alts', []):
        va = mc.get(str(a)); pa = altp.get(str(a))
        if va is None or pa is None: continue
        is_tie = (pa <= pmin + 1e-12)
        if is_tie:
            if va > vc: strict_w += 1
            elif va < vc: strict_l += 1
            else: strict_t += 1
        else:
            if va > vc: loose_w += 1
            elif va < vc: loose_l += 1
            else: loose_t += 1
print(f'STRICT p-tie pairs: alt>chosen {strict_w}, < {strict_l}, tie {strict_t}  -> P(alt>chosen | non-tie MC) = {strict_w/max(strict_w+strict_l,1):.3f}')
print(f'NON-tie p (alt p>pmin) pairs: alt>chosen {loose_w}, < {loose_l}, tie {loose_t}')