"""Fine-tune / retrain SweepNet-v2 with v3 feedback variants (numpy only).

Training data here are *virtual-only* on-policy fallback contexts labelled
offline with exact posteriors.  Validation is grouped by seed so no board from
a training seed is used for checkpoint/model selection.
"""
import argparse, json, os, sys, time
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
ARCH = [49, 128, 96, 1]


def transform(A, k):
    Z = A.reshape(-1, 7, 7)
    if k >= 4:
        Z = np.transpose(Z, (0, 2, 1))
    if k % 4:
        Z = np.rot90(Z, k % 4, axes=(1, 2))
    return Z.reshape(len(A), -1)


def load_weights(path):
    z = np.load(path)
    return [z['W0'].astype(np.float32), z['W1'].astype(np.float32), z['W2'].astype(np.float32)], \
           [z['b0'].astype(np.float32), z['b1'].astype(np.float32), z['b2'].astype(np.float32)]


def init_weights(seed, sizes=ARCH):
    rng = np.random.default_rng(seed); W = []; b = []
    for i in range(3):
        W.append((rng.standard_normal((sizes[i], sizes[i + 1])) * np.sqrt(2 / sizes[i])).astype(np.float32))
        b.append(np.zeros(sizes[i + 1], dtype=np.float32))
    return W, b


def predict(W, b, X, tta=True):
    if not tta:
        h = np.maximum(X.astype(np.float32) @ W[0] + b[0], 0)
        h = np.maximum(h @ W[1] + b[1], 0)
        return 1 / (1 + np.exp(-np.clip((h @ W[2] + b[2]).ravel(), -30, 30)))
    ps = []
    for k in range(8):
        A = transform(X, k)
        h = np.maximum(A @ W[0] + b[0], 0)
        h = np.maximum(h @ W[1] + b[1], 0)
        ps.append(1 / (1 + np.exp(-np.clip((h @ W[2] + b[2]).ravel(), -30, 30))))
    return np.mean(ps, axis=0)


