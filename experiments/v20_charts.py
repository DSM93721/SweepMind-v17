# -*- coding: utf-8 -*-
"""V20 图表生成：权重轨迹、偏离率、胜率滑动窗、机制影响对比。"""
import sys, json, math
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
HERE = Path(__file__).resolve().parent
RUNS = HERE / "bench" / "runs" / "v20"
OUT = HERE / "v20_report_assets"
OUT.mkdir(parents=True, exist_ok=True)

FEAT = ["risk", "info", "open", "dead"]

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

def discover():
    out = []
    for p in sorted(RUNS.glob("v20_expert_safe_*_s*.jsonl")):
        parts = p.stem.rsplit("_s", 1); tag = parts[0].replace("v20_expert_safe_", ""); seed = int(parts[1])
        out.append((tag, seed, load_jsonl(p)))
    return out

def win_movavg(rows, w=50):
    res = [1 if r["result"] == "win" else 0 for r in rows]
    mv = np.convolve(res, np.ones(w) / w, mode="valid")
    return mv

def theta_series(rows, feat):
    fi = FEAT.index(feat)
    arr = np.array([[row["theta"][c][fi] for c in range(len(row["theta"]))] for row in rows])
    return arr

def main():
    runs = discover()
    if not runs:
        print("no runs found"); return
    # --- 图 1：主要配置的权重轨迹（4 特征 x 上下文子图）---
    tags = ["a1", "a2s", "ctrl"]
    sel = [(t, s, r) for t, s, r in runs if t in tags]
    if sel:
        n = len(sel)
        fig, axes = plt.subplots(len(FEAT), 3, figsize=(16, 10), sharex=True)
        for fi, feat in enumerate(FEAT):
            for ci in range(3):
                ax = axes[fi][ci]
                for t, s, rows in sel:
                    arr = theta_series(rows, feat)
                    ax.plot(arr[:, ci], lw=0.8, alpha=0.85, label=f"{t}_s{s}")
                ax.set_title(f"{feat} ctx{ci}"); ax.legend(fontsize=6)
                if fi == len(FEAT) - 1:
                    ax.set_xlabel("game")
        fig.suptitle("V20 weight trajectories per context (a1 / a2s / ctrl)")
        fig.tight_layout(); fig.savefig(OUT / "v20_theta_trajectories.png", dpi=110)
        plt.close(fig)
        print("chart 1 saved")
    # --- 图 2：胜率滑动窗（train 段，50 局窗）---
    fig, ax = plt.subplots(figsize=(12, 5))
    for t, s, rows in runs:
        if t in ("ctrl",):
            continue
        tr = [r for r in rows if r["phase"] == "train"]
        if len(tr) < 60:
            continue
        mv = win_movavg(tr, 50)
        ax.plot(mv, lw=0.8, alpha=0.8, label=f"{t}_s{s}")
    ax.axhline(0.356, color="gray", ls="--", lw=1, label="baseline 356/1000"); ax.legend(fontsize=7)
    ax.set_xlabel("game (train)"); ax.set_ylabel("win rate (50-game MA)"); ax.set_title("V20 train win-rate moving average");
    fig.tight_layout(); fig.savefig(OUT / "v20_winrate_ma.png", dpi=110); plt.close(fig)
    print("chart 2 saved")
    # --- 图 3：偏离 min-p 比率随时间（分桶）---
    fig, ax = plt.subplots(figsize=(12, 5))
    for t, s, rows in runs:
        if t in ("ctrl",):
            continue
        tr = [r for r in rows if r["phase"] == "train"]
        if not tr:
            continue
        nbin = 10; bins = np.array_split(tr, nbin)
        rates = []
        for b in bins:
            ds = [1 for r in b for x in r.get("traces", []) if x.get("kind") == "guess" and x.get("dev")]
            tot = [1 for r in b for x in r.get("traces", []) if x.get("kind") == "guess"]
            rates.append(sum(ds) / max(len(tot), 1))
        ax.plot(np.linspace(0, 1, nbin), rates, marker="o", ms=3, lw=0.9, label=f"{t}_s{s}")
    ax.legend(fontsize=7); ax.set_xlabel("train progress"); ax.set_ylabel("dev-from-minp rate");
    ax.set_title("V20: rate of deviating from pure min-risk choice over training");
    fig.tight_layout(); fig.savefig(OUT / "v20_dev_rate.png", dpi=110); plt.close(fig)
    print("chart 3 saved")

if __name__ == "__main__":
    main()