import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
cf = [json.loads(l) for l in (HERE/'bench'/'runs'/'cf2'/'counterfactual_expert_safe.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
cfm = {r['board_id']: r for r in cf}
bmap = json.load(open(HERE/'bench'/'runs'/'v22_blind2_map.json', encoding='utf-8'))
picks = {829:'C', 612:'D', 506:'C', 294:'A', 811:'A', 818:'D', 928:'A', 726:'B', 266:'D', 502:'C', 251:'B'}
hits = 0; n = 0
for e in bmap:
    bid = e['board_id']; lbl = picks[bid]; cell = tuple(e['map'][lbl])
    row = cfm[bid]
    alts = {tuple(a['cell']): a['result'] for a in row.get('alternatives', [])}
    chosen = tuple(row['chosen'])
    res = 'win' if alts.get(cell) == 'win' else ('chosen-loss' if cell == chosen else alts.get(cell, '?'))
    wincells = [c for c, r in alts.items() if r == 'win']
    n += 1; hits += 1 if alts.get(cell) == 'win' else 0
    print(f'board {bid}: pick {lbl}={cell} -> {res} | chosen={chosen} | win alts={wincells} | all alts={alts}')
print(f'LLM blind hits: {hits}/{n} = {hits/n:.3f}  (chance level per board ~ 1/n_candidates)')
# 期望随机命中率（在候选里均匀随机选）：平均 win 格占比
import statistics
frac = []
for e in bmap:
    row = cfm[e['board_id']]
    ncand = len(e['map'])
    nwin = sum(1 for a in row.get('alternatives', []) if a['result'] == 'win')
    frac.append(nwin / ncand)
print(f'random-pick expected hit rate = {sum(frac)/len(frac):.3f}')