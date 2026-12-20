import numpy as np, random, time, json, sys, os
from sweep_solver import logic_state, choose_safe, encode_features, candidates, neighbors, ROWS,COLS,MINES
T0=time.time(); RNG=np.random.default_rng(20261216); PY=random.Random(20261216)
def new_board(first=(8,15)):
    safearea={first}|set(neighbors(*first))
    inds=[i for i in range(ROWS*COLS) if divmod(i,COLS) not in safearea]
    mi=RNG.choice(inds,size=MINES,replace=False); mine=np.zeros((ROWS,COLS),dtype=bool); mine.flat[mi]=True
    grid=np.full((ROWS,COLS),-2,dtype=np.int8); reveal(grid,mine,first[0],first[1]); return grid,mine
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
def gen_state(grid,mine):
    cs=candidates(grid,set())
    if not cs: return None
    X=np.stack([encode_features(grid,r,c) for r,c in cs]); y=np.array([mine[r,c] for r,c in cs],dtype=np.float32)
    return X,y,cs
def generate(n_games=80,max_steps=160):
    Xs=[]; ys=[]; nstates=0; nlogic=0; nguess=0; wins=0; moves_total=0
    for gi in range(n_games):
        # varied starts in the central region
        first=(int(RNG.integers(4,12)),int(RNG.integers(8,22)))
        grid,mine=new_board(first); moves=1
        for step in range(max_steps):
            safe,proven,cons=logic_state(grid)
            if safe:
                r,c=choose_safe(safe,grid); ok=reveal(grid,mine,r,c); nlogic+=1; moves+=1
                if not ok: break
                if int((grid!=-2).sum())==ROWS*COLS-MINES: wins+=1; break
                continue
            cs=candidates(grid,proven)
            if not cs:
                if int((grid!=-2).sum())==ROWS*COLS-MINES: wins+=1
                break
            st=gen_state(grid,mine)
            if st is not None: Xs.append(st[0]); ys.append(st[1]); nstates+=1
            # random baseline guess, slightly biased to frontier cells adjacent to a number
            frontier=[p for p in cs if any(grid[q]>0 for q in neighbors(*p))]
            p=PY.choice(frontier if frontier and PY.random()<0.8 else cs)
            nguess+=1; moves+=1
            if mine[p]: break
            reveal(grid,mine,*p)
            if int((grid!=-2).sum())==ROWS*COLS-MINES: wins+=1; break
        moves_total+=moves
        if (gi+1)%10==0: print(' gen progress',gi+1,'/',n_games,'states',len(Xs),'elapsed',round(time.time()-T0,1),'logic',nlogic,'guesses',nguess,flush=True)
    X=np.concatenate(Xs); y=np.concatenate(ys).astype(np.float32)
    print('generated',n_games,'games',nstates,'no-safe states',len(X),'samples',round(time.time()-T0,1),'s logic',nlogic,'guesses',nguess,'wins',wins,'mine frac',float(y.mean()),flush=True)
    return X,y,dict(games=n_games,states=nstates,samples=len(X),logic_moves=nlogic,guesses=nguess,sim_wins=wins,baseline_random_win_rate=wins/n_games,generation_seconds=time.time()-T0)
def augment(X,y):
    Xa=[]; ya=[]
    for k in range(8):
        Z=X.reshape(-1,7,7)
        if k>=4: Z=np.transpose(Z,(0,2,1))
        if k%4: Z=np.rot90(Z,k%4,axes=(1,2))
        Xa.append(Z.reshape(len(X),-1)); ya.append(y)
    return np.concatenate(Xa),np.concatenate(ya)
