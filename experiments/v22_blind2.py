import sys, json, random
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'bench')); sys.path.insert(0, str(HERE))
import bench, sweep_solver as ss
import counterfactual_analysis as ca
cf = [json.loads(l) for l in (HERE/'bench'/'runs'/'cf2'/'counterfactual_expert_safe.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
cfm = {r['board_id']: r for r in cf}
boards = bench.load_text_corpus(bench.CORPUS_DIR/'expert_safe.txt')[:1000]
byid = {b['id']: b for b in boards}
FRESH = [829, 612, 506, 294, 811, 818, 928, 726, 266, 502, 251]
rng = random.Random(777)
out = []
for bid in FRESH:
    row = cfm[bid]; b = byid[bid]
    w = bench.Worker('nf', 'expert', 16, 30, 99)
    try:
        grid, info = ca.play_until_first_guess(w, b)
    finally:
        w.close()
    cand = [tuple(row['chosen'])] + [tuple(a['cell']) for a in row.get('alternatives', [])]
    cand = sorted(set(cand))
    perm = list(range(len(cand))); rng.shuffle(perm)
    letters = [chr(ord('A') + perm[i]) for i in range(len(cand))]
    m = {c: letters[i] for i, c in enumerate(cand)}
    out.append({'board_id': bid, 'map': {letters[i]: list(c) for i, c in enumerate(cand)}})
    print('=' * 66)
    print('BOARD', bid, '| candidates:', ', '.join(letters[i] + '=' + str(cand[i]) for i in range(len(cand))))
    for r in range(16):
        line = f'{r:2d} | '
        for c in range(30):
            v = int(grid[r, c])
            if (r,c) in m: line += m[(r,c)]
            elif v == -2: line += '.'
            elif v == 0: line += ' '
            else: line += str(v)
        print(line)
    for lbl, cell in zip(letters, cand):
        r0, c0 = cell
        print(f'  -- {lbl} {cell} --')
        for rr in range(max(0, r0-2), min(16, r0+3)):
            s = ''
            for cc in range(max(0, c0-2), min(30, c0+3)):
                v = int(grid[rr, cc])
                if (rr, cc) == cell: s += '@'
                elif v == -2: s += '.'
                elif v == 0: s += ' '
                else: s += str(v)
            print('      ', s)
    print()
json.dump(out, open(HERE/'bench'/'runs'/'v22_blind2_map.json', 'w'), ensure_ascii=False)