import sys, json
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'bench')); sys.path.insert(0, str(HERE))
import bench, sweep_solver as ss
import counterfactual_analysis as ca
cf = [json.loads(l) for l in (HERE/'bench'/'runs'/'counterfactual_expert_safe.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
cfm = {r['board_id']: r for r in cf}
boards = bench.load_text_corpus(bench.CORPUS_DIR/'expert_safe.txt')[:1000]
byid = {b['id']: b for b in boards}
for bid in [27, 123, 163, 136]:
    row = cfm[bid]; b = byid[bid]
    w = bench.Worker('nf', 'expert', 16, 30, 99)
    try:
        grid, info = ca.play_until_first_guess(w, b)
    finally:
        w.close()
    chosen = tuple(row['chosen'])
    alts = [(tuple(a['cell']), a['result']) for a in row.get('alternatives', [])]
    print('=' * 70)
    print('BOARD', bid, 'chosenTrue=', chosen, 'alt outcomes:', alts)
    for r in range(16):
        line = f'{r:2d} | '
        for c in range(30):
            v = int(grid[r, c])
            if (r, c) == chosen: line += '*'
            elif any((r,c)==a for a,_ in alts): line += chr(ord('a') + [a for a,_ in alts].index((r,c)))
            elif v == -2: line += '.'
            elif v == 0: line += ' '
            else: line += str(v)
        print(line)
    # 每个候选的 5x5 邻域
    for lbl, cell in [('*chosen', chosen)] + [(chr(ord('a')+i), a) for i,(a,_) in enumerate(alts)]:
        r0, c0 = cell
        print(f'  -- {lbl} {cell} neighborhood (rows {r0-2}..{r0+2}, cols {c0-2}..{c0+2}) --')
        for rr in range(max(0,r0-2), min(16,r0+3)):
            s = ''
            for cc in range(max(0,c0-2), min(30,c0+3)):
                v = int(grid[rr,cc])
                if (rr,cc) == cell: s += '@'
                elif v == -2: s += '.'
                elif v == 0: s += ' '
                else: s += str(v)
            print('      ', s)