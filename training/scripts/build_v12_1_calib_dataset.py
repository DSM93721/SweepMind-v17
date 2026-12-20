# -*- coding: utf-8 -*-
"""Collect exact-posterior teacher labels for v12.1 IntuitionCalibrator on virtual states."""
import gzip,pickle,time,json,sys
from multiprocessing import Pool
from pathlib import Path
import numpy as np
import sweep_solver as ss
from v9_engine import get_nets
from v12_latent import LatentCloud,cloud_seed
from v12_1_calibrator import candidate_features, field_probs
HERE=Path(__file__).resolve().parent
PARAMS={'intuition_paths':['sweepnet_v2a_weights.npz','sweepnet_v2_weights.npz']}
def init():
    global NETS
    import v9_engine
    v9_engine._NETS={}
def job(row):
    ss.set_spec(16,30,99)
    seed=int(row['seed']); out=[]; idx=0
    for gs in row['guess_states']:
        g=np.array(gs['grid'],np.int8); cs=[tuple(c) for c in gs['candidates']]; p=np.asarray(gs['probs'],dtype=np.float32)
        proven=set(map(tuple,gs['proven'])); cons=ss.logic_state(g)[2]
        if isinstance(cons,str): continue
        q=field_probs(g,proven,cs,PARAMS); cloud=LatentCloud(g,cs,mine_probs={c:float(v) for c,v in zip(cs,q)},n=64,seed=cloud_seed(g))
        X=candidate_features(g,proven,cons,cs,q,cloud)
        out.append((X,p,seed,idx)); idx+=1
    return out
if __name__=='__main__':
    D=pickle.load(gzip.open(r'..\Minesweep_AI_v11\_work\v11_diag_baseline_dev.pkl.gz','rb')); rows=D['rows']; t=time.perf_counter()
    # Put rows in deterministic order, parallel across games
    allout=[]; state_id=0
    with Pool(8,initializer=init) as pool:
        for gi,res in enumerate(pool.imap(job,rows,chunksize=1)):
            if gi%50==0: print('row',gi,'/',len(rows),'elapsed',round(time.perf_counter()-t,1),flush=True)
            for X,p,seed,idx in res:
                allout.append((X,p,seed,state_id)); state_id+=1
    X=np.concatenate([a[0] for a in allout],axis=0); p=np.concatenate([a[1] for a in allout]); seed=np.concatenate([np.full(len(a[1]),a[2],np.int32) for a in allout]); state=np.concatenate([np.full(len(a[1]),a[3],np.int32) for a in allout]);
    np.savez_compressed(HERE/'_work'/'v12_1_calib_dataset.npz',X=X.astype(np.float32),p=p.astype(np.float32),seed=seed,state=state)
    meta={'n_states':len(allout),'n_rows':int(len(X)),'n_features':int(X.shape[1]),'train_seeds':[110000,110300],'val_seeds':[110300,110400],'elapsed_s':round(time.perf_counter()-t,1)}
    (HERE/'_work'/'v12_1_calib_dataset_meta.json').write_text(json.dumps(meta,indent=2),encoding='utf-8'); print('DONE',meta)
