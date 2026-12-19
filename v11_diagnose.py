"""Collect per-guess diagnostics for the inherited v10 exact-probability policy."""
import argparse, gzip, json, pickle, time
from multiprocessing import Pool
from v9_engine import play_one

PARAMS = None

def init(p):
    global PARAMS
    PARAMS = p

def job(seed):
    r = play_one(seed, dict(PARAMS), record_guesses=True)
    return {'seed': seed, 'result': r['result'], 'guesses': r['guesses'], 'guesses_ok': r['guesses_ok'], 'fallback': r['fallback'], 'guess_states': r.get('guess_states', [])}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seeds', type=int, nargs=2, required=True)
    ap.add_argument('--config', required=True)
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    params = json.load(open(a.config, encoding='utf-8'))
    seeds = list(range(a.seeds[0], a.seeds[1]))
    t0 = time.perf_counter()
    with Pool(a.workers, initializer=init, initargs=(params,)) as pool:
        rows = pool.map(job, seeds, chunksize=1)
    with gzip.open(a.out, 'wb', compresslevel=5) as f:
        pickle.dump({'params': params, 'seeds': seeds, 'rows': rows}, f, protocol=5)
    wins = [r['seed'] for r in rows if r['result'] == 'win']
    print('DIAG', a.seeds, 'wins', len(wins), 'n', len(rows), 'guesses', sum(r['guesses'] for r in rows), 'ok', sum(r['guesses_ok'] for r in rows), 'fallback', sum(r['fallback'] for r in rows), 's', round(time.perf_counter()-t0,1))

if __name__ == '__main__':
    main()
