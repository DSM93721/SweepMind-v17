import numpy as np, json, time, sys
from pathlib import Path
T0=time.time(); RNG=np.random.default_rng(20261217)
tr=np.load('v2_train.npz'); va=np.load('v2_val.npz'); old=np.load('hard_states_dataset.npz'); X=np.concatenate([tr['X'].astype(np.float32),old['X'].astype(np.float32)]); y=np.concatenate([tr['y'].astype(np.float32),old['y'].astype(np.float32)]); p=np.concatenate([tr['p'].astype(np.float32),old['y'].astype(np.float32)]); Xv=va['X'].astype(np.float32); yv=va['y'].astype(np.float32); pv=va['p'].astype(np.float32); print('UNION with v1 hard states',len(old['X']),flush=True)
print('train',X.shape,'val',Xv.shape,'p stats train',float(p.mean()),float((p<=1e-9).mean()),float((p>=1-1e-9).mean()),'val',float(pv.mean()),flush=True)
def transform(A,k):
    Z=A.reshape(-1,7,7)
    if k>=4: Z=np.transpose(Z,(0,2,1))
    if k%4: Z=np.rot90(Z,k%4,axes=(1,2))
    return Z.reshape(len(A),-1)
def auc(score,y):
    order=np.argsort(score); ranks=np.empty(len(score),dtype=np.float64); ranks[order]=np.arange(1,len(score)+1); n1=float(y.sum()); n0=len(y)-n1; return float((ranks[y==1].sum()-n1*(n1+1)/2)/(n1*n0))
def predict_v1(net,X):
    ps=[]
    for k in range(8): ps.append(1/(1+np.exp(-np.clip(net._forward(transform(X,k)),-30,30))))
    return np.mean(ps,axis=0)
def predict(params,X):
    W,b=params; ps=[]
    for k in range(8):
        A=transform(X,k); h=np.maximum(A@W[0]+b[0],0); h=np.maximum(h@W[1]+b[1],0); logit=(h@W[2]+b[2]).ravel()
        ps.append(1/(1+np.exp(-np.clip(logit,-30,30))))
    return np.mean(ps,axis=0)
def metrics(q,y,p):
    eps=1e-7; qc=np.clip(q,eps,1-eps); return {'acc':float(((q>.5)==y).mean()),'auc':auc(q,y),'brier_bin':float(((q-y)**2).mean()),'brier_soft':float(((q-p)**2).mean()),'mae_soft':float(np.abs(q-p).mean()),'soft_bce':float(-(p*np.log(qc)+(1-p)*np.log(1-qc)).mean())}
from sweepnet import SweepNet
try:
    v1=SweepNet('sweepnet_weights.npz'); q1=predict_v1(v1,Xv); print('V1 val',metrics(q1,yv,pv),flush=True); Path('v1_val_metrics.json').write_text(json.dumps(metrics(q1,yv,pv),indent=2))
except Exception as e: print('v1 eval failed',e)
sizes=[49,128,96,1]; W=[]; b=[]
for i in range(3): W.append((RNG.standard_normal((sizes[i],sizes[i+1]))*np.sqrt(2/sizes[i])).astype(np.float32)); b.append(np.zeros(sizes[i+1],dtype=np.float32))
ms=[np.zeros_like(q) for q in W+b]; vs=[np.zeros_like(q) for q in W+b]; step=0; bs=4096; epochs=int(sys.argv[1]) if len(sys.argv)>1 else 30; base_lr=1.3e-3; best=(-1,None); hist=[]
def fwd(A):
    z0=A@W[0]+b[0]; h0=np.maximum(z0,0); z1=h0@W[1]+b[1]; h1=np.maximum(z1,0); logit=(h1@W[2]+b[2]).ravel(); return logit,(A,h0,h1)
for ep in range(epochs):
    perm=RNG.permutation(len(X)); lr=base_lr*(0.5**(ep/12)); tl=0.0; nb=0
    for k0 in range(0,len(X),bs):
        ii=perm[k0:k0+bs]; kk=int(RNG.integers(0,8)); A=transform(X[ii],kk); A=np.ascontiguousarray(A); yy=y[ii]; pp=p[ii]; logit,(a,h0,h1)=fwd(A); q=1/(1+np.exp(-np.clip(logit,-30,30))); eps=1e-7; qc=np.clip(q,eps,1-eps); tl+=float(-(pp*np.log(qc)+(1-pp)*np.log(1-qc)).sum()); nb+=len(ii); d=(q-pp).astype(np.float32)/len(ii); gW=[None]*3; gb=[None]*3; gW[2]=(h1.T@d[:,None]).astype(np.float32); gb[2]=np.array([d.sum()],np.float32); dh=d[:,None]@W[2].T; dh*= (h1>0); gW[1]=(h0.T@dh).astype(np.float32); gb[1]=dh.sum(0).astype(np.float32); dh=dh@W[1].T; dh*= (h0>0); gW[0]=(a.T@dh).astype(np.float32); gb[0]=dh.sum(0).astype(np.float32); gs=gW+gb; gn=float(np.sqrt(sum(float((g*g).sum()) for g in gs))); step+=1
        for j,(g,par) in enumerate(zip(gs,W+b)):
            ms[j]=.9*ms[j]+.1*g; vs[j]=.999*vs[j]+.001*(g*g); mh=ms[j]/(1-.9**step); vh=vs[j]/(1-.999**step); par-=lr*mh/(np.sqrt(vh)+1e-8)
    qv=None
    if ep>=4 and (ep%2==0 or ep==epochs-1): qv=predict((W,b),Xv); mm=metrics(qv,yv,pv); print('epoch',ep,'trainloss',round(tl/nb,4),'val', {k:round(v,4) for k,v in mm.items()},'elapsed',round(time.time()-T0,1),flush=True); hist.append({'epoch':ep,'train_soft_bce':tl/nb,**mm})
    if qv is not None and mm['auc']>best[0]: best=(mm['auc'],{'W0':W[0].copy(),'b0':b[0].copy(),'W1':W[1].copy(),'b1':b[1].copy(),'W2':W[2].copy(),'b2':b[2].copy()},mm.copy())
if best[1] is None: best=(0,{'W0':W[0],'b0':b[0],'W1':W[1],'b1':b[1],'W2':W[2],'b2':b[2]},metrics(predict((W+b,),Xv),yv,pv))
np.savez('sweepnet_v2_weights.npz',**best[1]); meta={'version':'v2_soft_exact_posterior','architecture':sizes,'parameters':int(sum(q.size for q in W+b)),'train_rows':int(len(X)),'val_rows':int(len(Xv)),'train_games':int(tr['game'].max()-tr['game'].min()+1),'train_positive_rate':float(y.mean()),'soft_target_mean':float(p.mean()),'best_val_auc':best[0],'best_val_metrics':best[2],'epochs_run':len(hist),'history':hist,'generation':'80? see gen logs'}; open('sweepnet_v2_metadata.json','w').write(json.dumps(meta,indent=2)); print('BEST',best[0],best[2],'total',round(time.time()-T0,1))