"""SweepNet-v3 flat constraint-feature fallback model."""
import numpy as np
import sweep_solver as ss
from fb_features import cand_features, state_extra

class FlatSweepNet:
    def __init__(self, path):
        z = np.load(path, allow_pickle=True)
        self.W = [z['W0'], z['W1'], z['W2']]; self.b = [z['b0'], z['b1'], z['b2']]
        self.mu = z['mu']; self.sd = z['sd']
        flags = z['extra']; self.with_extra = bool(flags[0]); self.extra_only = bool(flags[1])
        self.with_bp = bool(flags[2]) if len(flags) > 2 else False
        self.path = str(path)
    def features(self, grid, cands):
        safe, proven, cons = ss.logic_state(grid)
        proven = set(proven)
        allcand, cons2, p0 = state_extra(grid, proven)
        cands = list(cands)
        E = cand_features(grid, proven, cons2, cands, p0)
        parts = []
        if not self.extra_only:
            parts.append(np.stack([ss.encode_features(grid, *q) for q in cands]).astype(np.float32))
        if self.with_extra:
            parts.append(E)
        if self.with_bp:
            from bp_solver import bp_mine_probs
            bp = bp_mine_probs(grid, proven, iters=30, damping=0.5)
            parts.append(np.array([[bp.get(q, 0.2)] for q in cands], dtype=np.float32))
        X = np.concatenate(parts, axis=1)
        return (X.astype(np.float32) - self.mu) / self.sd
    def predict_proba_from_features(self, X, tta=False):
        h = np.maximum(X @ self.W[0] + self.b[0], 0); h = np.maximum(h @ self.W[1] + self.b[1], 0)
        return 1 / (1 + np.exp(-np.clip((h @ self.W[2] + self.b[2]).ravel(), -30, 30)))
    def predict_proba(self, grid, cands, tta=False):
        return self.predict_proba_from_features(self.features(grid, cands), tta=False)

def load_model(path):
    z = np.load(path, allow_pickle=True)
    if 'mu' in z.files:
        return FlatSweepNet(path)
    from sweepnet import SweepNet
    return SweepNet(path)
