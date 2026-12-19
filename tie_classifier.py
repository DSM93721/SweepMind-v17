# -*- coding: utf-8 -*-
# Direction A: train a tie-cell outcome classifier and evaluate the learned
# first-guess policy against the baseline (board-level split to avoid leakage).
import sys, os, json
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.metrics import roc_auc_score

def load(path):
    rows = []
    for line in Path(path).read_text(encoding='utf-8').splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows

FEATURES = ['p', 'p_delta', 'is_frontier', 'dh', 'dfr', 'off', 'dead',
            'f0', 'R', 'n_ties', 'denom_log', 'opened_frac', 'blended', 'pmin', 'influence_log',
            'cell_r', 'cell_c', 'v19_value', 'la_weight', 'mean_p_nb', 'min_p_nb', 'max_p_nb', 'n_safe_nb', 'n_risky_nb', 'n_pn']

def main():
    rows = load(HERE / 'bench' / 'runs' / 'tie_features_v2.jsonl')
    tex_path = HERE / 'bench' / 'runs' / 'tie_texture.jsonl'
    if tex_path.exists():
        tex = {}
        for line in tex_path.read_text(encoding='utf-8').splitlines():
            if line.strip():
                t = json.loads(line)
                tex[(t['board_id'], tuple(t['cell']))] = t
        for r in rows:
            t = tex.get((r['board_id'], tuple(r['cell'])))
            if t:
                for k, v in t.items():
                    if k not in ('board_id', 'cell'):
                        r[k] = v
    else:
        for r in rows:
            for f in ['mean_p_nb', 'min_p_nb', 'max_p_nb', 'n_safe_nb', 'n_risky_nb', 'n_pn']:
                r[f] = 0.0
    print('rows:', len(rows), 'boards:', len(set(r['board_id'] for r in rows)))
    rows = [r for r in rows if r.get('v19_value') is not None and r.get('la_weight') is not None]
    # Dream augmentation A: exact symmetry copies (flip-x, flip-y, both, transpose x4).
    aug = []
    for r in rows:
        cr, cc = r['cell_r'], r['cell_c']
        for k, (cr2, cc2) in enumerate([(cr, cc), (29 - cr, cc), (cr, 15 - cc), (29 - cr, 15 - cc),
                           (cc, cr), (15 - cc, cr), (cc, 29 - cr), (15 - cc, 29 - cr)]):
            r2 = dict(r)
            r2['cell_r'] = cr2
            r2['cell_c'] = cc2
            r2['is_dream'] = 0 if k == 0 else 1
            r2['dream_w'] = 1.0
            aug.append(r2)
    rows = aug
    tr = [r for r in rows if r['board_id'] % 5 != 4]
    te = [r for r in rows if r['board_id'] % 5 == 4]
    import math
    for r in rows:
        r['influence_log'] = math.log10(float(r.get('influence', 0)) + 1.0)
    Xtr = np.array([[r[f] for f in FEATURES] for r in tr], dtype=np.float64)
    ytr = np.array([r['label'] for r in tr])
    Xte = np.array([[r[f] for f in FEATURES] for r in te], dtype=np.float64)
    yte = np.array([r['label'] for r in te])
    print('train cells', len(tr), 'pos', int(ytr.sum()), '| test cells', len(te), 'pos', int(yte.sum()))
    models = {}
    models['logreg'] = LogisticRegression(max_iter=2000, C=1.0)
    models['gbdt'] = GradientBoostingClassifier(n_estimators=200, max_depth=3, learning_rate=0.05, random_state=0)
    models['rf'] = RandomForestClassifier(n_estimators=300, max_depth=6, min_samples_leaf=10, random_state=0, n_jobs=-1)
    wtr = np.array([r['dream_w'] for r in tr])
    # reality anchor = non-dreamed test rows only
    te_anchor = [i for i, r in enumerate(te) if r.get('is_dream', 0) == 0]
    Xan = Xte[te_anchor]
    yan = yte[te_anchor]
    results = {}
    for name, m in models.items():
        if name == 'gbdt':
            m.fit(Xtr, ytr)
        else:
            m.fit(Xtr, ytr, sample_weight=wtr)
        p = m.predict_proba(Xte)[:, 1]
        auc = roc_auc_score(yte, p)
        pan = m.predict_proba(Xan)[:, 1]
        auc_anchor = roc_auc_score(yan, pan)
        results[name] = (m, auc)
        print(name, 'test AUC', round(auc, 4), '| reality-anchor AUC', round(auc_anchor, 4),
              '(anchor cells', len(te_anchor) + 0, ')')
    te_boards = {}
    for r in te:
        te_boards.setdefault(r['board_id'], []).append(r)
    base_wins = 0; base_n = 0
    for bid, rs in te_boards.items():
        base_n += 1
        base_row = [r for r in rs if tuple(r['cell']) == tuple(r['base_cell'])]
        if base_row:
            base_wins += base_row[0]['label']
        else:
            base_wins += (1 if rs[0]['base_result'] == 'win' else 0)
    print('baseline on test boards:', base_wins, '/', base_n)
    for name, (m, auc) in results.items():
        wins = 0
        for bid, rs in te_boards.items():
            Xb = np.array([[r[f] for f in FEATURES] for r in rs], dtype=np.float64)
            pb = m.predict_proba(Xb)[:, 1]
            best = rs[int(np.argmax(pb))]
            wins += best['label']
        print('policy', name, ':', wins, '/', base_n, 'vs baseline', base_wins)
    oracle = sum(max(r['label'] for r in rs) for rs in te_boards.values())
    print('oracle (best tie cell):', oracle, '/', base_n)

if __name__ == '__main__':
    main()
