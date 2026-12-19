# -*- coding: utf-8 -*-
"""v12.1 IntuitionCalibrator: learn to correct the fast probability field.

The v12 timeout branch used raw SweepNet-v2 local-patch probabilities.  Those are *not*
constraint-conditioned posterior probabilities: on diagnostic states their argmin had
mean exact p ~0.246 while the true p_min was ~0.182.  Here a small candidate-level model
is trained by stochastic gradient descent (Adam, soft-BCE) to predict the exact posterior
mine probability from:
  * the fast field logit (explicit prior),
  * cheap constraint features (certainty/structural evidence from revealed clues),
  * stochastic ghost-cloud moments (latent uncertainty / zero-zone information).
Weights are learned by mathematical optimisation on exact-belief teacher labels from
virtual states; no manual beta/zdeg weights are used in the calibrated click score.
"""
import numpy as np
from v9_engine import get_nets
from v12_latent import LatentCloud, cloud_seed
import sweep_solver as ss

FEATURE_NAMES = [
 'deg','rev','rev_sum','adj_cons','min_ratio','max_ratio','mean_ratio','sum_L','sum_need','len_hid','len_rev','p0','log_cands','log_cons','all_ratio_mean','all_ratio_std','row','col','edge_r','edge_c','nrat_n','nrat_min','nrat_mean',
 'q_logit','cloud_pzero_cond','cloud_zdeg','cloud_ghost_entropy','cloud_eopen_local','cloud_deg'
]

def fast_cand_features(grid, proven, cons, cands, p0):
    """Exact copy of fb_features.cand_features minus its redundant logic_state() call."""
    proven = set(proven)
    rows, cols = grid.shape
    cons_by_cell = {}
    for U, need in cons:
        for q in U:
            cons_by_cell.setdefault(q, []).append((len(U), need))
    all_ratios = [need / len(U) for U, need in cons if U]
    out = []
    for q in cands:
        r, c = q
        nb = list(ss.neighbors(r, c))
        hid = [z for z in nb if grid[z] == -2 and z not in proven]
        rev = [z for z in nb if grid[z] >= 0]
        adj_cons = cons_by_cell.get(q, [])
        ratios = [need / L for L, need in adj_cons]
        nrat = []
        for z in hid:
            rr = [need / L for L, need in cons_by_cell.get(z, []) if need]
            if rr: nrat.append(min(rr))
        out.append([
            len(hid) / 8.0, len(rev) / 8.0, sum(int(grid[z]) for z in rev) / 40.0,
            len(adj_cons) / 8.0, (min(ratios) if ratios else p0), (max(ratios) if ratios else p0),
            (sum(ratios) / len(ratios) if ratios else p0), sum(L for L, need in adj_cons) / 80.0,
            sum(need for L, need in adj_cons) / 40.0, len(hid), len(rev), p0, np.log1p(len(cands)) / 6.0,
            np.log1p(len(cons)) / 4.0, (np.mean(all_ratios) if all_ratios else p0),
            (np.std(all_ratios) if all_ratios else 0.0), r / (rows - 1), c / (cols - 1),
            min(r, rows - 1 - r) / 7.5, min(c, cols - 1 - c) / 14.5,
            len(nrat) / 8.0, (min(nrat) if nrat else p0), (np.mean(nrat) if nrat else p0)])
    return np.asarray(out, dtype=np.float32) if out else np.zeros((0,23),dtype=np.float32)


def field_probs(grid, proven, candidates, params=None):
    params = params or {}; cs = list(candidates)
    nets = get_nets(params.get('intuition_paths', params.get('fallback_paths')))
    sw = sum(n.predict_proba(grid, cs, tta=False) for n in nets) / len(nets)
    return np.asarray(sw, dtype=np.float64)


