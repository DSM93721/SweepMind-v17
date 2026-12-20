import numpy as np, time, json, os, sys, pickle
from multiprocessing import Pool
from sweep_solver import ROWS,COLS,MINES,neighbors,logic_state,choose_safe,candidates,encode_features
from exact_solver import exact_mine_probs,EnumLimit
from sweepnet import SweepNet
CAP=36; MAXCAND=96
def board_from_seed(seed,first=(8,15)):
    rng=np.random.default_rng(seed); safearea={first}|set(neighbors(*first)); inds=[i for i in range(ROWS*COLS) if divmod(i,COLS) not in safearea]; mi=rng.choice(inds,size=MINES,replace=False); mine=np.zeros((ROWS,COLS),bool); mine.flat[mi]=True; grid=np.full((ROWS,COLS),-2,np.int8); reveal(grid,mine,*first); return grid,mine
def reveal(grid,mine,r,c):
    if mine[r,c]: return False
    st=[(r,c)]
    while st:
        rr,cc=st.pop()
        if grid[rr,cc]!=-2: continue
        n=sum(1 for q in neighbors(rr,cc) if mine[q]); grid[rr,cc]=n
        if n==0:
            for q in neighbors(rr,cc):
                if grid[q]==-2 and not mine[q]: st.append(q)
    return True
_net=None
def gen_one(seed):
    global _net
    if _net is None: _net=SweepNet()
    grid,mine=board_from_seed(seed); rng=np.random.default_rng(seed+777777); blocks=[]; dec=0; guesses=0; gok=0; safe_exact=0; fallback=0; t0=time.time()
    while True:
        safe,proven,cons=logic_state(grid)
        if safe:
            p=choose_safe(safe,grid); safe_exact+=0
        else:
            cs=candidates(grid,proven)
            if not cs: break
            try: probs,nodes=exact_mine_probs(grid,proven,limit=15000)
            except EnumLimit: probs=None
            dec+=1
            if probs is None:
                fallback+=1; pr=_net.predict_proba(grid,cs); p=cs[int(np.argmax(1-pr))]; minp=1-float(pr.max())
            else:
                p=min(cs,key=lambda q: probs[q]); minp=float(probs[p])
            # soft-target reservoir: random whole-state blocks across the whole game
            if probs is not None and dec and (len(blocks)<CAP or rng.random()<CAP/dec):
                chosen_set={p}
                if len(cs)>MAXCAND:
                    rest=[q for q in cs if q!=p]; take=rng.choice(len(rest),size=MAXCAND-1,replace=False); pick=[p]+[rest[i] for i in take]
                else: pick=list(cs)
                X=np.stack([encode_features(grid,*q) for q in pick]).astype(np.float32); y=np.array([mine[q] for q in pick],dtype=np.float32); ps=np.array([probs[q] for q in pick],dtype=np.float32)
                if len(blocks)<CAP: blocks.append((X,y,ps))
                else:
                    j=int(rng.integers(0,dec));
                    if j<CAP: blocks[j]=(X,y,ps)
            if minp>1e-12:
                guesses+=1
        if mine[p]: break
        reveal(grid,mine,*p)
        if int((grid!=-1).sum())==ROWS*COLS-MINES: result='win'; break
    else: pass
    try: result
    except NameError: result='win' if int((grid!=-1).sum())==ROWS*COLS-MINES else 'loss'
    Xs=np.concatenate([b[0] for b in blocks]) if blocks else np.zeros((0,49),np.float32); ys=np.concatenate([b[1] for b in blocks]) if blocks else np.zeros(0,np.float32); ps=np.concatenate([b[2] for b in blocks]) if blocks else np.zeros(0,np.float32); gids=np.full(len(ys),seed,np.int32)
    return Xs,ys,ps,gids,{'seed':seed,'result':result,'blocks':len(blocks),'rows':len(ys),'decisions':dec,'guesses':guesses,'fallback':fallback,'duration':time.time()-t0}
if __name__=='__main__':
    a=sys.argv[1]; n=int(sys.argv[2]); off=int(sys.argv[3]); workers=int(sys.argv[4]) if len(sys.argv)>4 else 4; seeds=list(range(off,off+n)); t=time.time(); print('start',a,n,'seeds',off,off+n-1,'workers',workers,flush=True)
    res=[]
    with Pool(workers) as pool:
        for i,r in enumerate(pool.imap_unordered(gen_one,seeds,chunksize=1),1):
            res.append(r); print('PROGRESS',a,i,'/',n,'seed',r[4]['seed'],r[4]['result'],'rows',r[4]['rows'],'dec',r[4]['decisions'],'dt',round(r[4]['duration'],1),flush=True)
            if i%5==0:
                Xp=np.concatenate([q[0] for q in res]); yp=np.concatenate([q[1] for q in res]); psp=np.concatenate([q[2] for q in res]); gp=np.concatenate([q[3] for q in res]); np.savez_compressed('v2_'+a+'_partial.npz',X=Xp,y=yp,p=psp,game=gp); json.dump([q[4] for q in res],open('v2_'+a+'_partial_info.json','w'))
    X=np.concatenate([r[0] for r in res]); y=np.concatenate([r[1] for r in res]); ps=np.concatenate([r[2] for r in res]); gids=np.concatenate([r[3] for r in res]); info=[r[4] for r in res]
    np.savez_compressed('v2_'+a+'.npz',X=X,y=y,p=ps,game=gids); json.dump(info,open('v2_'+a+'_info.json','w'),indent=2)
    print('done',len(X),'rows',len(info),'games','wins',sum(r['result']=='win' for r in info),'fallback',sum(r['fallback'] for r in info),'elapsed',round(time.time()-t,1),'p mean',round(float(ps.mean()),3),'p0',float((ps<=1e-9).mean()),'p1',float((ps>=1-1e-9).mean()),flush=True)