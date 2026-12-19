import numpy as np, json, os
from sweep_solver import encode_features,ROWS,COLS
class SweepNet:
    def __init__(self,path='sweepnet_weights.npz'):
        z=np.load(path); self.W=[z['W0'],z['W1'],z['W2']]; self.b=[z['b0'],z['b1'],z['b2']]
        self.meta=json.load(open('sweepnet_metadata.json')) if os.path.exists('sweepnet_metadata.json') else {}
    def _forward(self,X):
        h=X.astype(np.float32)
        h=np.maximum(h@self.W[0]+self.b[0],0); h=np.maximum(h@self.W[1]+self.b[1],0); z=(h@self.W[2]+self.b[2]).ravel(); return z
    def predict_proba_from_features(self,X,tta=True):
        if not tta: return 1/(1+np.exp(-np.clip(self._forward(X),-30,30)))
        ps=[]; A=X.reshape(-1,7,7)
        for k in range(8):
            Z=np.transpose(A,(0,2,1)) if k>=4 else A
            if k%4: Z=np.rot90(Z,k%4,axes=(1,2))
            ps.append(1/(1+np.exp(-np.clip(self._forward(Z.reshape(len(X),-1)),-30,30))))
        return np.mean(ps,axis=0)
    def predict_proba(self,grid,cands,tta=True):
        X=np.stack([encode_features(grid,r,c) for r,c in cands])
        return self.predict_proba_from_features(X,tta)