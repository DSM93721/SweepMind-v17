"""Merge on-policy labels + compute constraint features for SweepNet-v3."""
import gzip, json, pickle, sys, time
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sweep_solver as ss
from fb_features import cand_features, state_extra

PARTS = [
    ('_work/onpolicy_94000_95000.pkl.gz', '_work/fallback_labels_94000_95000.npz'),
    ('_work/onpolicy_95000_97000.pkl.gz', '_work/fallback_labels_95000_97000.npz'),
]

def build(parts=PARTS):
    ss.set_spec(16, 30, 99)
    allX=[]; allE=[]; allp=[]; ally=[]; alls=[]; allseed=[]; off=0; stats=[]
    for k,(col,lab) in enumerate(parts):
        cpath=HERE/col; lpath=HERE/lab
        if not lpath.exists(): print('SKIP missing',lpath); continue
        d=pickle.load(gzip.open(cpath,'rb')); meta=json.load(open(str(lpath)+'.meta.json'))
        snaps=[s for r in d['records'] for s in r.get('snapshots',[])]
        seeds=[r['seed'] for r in d['records'] for s in r.get('snapshots',[])]
        z=np.load(lpath); rows=len(z['p'])
        E=np.zeros((rows,23),np.float32); seedrow=np.zeros(rows,np.int32); t0=time.time(); cur=0
        for i,orig in enumerate(meta['states']):
            snap=snaps[orig]; grid=np.array(snap['grid']); proven=set(map(tuple,snap['proven'])); cands=[tuple(c) for c in snap['candidates']]
            _,cons,p0=state_extra(grid,proven)
            ee=cand_features(grid,proven,cons,cands,p0)
            n=len(ee); assert n==int((z['state']==i).sum()), (n,int((z['state']==i).sum()))
            E[cur:cur+n]=ee; seedrow[cur:cur+n]=seeds[orig]; cur+=n
        assert cur==rows
        allX.append(z['X'].astype(np.float32)); allE.append(E); allp.append(z['p'].astype(np.float32)); ally.append(z['y'].astype(np.float32)); alls.append(z['state'].astype(np.int32)+off); allseed.append(seedrow)
        stats.append({'part':k,'rows':rows,'states':len(meta['states']),'seeds':len(set(seedrow.tolist())),'label_file':lab,'state_offset':off})
        off+=len(meta['states']); print('PART',k,'rows',rows,'states',len(meta['states']),'sec',round(time.time()-t0,1),flush=True)
    out=HERE/'_work/fallback_v3_dataset.npz'
    np.savez_compressed(out,X=np.concatenate(allX),E=np.concatenate(allE),p=np.concatenate(allp),y=np.concatenate(ally),state=np.concatenate(alls),seed=np.concatenate(allseed))
    json.dump(stats,open(str(out)+'.parts.json','w'),indent=2)
    print('SAVED',out,'rows',sum(len(x) for x in allp),'states',off,'seeds',len(set(np.concatenate(allseed).tolist())))

if __name__=='__main__': build()
