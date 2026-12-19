"""Small sum-product loopy-BP approximate posterior for fallback diagnostics."""
import numpy as np
import sweep_solver as ss


def bp_mine_probs(grid, proven=None, iters=40, damping=0.5, prior_power=1.0):
    ss.set_spec(*grid.shape, ss.MINES)
    if proven is None:
        proven = set()
    safe, inferred, cons = ss.logic_state(grid)
    if isinstance(cons, str):
        return {}
    if not cons:
        cand = ss.candidates(grid, proven | inferred)
        return {q: ss.MINES / (grid.shape[0] * grid.shape[1]) for q in cand}
    # use live constraints after closure; candidates not in cons share free probability
    vars_ = sorted({q for U, n in cons for q in U})
    idx = {q: i for i, q in enumerate(vars_)}
    m = len(vars_)
    R = ss.MINES - len(inferred)
    allcand = ss.candidates(grid, proven | inferred)
    p0 = float(np.clip(R / max(1, len(allcand)), 1e-4, 1 - 1e-4))
    # factor adjacency
    fac = []
    for U, need in cons:
        vs = [idx[q] for q in U]
        fac.append((vs, int(need)))
    # variable->factor messages initialized to prior odds, factor->variable initialized 1 (neutral)
    # messages stored as log-odds-ish probabilities in [eps,1-eps]
    eps = 1e-6
    mvf = [dict() for _ in range(m)]  # per var per factor index: prob(x=1)
    # We will store message factors as arrays
    # msg_vf[fi][pos] probability
    msg_vf = []
    for fi, (vs, need) in enumerate(fac):
        # variable-to-factor initialized to prior
        msg_vf.append(np.full(len(vs), p0))
    msg_fv = [np.full(len(vs), 0.5) for vs, need in fac]  # probability x=1 sent from factor
    var_fac = [[] for _ in range(m)]
    for fi, (vs, need) in enumerate(fac):
        for pos, vi in enumerate(vs):
            var_fac[vi].append((fi, pos))
    for it in range(iters):
        # factor -> variable updates
        new_fv = []
        for fi, (vs, need) in enumerate(fac):
            k = len(vs)
            w1 = np.clip(msg_vf[fi], eps, 1 - eps)
            w0 = 1.0 - w1
            # prefix/suffix polynomials for leave-one-out
            pref = [np.array([1.0])]
            for j in range(k):
                pref.append(np.convolve(pref[-1], [w0[j], w1[j]]))
            suff = [None] * (k + 1)
            suff[k] = np.array([1.0])
            for j in range(k - 1, -1, -1):
                suff[j] = np.convolve([w0[j], w1[j]], suff[j + 1])
            out = np.zeros(k)
            for j in range(k):
                # leave-one-out polynomial
                poly = np.convolve(pref[j], suff[j + 1])
                c1 = poly[need - 1] if 0 <= need - 1 < len(poly) else 0.0
                c0 = poly[need] if 0 <= need < len(poly) else 0.0
                tot = c1 + c0
                out[j] = 0.5 if tot <= 0 else c1 / tot
            new_fv.append(out)
        for fi in range(len(fac)):
            msg_fv[fi] = damping * msg_fv[fi] + (1 - damping) * new_fv[fi]
        # variable -> factor updates
        new_vf = []
        for fi, (vs, need) in enumerate(fac):
            arr = np.empty(len(vs))
            for pos, vi in enumerate(vs):
                log1 = np.log(p0) * prior_power
                log0 = np.log(1 - p0) * prior_power
                for fj, jpos in var_fac[vi]:
                    if fj == fi: continue
                    q = np.clip(msg_fv[fj][jpos], eps, 1 - eps)
                    log1 += np.log(q); log0 += np.log(1 - q)
                a = np.exp(np.clip(log1, -50, 50)); b = np.exp(np.clip(log0, -50, 50))
                arr[pos] = a / (a + b)
            new_vf.append(arr)
        for fi in range(len(fac)):
            msg_vf[fi] = damping * msg_vf[fi] + (1 - damping) * new_vf[fi]
    # beliefs
    probs = {}
    for vi, q in enumerate(vars_):
        log1 = np.log(p0) * prior_power; log0 = np.log(1 - p0) * prior_power
        for fi, pos in var_fac[vi]:
            a = np.clip(msg_fv[fi][pos], eps, 1 - eps)
            log1 += np.log(a); log0 += np.log(1 - a)
        a = np.exp(np.clip(log1, -50, 50)); b = np.exp(np.clip(log0, -50, 50))
        probs[q] = float(a / (a + b))
    # variables not in any constraint: use free probability after applying residual mass correction
    # (leave untouched at prior density)
    for q in allcand:
        if q not in probs: probs[q] = p0
    return probs
