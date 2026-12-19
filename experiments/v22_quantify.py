import sys, json
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'bench')); sys.path.insert(0, str(HERE))
import bench, sweep_solver as ss
import counterfactual_analysis as ca
cf = [json.loads(l) for l in (HERE/'bench'/'runs'/'counterfactual_expert_safe.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
flips = [r for r in cf if r.get('result')=='loss' and any(x.get('result')=='win' for x in r.get('alternatives',[]))]
boards = bench.load_text_corpus(bench.CORPUS_DIR/'expert_safe.txt')[:1000]
byid = {b['id']: b for b in boards}
out = []
for row in flips:
    b = byid[row['board_id']]
    w = bench.Worker('nf', 'expert', 16, 30, 99)
    try:
        grid, info = ca.play_until_first_guess(w, b)
    finally:
        w.close()
    if grid is None: continue
    opened = int((grid >= 0).sum())
    nclue = int(((grid > 0)).sum())
    out.append({'board_id': row['board_id'], 'opened': opened, 'nclue': nclue, 'pmin': row.get('pmin')})
out.sort(key=lambda r: -r['opened'])
print('total flips:', len(out))
print('opened distribution:', [r['opened'] for r in out])
print('structured (opened>15):', sum(1 for r in out if r['opened']>15))
print('low-info (opened<=15):', sum(1 for r in out if r['opened']<=15))
for r in out[:12]: print(r)
json.dump(out, open(HERE/'bench'/'runs'/'v22_flip_struct.json','w',encoding='utf-8'))