# -*- coding: utf-8 -*-
"""Benchmark driver for V18 risk experiments: patches the expert config to
cfg_v18_nf_expert.json and runs the same fixed-board paired protocol as bench.py.
Results land in bench/runs/<mode>_<corpus>_v18.jsonl (part files merged)."""
import sys, os, json, time, argparse
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'bench'))
import bench
bench.CONFIG['nf']['expert'] = os.environ.get('V18_CFG', 'cfg_v18_nf_expert.json')
bench.CONFIG['f']['expert'] = os.environ.get('V18_CFG', 'cfg_v18_nf_expert.json')

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--corpus', default='expert_safe')
    ap.add_argument('--boards', type=int, default=1000)
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--mode', default='nf')
    ap.add_argument('--out', default=None)
    a = ap.parse_args()
    names = a.corpus.split(',')
    outdir = Path(a.out) if a.out else (HERE / 'bench' / 'runs')
    outdir.mkdir(parents=True, exist_ok=True)
    tasks = []
    for name in names:
        boards = bench.load_text_corpus(bench.CORPUS_DIR / (name + '.txt'))[:a.boards]
        n = (len(boards) + a.workers - 1) // a.workers
        for i in range(a.workers):
            tasks.append((name, boards[i*n:(i+1)*n], i))
    def run_task(name, b, part):
        level = bench.LEVEL[name]; sp = bench.SPECS[name]
        tag = os.environ.get('V18_TAG', 'v18')
        outpath = outdir / (f'{a.mode}_{name}_{tag}' + ('' if part == 0 else f'.part{part}') + '.jsonl')
        w = bench.Worker(a.mode, level, sp['rows'], sp['cols'], sp['mines']); t0 = time.perf_counter(); done = 0
        try:
            with outpath.open('w', encoding='utf-8') as f:
                for bb in b:
                    r = bench.play_board(w, a.mode, name, bb)
                    f.write(json.dumps(r, separators=(',', ':')) + '\n'); f.flush()
                    done += 1
                    if done % 20 == 0:
                        print(f'{name} p{part} {done}/{len(b)} last={r["result"]} t={time.perf_counter()-t0:.0f}s', flush=True)
            return name, part, done, time.perf_counter()-t0, None
        except Exception as e:
            return name, part, done, time.perf_counter()-t0, repr(e)
        finally:
            w.close()
    print('START_V18', names, a.boards, 'workers', a.workers, 'mode', a.mode, flush=True)
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = [ex.submit(run_task, n, b, p) for n, b, p in tasks]
        for fu in as_completed(futs): print('TASK_DONE', fu.result(), flush=True)
    print('ALL_DONE', flush=True)

if __name__ == '__main__':
    main()
