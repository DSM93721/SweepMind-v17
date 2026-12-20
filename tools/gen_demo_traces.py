#!/usr/bin/env python3
"""Generate pre-recorded decision traces for the GitHub Pages demo.

Plays a few boards with the frozen V17 worker (NF mode) and records the full
visible state after every action, so a static page can replay the real solver
without a Python backend.
"""
import importlib.util, json, sys
from pathlib import Path
import numpy as np

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("v17_bench", REPO / "bench" / "bench.py")
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


def state(grid, flags):
    return {"grid": [int(x) for x in grid.reshape(-1)],
            "flags": [[int(y), int(x)] for y, x in sorted(flags)]}


def trace_board(name, board_id):
    b = bench.load_text_corpus(bench.CORPUS_DIR / (name + ".txt"))[board_id]
    sp = bench.SPECS[name]
    rows, cols, mines = b["rows"], b["cols"], b["mines"]
    target = rows * cols - mines
    mine = np.zeros((rows, cols), bool)
    for x, y in b["mine_points"]:
        mine[y, x] = True
    grid = np.full((rows, cols), -2, dtype=np.int8)
    flags = set()
    assert bench.flood_reveal(grid, mine, b["sy"], b["sx"])
    steps = [dict(state(grid, flags), kind="start", cells=[[int(b["sy"]), int(b["sx"])]],
                  pmin=None, pchosen=None, chosen=None, denom=None, dp_used=None)]
    status = "unknown"
    w = bench.Worker("nf", bench.LEVEL[name], sp["rows"], sp["cols"], sp["mines"])
    guesses = 0
    try:
        while True:
            opened = int((grid != -2).sum())
            if opened >= target:
                status = "win"; break
            req = {"cmd": "move", "grid": grid.reshape(-1).tolist(),
                   "flagged": [[int(y), int(x)] for y, x in sorted(flags)]}
            res = w.send(req)
            if not res.get("ok"):
                status = "error"; break
            kind = res.get("kind"); meta = res.get("meta") or {}
            if kind == "win_confirm":
                status = "win"; break
            if kind in ("contradiction", "none"):
                status = "error"; break
            cells = [tuple(q) for q in (res.get("cells") or [])]
            if not cells:
                status = "error"; break
            if kind in ("logic_wave", "exact_safe_wave"):
                for r, c in cells:
                    if grid[r, c] == -2:
                        if mine[r, c]:
                            status = "contradiction"; break
                        bench.flood_reveal(grid, mine, r, c)
                if status == "contradiction":
                    break
                steps.append(dict(state(grid, flags), kind=kind, cells=[[int(r), int(c)] for r, c in cells],
                                  pmin=None, pchosen=None, chosen=None, denom=None, dp_used=None))
            elif kind in ("guess", "latent_intuition"):
                r, c = cells[0]
                guesses += 1
                meta = res.get("meta") or {}
                steps.append(dict(state(grid, flags), kind=kind, cells=[[int(r), int(c)]],
                                  pmin=res.get("pmin"), pchosen=res.get("pchosen"), chosen=[int(r), int(c)],
                                  denom=meta.get("denom"), dp_used=bool(meta.get("dp_used"))))
                if mine[r, c]:
                    status = "loss"
                    grid[r, c] = -3  # exploded mine
                    steps.append(dict(state(grid, flags), kind="bomb", cells=[[int(r), int(c)]],
                                      pmin=None, pchosen=None, chosen=None, denom=None, dp_used=None))
                    break
                bench.flood_reveal(grid, mine, r, c)
                steps.append(dict(state(grid, flags), kind=kind, cells=[[int(r), int(c)]],
                                  pmin=None, pchosen=None, chosen=None, denom=None, dp_used=None))
                if int((grid != -2).sum()) >= target:
                    status = "win"; break
            else:
                status = "error"; break
            if int((grid != -2).sum()) >= target:
                status = "win"; break
    finally:
        w.close()
    return {"name": name, "board_id": board_id, "level": bench.LEVEL[name],
            "rows": rows, "cols": cols, "mines": mines, "start": [int(b["sy"]), int(b["sx"])],
            "result": status, "guesses": guesses, "steps": steps}


def main():
    # v17.1 demo picks: one win per corpus (from the 1000-board NF runs) + one
    # honest loss example.  expert_zero 5 / expert_safe 7 / expert_rand_zero 3 /
    # expert_rand_safe 2 were wins in the v17.1_benchmark runs.
    picks = [("beginner", 0), ("intermed", 0), ("expert_easy", 0),
             ("expert_zero", 5), ("expert_safe", 7),
             ("expert_rand_zero", 3), ("expert_rand_safe", 2),
             ("expert_safe", 0)]
    traces = []
    for name, bid in picks:
        try:
            t = trace_board(name, bid)
            traces.append(t)
            print("OK", name, bid, t["result"], "guesses", t["guesses"], "steps", len(t["steps"]), flush=True)
        except Exception as e:
            print("FAIL", name, bid, repr(e), flush=True)
    out = REPO / "docs" / "demo" / "traces.js"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("window.DEMO_TRACES = " + json.dumps(traces, separators=(",", ":")) + ";\n", encoding="utf-8")
    print("WROTE", out, "traces", len(traces))


if __name__ == "__main__":
    main()
