import json, sys
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent; sys.path.insert(0,str(HERE))
from train_sweepnet_v3 import metrics, load_weights, predict
z=np.load(HERE/'_work/fallback_v3_dataset.npz'); X=z['X'].astype(np.float32); E=z['E'].astype(np.float32); B=np.load(HERE/'_work/fallback_bp_v3.npz')['B'].astype(np.float32)
p=z['p'].astype(np.float32); y=z['y'].astype(np.float32); state=z['state'].astype(np.int32); seed=z['seed'].astype(np.int32)
rng=np.random.default_rng(11+9173); us=np.unique(seed); rng.shuffle(us); nv=max(1,int(round(len(us)*.2))); vse=set(int(s) for s in us[:nv]); vam=np.array([int(s) in vse for s in seed])
Xv=X[vam]; Ev=E[vam]; Bv=B[vam]; pv=p[vam]; yv=y[vam]; sv=state[vam]
ids=np.unique(sv); mp={int(s):i for i,s in enumerate(ids)}; sv=np.array([mp[int(s)] for s in sv],np.int32)
res={}; nval_states=len(ids); nval_rows=len(Xv); print('VAL rows',nval_rows,'states',nval_states,'seeds',len(vse))
# legacy ensemble
qs=[]
for fn in ['sweepnet_v2a_weights.npz','sweepnet_v2_weights.npz']:
 W,b=load_weights(HERE/fn); qs.append(predict(W,b,Xv,tta=True))
qlegacy=np.mean(qs,axis=0); res['v8_ensemble_legacy']=metrics(qlegacy,yv,pv,sv); print('v8_ensemble_legacy',res['v8_ensemble_legacy'])
for name,fn,cols in [('v3b_flat_state','_work/v3b_flat_state.npz',[Xv,Ev]),('v3c_flat_bp','_work/v3c_flat_bp.npz',[Xv,Ev,Bv]),('v3c_uniform','_work/v3c_uniform.npz',[Xv,Ev,Bv]),('v3c_focus','_work/v3c_focus.npz',[Xv,Ev,Bv])]:
 path=HERE/fn
 if not path.exists(): continue
 m=np.load(path,allow_pickle=True); Z=(np.concatenate(cols,axis=1)-m['mu'])/m['sd']; W=[m['W0'],m['W1'],m['W2']]; b=[m['b0'],m['b1'],m['b2']]
 h=np.maximum(Z@W[0]+b[0],0); h=np.maximum(h@W[1]+b[1],0); q=1/(1+np.exp(-np.clip((h@W[2]+b[2]).ravel(),-30,30)))
 res[name]=metrics(q,yv,pv,sv); print(name,res[name])
res['_meta']={'rows':int(nval_rows),'states':int(nval_states),'val_seeds':int(len(vse)),'split_seed':11}
json.dump(res,open(HERE/'_work/fallback_validation_metrics_seed11.json','w'),indent=2)
print('saved')
