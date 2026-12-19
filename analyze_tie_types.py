import json,sys,collections,numpy as np
import sweep_solver as ss
d=json.load(open(sys.argv[1],encoding='utf-8')); ss.set_spec(16,30,99)
cnt=collections.Counter(); per_game=collections.Counter(); tie_sizes=collections.Counter(); pmin_info=[]
for r in d['results']:
  for gs in r.get('guess_states',[]):
    if gs.get('probs') is None: continue
    g=np.array(gs['grid'],dtype=np.int8); safe,proven,cons=ss.logic_state(g)
    cs=[tuple(x) for x in gs['candidates']]; pr=np.array(gs['probs']); pm=pr.min(); idx=np.flatnonzero(pr<=pm+1e-12); t=[cs[i] for i in idx]
    used={p for U,n in cons for p in U} if not isinstance(cons,str) else set()
    nf=sum(q in used for q in t); k='free' if nf==0 else ('frontier' if nf==len(t) else 'mixed')
    cnt[k]+=1; tie_sizes[(k,len(t))]+=1
    per_game[k]+=1; pmin_info.append((k,pm,len(t),len(cs),len(used)))
print('tie type states',cnt)
for k in ['free','frontier','mixed']:
  arr=[x for x in pmin_info if x[0]==k]
  if arr: print(k,'n',len(arr),'median tie',np.median([x[2] for x in arr]),'median pmin',np.median([x[1] for x in arr]),'games',len(set()))
print('tie size by type',collections.Counter({k:sum(v for (kk,n),v in tie_sizes.items() if kk==k) for k in ['free','frontier','mixed']}))
print('top combos',tie_sizes.most_common(30))