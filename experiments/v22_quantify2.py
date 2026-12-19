# -*- coding: utf-8 -*-
"""对 cf2 全量反事实结果做翻转盘结构分类（opened 计数）。"""
import sys, json
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'bench')); sys.path.insert(0, str(HERE))
import bench, sweep_solver as ss
import counterfactual_analysis as ca
cf = [json.loads(l) for l in (HERE/'bench'/'runs'/'cf2'/'counterfactual_expert_safe.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
losses = [r for r in cf if r.get('result') == 'loss']
flips = [r for r in losses if any(x.get('result') == 'win' for x in r.get('alternatives', []))]
print('cf2 rows', len(cf), 'losses', len(losses), 'flips', len(flips))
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
    out.append({'board_id': row['board_id'], 'opened': opened, 'pmin': row.get('pmin'), 'n_alts': len(row.get('alternatives', []))})
out.sort(key=lambda r: -r['opened'])
print('opened distribution of flips:', [r['opened'] for r in out])
print('low-info opened<=15:', sum(1 for r in out if r['opened'] <= 15), 'mid/struct 15<opened<379:', sum(1 for r in out if 15 < r['opened'] < 379), 'endgame 50/50 open>=379:', sum(1 for r in out if r['opened'] >= 379))
json.dump(out, open(HERE/'bench'/'runs'/'v22_flip_struct2.json', 'w', encoding='utf-8'))
for r in out:
    if 15 < r['opened'] < 379: print('  STRUCTURED:', r)