def train(X,y,meta):
    Xa,ya=augment(X,y); idx=RNG.permutation(len(Xa)); nval=max(5000,len(Xa)//10); vi=idx[:nval]; ti=idx[nval:]; Xt=Xa[ti]; yt=ya[ti]; Xv=Xa[vi]; yv=ya[vi]
    sizes=[49,96,48,1]; W=[]; b=[]
    for i in range(3):
        W.append((RNG.standard_normal((sizes[i],sizes[i+1]))*np.sqrt(2/(sizes[i]+sizes[i+1]))).astype(np.float32)); b.append(np.zeros(sizes[i+1],dtype=np.float32))
    ms=[np.zeros_like(q) for q in W+b]; vs=[np.zeros_like(q) for q in W+b]; step=0; bs=2048; epochs=18; lr=2.5e-3; hist=[]
    def forward(A,drop=False):
        h=A; acts=[h]
        for i in range(2):
            z=h@W[i]+b[i]; h=np.maximum(z,0); acts.append(h)
        logit=(h@W[2]+b[2]).ravel(); return logit,acts
    def eval():
        logit,acts=forward(Xv); p=1/(1+np.exp(-np.clip(logit,-30,30))); return p
    for ep in range(epochs):
        perm=RNG.permutation(len(Xt)); lr_e=lr*(0.5**(ep/10))
        for k in range(0,len(Xt),bs):
            ii=perm[k:k+bs]; A=Xt[ii]; yy=yt[ii]; logit,acts=forward(A); p=1/(1+np.exp(-np.clip(logit,-30,30))); dz=(p-yy)/len(ii); gW=[None]*3; gb=[None]*3
            gW[2]=(acts[2].T@dz[:,None]).astype(np.float32); gb[2]=np.array([dz.sum()],dtype=np.float32); dh=dz[:,None]@W[2].T
            for i in [1,0]: dh=dh*(acts[i+1]>0); gW[i]=(acts[i].T@dh).astype(np.float32); gb[i]=dh.sum(0).astype(np.float32); dh=dh@W[i].T
            step+=1; grads=gW+gb
            for j,(g,par) in enumerate(zip(grads,W+b)):
                ms[j]=.9*ms[j]+.1*g; vs[j]=.999*vs[j]+.001*(g*g); mh=ms[j]/(1-.9**step); vh=vs[j]/(1-.999**step); par-=lr_e*mh/(np.sqrt(vh)+1e-8)
        pv=eval(); loss=float(-(yv*np.log(np.clip(pv,1e-6,1))+(1-yv)*np.log(np.clip(1-pv,1e-6,1))).mean()); acc=float(((pv>.5)==yv).mean());
        # AUC
        order=np.argsort(pv); ranks=np.empty(len(pv)); ranks[order]=np.arange(1,len(pv)+1); n1=int(yv.sum()); n0=len(yv)-n1; auc=float((ranks[yv==1].sum()-n1*(n1+1)/2)/(n1*n0)); brier=float(((pv-yv)**2).mean());
        if ep%2==0 or ep==epochs-1: print('epoch',ep,'loss',round(loss,4),'valacc',round(acc,4),'auc',round(auc,4),'brier',round(brier,4),'elapsed',round(time.time()-T0,1),flush=True)
        hist.append(dict(epoch=ep,loss=loss,val_acc=acc,val_auc=auc,val_brier=brier))
    np.savez('sweepnet_weights.npz',W0=W[0],b0=b[0],W1=W[1],b1=b[1],W2=W[2],b2=b[2])
    final={'samples_raw':int(len(X)),'samples_augmented':int(len(Xa)),'val_samples':int(len(Xv)),'parameters':int(sum(p.size for p in W+b)),'architecture':[49,96,48,1],'final_val_acc':acc,'final_val_auc':auc,'final_val_brier':brier,'final_val_logloss':loss,'mine_fraction':float(y.mean()),'epochs':epochs,'batch_size':bs,'history':hist,**meta}
    open('sweepnet_metadata.json','w').write(json.dumps(final))
if __name__=='__main__':
    ng=int(sys.argv[1]) if len(sys.argv)>1 else 400
    X,y,meta=generate(ng); np.savez_compressed('hard_states_dataset.npz',X=X,y=y); train(X,y,meta); print('DONE total',round(time.time()-T0,1),flush=True)