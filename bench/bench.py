# -*- coding: utf-8 -*-
"""Self-contained offline fixed-board benchmark for SweepMind v17.

Spawns the v17 decision worker (v17_web_worker.py, gate-off) and plays fixed boards
with a real Minesweeper simulator. Relocatable: resolves everything relative to this
file, so the folder can be copied anywhere.

Usage:
  python bench.py --corpus expert_easy --boards 200 --workers 4
  python bench.py --corpus expert_zero --boards 1000 --workers 4
  python bench.py --corpus beginner,intermed --boards 1000 --mode nf,f --workers 4
"""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import argparse, json, subprocess, sys, time
import numpy as np

V17 = Path(__file__).resolve().parents[1]
CORPUS_DIR = Path(__file__).resolve().parent / "corpus"
sys.path.insert(0, str(V17))

SPECS = {
    "beginner":     {"cols": 9,  "rows": 9,  "mines": 10,  "start": "zero3x3"},
    "intermed":     {"cols": 16, "rows": 16, "mines": 40,  "start": "zero3x3"},
    "expert_zero":  {"cols": 30, "rows": 16, "mines": 99,  "start": "zero3x3"},
    "expert_safe":  {"cols": 30, "rows": 16, "mines": 99,  "start": "safe1"},
    "expert_easy":  {"cols": 30, "rows": 16, "mines": 99,  "start": "no_guess_easy"},
    "expert_hard_ng": {"cols": 30, "rows": 16, "mines": 99, "start": "no_guess_hard"},
    "expert_dense": {"cols": 30, "rows": 16, "mines": 125, "start": "no_guess_dense"},
    "expert_rand_zero": {"cols": 30, "rows": 16, "mines": 99, "start": "zero3x3"},
    "expert_rand_safe": {"cols": 30, "rows": 16, "mines": 99, "start": "safe1"},
}
LEVEL = {"beginner": "beginner", "intermed": "intermediate", "expert_zero": "expert",
         "expert_safe": "expert", "expert_easy": "expert", "expert_hard_ng": "expert", "expert_dense": "expert",
         "expert_rand_zero": "expert", "expert_rand_safe": "expert"}
CONFIG = {"nf": {"beginner": "cfg_v17_nf_beginner.json", "intermediate": "cfg_v17_nf_intermediate.json", "expert": "cfg_v17_nf_expert.json"},
          "f":  {"beginner": "cfg_v17_f_beginner.json",  "intermediate": "cfg_v17_f_intermediate.json",  "expert": "cfg_v17_f_expert.json"}}

def check_native_planner(names, mode, allow_missing=False):
    """Refuse to silently benchmark the planner-disabled fallback by accident."""
    needed = False
    for name in names:
        params = json.loads((V17 / CONFIG[mode][LEVEL[name]]).read_text(encoding="utf-8"))
        needed = needed or bool(params.get("anytime_dp") or params.get("endgame_dp"))
    if not needed:
        return
    import v15_native
    if v15_native.available():
        print("NATIVE_PLANNER available", flush=True)
        return
    detail = v15_native.load_error() or "unknown load error"
    message = ("native planner unavailable: " + detail + ". Need "
               "native/target/release/sweep_core.dll (see FREEZE_v17.json); "
               "pass --allow-fallback-without-planner only for a deliberate ablation.")
    if allow_missing:
        print("WARNING " + message, flush=True)
    else:
        raise SystemExit(message)

def load_text_corpus(p):
    arr = []
    for i, line in enumerate(Path(p).read_text(encoding="utf-8").splitlines()):
        if not line.strip(): continue
        toks = line.split(); w, h, m, sx, sy = map(int, toks[:5]); pts = [tuple(map(int, t.split(","))) for t in toks[5:]]
        assert len(pts) == m
        arr.append({"id": i, "cols": w, "rows": h, "mines": m, "sx": sx, "sy": sy, "mine_points": pts})
    return arr

