"""SweepMind v5 generic virtual engine (Beginner/Intermediate/Expert) with exact posterior waves."""
import time, numpy as np
import sweep_solver as ss
from exact_budget import exact_mine_probs
LEVELS={'beginner':(8,8,10),'intermediate':(16,16,40),'expert':(16,30,99)}
FIRST={'beginner':(4,4),'intermediate':(8,8),'expert':(8,15)}
_NETS=None
def get_nets():
    global _NETS
    if _NETS is None:
        from sweepnet import SweepNet
        _NETS=[SweepNet('sweepnet_v2a_weights.npz'),SweepNet('sweepnet_v2_weights.npz')]
    return _NETS
def reveal(grid,mine,r,c):
    if mine[r,c]: return False
    st=[(r,c)]
    while st:
        rr,cc=st.pop()
        if grid[rr,cc]!=-2: continue
        n=sum(1 for q in ss.neighbors(rr,cc) if mine[q]); grid[rr,cc]=n
        if n==0:
            for q in ss.neighbors(rr,cc):
                if grid[q]==-2 and not mine[q]: st.append(q)
    return True
def board_from_seed(seed,params=None):
    params=params or {}; level=params.get('level','expert'); rows,cols,mines=LEVELS[level]; ss.set_spec(rows,cols,mines)
    first=tuple(params.get('first',FIRST[level])); rng=np.random.default_rng(seed)
    # Arbiter 0.52.3 guarantees only the first-clicked cell is mine-free (the mine is relocated);
    # unlike the v4 in-memory Minesweep engine it does NOT guarantee a mine-free 3x3 block.
    safearea={first}
    if params.get('opening','arbiter')=='safe3x3': safearea|set(ss.neighbors(*first))
    inds=[i for i in range(rows*cols) if divmod(i,cols) not in safearea]
    mi=rng.choice(inds,size=mines,replace=False); mine=np.zeros((rows,cols),bool); mine.flat[mi]=True; grid=np.full((rows,cols),-2,np.int8); reveal(grid,mine,*first); return grid,mine
def order_safe(safe,grid):
    def key(p):
        r,c=p; deg=sum(1 for q in ss.neighbors(r,c) if grid[q]==-2); return (-deg,r,c)
    return sorted(safe,key=key)
def features_for_cell(grid,probs,q):
    r,c=q; hid=[z for z in ss.neighbors(r,c) if grid[z]==-2]; deg=len(hid)
    safe_mass=sum(1.0-probs.get(z,0.0) for z in hid)
    adj=sum(1 for z in ss.neighbors(r,c) if grid[z]>=0)
    lowmass=sum((1.0-probs.get(z,0.0))**2 for z in hid)
    return deg,adj,safe_mass,lowmass
def choose_guess_v5(grid,probs,params):
    """Risk-first, then configurable information tie-break. Baseline is exactly argmin p."""
    cs=list(probs); pmin=min(probs[q] for q in cs); mode=params.get('mode','baseline')
    if mode=='baseline': return min(cs,key=lambda q:probs[q]), pmin
    pm=float(params.get('pm',0.0)); alpha=float(params.get('alpha',0.0))
    pool=[q for q in cs if probs[q] <= pmin + pm + 1e-15] if pm>0 else [q for q in cs if probs[q] <= pmin + 1e-12]
    if len(pool)==1 and alpha==0: return pool[0],pmin
    # Normalised channel score in [0,1]; larger = more informative / more useful after survival.
    vals={q:features_for_cell(grid,probs,q) for q in pool}
    def ch(q):
        deg,adj,mass,low=vals[q]
        if mode=='degree': return deg/8.0
        if mode=='mass': return mass/8.0
        if mode=='hybrid': return 0.5*deg/8.0+0.5*mass/8.0
        if mode=='lowmass': return low/8.0
        if mode=='safe_ratio': return mass/deg if deg else 0.0
        if mode=='adjdeg': return (adj+deg)/16.0
        if mode=='center': return 1-((abs(q[0]-(grid.shape[0]-1)/2)/((grid.shape[0]-1)/2))+(abs(q[1]-(grid.shape[1]-1)/2)/((grid.shape[1]-1)/2)))/2 if grid.shape[0]>1 and grid.shape[1]>1 else 0
        if mode=='corner': return (abs(q[0]-(grid.shape[0]-1)/2)/((grid.shape[0]-1)/2)+abs(q[1]-(grid.shape[1]-1)/2)/((grid.shape[1]-1)/2))/2 if grid.shape[0]>1 and grid.shape[1]>1 else 0
        if mode=='safe_progress': return deg/8.0 + mass/8.0
        return 0.0
    # If alpha > 0, trade a tiny amount of survival probability for information.
    # v10 fix: see v5_engine.py; make the requested tie channel effective at alpha=0.
    if alpha>0:
        q=min(pool,key=lambda x:(probs[x]-alpha*ch(x),probs[x],x))
    else:
        q=min(pool,key=lambda x:(probs[x],-ch(x),x))
    return q,pmin
