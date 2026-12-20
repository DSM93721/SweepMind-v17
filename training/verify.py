#!/usr/bin/env python3
"""Verify training/ archive: MANIFEST hashes + dataset shapes (needs numpy)."""
import hashlib, json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent

def sha(p, norm=False):
    b = p.read_bytes()
    if norm:
        b = b.replace(b"\r\n", b"\n")
    return hashlib.sha256(b).hexdigest()

def main():
    man = (HERE / "MANIFEST.sha256").read_text(encoding="utf-8").splitlines()
    for line in man:
        if not line.strip(): continue
        h, rel = line.split(None, 1)
        p = HERE.parent / rel  # manifest paths are relative to repo root
        assert p.exists(), f"missing {rel}"
        # Windows checkouts with core.autocrlf=true turn LF into CRLF for text files
        assert sha(p) == h or sha(p, norm=True) == h, f"hash mismatch {rel}"
    print("MANIFEST OK:", len(man), "files")
    try:
        import numpy as np
    except Exception:
        print("numpy not installed; only MANIFEST checked"); return 0
    shapes = {
        "hard_states_dataset.npz": {"X": (60758, 49)},
        "v2_train.npz": {"X": (48268, 49)},
        "v2_val.npz": {"X": (25578, 49)},
        "fallback_v3_dataset.npz": {"X": (304625, 49), "E": (304625, 23)},
        "fallback_bp_v3.npz": {"B": (304625, 1)},
        "v12_1_calib_dataset.npz": {"X": (504180, 29)},
        "v12_3_new_calib_dataset.npz": {"X": (1084887, 29)},
    }
    for f, want in shapes.items():
        z = np.load(HERE / "data" / f)
        for k, shape in want.items():
            assert z[k].shape == shape, (f, k, z[k].shape)
            assert z[k].dtype.kind in "fiu", (f, k, z[k].dtype)
        print("OK", f, {k: z[k].shape for k in want})
    return 0

if __name__ == "__main__":
    sys.exit(main())
