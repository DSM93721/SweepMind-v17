# -*- coding: utf-8 -*-
"""V20 分析器：读 v20 运行记录 + 基线，输出统计表与图表（PNG）。

用法: python -u v20_analyze.py [--out v20_report_assets]"""
import sys, os, json, math, argparse
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
RUNS = HERE / "bench" / "runs"

def load_jsonl(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
    return rows

def load_baseline():
    rows = []
    for cand in ["nf_expert_safe.jsonl", "nf_expert_safe.part1.jsonl",
                 "nf_expert_safe.part2.jsonl", "nf_expert_safe.part3.jsonl"]:
        p = RUNS / cand
        if p.exists():
            rows.extend(load_jsonl(p))
    return {r["board_id"]: r for r in rows}

def wilson(w, n, z=1.959963984540054):
    if n == 0:
        return (0.0, 1.0)
    p = w / n
    den = 1 + z*z/n; c = p + z*z/(2*n); m = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))
    return ((c-m)/den, (c+m)/den)

def mcnemar_p(a, b):
    n = a + b
    if n == 0:
        return 1.0
    from math import comb
    p = sum(comb(n, k) * 0.5**n for k in range(min(a, b) + 1))
    p += sum(comb(n, k) * 0.5**n for k in range(max(a, b), n + 1))
    return p

def run_stats(run, base, n_train):
    rows = run["rows"]; tag = run["tag"]
    train = [r for r in rows if r["phase"] == "train"]
    evl = [r for r in rows if r["phase"] == "eval"]
    tw = sum(1 for r in train if r["result"] == "win")
    ew = sum(1 for r in evl if r["result"] == "win")
    terr = sum(1 for r in train if r["result"] not in ("win", "loss"))
    eerr = sum(1 for r in evl if r["result"] not in ("win", "loss"))
    # 基线同盘对比（eval 盘）
    bid_map = {r["board_id"]: r for r in evl}
    ids = sorted(set(bid_map) & set(base))
    bw = sum(1 for i in ids if base[i]["result"] == "win")
    flips_pos = [i for i in ids if base[i]["result"] == "loss" and bid_map[i]["result"] == "win"]
    flips_neg = [i for i in ids if base[i]["result"] == "win" and bid_map[i]["result"] == "loss"]
    # 权重动态
    thetas = np.array([r["theta"] for r in rows], dtype=float)  # (n, nctx, 4)
    dth = np.array([r.get("dtheta", 0.0) for r in rows])
    # 每局 Δθ（相邻 theta 差）
    if len(thetas) > 1:
        diffs = np.abs(np.diff(thetas, axis=0))
        mean_step = float(diffs.mean()); max_step = float(diffs.max())
        lag1 = float(np.corrcoef(diffs[:-1].sum(axis=(1, 2)), diffs[1:].sum(axis=(1, 2)))[0, 1]) if len(diffs) > 3 else float("nan")
    else:
        mean_step = max_step = float("nan"); lag1 = float("nan")
    theta_final = thetas[-1]
    theta0 = np.array(run["summary"].get("cfg", {}).get("theta0", [1, 0, 0, 0]), float)
    drift = float(np.abs(theta_final - theta0).sum(axis=1).mean())
    # 上下文特化度：最终各上下文向量与均值的距离
    spec = float(np.linalg.norm(theta_final - theta_final.mean(axis=0)))
    # dev 率与熵（train 段分桶）
    devs, ents, ctxs = [], [], []
    for r in train:
        for t in r.get("traces", []):
            if t.get("kind") == "guess":
                devs.append(1 if t.get("dev") else 0)
                if t.get("entropy") is not None:
                    ents.append(t["entropy"])
                ctxs.append(t.get("ctx"))
    dev_rate = float(np.mean(devs)) if devs else float("nan")
    ent_mean = float(np.mean(ents)) if ents else float("nan")
    per_ctx_win = {}
    for r in train:
        c = r["traces"][0].get("ctx") if r.get("traces") else None
        if c is not None and c >= 0:
            per_ctx_win.setdefault(c, [0, 0])[1] += 1
            per_ctx_win[c][0] += 1 if r["result"] == "win" else 0
    return {"tag": tag, "n_train": len(train), "n_eval": len(evl),
            "tw": tw, "ew": ew, "terr": terr, "eerr": eerr,
            "tw_rate": tw / max(len(train), 1), "ew_rate": ew / max(len(evl), 1),
            "ew_ci": wilson(ew, max(len(evl), 1)),
            "base_ew": bw, "base_n": len(ids),
            "flips_pos": len(flips_pos), "flips_neg": len(flips_neg),
            "mcnemar_vs_base": mcnemar_p(len(flips_neg), len(flips_pos)),
            "mean_step": mean_step, "max_step": max_step, "lag1": lag1,
            "drift": drift, "spec": spec, "dev_rate": dev_rate, "ent_mean": ent_mean,
            "theta_final": [[round(float(x), 3) for x in row] for row in theta_final],
            "per_ctx_win": {str(k): (v[0], v[1]) for k, v in per_ctx_win.items()}}