def candidate_features(grid, proven, cons, candidates, q, cloud):
    """Return (N,29) raw features; q is the fast field in candidate order."""
    cs = list(candidates); q = np.asarray(q, dtype=np.float64); p0 = (ss.MINES - len(proven)) / max(1, len(cs))
    E = fast_cand_features(grid, proven, cons, cs, p0)
    ql = np.log(np.clip(q, 1e-5, 1 - 1e-5) / np.clip(1 - q, 1e-5, 1 - 1e-5))[:, None]
    cf = []
    for c in cs:
        s = cloud.features(c)
        cf.append([s['p_zero_cond'], s['zdeg'], s['ghost_entropy'], s['eopen_local'], s['deg']])
    cf = np.asarray(cf, dtype=np.float32)
    return np.concatenate([E.astype(np.float32), ql.astype(np.float32), cf], axis=1)


_CALIB_CACHE = {}
def load_calibrator(path='v12_1_calibrator.npz'):
    if path not in _CALIB_CACHE: _CALIB_CACHE[path] = CalibNet(path)
    return _CALIB_CACHE[path]


def calibrated_decision(grid, proven, cons, cs, q0, cloud, params, net=None):
    """v12.1 fast decision: calibrate q0, prune obvious-mine uncertainty, rebuild cloud.

    Exact evidence (proven mines) was already excluded from `cs`; an additional calibrated
    threshold removes cells whose learned mine probability is >= tau_mine from action and
    pins them to label 9 (certainty) in the ghost cloud.  Obvious-safe cells (<= tau_safe)
    are pinned safe.  The click itself minimises the learned calibrated probability, so all
    explicit/latent/uncertainty/action features contribute with learned weights only.
    """
    cs = list(cs); q0 = np.asarray(q0, dtype=np.float64)
    if net is None: net = load_calibrator(params.get('calibrator_path', 'v12_1_calibrator.npz'))
    p_hat = net.predict_candidates(grid, proven, cons, cs, q0, cloud)
    tau_m = float(params.get('obvious_mine_threshold', 0.90)); tau_s = float(params.get('obvious_safe_threshold', 0.01))
    mine_mask = p_hat >= tau_m; safe_mask = p_hat <= tau_s
    if bool(mine_mask.all()): mine_mask[:] = False  # never leave zero actionable candidates
    q_final = p_hat.copy(); q_final[mine_mask] = 1.0; q_final[safe_mask] = 0.0
    # Rebuild the ghost cloud *after* hard-evidence clamping; obvious mines have zero
    # residual uncertainty and are never sampled as safe.
    cloud2 = LatentCloud(grid, cs, mine_probs={c: float(v) for c, v in zip(cs, q_final)}, n=cloud.n,
                         seed=(cloud_seed(grid) ^ 0x1234ABCD) & 0xFFFFFFFF)
    actionable = np.flatnonzero(~mine_mask)
    k = int(actionable[int(np.argmin(q_final[actionable]))]) if len(actionable) else int(np.argmin(p_hat))
    return cs[k], float(p_hat[k]), int(actionable.size), int(mine_mask.sum()), int(safe_mask.sum()), cloud2, q_final, p_hat


