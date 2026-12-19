# -*- coding: utf-8 -*-
"""V20 机制影响排序：读 v20_stats.json，按权重变化幅度与 eval 胜率效应量排序各机制。"""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
ASSETS = HERE / "v20_report_assets"

MECH = {
    "a1r600": ("a1 参照", None),
    "nm": ("去动量", "mu"),
    "nh": ("去稳态", "kappa"),
    "ld": ("lr 衰减", "lr_scheme"),
    "ag": ("adagrad", "lr_scheme"),
    "ta": ("温度自适应", "temp_scheme"),
    "tn": ("温度退火", "temp_scheme"),
    "gl": ("仅输局更新", "gate"),
    "gw": ("仅赢局更新", "gate"),
    "d2": ("死亡信号×2", "death_boost"),
    "l0": ("资格迹 λ=0", "lam"),
    "e3x": ("η×3", "eta"),
    "e3": ("η÷3", "eta"),
    "neu": ("中性先验", "theta0"),
}

def main():
    stats = json.loads((ASSETS / "v20_stats.json").read_text(encoding="utf-8"))
    ref = next((s for s in stats if s["tag"] == "a1r600"), None)
    rows = []
    for s in stats:
        if s["tag"] not in MECH or s["tag"] == "a1r600":
            continue
        name, knob = MECH[s["tag"]]
        rows.append((name, knob, s))
    if not ref:
        print("a1r600 参照缺失"); return
    print("a1 参照: train", ref["tw_rate"], "eval", ref["ew_rate"],
          "meanΔθ", ref["mean_step"], "lag1", ref["lag1"], "drift", ref["drift"])
    print()
    print(f"{'机制':12s} {'eval 胜率':10s} {'Δeval(pp)':>9s} {'meanΔθ':>9s} {'ΔmeanΔθ':>9s} {'lag1':>7s} {'drift':>7s} {'dev率':>6s}")
    out = []
    for name, knob, s in rows:
        deval = (s["ew_rate"] - ref["ew_rate"]) * 100
        ddth = s["mean_step"] - ref["mean_step"]
        out.append((name, knob, s["ew_rate"], deval, s["mean_step"], ddth, s["lag1"], s["drift"], s["dev_rate"]))
        print(f"{name:12s} {s['ew_rate']:.3f}   {deval:+8.2f} {s['mean_step']:.4f}  {ddth:+9.4f} {s['lag1']:7.3f} {s['drift']:7.3f} {s['dev_rate']:6.3f}")
    print()
    print("=== 按 |ΔmeanΔθ| 排序（机制对权重变化幅度的影响） ===")
    for name, knob, _, _, _, ddth, *_ in sorted(out, key=lambda x: -abs(x[5])):
        print(f"{name:12s} ({knob or '-'}): {ddth:+.4f}")
    print()
    print("=== 按 eval 胜率效应量排序 ===")
    for name, knob, _, deval, *_ in sorted(out, key=lambda x: -x[3]):
        print(f"{name:12s} ({knob or '-'}): {deval:+.2f} pp")

if __name__ == "__main__":
    main()