"""Sandbox-safe parallel evaluator: independent Python subprocesses, file-based results (no multiprocessing pipes)."""
import sys,os,json,time,argparse,subprocess,math
from pathlib import Path
HERE=Path(__file__).resolve().parent
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--seeds',type=int,nargs=2,required=True); ap.add_argument('--config',required=True); ap.add_argument('--workers',type=int,default=8); ap.add_argument('--out',required=True); a=ap.parse_args()
    ss=list(range(a.seeds[0],a.seeds[1])); out=Path(a.out); work=out.parent/(out.stem+'_parts'); work.mkdir(exist_ok=True)
    procs=[]; parts=[]; logs=[]
    for i in range(a.workers):
        part=ss[i::a.workers]
        if not part: continue
        # v5_eval accepts contiguous only: write a small runner list through a temp args file is overkill; group strided seeds via JS? use env
        p=work/f'part_{i:02d}.json'; l=work/f'part_{i:02d}.log'; parts.append((p,part)); logs.append(open(l,'wb'))
        # worker script reads seed list via tiny driver
        code='import json,sys; from v6_eval import run; params=json.load(open(sys.argv[1])); seeds=json.loads(sys.argv[2]); out=run(seeds,params,workers=1); json.dump(out,open(sys.argv[3],"w",encoding="utf-8")); print(out["wins"],out["n"],flush=True)'
        env=os.environ.copy(); env['PYTHONUTF8']='1'
        proc=subprocess.Popen([sys.executable,'-c',code,a.config,json.dumps(part),str(p)],cwd=str(HERE),stdout=logs[-1],stderr=subprocess.STDOUT,env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)); procs.append(proc)
    bad=[]
    for proc in procs:
        rc=proc.wait();
        if rc: bad.append(rc)
    for f in logs: f.close()
    if bad:
        print('WORKER FAILURE',bad); print([(p, l if False else '') for p,l in zip(parts,logs)]); [print(Path(str(l.name)).read_text(errors='replace')[-3000:]) for l in logs]; raise SystemExit(1)
    res=[]
    for p,part in parts:
        z=json.load(open(p,encoding='utf-8')); res+=z['results']
    byseed={r['seed']:r for r in res}; res=[byseed[s] for s in ss]; wins=[r['seed'] for r in res if r['result']=='win']; other=[r['seed'] for r in res if r['result'] not in ('win','loss')]; dur=[r['duration'] for r in res]
    merged={'schema':'v6_eval/1','params':json.load(open(a.config)),'seeds':ss,'n':len(res),'wins':len(wins),'losses':len(res)-len(wins)-len(other),'other':len(other),'winrate':len(wins)/len(res) if res else None,'win_seeds':wins,'other_seeds':other,'guesses':sum(r['guesses'] for r in res),'guesses_ok':sum(r['guesses_ok'] for r in res),'fallback':sum(r['fallback'] for r in res),'solver_calls':sum(r['solver_calls'] for r in res),'solver_s_sum':round(sum(r['solver_s'] for r in res),3),'solver_s_max':max([r['solver_max_s'] for r in res] or [0]),'elapsed_s':None,'duration_sum':round(sum(dur),2),'results':res}
    json.dump(merged,open(out,'w',encoding='utf-8'),ensure_ascii=False); print('MERGED',a.config,'n',len(res),'wins',len(wins),'rate',merged['winrate'],'fallback',merged['fallback'])
if __name__=='__main__': main()