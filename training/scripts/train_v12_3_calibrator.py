# -*- coding: utf-8 -*-
"""Larger-data v12.3 calibrator: old dev + 800 new virtual seeds, same validation split."""
import json,time
from pathlib import Path
import numpy as np
from v12_1_calibrator import CalibNet
HERE=Path(__file__).resolve().parent
old=np.load(HERE.parent/'Minesweep_AI_v12_1'/'_work'/'v12_1_calib_dataset.npz'); new=np.load(HERE/'_work'/'v12_3_new_calib_dataset.npz')
X=np.concatenate([old['X'],new['X']],0).astype(np.float32); p=np.concatenate([old['p'],new['p']],0).astype(np.float64); seed=np.concatenate([old['seed'],new['seed']]); st=np.concatenate([old['state'],new['state']+100000]); tr=(seed<110300)|(seed>=130000); va=(seed>=110300)&(seed<110400)
print('train rows',int(tr.sum()),'val rows',int(va.sum()),'train states',len(np.unique(st[tr])),'val states',len(np.unique(st[va]))); print('by dataset',len(old['X']),len(new['X']),flush=True)
def top_metrics(pred_raw, labels, sts):
 pred=np.asarray(pred_raw); chosen=[]; mins=[]; exact=0
 for s in np.unique(sts):
  m=sts==s; idx=np.flatnonzero(m); k=idx[int(np.argmin(pred[m]))]; chosen.append(float(labels[k])); mins.append(float(labels[m].min())); exact+=int(labels[k]<=labels[m].min()+1e-12)
 chosen=np.array(chosen); mins=np.array(mins); eps=1e-7; pc=np.clip(pred,eps,1-eps)
 return {'top1_true_p':round(float(chosen.mean()),5),'top1_oracle_gap':round(float((chosen-mins).mean()),5),'top1_matches_exact_min':round(100*exact/len(np.unique(sts)),1),'soft_bce':round(float(-(labels*np.log(pc)+(1-labels)*np.log(1-pc)).mean()),5),'mae':round(float(np.abs(pred-labels).mean()),5)}
q0=1/(1+np.exp(-X[:,23])); print('RAW FIELD VAL',top_metrics(q0[va],p[va],st[va]),flush=True)
t=time.perf_counter(); net,hist=CalibNet.fit(X[tr],p[tr],seed=33,epochs=20,lr=1.5e-3,hidden=64,state=st[tr],log=lambda s:print(s,flush=True)); pv,_=net.predict_from_raw(X[va]); mv=top_metrics(pv,p[va],st[va]); print('VAL v12.3',mv,'elapsed',round(time.perf_counter()-t,1),flush=True)
oldmeta=json.load(open(HERE.parent/'Minesweep_AI_v12_1'/'v12_1_calibrator.npz.meta.json',encoding='utf-8')); print('v12.1 old VAL',oldmeta['val_metrics'])
net.save(HERE/'v12_3_calibrator.npz',hist,{'train_seeds':'110000-110299 + 130000-130799','val_seeds':[110300,110400],'train_states':int(len(np.unique(st[tr]))),'train_rows':int(tr.sum()),'val_metrics':mv,'baseline_val':top_metrics(q0[va],p[va],st[va]),'previous_v12_1_val':oldmeta['val_metrics'],'elapsed_s':round(time.perf_counter()-t,1),'architecture':[29,64,16,1]})
