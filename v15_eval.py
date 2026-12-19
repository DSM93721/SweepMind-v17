"""Same-seed parallel evaluator for the v13 policy experiments."""
import json, time, argparse
from multiprocessing import Pool
from v15_engine import play_one

_PARAMS = None
_COLLECT = False

def init(p, collect):
    global _PARAMS, _COLLECT
    _PARAMS = p; _COLLECT = collect

def job(seed):
    return play_one(seed, dict(_PARAMS), collect=_COLLECT)

def run(seeds, params, workers=8, collect=False):
    t0 = time.perf_counter()
    if workers <= 1:
        res = [play_one(s, dict(params), collect=collect) for s in seeds]
    else:
        with Pool(workers, initializer=init, initargs=(params, collect)) as pool:
            res = pool.map(job, seeds, chunksize=1)
    wins = [r['seed'] for r in res if r['result'] == 'win']
    losses = [r['seed'] for r in res if r['result'] == 'loss']
    other = [r['seed'] for r in res if r['result'] not in ('win', 'loss')]
    dur = [r['duration'] for r in res]
    return {'schema': 'v15_eval/1', 'params': params, 'seeds': seeds, 'n': len(res),
            'wins': len(wins), 'losses': len(losses), 'other': len(other),
            'winrate': len(wins) / len(res) if res else None, 'win_seeds': wins, 'other_seeds': other,
            'guesses': sum(r['guesses'] for r in res), 'guesses_ok': sum(r['guesses_ok'] for r in res),
            'fallback': sum(r['fallback'] for r in res), 'solver_calls': sum(r['solver_calls'] for r in res),
            'solver_s_sum': round(sum(r['solver_s'] for r in res), 3),
            'policy_s_sum': round(sum(r.get('policy_s', 0) for r in res), 3), 'intuition_calls': sum(r.get('intuition_calls', 0) for r in res), 'intuition_s_sum': round(sum(r.get('intuition_s', 0) for r in res), 3),
            'solver_s_max': max([r['solver_max_s'] for r in res] or [0]),
            'elapsed_s': round(time.perf_counter() - t0, 2), 'duration_sum': round(sum(dur), 2),
            'planner_calls': sum(r.get('planner_calls', 0) for r in res), 'planner_exact': sum(r.get('planner_exact', 0) for r in res), 'planner_budget': sum(r.get('planner_budget', 0) for r in res), 'planner_time': round(sum(r.get('planner_time', 0.0) for r in res), 3), 'rollout_calls': sum(r.get('rollout_calls', 0) for r in res), 'rollout_sampled_exact': sum(r.get('rollout_sampled_exact', 0) for r in res), 'rollout_budget': sum(r.get('rollout_budget', 0) for r in res),
            'results': res}

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--seeds', type=int, nargs=2, default=[110000, 110400])
    ap.add_argument('--config', required=True)
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--out', required=True)
    ap.add_argument('--collect', action='store_true')
    a = ap.parse_args()
    params = json.load(open(a.config, encoding='utf-8'))
    seeds = list(range(a.seeds[0], a.seeds[1]))
    out = run(seeds, params, a.workers, a.collect)
    json.dump(out, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False)
    print('EVAL13', {k: params.get(k) for k in ('level','policy','first','time_budget','pace_enabled','pace_threshold','tie_entropy_weight','opening')}, 'n', out['n'], 'wins', out['wins'], 'rate', out['winrate'], 'fallback', out['fallback'], 'elapsed', out['elapsed_s'])