def play_one(seed,params=None,collect=False):
    params=params or {}; level=params.get('level','expert'); rows,cols,mines=LEVELS[level]; ss.set_spec(rows,cols,mines)
    params.setdefault('mode','baseline'); params.setdefault('time_budget',1.5)
    grid,mine=board_from_seed(seed,params); moves=1; safe_moves=0; guesses=0; guesses_ok=0; fallback=0; decisions=[]; t0=time.perf_counter(); budget=float(params.get('time_budget',1.5))
    solver_calls=0; solver_time=0.0; solver_max=0.0; solver_nodes=0; batch_calls=0; guess_ps=[]; result='unknown'; guess_clicks=0
    while True:
        safe,proven,cons=ss.logic_state(grid)
        if isinstance(cons,str): result='contradiction'; break
        if safe:
            batch_calls+=1
            for q in order_safe(safe,grid):
                if grid[q]!=-2: continue
                if mine[q]: result='contradiction'; break
                reveal(grid,mine,*q); moves+=1; safe_moves+=1
            if result=='contradiction': break
            if int((grid!=-2).sum())==rows*cols-mines: result='win'; break
            continue
        cs=ss.candidates(grid,proven)
        if not cs: result='win'; break
        solver_calls+=1; st=time.perf_counter()
        try: probs,nodes=exact_mine_probs(grid,proven,time_budget=budget)
        except Exception: probs=None; nodes=-1
        dt=time.perf_counter()-st; solver_time+=dt; solver_max=max(solver_max,dt); solver_nodes+=max(0,nodes)
        if probs is None:
            fallback+=1; st=time.perf_counter(); nets=get_nets(); pr=0.5*(nets[0].predict_proba(grid,cs)+nets[1].predict_proba(grid,cs)); k=int(np.argmax(1-pr)); p=cs[k]; pmin=float(pr[k]); source='fallback'
            if collect: decisions.append({'pmin':pmin,'pchosen':pmin,'chosen':p,'kind':'fail' if mine[p] else 'ok','source':'fallback','solve_s':dt,'nodes':int(nodes)})
            if mine[p]: result='loss'; break
            moves+=1; reveal(grid,mine,*p)
            if int((grid!=-2).sum())==rows*cols-mines: result='win'; break
            continue
        else:
            p,pmin=choose_guess_v5(grid,probs,params)
            if pmin <= 1e-9:
                zs=[q for q in cs if probs[q] <= 1e-9]
                if not params.get('batch_exact',True): zs=[p]
                if not zs: zs=[p]
                batch_calls+=1; ok=True
                for q in zs:
                    if grid[q]!=-2: continue
                    if mine[q]: ok=False; break
                    reveal(grid,mine,*q); moves+=1; safe_moves+=1
                if collect: decisions.append({'pmin':0.0,'pchosen':0.0,'chosen':p,'kind':'safe','source':'exact_safe','nzero':len(zs),'solve_s':dt,'nodes':int(nodes)})
                if not ok: result='contradiction'; break
                if int((grid!=-2).sum())==rows*cols-mines: result='win'; break
                continue
            source='guess'; guesses+=1; guess_ps.append(float(pmin)); k=int(params.get('guess_batch_k',1) or 1)
            if k>1:
                chosen=sorted(cs,key=lambda q:(probs[q],q))[:min(k,len(cs))]; p=chosen[0]; source='guess_batch'
            else: chosen=[p]
            guess_clicks+=len(chosen); anymine=any(mine[q] for q in chosen)
            if collect: decisions.append({'pmin':pmin,'pchosen':probs[p],'chosen':p,'kind':'fail' if anymine else 'ok','source':source,'ncells':len(chosen),'solve_s':dt,'nodes':int(nodes)})
            if anymine: result='loss'; break
            guesses_ok+=1
            for q in chosen:
                if grid[q]!=-2: continue
                reveal(grid,mine,*q); moves+=1; safe_moves+=1
            if int((grid!=-2).sum())==rows*cols-mines: result='win'; break
            continue
    return {'seed':seed,'level':level,'result':result,'moves':moves,'safe_moves':safe_moves,'guesses':guesses,'guesses_ok':guesses_ok,'fallback':fallback,'duration':round(time.perf_counter()-t0,3),'solver_calls':solver_calls,'solver_s':round(solver_time,4),'solver_max_s':round(solver_max,4),'solver_nodes':solver_nodes,'batch_calls':batch_calls,'guess_pmin':guess_ps if collect else None,'guess_clicks':guess_clicks,'decisions':decisions if collect else None}
