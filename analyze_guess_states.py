import json,sys,collections,numpy as np, math
p=sys.argv[1]; d=json.load(open(p,encoding='utf-8')); rs=d['results']
allg=[(r['seed'],i,g) for r in rs for i,g in enumerate(r.get('guess_states',[]))]
ex=[x for x in allg if x[2].get('probs') is not None]; fb=[x for x in allg if x[2].get('probs') is None]
print('games',len(rs),'wins',d['wins'],'rate',d['wins']/len(rs))
print('guess transitions',len(allg),'exact',len(ex),'fallback',len(fb),'survived',sum(g['survived'] for _,_,g in allg))
tie=[x for x in ex if x[2].get('pool_n',0)>1]; tie4=[x for x in ex if x[2].get('pool_n',0)>=4]
print('exact tied pmin states',len(tie),'pool>=4',len(tie4),'games with tie',len(set(s for s,_,_ in tie)))
print('pool_n hist',collections.Counter(min(g.get('pool_n',0),20) for _,_,g in ex).most_common(25))
print('pool safe hist',collections.Counter(min(g.get('pool_safe_n',0),10) for _,_,g in ex).most_common(15))
print('survival exact',sum(g['survived'] for _,_,g in ex),'/',len(ex),'tied',sum(g['survived'] for _,_,g in tie),'/',len(tie),'pool>=4',sum(g['survived'] for _,_,g in tie4),'/',len(tie4))
print('pmin dist quantiles',np.quantile([min(g['probs']) for _,_,g in ex],[0,.1,.25,.5,.75,.9,1]))
print('pchosen vs pmin mismatch',sum(abs(g['probs'][g['candidates'].index(g['chosen'])]-min(g['probs']))>1e-12 for _,_,g in ex))
print('tie by game result:',collections.Counter(('win' if next(r['result'] for r in rs if r['seed']==s)=='win' else 'loss', g['survived']) for s,_,g in tie))
# by whether chosen in tie is safe (but state can have multiple safe in tied set)
print('tie_sizes / safe fraction when tie>1:',[(n,sum(g['survived'] for _,_,g in tie if g['pool_n']==n),sum(1 for _,_,g in tie if g['pool_n']==n)) for n in sorted(set(g['pool_n'] for _,_,g in tie))][:20])
print('free-like ties: pmin==p of many; top tie probs equal',sum(1 for _,_,g in tie if max(g['probs'][g['candidates'].index(c)] for c in [g['chosen']] )<1e-9))
# dominant outcome relation: choose baseline first by candidate order = row-major; see chosen index in pmin pool
idx=collections.Counter(); chosen_pool_pos=[]
for s,i,g in tie:
    cs=g['candidates']; pr=g['probs']; pmin=min(pr); ids=[k for k,x in enumerate(pr) if x<=pmin+1e-12]; chosen=g['chosen']; pos=cs.index(chosen); chosen_pool_pos.append(ids.index(pos))
print('chosen first in pmin pool?',sum(x==0 for x in chosen_pool_pos),'/',len(chosen_pool_pos))
print('tie selected survived when chosen first?',sum(g['survived'] for (_,_,g),p in zip(tie,chosen_pool_pos) if p==0),'/',sum(p==0 for p in chosen_pool_pos))
# number of ties that exist when no fallback
gamt=collections.Counter(s for s,_,g in tie)
print('games with tie count hist',collections.Counter(gamt.values()))