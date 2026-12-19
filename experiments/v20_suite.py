# -*- coding: utf-8 -*-
"""V20 实验套件驱动器：顺序跑一组 (config, seed, boards, train) 组合，已存在的输出自动跳过（可断点续跑）。"""
import sys, os, json, time, subprocess
from pathlib import Path
HERE = Path(__file__).resolve().parent
PY = r"<DSH>\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"

SUITES = {
    # X1 主探索：a1 三种子 + 冻结控制 + 环境上下文消融
    "A1": [
        ("a1", 0, 1000, 500, "a1"),
        ("a1", 1, 1000, 500, "a1"),
        ("a1", 2, 1000, 500, "a1"),
        ("ctrl_static", 0, 1000, 500, "ctrl"),
        ("a1_nocontext", 0, 1000, 500, "a1nc"),
    ],
    # X2 睡眠训练系列（延续上轮做梦训练讨论）
    "A2": [
        ("a2_sleep", 0, 1000, 500, "a2s"),
        ("a2_sleep", 1, 1000, 500, "a2s"),
        ("a2_sleep_replay_only", 0, 1000, 500, "a2sr"),
        ("a2_sleep_scale_only", 0, 1000, 500, "a2ss"),
        ("a2_sleep_renorm", 0, 1000, 500, "a2rn"),
    ],
    # X3 权重变化机制消融
    "B": [
        ("a1_nomom", 0, 600, 300, "nm"),
        ("a1_nohomeo", 0, 600, 300, "nh"),
        ("a1_lrdecay", 0, 600, 300, "ld"),
        ("a1_adagrad", 0, 600, 300, "ag"),
        ("a1_tadaptive", 0, 600, 300, "ta"),
        ("a1_tanneal", 0, 600, 300, "tn"),
        ("a1_gateloss", 0, 600, 300, "gl"),
        ("a1_gatewin", 0, 600, 300, "gw"),
        ("a1_death2", 0, 600, 300, "d2"),
        ("a1_lam0", 0, 600, 300, "l0"),
        ("a1_eta3x", 0, 600, 300, "e3x"),
        ("a1_eta3", 0, 600, 300, "e3"),
        ("a1_neutral", 0, 600, 300, "neu"),
    ],
}

def run_one(cfg, seed, boards, train, tag):
    outdir = HERE / "bench" / "runs" / "v20"
    outdir.mkdir(parents=True, exist_ok=True)
    out = outdir / f"v20_expert_safe_{tag}_s{seed}.jsonl"
    if out.exists():
        n = sum(1 for _ in open(out, encoding="utf-8"))
        if n >= boards:
            print(f"SKIP {tag} s{seed} (exists, {n} boards)", flush=True)
            return
        print(f"RESUME note {tag} s{seed} exists with {n}/{boards}; rerunning", flush=True)
    cmd = [PY, "-u", str(HERE / "v20_plastic.py"), "--corpus", "expert_safe",
           "--boards", str(boards), "--train", str(train), "--config", cfg,
           "--seed", str(seed), "--tag", tag, "--out", str(outdir)]
    t0 = time.perf_counter()
    p = subprocess.Popen(cmd, cwd=str(HERE), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace")
    logf = (outdir / f"v20_expert_safe_{tag}_s{seed}.log").open("w", encoding="utf-8")
    for line in p.stdout:
        logf.write(line); logf.flush()
    p.wait()
    logf.close()
    print(f"SUITE_DONE {tag} s{seed} rc={p.returncode} wall={time.perf_counter()-t0:.0f}s", flush=True)

def main():
    name = sys.argv[1]
    for cfg, seed, boards, train, tag in SUITES[name]:
        run_one(cfg, seed, boards, train, tag)
    print("ALL_SUITE_DONE", name, flush=True)

if __name__ == "__main__":
    main()