class CalibNet:
    def __init__(self, path=None):
        self.path = path
        if path:
            z = np.load(path); self.mu = z['mu'].astype(np.float64); self.sd = z['sd'].astype(np.float64)
            self.W = [z['W0'].astype(np.float64), z['W1'].astype(np.float64), z['W2'].astype(np.float64)]
            self.b = [z['b0'].astype(np.float64), z['b1'].astype(np.float64), z['b2'].astype(np.float64)]
        else:
            self.mu = None; self.sd = None; self.W = None; self.b = None

    def predict_from_raw(self, Xraw):
        X = (np.asarray(Xraw, dtype=np.float64) - self.mu) / self.sd
        h = np.maximum(X @ self.W[0] + self.b[0], 0.0); h = np.maximum(h @ self.W[1] + self.b[1], 0.0)
        logit = (h @ self.W[2] + self.b[2]).ravel()
        return 1.0 / (1.0 + np.exp(-np.clip(logit, -30, 30))), logit

    def predict_candidates(self, grid, proven, cons, candidates, q, cloud):
        X = candidate_features(grid, proven, cons, candidates, q, cloud)
        return self.predict_from_raw(X)[0]

    def save(self, path, hist, extra=None):
        np.savez(path, W0=self.W[0], b0=self.b[0], W1=self.W[1], b1=self.b[1], W2=self.W[2], b2=self.b[2], mu=self.mu, sd=self.sd)
        import json
        meta = {'feature_names': FEATURE_NAMES, 'history': hist, 'n_features': len(FEATURE_NAMES), 'architecture': [len(FEATURE_NAMES),32,16,1]}
        if extra: meta.update(extra)
        open(str(path)+'.meta.json','w',encoding='utf-8').write(json.dumps(meta,ensure_ascii=False,indent=2))

    @staticmethod
    def fit(X, p, seed, epochs=24, lr=2e-3, hidden=32, state=None, log=print):
        """Adam soft-BCE. p = exact posterior mine probability (teacher)."""
        X = np.asarray(X, dtype=np.float64); p = np.asarray(p, dtype=np.float64); n = len(X); rng = np.random.default_rng(seed)
        mu = X.mean(0); sd = X.std(0) + 1e-4; Z = ((X - mu) / sd).astype(np.float32)
        sizes = [Z.shape[1], hidden, 16, 1]
        W = [(rng.standard_normal((sizes[i], sizes[i+1])) * np.sqrt(2.0/sizes[i])).astype(np.float32) for i in range(3)]; b = [np.zeros(sizes[i+1], dtype=np.float32) for i in range(3)]
        params = W + b; ms = [np.zeros_like(q) for q in params]; vs = [np.zeros_like(q) for q in params]
        # state-balanced weights: each exact state contributes equal total mass to the loss
        w = np.ones(n, dtype=np.float32)
        if state is not None:
            ids, cnt = np.unique(state, return_counts=True); mp = dict(zip(ids.tolist(), cnt.tolist())); w = np.array([1.0/mp[int(s)] for s in state], dtype=np.float32); w *= n / w.sum()
        step = 0; hist = []; best = (1e9, None, -1)
        bs = 4096
        for ep in range(epochs):
            perm = rng.permutation(n); total = 0.0; tw = 0.0
            for k0 in range(0, n, bs):
                ii = perm[k0:k0+bs]; A = Z[ii]; pp = p[ii].astype(np.float32); ww = w[ii]
                h0 = np.maximum(A @ W[0] + b[0], 0); h1 = np.maximum(h0 @ W[1] + b[1], 0); logit = (h1 @ W[2] + b[2]).ravel(); qv = 1/(1+np.exp(-np.clip(logit,-30,30)))
                eps = 1e-7; qc = np.clip(qv,eps,1-eps); total += float(-(ww*(pp*np.log(qc)+(1-pp)*np.log(1-qc))).sum()); tw += float(ww.sum())
                d = ((qv-pp)*ww).astype(np.float32)/float(ww.sum())
                gW=[None]*3; gb=[None]*3; gW[2]=(h1.T@d[:,None]).astype(np.float32); gb[2]=np.array([d.sum()],np.float32); dh=d[:,None]@W[2].T; dh*=(h1>0); gW[1]=(h0.T@dh).astype(np.float32); gb[1]=dh.sum(0).astype(np.float32); dh=dh@W[1].T; dh*=(h0>0); gW[0]=(A.T@dh).astype(np.float32); gb[0]=dh.sum(0).astype(np.float32)
                gs=gW+gb; gn=float(np.sqrt(sum(float((g*g).sum()) for g in gs)));
                if gn>5.0:
                    for g in gs: g*=5.0/gn
                step+=1
                for j,(g,par) in enumerate(zip(gs,params)):
                    ms[j]=.9*ms[j]+.1*g; vs[j]=.999*vs[j]+.001*(g*g); par -= lr*(ms[j]/(1-.9**step))/(np.sqrt(vs[j]/(1-.999**step))+1e-8)
            rec={'epoch':ep,'train_wbce':round(total/max(tw,1e-9),5)}; hist.append(rec); log('EPOCH '+str(rec))
            if rec['train_wbce'] < best[0]: best=(rec['train_wbce'], [q.copy() for q in params], ep)
        net=CalibNet(); net.mu=mu; net.sd=sd; net.W=best[1][:3]; net.b=best[1][3:]
        return net,hist
