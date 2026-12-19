import json,sys,os,time,argparse,gzip
from multiprocessing import Pool
from v14_engine import play_one
import numpy as np
CFG=None
def job(seed):
    r=play_one(seed, dict(CFG), collect=False, record_guesses=True)
    return {'seed':seed,'result':r['result'],'guesses':r['guesses'],'guesses_ok':r['guesses_ok'],'fallback':r['fallback'],'guess_states':r.get('guess_states',[]),'duration':r['duration']}
def init(c):
    global CFG; CFG=c
if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--config',required=True); ap.add_argument('--seeds',nargs=2,type=int,required=True); ap.add_argument('--workers',type=int,default=8); ap.add_argument('--out',required=True); ap.add_argument('--limit',type=int,default=0)
    a=ap.parse_args(); CFG=json.load(open(a.config,encoding='utf-8')); seeds=list(range(*a.seeds))
    if a.limit: seeds=seeds[:a.limit]
    t=time.time()
    with Pool(a.workers,initializer=init,initargs=(CFG,)) as p: res=p.map(job,seeds,chunksize=1)
    out={'schema':'v14_probe/1','params':CFG,'seeds':seeds,'n':len(res),'wins':sum(r['result']=='win' for r in res),'losses':sum(r['result']=='loss' for r in res),'elapsed_s':round(time.time()-t,2),'results':res}
    with open(a.out,'w',encoding='utf-8') as f: json.dump(out,f)
    print('PROBE n',len(res),'wins',out['wins'],'fallback',sum(r['fallback'] for r in res),'elapsed',out['elapsed_s'])