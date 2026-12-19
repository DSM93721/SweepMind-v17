# -*- coding: utf-8 -*-
"""V21 试点：蒙特卡洛深值能否判别深度-1 精确值无法判别的平局格？

数据：counterfactual_expert_safe.jsonl 中的翻转盘（基线首猜输、某平局格赢，共 43 盘）。
方法：重放到首猜状态 → 采样 K 个后验世界 → 对每个候选格 c 用强策略把整局打完：
      V(c) = 平均胜率（在采样世界上继续用基线决策打完整局）。
判别：P(V(赢格) > V(输格)) 是否 > 0.6。深度-1 精确值的同指标为 0.339（反相关），
      若 MC 深值显著高于 0.5，说明深值信号存在且可离线化。
"""
import sys, os, json, time, argparse
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'bench'))
sys.path.insert(0, str(HERE))
import bench
import counterfactual_analysis as ca
import sweep_solver as ss
from v11_belief import ExactBelief, BeliefLimit
from v15_rollout import fast_sample_worlds
import v17_web_worker as wk

PARAMS = json.loads((HERE / 'cfg_v17_nf_expert.json').read_text(encoding='utf-8'))
PARAMS['time_budget'] = 0.4
PARAMS['extended_budget'] = 0.8
PARAMS['anytime_dp'] = False
PARAMS['anytime_rollout'] = False
PARAMS['policy'] = 'baseline'
SPEC = {'level': 'expert', 'rows': 16, 'cols': 30, 'mines': 99}

def playout(grid, mine, first_cell, cap=250):
    """在已知地雷 world 上，用基线决策(in-process)从 first_cell 打完整局。返回 1 赢 / 0 输。"""
    g = grid.copy()
    r, c = first_cell
    if mine[r, c]:
        return 0.0
    bench.flood_reveal(g, mine, r, c)
    flagged = set()
    for _ in range(cap):
        if int((g != -2).sum()) >= 381:
            return 1.0
        req = {'cmd': 'move', 'grid': g.reshape(-1).tolist(), 'flagged': [[int(y), int(x)] for y, x in sorted(flagged)]}
        res = wk.decide(req, PARAMS, SPEC)
        kind = res.get('kind'); cells = [tuple(q) for q in (res.get('cells') or [])]
        if kind == 'win_confirm':
            return 1.0
        if kind == 'flag_wave':
            for rr, cc in cells:
                flagged.add((rr, cc))
        elif kind in ('logic_wave', 'exact_safe_wave'):
            for rr, cc in cells:
                if mine[rr, cc]:
                    return 0.0
                bench.flood_reveal(g, mine, rr, cc)
        elif kind in ('guess', 'latent_intuition'):
            rr, cc = cells[0]
            if mine[rr, cc]:
                return 0.0
            bench.flood_reveal(g, mine, rr, cc)
        else:
            return 0.5
    return 0.5

def mc_value(grid, belief, cell, K=16, seed0=0):
    """V(c) = E_{w~后验}[ playout(world w, 先点 c) ]。"""
    import zlib
    h = int(zlib.crc32(np.asarray(grid, np.int8).tobytes()))
    rng = np.random.default_rng((seed0 ^ (cell[0] * 31 + cell[1] * 977 + h)) & 0xffffffff)
    worlds = fast_sample_worlds(belief, K, rng)
    vals = [playout(grid, w, cell) for w in worlds]
    return float(np.mean(vals))

def process_flip(row, corpus, boards_by_id):
    try:
        return _process_flip(row, corpus, boards_by_id)
    except Exception as ex:
        import traceback
        return {'board_id': row.get('board_id'), 'ok': False, 'error': repr(ex), 'trace': traceback.format_exc()[-400:]}

def _process_flip(row, corpus, boards_by_id):
    bid = row['board_id']; b = boards_by_id[bid]
    w = bench.Worker('nf', 'expert', 16, 30, 99)
    try:
        grid, info = ca.play_until_first_guess(w, b)
        if grid is None:
            return {'board_id': bid, 'skip': info, 'ok': False}
        safe, proven, cons = ss.logic_state(grid)
        try:
            belief = ExactBelief(grid, proven, limit=400000, deadline=time.monotonic() + 6.0)
        except (BeliefLimit, ValueError):
            return {'board_id': bid, 'skip': 'belief_fail', 'ok': False}
        chosen = tuple(row['chosen'])
        wins = [tuple(a['cell']) for a in row.get('alternatives', []) if a.get('result') == 'win']
        cells = [chosen] + wins[:2]
        t0 = time.perf_counter()
        vals = {str(list(c)): mc_value(grid, belief, c) for c in cells}
        return {'board_id': bid, 'ok': True, 'chosen': list(chosen), 'winning_alts': [list(c) for c in wins],
                'mc': vals, 'wall': round(time.perf_counter() - t0, 2)}
    finally:
        w.close()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--boards', type=int, default=0, help='0=全部翻转盘')
    a = ap.parse_args()
    runs = HERE / 'bench' / 'runs'
    cf = [json.loads(l) for l in (runs / 'counterfactual_expert_safe.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
    flips = [r for r in cf if r.get('result') == 'loss' and any(x.get('result') == 'win' for x in r.get('alternatives', []))]
    if a.boards:
        flips = flips[:a.boards]
    boards = bench.load_text_corpus(bench.CORPUS_DIR / 'expert_safe.txt')[:1000]
    byid = {b['id']: b for b in boards}
    outpath = runs / 'v21_mc_pilot.jsonl'
    t0 = time.perf_counter()
    with outpath.open('w', encoding='utf-8') as f:
        with ThreadPoolExecutor(max_workers=a.workers) as ex:
            futs = [ex.submit(process_flip, r, None, byid) for r in flips]
            for i, fu in enumerate(as_completed(futs)):
                row = fu.result()
                f.write(json.dumps(row, separators=(',', ':')) + '\n'); f.flush()
                if (i + 1) % 5 == 0:
                    print(f'{i+1}/{len(flips)} t={time.perf_counter()-t0:.0f}s', flush=True)
    print('MC_PILOT_DONE', len(flips), flush=True)

if __name__ == '__main__':
    main()