def discover_runs():
    runs = []
    for p in (RUNS / "v20").glob("v20_expert_safe_*_s*.jsonl"):
        name = p.stem  # v20_expert_safe_{tag}_s{seed}
        parts = name.rsplit("_s", 1); tag = parts[0].replace("v20_expert_safe_", ""); seed = int(parts[1])
        sp = p.with_name(p.stem + ".summary.json")
        summary = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}
        runs.append({"tag": tag, "seed": seed, "rows": load_jsonl(p), "summary": summary})
    return runs

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    outdir = Path(a.out) if a.out else (HERE / "v20_report_assets")
    outdir.mkdir(parents=True, exist_ok=True)
    base = load_baseline()
    print(f"baseline rows loaded: {len(base)}")
    runs = discover_runs()
    print(f"v20 runs found: {len(runs)}")
    lines = []
    for run in runs:
        st = run_stats(run, base, None)
        lines.append(st)
        print(f"[{st['tag']} s{run['seed']}] train {st['tw']}/{st['n_train']} ({st['tw_rate']:.3f}) | "
              f"eval {st['ew']}/{st['n_eval']} ({st['ew_rate']:.3f}, CI {st['ew_ci'][0]:.3f}-{st['ew_ci'][1]:.3f}) | "
              f"base-eval {st['base_ew']}/{st['base_n']} | flips +{st['flips_pos']}/-{st['flips_neg']} "
              f"McNemar {st['mcnemar_vs_base']:.3f} | meanΔθ {st['mean_step']:.4f} lag1 {st['lag1']:.3f} "
              f"drift {st['drift']:.3f} spec {st['spec']:.3f} dev {st['dev_rate']:.3f} ent {st['ent_mean']:.3f}")
    json.dump(lines, (outdir / "v20_stats.json").open("w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # 对照组比较：X1/X2 对 ctrl（500-999 盘）；X3 对 a1r600（300-599 盘）
    for ref_tag in ("ctrl", "a1r600"):
        refs = [run for run in runs if run["tag"] == ref_tag]
        if not refs:
            continue
        ref_run = refs[0]
        ref_rows = {r["board_id"]: r["result"] for r in ref_run["rows"] if r["phase"] == "eval"}
        print()
        print(f"=== vs {ref_tag} (同盘配对, eval 段, {len(ref_rows)} 盘) ===")
        for run in runs:
            if run["tag"] == ref_tag:
                continue
            evl = [r for r in run["rows"] if r["phase"] == "eval"]
            ids = sorted(set(r["board_id"] for r in evl) & set(ref_rows))
            if not ids:
                continue
            vres = {r["board_id"]: r["result"] for r in evl}
            vw = sum(1 for i in ids if vres[i] == "win")
            cw = sum(1 for i in ids if ref_rows[i] == "win")
            pos = sum(1 for i in ids if ref_rows[i] == "loss" and vres[i] == "win")
            neg = sum(1 for i in ids if ref_rows[i] == "win" and vres[i] == "loss")
            print(f"{run['tag']} s{run['seed']}: v20 {vw}/{len(ids)} ({vw/len(ids):.3f}) vs ref {cw}/{len(ids)} ({vw-cw:+d}), "
                  f"+{pos}/-{neg}, McNemar {mcnemar_p(neg, pos):.3f}")
    print()
    print("stats written to", outdir / "v20_stats.json")

if __name__ == "__main__":
    main()