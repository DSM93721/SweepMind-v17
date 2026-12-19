#!/usr/bin/env python3
"""Fail-fast runtime check for the Rust anytime planner required by V17."""
import sys
from pathlib import Path

V17 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(V17))

def main():
    import v15_native
    print("v15_native.available():", v15_native.available())
    if not v15_native.available():
        print("load_error:", v15_native.load_error())
        print("FIX: ship native/target/release/sweep_core.dll (420911 bytes, see FREEZE_v17.json), cwd must contain the model files.")
        return 1
    print("Rust planner ready")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
