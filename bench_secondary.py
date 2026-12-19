import json,sys,time,numpy as np
import sweep_solver as ss
from v11_belief import ExactBelief
d=json.load(open(sys.argv[1],encoding='utf-8')); ss.set_spec(16,30,99)
ns=0; nq=0; nk=0; succ=0; fail=0; ttot=0; vals=[]
for r in d['results']:
  for gs in r.get('guess_states',[]):
    if gs.get('probs') is None: continue
    g=np.array(gs['grid'],dtype=np.int8); safe,proven,cons=ss.logic_state(g)
    cs=[tuple(x) for x in gs['candidates']]; pr=np.array(gs['probs']); pm=pr.min(); ii=np.flatnonzero(pr<=pm+1e-12); tc=[cs[i] for i in ii]
    used={p for U,n in cons for p in U}
    if len(tc)<2 or not all(q in used for q in tc): continue
    ns+=1
    if ns>int(sys.argv[2] if len(sys.argv)>2 else 2): raise SystemExit
    print('state',ns,'tie',len(tc),'pmin',float(pm),'candidates',len(cs),'p',gs.get('p_est'))
    try:
      eb=ExactBelief(g,proven,limit=400000,deadline=time.monotonic()+1.0)
    except Exception as e: print('initial fail',e); continue
    for q in tc[:4]:
      cd=eb.clue_distribution(q); nq+=1; kn=int(cd.get('known_nb',0))
      for kv,pv in enumerate(cd['probs']):
        if pv<=1e-12 or kv+kn==0: continue
        g2=g.copy(); g2[q]=kv+kn; st=time.perf_counter(); s2,p2,c2=ss.logic_state(g2)
        if isinstance(c2,str): print(' contradiction',q,kv+kn); continue
        if s2: print('  q',q,'val',kv+kn,'pv',round(pv,3),'safe',len(s2),'time',round(time.perf_counter()-st,4)); nk+=1; continue
        try:
          eb2=ExactBelief(g2,p2,limit=200000,deadline=time.monotonic()+0.5); dt=time.perf_counter()-st; nk+=1; succ+=1; ttot+=dt; vals.append(dt); print('  q',q,'val',kv+kn,'pv',round(pv,3),'nodes',eb2.nodes,'pmin_next',round(min(eb2.probs.values()),4),'time',round(dt,3))
        except Exception as e: dt=time.perf_counter()-st; fail+=1; ttot+=dt; print('  q',q,'val',kv+kn,'FAIL',type(e).__name__,round(dt,3))
print('summary states',ns,'queries',nk,'succ',succ,'fail',fail,'total',round(ttot,2),'mean',round(ttot/max(1,nk),3),'max',round(max(vals or [0]),3))