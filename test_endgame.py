import json,sys,time,numpy as np
import sweep_solver as ss
from v11_belief import ExactBelief
from v14_endgame import EndgameSolver,BudgetExceeded
d=json.load(open(sys.argv[1],encoding='utf-8')); ss.set_spec(16,30,99)
lim=int(sys.argv[2]) if len(sys.argv)>2 else 8; cap=int(sys.argv[3]) if len(sys.argv)>3 else 64; tl=float(sys.argv[4]) if len(sys.argv)>4 else 1.0
n=0; succ=0; fail=0
for r in d['results']:
  for gi,gs in enumerate(r.get('guess_states',[])):
    if gs.get('probs') is None or int(gs['denom'])>cap: continue
    n+=1
    if n>lim: raise SystemExit
    g=np.array(gs['grid'],dtype=np.int8); proven=set(map(tuple,gs.get('proven',[])));
    if not proven: safe,proven2,cons=ss.logic_state(g); proven=proven2
    try: eb=ExactBelief(g,proven,limit=400000,deadline=time.monotonic()+2.0)
    except Exception as ex: print('belief fail',r['seed'],gi,ex); continue
    st=time.perf_counter()
    try:
      out=EndgameSolver(eb,g,time_limit=tl,node_limit=50000,worlds_cap=cap).solve(); dt=time.perf_counter()-st; succ+=1
      pmin=min(eb.probs[q] for q in eb.candidates); a=out['action']; pa=float(eb.probs[a]); print('seed',r['seed'],'gi',gi,'den',gs['denom'],'cands',len(eb.candidates),'pmin',round(pmin,4),'=> V',round(out['value'],5),'a',a,'pa',round(pa,4),'changed',a!=tuple(gs['chosen']),'nodes',out['nodes'],'t',round(dt,3))
    except BudgetExceeded: dt=time.perf_counter()-st; fail+=1; print('seed',r['seed'],'gi',gi,'den',gs['denom'],'TIMEOUT',round(dt,3))
    except Exception as ex:
      import traceback; print('ERR',r['seed'],gi); traceback.print_exc(); raise SystemExit
print('done succ',succ,'fail',fail)