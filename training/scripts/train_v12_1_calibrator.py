# -*- coding: utf-8 -*-
"""Optimise v12.1 calibrator weights by Adam on exact posterior soft labels."""
import json,time
from pathlib import Path
import numpy as np
from v12_1_calibrator import CalibNet
HERE=Path(__file__).resolve().parent
z=np.load(HERE/'_work'/'v12_1_calib_dataset.npz'); X=z['X'].astype(np.float32); p=z['p'].astype(np.float64); seed=z['seed']; state=z['state']; tr=seed<110300; va=~tr
print('train rows',int(tr.sum()),'val rows',int(va.sum()),'train states',len(np.unique(state[tr])),'val states',len(np.unique(state[va])),flush=True)
def top_metrics(pred_raw, labels=p, st=state, mask=None):
    if mask is None: mask=np.ones(len(pred_raw),bool)
    pred=np.asarray(pred_raw)[mask]; lab=labels[mask]; sts=st[mask]; chosen=[]; mins=[]; exact=0
    for s in np.unique(sts):
        m=sts==s; idx=np.flatnonzero(m); k=idx[int(np.argmin(pred[m]))]; chosen.append(float(lab[k])); mins.append(float(lab[m].min())); exact+=int(lab[k]<=lab[m].min()+1e-12)
    chosen=np.array(chosen); mins=np.array(mins); eps=1e-7; pc=np.clip(pred,eps,1-eps)
    return {'top1_true_p':round(float(chosen.mean()),5),'top1_oracle_gap':round(float((chosen-mins).mean()),5),'top1_matches_exact_min':round(100*exact/len(np.unique(sts)),1),'soft_bce':round(float(-(lab*np.log(pc)+(1-lab)*np.log(1-pc)).mean()),5),'mae':round(float(np.abs(pred-lab).mean()),5)}
q0=1/(1+np.exp(-X[:,23]))  # raw fast field baseline
print('BASELINE q val',top_metrics(q0,mask=va),flush=True)
t=time.perf_counter(); net,hist=CalibNet.fit(X[tr],p[tr],seed=12,epochs=28,lr=1.5e-3,hidden=32,state=state[tr],log=lambda s:print(s,flush=True));
pv,_=net.predict_from_raw(X[va]); pt,_=net.predict_from_raw(X[tr]); mv=top_metrics(pv,labels=p[va],st=state[va]); mt=top_metrics(pt,labels=p[tr],st=state[tr])
print('TRAIN',mt,'VAL',mv,'elapsed',round(time.perf_counter()-t,1),flush=True)
net.save(HERE/'v12_1_calibrator.npz',hist,{'train_seeds':[110000,110300],'val_seeds':[110300,110400],'train_metrics':mt,'val_metrics':mv,'baseline_val':top_metrics(q0,mask=va),'elapsed_s':round(time.perf_counter()-t,1)})
(HERE/'_work'/'train_v12_1_calibrator.log').write_text('\n'.join([json.dumps({'epoch':i,'train_wbce':h['train_wbce']}) for i,h in enumerate(hist)]+[json.dumps({'train':mt}),json.dumps({'val':mv}),json.dumps({'baseline_val':top_metrics(q0,mask=va)})]),encoding='utf-8')
