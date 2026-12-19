# -*- coding: utf-8 -*-
import sys, json
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'bench')); sys.path.insert(0, str(HERE))
import bench, sweep_solver as ss
import counterfactual_analysis as ca
from v11_belief import ExactBelief, BeliefLimit

def render(grid, candidates):
    letter = {tuple(c): chr(ord('A') + i) for i, c in enumerate(candidates)}
    lines = ['     ' + ''.join(str(c % 10) for c in range(30))]
    for r in range(16):
        row = []
        for c in range(30):
            v = int(grid[r, c])
            if (r, c) in letter: row.append(letter[(r, c)])
            elif v == -2: row.append('.')
            elif v == 0: row.append(' ')
            else: row.append(str(v))
        lines.append(f'{r:2d} | ' + ''.join(row))
    return '\n'.join(lines)

def main():
    cf = [json.loads(l) for l in (HERE/'bench'/'runs'/'counterfactual_expert_safe.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
    st = json.load(open(HERE/'bench'/'runs'/'v22_flip_struct.json', encoding='utf-8'))
    want = {r['board_id'] for r in st if r['opened'] > 15}
    boards = bench.load_text_corpus(bench.CORPUS_DIR/'expert_safe.txt')[:1000]
    byid = {b['id']: b for b in boards}
    cfm = {r['board_id']: r for r in cf}
    out = []
    for bid in sorted(want):
        row = cfm[bid]; b = byid[bid]
        w = bench.Worker('nf', 'expert', 16, 30, 99)
        try:
            grid, info = ca.play_until_first_guess(w, b)
        finally:
            w.close()
        cand = [tuple(row['chosen'])]
        for a in row.get('alternatives', []):
            c = tuple(a['cell'])
            if c not in cand: cand.append(c)
        cand = sorted(cand)
        # exact tie set size
        safe, proven, cons = ss.logic_state(grid)
        try:
            bel = ExactBelief(grid, proven, limit=400000, deadline=time.monotonic()+6.0)
            cs2 = ss.candidates(grid, proven)
            pmin2 = min(float(bel.probs[q]) for q in cs2)
            tieset = [q for q in cs2 if float(bel.probs[q]) <= pmin2 + 1e-12]
        except Exception:
            tieset = None; pmin2 = None
        out.append({'board_id': bid, 'candidates': [list(c) for c in cand], 'grid': grid.tolist()})
        print('=' * 72)
        print(f'BOARD {bid} | candidates: ' + ', '.join(chr(ord('A')+i) + '=' + str(tuple(c)) for i, c in enumerate(cand)))
        print('pmin=%.6f | tie set size=%s | tie set=%s' % (pmin2 or -1, len(tieset) if tieset else '?', [list(q) for q in (tieset or [])][:20]))
        print(render(grid, cand))
        print()
    (HERE/'bench'/'runs'/'v22_structured_states.jsonl').write_text('\n'.join(json.dumps(x) for x in out), encoding='utf-8')
    print('DUMPED', len(out))

if __name__ == '__main__':
    main()