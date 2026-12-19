# -*- coding: utf-8 -*-
"""V22 LLM-as-teacher 试点：把翻转盘首猜状态渲染成文本棋盘（平局候选标字母）。"""
import sys, json, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'bench')); sys.path.insert(0, str(HERE))
import bench, sweep_solver as ss
import counterfactual_analysis as ca
from v11_belief import ExactBelief, BeliefLimit

def render(grid, candidates):
    # candidates: list of (r,c) tie candidates -> letters
    letter = {}
    for i, c in enumerate(candidates):
        letter[tuple(c)] = chr(ord('A') + i)
    lines = []
    lines.append('     ' + ''.join(str(c % 10) for c in range(30)))
    for r in range(16):
        row = []
        for c in range(30):
            v = int(grid[r, c])
            if (r, c) in letter:
                row.append(letter[(r, c)])
            elif v == -2:
                row.append('.')
            elif v == 0:
                row.append(' ')
            else:
                row.append(str(v))
        lines.append(f'{r:2d} | ' + ''.join(row))
    return '\n'.join(lines)

def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 12
    cf = [json.loads(l) for l in (HERE / 'bench' / 'runs' / 'counterfactual_expert_safe.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
    flips = [r for r in cf if r.get('result') == 'loss' and any(x.get('result') == 'win' for x in r.get('alternatives', []))]
    flips = flips[:n]
    boards = bench.load_text_corpus(bench.CORPUS_DIR / 'expert_safe.txt')[:1000]
    byid = {b['id']: b for b in boards}
    out = []
    for row in flips:
        b = byid[row['board_id']]
        w = bench.Worker('nf', 'expert', 16, 30, 99)
        try:
            grid, info = ca.play_until_first_guess(w, b)
        finally:
            w.close()
        if grid is None:
            continue
        # 候选 = chosen + 反事实里已评估的 top 备选
        cand = [tuple(row['chosen'])]
        for a in row.get('alternatives', []):
            c = tuple(a['cell'])
            if c not in cand:
                cand.append(c)
        # 按字典序排序以便盲测（字母分配不泄露 role）
        cand = sorted(cand)
        out.append({'board_id': row['board_id'], 'candidates': [list(c) for c in cand], 'grid': grid.tolist()})
        print('=' * 70)
        print(f'BOARD {row["board_id"]} | candidates: ' + ', '.join(chr(ord('A') + i) + '=' + str(tuple(c)) for i, c in enumerate(cand)))
        print(render(grid, cand))
        print()
    (HERE / 'bench' / 'runs' / 'v22_states.jsonl').write_text('\n'.join(json.dumps(x) for x in out), encoding='utf-8')
    print('DUMPED', len(out), 'states')

if __name__ == '__main__':
    main()