import json,sys,numpy as np,collections
d=json.load(open(sys.argv[1],encoding='utf-8')); ss=[g for r in d['results'] for g in r.get('guess_states',[]) if g.get('probs') is not None]
ds=np.array([max(1,int(g['denom'])) for g in ss],dtype=np.float64)
print('states',len(ss),'games',sum(1 for r in d['results'] if any(g.get('probs') is not None for g in r.get('guess_states',[]))))
print('denom quantiles',np.quantile(ds,[0,.05,.1,.25,.5,.75,.9,.95,1]))
for t in [1,8,32,128,512,2048,8192,32768,131072,524288,2097152]: print('<=',t,int((ds<=t).sum()),round(float((ds<=t).mean()),3))
for t in [128,512,2048,8192,32768]:
  q=[g for g in ss if int(g['denom'])<=t]; print('thresh',t,'states',len(q),'games',len(set((r['seed'],i) for r in d['results'] for i,g in enumerate(r.get('guess_states',[])) if g.get('probs') is not None and int(g['denom'])<=t)),'median hidden',np.median([g['hidden_n'] for g in q]) if q else None,'median free',np.median([g['free_n'] for g in q]) if q else None)
print('median hidden',np.median([g['hidden_n'] for g in ss]),'free',np.median([g['free_n'] for g in ss]))