def auc(score, y):
    order = np.argsort(score); ranks = np.empty(len(score), dtype=np.float64); ranks[order] = np.arange(1, len(score) + 1)
    n1 = float(y.sum()); n0 = len(y) - n1
    return float((ranks[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)) if n1 and n0 else 0.5


def metrics(q, y, p, state):
    eps = 1e-7; qc = np.clip(q, eps, 1 - eps)
    chosen_p = []; chosen_mine = []; mn = []
    for s in np.unique(state):
        m = state == s
        k = int(np.argmin(q[m])); chosen_p.append(float(p[m][k])); chosen_mine.append(float(y[m][k])); mn.append(float(p[m].min()))
    return {'auc': round(auc(q, y), 5), 'soft_bce': round(float(-(p * np.log(qc) + (1 - p) * np.log(1 - qc)).mean()), 5),
            'brier_soft': round(float(((q - p) ** 2).mean()), 5), 'mae_soft': round(float(np.abs(q - p).mean()), 5),
            'top1_true_p': round(float(np.mean(chosen_p)), 5), 'top1_mine': round(float(np.mean(chosen_mine)), 5),
            'top1_regret': round(float(np.mean(np.array(chosen_p) - np.array(mn))), 5)}


def make_weights(p, state, y, mode, tau=0.05, hard_state=None):
    n = len(p); w = np.ones(n, np.float32)
    is_state = np.zeros(n, bool)
    if mode in ('state', 'focus', 'focus_hard', 'regret'):
        # assign equal total mass per state
        for s in np.unique(state):
            m = state == s; is_state[m] = True
            w[m] = 1.0 / max(1, int(m.sum()))
        w *= len(w) / w.sum()
    if mode in ('focus', 'focus_hard'):
        for s in np.unique(state):
            m = state == s; pmin = p[m].min()
            raw = np.exp(-np.clip(p[m] - pmin, 0, 1) / tau)
            w[m] *= raw / raw.mean()
        w *= len(w) / w.sum()
    if mode == 'focus_hard' and hard_state is not None:
        for s in np.unique(state):
            m = state == s
            if hard_state.get(int(s), False):
                w[m] *= 3.0
        w *= len(w) / w.sum()
    if mode == 'regret':
        for s in np.unique(state):
            m = state == s
            # state weight scales with uncertainty/entropy of p (harder states get more mass)
            ent = -float(np.sum(p[m] * np.log(np.clip(p[m], 1e-8, 1)) + (1 - p[m]) * np.log(np.clip(1 - p[m], 1e-8, 1)))) / max(1, int(m.sum()))
            w[m] *= float(np.clip(ent / 0.5, 0.5, 2.0))
        w *= len(w) / w.sum()
    return w.astype(np.float32)


def train(X, p, y, state, W, b, epochs=3, lr=3e-4, bs=4096, seed=0, w=None, Xv=None, pv=None, yv=None, statev=None, log=print):
    rng = np.random.default_rng(seed); step = 0
    ms = [np.zeros_like(q) for q in W + b]; vs = [np.zeros_like(q) for q in W + b]
    hist = []; best = None
    if w is None: w = np.ones(len(X), np.float32)
    for ep in range(epochs):
        perm = rng.permutation(len(X)); tl = 0.0; tw = 0.0
        for k0 in range(0, len(X), bs):
            ii = perm[k0:k0 + bs]; kk = int(rng.integers(0, 8)); A = np.ascontiguousarray(transform(X[ii], kk))
            yy = y[ii]; pp = p[ii]; ww = w[ii]
            h0 = np.maximum(A @ W[0] + b[0], 0); h1 = np.maximum(h0 @ W[1] + b[1], 0)
            logit = (h1 @ W[2] + b[2]).ravel(); q = 1 / (1 + np.exp(-np.clip(logit, -30, 30)))
            eps = 1e-7; qc = np.clip(q, eps, 1 - eps)
            d = ((q - pp) * ww).astype(np.float32) / float(len(ii))  # weights normalized to mean 1 overall
            tl += float(-(ww * (pp * np.log(qc) + (1 - pp) * np.log(1 - qc))).sum()); tw += float(ww.sum())
            gW = [None] * 3; gb = [None] * 3
            gW[2] = (h1.T @ d[:, None]).astype(np.float32); gb[2] = np.array([d.sum()], np.float32)
            dh = d[:, None] @ W[2].T; dh *= (h1 > 0)
            gW[1] = (h0.T @ dh).astype(np.float32); gb[1] = dh.sum(0).astype(np.float32)
            dh = dh @ W[1].T; dh *= (h0 > 0)
            gW[0] = (A.T @ dh).astype(np.float32); gb[0] = dh.sum(0).astype(np.float32)
            gs = gW + gb; gn = float(np.sqrt(sum(float((g * g).sum()) for g in gs)))
            if gn > 5.0:
                for g in gs: g *= 5.0 / gn
            step += 1
            for j, (g, par) in enumerate(zip(gs, W + b)):
                ms[j] = .9 * ms[j] + .1 * g; vs[j] = .999 * vs[j] + .001 * (g * g)
                mh = ms[j] / (1 - .9 ** step); vh = vs[j] / (1 - .999 ** step)
                par -= lr * mh / (np.sqrt(vh) + 1e-8)
        rec = {'epoch': ep, 'train_wbce': round(tl / max(tw, 1e-9), 5), 'gn': round(gn, 4)}
        if Xv is not None:
            rec.update({('val_' + k): v for k, v in metrics(predict(W, b, Xv), yv, pv, statev).items()})
            if best is None or rec['val_top1_true_p'] < best[0]:
                best = (rec['val_top1_true_p'], [z.copy() for z in W + b], ep)
        hist.append(rec); log('EPOCH ' + json.dumps(rec))
    return best, hist


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--init', default='')
    ap.add_argument('--out', required=True)
    ap.add_argument('--epochs', type=int, default=3)
    ap.add_argument('--lr', type=float, default=3e-4)
    ap.add_argument('--bs', type=int, default=4096)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--feedback', default='uniform', choices=['uniform', 'state', 'focus', 'focus_hard', 'regret'])
    ap.add_argument('--tau', type=float, default=0.05)
    ap.add_argument('--val-frac', type=float, default=0.2)
    ap.add_argument('--split-file', default='')
    ap.add_argument('--hard-file', default='')
    ap.add_argument('--train-seeds', type=int, nargs=2, default=None)
    ap.add_argument('--val-seeds', type=int, nargs=2, default=None)
    a = ap.parse_args()
    t0 = time.time(); z = np.load(a.data); X = z['X'].astype(np.float32); p = z['p'].astype(np.float32); y = z['y'].astype(np.float32); state = z['state'].astype(np.int32)
    seed = z['seed'].astype(np.int32) if 'seed' in z.files else None
    if seed is None: raise SystemExit('data npz needs seed array for grouped split')
    us = np.unique(seed)
    if a.train_seeds and a.val_seeds:
        trm = (seed >= a.train_seeds[0]) & (seed < a.train_seeds[1]); vam = (seed >= a.val_seeds[0]) & (seed < a.val_seeds[1])
    else:
        rng = np.random.default_rng(a.seed + 9173); rng.shuffle(us); nv = max(1, int(round(len(us) * a.val_frac))); vse = set(int(s) for s in us[:nv])
        vam = np.array([int(s) in vse for s in seed]); trm = ~vam
    # remap state ids to compact local ids on each side
    def remap(mask):
        ids = np.unique(state[mask]); mp = {int(s): i for i, s in enumerate(ids)}; return np.array([mp[int(s)] for s in state[mask]], np.int32), ids
    st, tr_states = remap(trm); sv, va_states = remap(vam)
    Xt, pt, yt, stt = X[trm], p[trm], y[trm], st; Xv, pv, yv, svv = X[vam], p[vam], y[vam], sv
    hard = None
    if a.feedback == 'focus_hard' and a.hard_file:
        hard = {int(k): bool(v) for k, v in json.load(open(a.hard_file)).items()}
        # hard file keys are original global state ids for training states only
        hard = {int(i): hard.get(int(orig), False) for i, orig in enumerate(tr_states)}
    w = make_weights(pt, stt, yt, a.feedback, a.tau, hard)
    W, b = load_weights(a.init) if a.init else init_weights(a.seed)
    print('TRAIN rows', len(Xt), 'states', len(tr_states), 'seeds', len(set(seed[trm].tolist())), 'VAL rows', len(Xv), 'states', len(va_states), 'seeds', len(set(seed[vam].tolist())), 'feedback', a.feedback, flush=True)
    if len(Xv):
        q0 = predict(W, b, Xv); print('INIT val', metrics(q0, yv, pv, svv), flush=True)
    best, hist = train(Xt, pt, yt, stt, W, b, a.epochs, a.lr, a.bs, a.seed, w, Xv, pv, yv, svv, log=lambda s: print(s, flush=True))
    Wf, bf = (best[1][:3], best[1][3:]) if best is not None else (W, b)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    np.savez(a.out, W0=Wf[0], b0=bf[0], W1=Wf[1], b1=bf[1], W2=Wf[2], b2=bf[2])
    meta = {'out': str(a.out), 'init': a.init, 'data': a.data, 'feedback': a.feedback, 'epochs': a.epochs, 'lr': a.lr, 'bs': a.bs,
            'tau': a.tau, 'best_epoch': None if best is None else int(best[2]), 'best_val_top1_true_p': None if best is None else best[0],
            'init_val': None if len(Xv) == 0 else metrics(q0, yv, pv, svv), 'history': hist, 'train_rows': int(len(Xt)), 'val_rows': int(len(Xv)),
            'train_states': int(len(tr_states)), 'val_states': int(len(va_states)), 'elapsed_s': round(time.time() - t0, 2),
            'train_state_orig': [int(x) for x in tr_states], 'val_state_orig': [int(x) for x in va_states]}
    json.dump(meta, open(str(a.out) + '.meta.json', 'w'), indent=2)
    print('DONE', a.out, 'best_ep', None if best is None else best[2], 'best_val_top1_p', None if best is None else best[0], 'elapsed', round(time.time() - t0, 1), flush=True)
