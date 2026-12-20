"""Train on local-patch + handcrafted constraint features for fallback states."""
import argparse, json, time
from pathlib import Path
import numpy as np
from train_sweepnet_v3 import metrics, make_weights, auc

def predict(W, b, X):
    h = np.maximum(X @ W[0] + b[0], 0); h = np.maximum(h @ W[1] + b[1], 0)
    return 1 / (1 + np.exp(-np.clip((h @ W[2] + b[2]).ravel(), -30, 30)))

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--extra', default='')
    ap.add_argument('--out', required=True)
    ap.add_argument('--epochs', type=int, default=10)
    ap.add_argument('--lr', type=float, default=1e-3)
    ap.add_argument('--bs', type=int, default=4096)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--feedback', default='state')
    ap.add_argument('--target', default='p', choices=['p', 'y'])
    ap.add_argument('--tau', type=float, default=0.05)
    ap.add_argument('--hidden', type=int, nargs=2, default=[256, 128])
    ap.add_argument('--extra-only', action='store_true')
    ap.add_argument('--val-frac', type=float, default=0.2)
    a = ap.parse_args(); t0 = time.time()
    z = np.load(a.data); X = z['X'].astype(np.float32); p = z['p'].astype(np.float32); y = z['y'].astype(np.float32); state = z['state'].astype(np.int32); seed = z['seed'].astype(np.int32)
    Eparts = []
    if a.extra:
        ex = np.load(a.extra)
        Eparts.append((ex['E'] if 'E' in ex.files else ex['B']).astype(np.float32))
    if 'E' in z.files:
        Eparts.insert(0, z['E'].astype(np.float32))
    E = np.concatenate(Eparts, axis=1) if Eparts else None
    if E is not None:
        X = E if a.extra_only else np.concatenate([X, E], axis=1)
    rng = np.random.default_rng(a.seed + 9173); us = np.unique(seed); rng.shuffle(us); nv = max(1, int(round(len(us) * a.val_frac))); vse = set(int(s) for s in us[:nv])
    vam = np.array([int(s) in vse for s in seed]); trm = ~vam
    def remap(mask):
        ids = np.unique(state[mask]); mp = {int(s): i for i, s in enumerate(ids)}; return np.array([mp[int(s)] for s in state[mask]], np.int32), ids
    st, tr_states = remap(trm); sv, va_states = remap(vam)
    Xt, pt, yt, stt = X[trm], p[trm], y[trm], st; Xv, pv, yv, svv = X[vam], p[vam], y[vam], sv
    # standardize using training statistics
    mu = Xt.mean(0); sd = Xt.std(0) + 1e-4; Xt = (Xt - mu) / sd; Xv = (Xv - mu) / sd
    tt = pt if a.target == 'p' else yt
    w = make_weights(pt, stt, yt, a.feedback, a.tau)
    sizes = [X.shape[1]] + a.hidden + [1]; W = []; b = []
    for i in range(3):
        W.append((rng.standard_normal((sizes[i], sizes[i + 1])) * np.sqrt(2 / sizes[i])).astype(np.float32)); b.append(np.zeros(sizes[i + 1], dtype=np.float32))
    ms = [np.zeros_like(q) for q in W + b]; vs = [np.zeros_like(q) for q in W + b]; step = 0; hist = []; best = None
    print('TRAIN rows', len(Xt), 'val rows', len(Xv), 'features', X.shape[1], 'states', len(tr_states), len(va_states), 'feedback', a.feedback, 'init_val', metrics(predict(W,b,Xv), yv,pv,svv), flush=True)
    for ep in range(a.epochs):
        perm = rng.permutation(len(Xt)); lr = a.lr * (0.7 ** ep); tl = 0; tw = 0
        for k0 in range(0, len(Xt), a.bs):
            ii = perm[k0:k0 + a.bs]; A = Xt[ii]; pp = tt[ii]; ww = w[ii]
            h0 = np.maximum(A @ W[0] + b[0], 0); h1 = np.maximum(h0 @ W[1] + b[1], 0)
            logit = (h1 @ W[2] + b[2]).ravel(); q = 1 / (1 + np.exp(-np.clip(logit, -30, 30)))
            qc = np.clip(q, 1e-7, 1 - 1e-7); d = ((q - pp) * ww).astype(np.float32) / len(ii)
            tl += float(-(ww * (pp * np.log(qc) + (1 - pp) * np.log(1 - qc))).sum()); tw += float(ww.sum())
            gW = [None] * 3; gb = [None] * 3
            gW[2] = (h1.T @ d[:, None]).astype(np.float32); gb[2] = np.array([d.sum()], np.float32)
            dh = d[:, None] @ W[2].T; dh *= (h1 > 0); gW[1] = (h0.T @ dh).astype(np.float32); gb[1] = dh.sum(0).astype(np.float32)
            dh = dh @ W[1].T; dh *= (h0 > 0); gW[0] = (A.T @ dh).astype(np.float32); gb[0] = dh.sum(0).astype(np.float32)
            gs = gW + gb; gn = float(np.sqrt(sum(float((g * g).sum()) for g in gs)))
            if gn > 5.0:
                for g in gs: g *= 5.0 / gn
            step += 1
            for j, (g, par) in enumerate(zip(gs, W + b)):
                ms[j] = .9 * ms[j] + .1 * g; vs[j] = .999 * vs[j] + .001 * (g * g)
                par -= lr * (ms[j] / (1 - .9 ** step)) / (np.sqrt(vs[j] / (1 - .999 ** step)) + 1e-8)
        rec = {'epoch': ep, 'train_wbce': round(tl / tw, 5)}; rec.update({('val_' + k): v for k, v in metrics(predict(W, b, Xv), yv, pv, svv).items()})
        hist.append(rec); print('EPOCH', rec, flush=True)
        if best is None or rec['val_top1_true_p'] < best[0]: best = (rec['val_top1_true_p'], [q.copy() for q in W + b], ep, rec['val_soft_bce'])
    Wf, bf = best[1][:3], best[1][3:]
    np.savez(a.out, W0=Wf[0], b0=bf[0], W1=Wf[1], b1=bf[1], W2=Wf[2], b2=bf[2], mu=mu, sd=sd,
             extra=np.array([E is not None, a.extra_only, bool(a.extra) and E is not None]))
    json.dump({'history': hist, 'best_epoch': best[2], 'best_val_top1_true_p': best[0], 'feedback': a.feedback, 'features': int(X.shape[1]), 'elapsed_s': round(time.time() - t0, 2), 'seed': a.seed}, open(a.out + '.meta.json', 'w'), indent=2)
    print('DONE', a.out, 'best', best, 'elapsed', round(time.time() - t0, 1), flush=True)
