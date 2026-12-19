import json,sys,numpy as np
d=json.load(open(sys.argv[1],encoding='utf-8')); k=0
for r in d['results']:
  for i,g in enumerate(r.get('guess_states',[])):
    if g.get('probs') is None: continue
    den=int(g['denom'])
    if den<=2048:
      pr=np.array(g['probs']); k+=1
      if k<=30: print('seed',r['seed'],'gsidx',i,'den',den,'cands',len(pr),'pooln',g['pool_n'],'pmin',round(pr.min(),5),'uniq',len(np.unique(np.round(pr,9))),'chosen',g['chosen'],'survived',g['survived'],'outcome',r['result'])
print('count',k)