"""Feature extraction for on-policy fallback states (v3 experiments)."""
import numpy as np
import sweep_solver as ss

def cand_features(grid, proven, cons, cands, p0):
    rows, cols = grid.shape
    proven = set(proven) | set(ss.logic_state(grid)[1])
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
        # local ratio of constraints adjacent to hidden neighbours (exclude candidate)
        nrat = []
        for z in hid:
            rr = [need / L for L, need in cons_by_cell.get(z, []) if need]
            if rr: nrat.append(min(rr))
        feats = [
            len(hid) / 8.0, len(rev) / 8.0,
            sum(int(grid[z]) for z in rev) / 40.0,
            len(adj_cons) / 8.0,
            (min(ratios) if ratios else p0), (max(ratios) if ratios else p0),
            (sum(ratios) / len(ratios) if ratios else p0),
            sum(L for L, need in adj_cons) / 80.0,
            sum(need for L, need in adj_cons) / 40.0,
            len(hid), len(rev),
            p0, np.log1p(len(cands)) / 6.0, np.log1p(len(cons)) / 4.0,
            (np.mean(all_ratios) if all_ratios else p0),
            (np.std(all_ratios) if all_ratios else 0.0),
            r / (rows - 1), c / (cols - 1),
            min(r, rows - 1 - r) / 7.5, min(c, cols - 1 - c) / 14.5,
            len(nrat) / 8.0, (min(nrat) if nrat else p0), (np.mean(nrat) if nrat else p0),
        ]
        out.append(feats)
    return np.asarray(out, dtype=np.float32)


def state_extra(grid, proven):
    safe, inferred, cons = ss.logic_state(grid)
    cand = ss.candidates(grid, proven | inferred)
    p0 = (ss.MINES - len(inferred)) / max(1, len(cand))
    return cand, cons, p0
