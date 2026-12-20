#!/usr/bin/env python3
"""Dependency-free sanity checks for oracle_v15_exact_122.jsonl."""
import json, sys
from pathlib import Path

p = Path(__file__).with_name("oracle_v15_exact_122.jsonl")
rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
assert len(rows) == 122, len(rows)
for r in rows:
    assert r["rows"] == 16 and r["cols"] == 30 and r["mines"] == 99
    assert len(r["grid"]) == 480 and all(-2 <= v <= 8 for v in r["grid"])
    assert 2 <= r["denom"] <= 256
    assert 0.0 <= r["value"] <= 1.0
    assert len(r["best_action"]) == 2
print("OK", len(rows), "rows; value range", min(r["value"] for r in rows), max(r["value"] for r in rows))
