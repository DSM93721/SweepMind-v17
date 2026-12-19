# -*- coding: utf-8 -*-
"""V20 并行 helper：反向跑 B 套件尾部配置（与 v20_suite.py 的 B 共享同一输出目录，靠存在性跳过去重）。"""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import v20_suite as S

HELPER = [
    ("a1_neutral", 0, 600, 300, "neu"),
    ("a1_eta3", 0, 600, 300, "e3"),
    ("a1_eta3x", 0, 600, 300, "e3x"),
    ("a1_lam0", 0, 600, 300, "l0"),
    ("a1_death2", 0, 600, 300, "d2"),
    ("a1_gatewin", 0, 600, 300, "gw"),
]

if __name__ == "__main__":
    for cfg, seed, boards, train, tag in HELPER:
        S.run_one(cfg, seed, boards, train, tag)
    print("HELPER_DONE", flush=True)