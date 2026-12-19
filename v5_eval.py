import sys,os,json,time,argparse,statistics
from multiprocessing import Pool
from v5_engine import play_one
_params=None
def init(p):
    global _params; _params=p
def job(seed): return play_one(seed,_params)
def run(seeds,params,workers=8):
    t0=time.perf_counter()
    if workers<=1: res=[play_one(s,params) for s in seeds]
    else:
        with Pool(workers,initializer=init,initargs=(params,)) as pool: res=pool.map(job,seeds,chunksize=1)
    wins=[r['seed'] for r in res if r['result']=='win']; losses=[r['seed'] for r in res if r['result']=='loss']; other=[r['seed'] for r in res if r['result'] not in ('win','loss')]; dur=[r['duration'] for r in res]
    return {'schema':'v5_eval/1','params':params,'seeds':seeds,'n':len(res),'wins':len(wins),'losses':len(losses),'other':len(other),'winrate':len(wins)/len(res) if res else None,'win_seeds':wins,'other_seeds':other,'guesses':sum(r['guesses'] for r in res),'guesses_ok':sum(r['guesses_ok'] for r in res),'fallback':sum(r['fallback'] for r in res),'solver_calls':sum(r['solver_calls'] for r in res),'solver_s_sum':round(sum(r['solver_s'] for r in res),3),'solver_s_max':max([r['solver_max_s'] for r in res] or [0]),'elapsed_s':round(time.perf_counter()-t0,2),'duration_sum':round(sum(dur),2),'results':res}
if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--seeds',type=int,nargs=2,default=[81000,81080]); ap.add_argument('--config',required=True); ap.add_argument('--workers',type=int,default=8); ap.add_argument('--out',required=True); a=ap.parse_args(); params=json.load(open(a.config,encoding='utf-8')); seeds=list(range(a.seeds[0],a.seeds[1])); out=run(seeds,params,a.workers); json.dump(out,open(a.out,'w',encoding='utf-8')); print('EVAL',params,'n',out['n'],'wins',out['wins'],'rate',out['winrate'],'fallback',out['fallback'],'elapsed',out['elapsed_s']); print('WIN_SEEDS',out['win_seeds'])