class Worker:
    def __init__(self, mode, level, rows, cols, mines):
        params = json.loads((V17 / CONFIG[mode][level]).read_text(encoding="utf-8"))
        self.p = subprocess.Popen([sys.executable, "-u", str(V17 / "v17_web_worker.py")], cwd=str(V17),
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        self.send({"cmd": "init", "params": params, "level": level, "rows": rows, "cols": cols, "mines": mines})
    def send(self, q):
        self.p.stdin.write(json.dumps(q, separators=(",", ":")) + "\n"); self.p.stdin.flush()
        line = self.p.stdout.readline()
        if not line: raise RuntimeError("worker exited: " + self.p.stderr.read()[-2000:])
        return json.loads(line)
    def close(self):
        try: self.send({"cmd": "quit"})
        except Exception: pass
        try: self.p.stdin.close()
        except Exception: pass
        try: self.p.wait(timeout=5)
        except Exception: self.p.kill()

def flood_reveal(grid, mine, r, c):
    if mine[r, c]: return False
    rows, cols = grid.shape; st = [(r, c)]
    while st:
        rr, cc = st.pop()
        if grid[rr, cc] != -2: continue
        count = int(mine[max(0, rr-1):min(rows, rr+2), max(0, cc-1):min(cols, cc+2)].sum())
        grid[rr, cc] = count
        if count == 0:
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    nr, nc = rr+dr, cc+dc
                    if 0 <= nr < rows and 0 <= nc < cols and grid[nr, nc] == -2 and not mine[nr, nc]: st.append((nr, nc))
    return True

def play_board(worker, mode, name, b):
    sp = SPECS[name]; rows, cols, mines = b["rows"], b["cols"], b["mines"]; target = rows*cols - mines
    mine = np.zeros((rows, cols), bool)
    for x, y in b["mine_points"]: mine[y, x] = True
    assert int(mine.sum()) == mines and not mine[b["sy"], b["sx"]]
    grid = np.full((rows, cols), -2, dtype=np.int8); flags = set()
    t0 = time.perf_counter()
    assert flood_reveal(grid, mine, b["sy"], b["sx"])
    actions_count = 0; guesses = []; status = "unknown"; error = None; intuition = 0; dp_actions = 0
    while True:
        opened = int((grid != -2).sum())
        if opened >= target: status = "win"; break
        req = {"cmd": "move", "grid": grid.reshape(-1).tolist(), "flagged": [[int(y), int(x)] for y, x in sorted(flags)]}
        res = worker.send(req)
        if not res.get("ok"): status = "error"; error = str(res.get("error")) + " " + str(res.get("trace", ""))[-600:]; break
        kind = res.get("kind"); meta = res.get("meta") or {}
        if kind == "win_confirm": status = "win"; break
        if kind in ("contradiction", "none"): status = "error"; error = f"{kind} {meta}"; break
        cells = [tuple(q) for q in (res.get("cells") or [])]
        if not cells: status = "error"; error = "empty " + str(kind); break
        actions_count += 1
        if kind == "flag_wave":
            for r, c in cells:
                if grid[r, c] == -2 and (r, c) not in flags: flags.add((r, c))
        elif kind == "chord_wave":
            for r, c in cells:
                clue = int(grid[r, c]); neigh = [(rr, cc) for rr in range(max(0, r-1), min(rows, r+2)) for cc in range(max(0, c-1), min(cols, c+2)) if (rr, cc) != (r, c)]
                hidden = [(rr, cc) for rr, cc in neigh if grid[rr, cc] == -2 and (rr, cc) not in flags]
                if sum((rr, cc) in flags for rr, cc in neigh) == clue:
                    for rr, cc in hidden: flood_reveal(grid, mine, rr, cc)
            if int((grid != -2).sum()) >= target: status = "win"; break
        elif kind in ("logic_wave", "exact_safe_wave"):
            for r, c in cells:
                if grid[r, c] == -2:
                    if mine[r, c]: status = "contradiction"; error = "safe wave hit mine"; break
                    flood_reveal(grid, mine, r, c)
            if status == "contradiction": break
            if int((grid != -2).sum()) >= target: status = "win"; break
        elif kind in ("guess", "latent_intuition"):
            r, c = cells[0]; intuition += int(kind == "latent_intuition"); dp_actions += int(bool(meta.get("dp_used")))
            guesses.append({"chosen": [r, c], "pmin": res.get("pmin"), "pchosen": res.get("pchosen"), "kind": kind, "dp_used": bool(meta.get("dp_used")), "denom": meta.get("denom")})
            if mine[r, c]: status = "loss"; break
            flood_reveal(grid, mine, r, c)
            if int((grid != -2).sum()) >= target: status = "win"; break
        else:
            status = "error"; error = "unknown kind " + str(kind); break
        if actions_count >= 5000: status = "error"; error = "action cap"; break
    return {"corpus": name, "board_id": b["id"], "mode": mode, "result": status, "duration_s": round(time.perf_counter()-t0, 4),
            "actions": actions_count, "guesses": len(guesses), "intuition": intuition, "planner_dp_actions": dp_actions,
            "opened": int((grid != -2).sum()), "target": target, "guess_trace": guesses, "error": error}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default="expert_zero")
    ap.add_argument("--boards", type=int, default=1000)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--mode", default="nf")
    ap.add_argument("--out", default=None)
    ap.add_argument("--allow-fallback-without-planner", action="store_true",
                    help="Allow a knowingly planner-disabled ablation when sweep_core.dll is missing")
    a = ap.parse_args()
    names = a.corpus.split(",")
    check_native_planner(names, a.mode, a.allow_fallback_without_planner)
    outdir = Path(a.out) if a.out else (Path(__file__).resolve().parent / "runs")
    outdir.mkdir(parents=True, exist_ok=True)
    tasks = []
    for name in names:
        boards = load_text_corpus(CORPUS_DIR / (name + ".txt"))[:a.boards]
        n = (len(boards) + a.workers - 1) // a.workers
        for i in range(a.workers):
            tasks.append((name, boards[i*n:(i+1)*n], i))
    def run_task(name, b, part):
        level = LEVEL[name]; sp = SPECS[name]
        outpath = outdir / (f"{a.mode}_{name}" + ("" if part == 0 else f".part{part}") + ".jsonl")
        w = Worker(a.mode, level, sp["rows"], sp["cols"], sp["mines"]); t0 = time.perf_counter(); done = 0
        try:
            with outpath.open("w", encoding="utf-8") as f:
                for bb in b:
                    r = play_board(w, a.mode, name, bb); f.write(json.dumps(r, separators=(",", ":")) + "\n"); f.flush()
                    done += 1
                    if done % 50 == 0: print(f"{name} p{part} {done}/{len(b)} last={r[chr(114)+chr(101)+chr(115)+chr(117)+chr(108)+chr(116)]} t={time.perf_counter()-t0:.0f}s", flush=True)
            return name, part, done, time.perf_counter()-t0, None
        except Exception as e:
            return name, part, done, time.perf_counter()-t0, repr(e)
        finally:
            w.close()
    print("START", names, a.boards, "workers", a.workers, "mode", a.mode, flush=True)
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = [ex.submit(run_task, n, b, p) for n, b, p in tasks]
        for fu in as_completed(futs): print("TASK_DONE", fu.result(), flush=True)
    print("ALL_DONE", flush=True)

if __name__ == "__main__":
    main()