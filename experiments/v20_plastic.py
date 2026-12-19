# -*- coding: utf-8 -*-
"""V20 PlasticSolver — 自适应权重扫雷智能体（本轮研究主框架）。

设计原则（本轮目标）：干净、单一文件、可开关机制，不做概率求解器补丁。
  1. 权重可增减：每个环境上下文一个权重向量 theta_c in R^4，
     策略 = softmax(theta_c . f(cell) / T) 采样候选格。
  2. 环境关联反应：上下文 c = (阶段, 前沿密度) 共 6 桶（可关为 1 桶全局），
     theta_c 只在对应环境出现时被使用与更新。
  3. 权重变化机制（可开关元机制，消融对象）：
     lr 方案(const/decay/adagrad)、温度方案(fixed/anneal/adaptive)、
     动量 mu、稳态约束(kappa 拖回先验 + 裁剪)、更新门控(always/loss_only/win_only)、
     回溯资格迹 lam、死亡信号加成 death_boost。
  4. 反馈：整局 +/-1；REINFORCE 梯度 + 每上下文奖励基线 b_c（EMA）。
  5. 温启动 theta0=[1,0,0,0]（= 最小风险概率求解器），学习可以偏离它。
  6. 睡眠训练（延续上轮做梦训练讨论，CLS 互补学习系统 + SHY 突触稳态）：
     醒期 = 对局在线学习；睡眠 = 每 sleep_every 局后离线巩固——
     (a) 回放重演：洗牌经验缓冲（近期局内 (ctx, 特征, 期望, 优势) 记录），
         以小学习率重放若干步，把一次性经历重压成稳定权值；
     (b) 突触稳态下调：theta 全局乘 (1-sleep_scale) 或重整化到先验范数，
         弱权重归零、强权重相对增强（SHY 的"信号/噪声比"假说）。

特性（4 维，逐步跨候选 z-score 后裁剪 ±3）：
  f0 risk    = -log(P(mine))   （ExactBelief，失败退 BoxBelief，再退均匀）
  f1 info    = 潜在揭示量：隐藏邻格数 + 0.5 * 隐藏邻格的平均隐藏度
  f2 open    = 已揭示邻格数（贴边程度）
  f3 dead    = -1 若在 BoxBelief dead 集合（50/50 死格），否则 0

用法：
  python -u v20_plastic.py --corpus expert_safe --boards 200 --seed 0 --config a1 --out runs/v20
  python -u v20_plastic.py --train 500  # 前 500 盘学习，其余盘冻结评估（T=0.01 贪心）
"""
import sys, os, json, math, time, argparse
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.chdir(str(HERE))
import sweep_solver as ss
from v11_belief import ExactBelief

CORPUS_DIR = HERE / "bench" / "corpus"

SPECS = {
    "beginner":     {"cols": 9,  "rows": 9,  "mines": 10,  "start": "zero3x3"},
    "intermed":     {"cols": 16, "rows": 16, "mines": 40,  "start": "zero3x3"},
    "expert_zero":  {"cols": 30, "rows": 16, "mines": 99,  "start": "zero3x3"},
    "expert_safe":  {"cols": 30, "rows": 16, "mines": 99,  "start": "safe1"},
    "expert_easy":  {"cols": 30, "rows": 16, "mines": 99,  "start": "no_guess_easy"},
}

# ---- 配置预置：a1 = 全机制主配置；其余为单机制消融；ctrl_static = 冻结控制 ----
_BASE = {
    "contexts": 6, "theta0": [1.0, 0.0, 0.0, 0.0], "b_prior": 0.35, "beta": 0.05,
    "eta": 0.15, "lr_scheme": "const", "lr_gamma": 300.0,
    "T0": 0.15, "temp_scheme": "fixed", "tau": 300.0, "win_window": 30,
    "thr_low": 0.30, "T_high": 0.60, "T_eval": 0.01,
    "mu": 0.9, "kappa": 0.02, "clip": 3.0,
    "gate": "always", "lam": 0.9, "death_boost": 1.0,
    "dense_w": 0.0, "bs_prior": 0.85,
    "sleep_every": 0, "sleep_replay": 0, "sleep_lr": 0.05,
    "sleep_homeo": "none", "sleep_scale": 0.05, "buffer_size": 20,
    "density_split": 0.18, "solve_budget": 1.0, "ext_budget": 8.0,
    "seed": 0,
}
PRESETS = {
    "ctrl_static": dict(_BASE, eta=0.0, T0=0.01),
    "a1": dict(_BASE),
    "a1_nocontext": dict(_BASE, contexts=1),
    "a1_nomom": dict(_BASE, mu=0.0),
    "a1_nohomeo": dict(_BASE, kappa=0.0, clip=1e9),
    "a1_lrdecay": dict(_BASE, lr_scheme="decay"),
    "a1_adagrad": dict(_BASE, lr_scheme="adagrad"),
    "a1_tadaptive": dict(_BASE, temp_scheme="adaptive"),
    "a1_tanneal": dict(_BASE, temp_scheme="anneal"),
    "a1_gateloss": dict(_BASE, gate="loss_only"),
    "a1_gatewin": dict(_BASE, gate="win_only"),
    "a1_death2": dict(_BASE, death_boost=2.0),
    "a1_lam0": dict(_BASE, lam=0.0),
    "a1_eta3x": dict(_BASE, eta=0.45),
    "a1_eta3": dict(_BASE, eta=0.05),
    "a1_neutral": dict(_BASE, theta0=[0.25, 0.25, 0.25, 0.25]),
    # ---- 睡眠训练系列（CLS 回放 + SHY 稳态下调）----
    "a2_sleep": dict(_BASE, sleep_every=4, sleep_replay=2, sleep_lr=0.05,
                     sleep_homeo="scale", sleep_scale=0.05, buffer_size=20),
    "a2_sleep_replay_only": dict(_BASE, sleep_every=4, sleep_replay=2, sleep_lr=0.05,
                     sleep_homeo="none", buffer_size=20),
    "a2_sleep_scale_only": dict(_BASE, sleep_every=4, sleep_replay=0,
                     sleep_homeo="scale", sleep_scale=0.05, buffer_size=20),
    "a2_sleep_renorm": dict(_BASE, sleep_every=4, sleep_replay=2, sleep_lr=0.05,
                     sleep_homeo="renorm", buffer_size=20),
    # ---- 温和睡眠（回放学习率与下调幅度 10x 缩小，公平测试理论）----
    "a3_sleep_mild": dict(_BASE, sleep_every=4, sleep_replay=1, sleep_lr=0.005,
                     sleep_homeo="scale", sleep_scale=0.02, buffer_size=20),
    "a3_sleep_renorm_mild": dict(_BASE, sleep_every=4, sleep_replay=1, sleep_lr=0.005,
                     sleep_homeo="renorm", buffer_size=20),
    # ---- V20d 更高效训练：稠密逐步生存 shaping（用概率解析提供的即时反馈）----
    "a1_dense": dict(_BASE, dense_w=0.5),
    "a1_dense15": dict(_BASE, dense_w=1.5),
}

def load_text_corpus(p):
    arr = []
    for i, line in enumerate(Path(p).read_text(encoding="utf-8").splitlines()):
        if not line.strip():
            continue
        toks = line.split(); w, h, m, sx, sy = map(int, toks[:5])
        pts = [tuple(map(int, t.split(","))) for t in toks[5:]]
        assert len(pts) == m
        arr.append({"id": i, "cols": w, "rows": h, "mines": m, "sx": sx, "sy": sy, "mine_points": pts})
    return arr

def flood_reveal(grid, mine, r, c):
    if mine[r, c]:
        return False
    rows, cols = grid.shape; st = [(r, c)]
    while st:
        rr, cc = st.pop()
        if grid[rr, cc] != -2:
            continue
        count = int(mine[max(0, rr-1):min(rows, rr+2), max(0, cc-1):min(cols, cc+2)].sum())
        grid[rr, cc] = count
        if count == 0:
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    nr, nc = rr+dr, cc+dc
                    if 0 <= nr < rows and 0 <= nc < cols and grid[nr, nc] == -2 and not mine[nr, nc]:
                        st.append((nr, nc))
    return True

def softmax(x):
    x = np.asarray(x, float); m = x.max(); e = np.exp(x - m); return e / e.sum()

class PlasticAgent:
    def __init__(self, cfg, rng, rows, cols, mines):
        self.cfg = cfg; self.rng = rng; self.rows = rows; self.cols = cols; self.mines = mines
        self.nctx = int(cfg["contexts"])
        self.theta = np.tile(np.asarray(cfg["theta0"], float), (self.nctx, 1))
        self.mom = np.zeros_like(self.theta)
        self.g2 = np.ones_like(self.theta)
        self.b = np.full(self.nctx, float(cfg["b_prior"]))
        self.bs = np.full(self.nctx, float(cfg.get("bs_prior", 0.85)))
        self.learn = True
        self.games = 0; self.guess_steps = 0
        self.win_hist = []  # 最近 win_window 局结果
        self.last_dtheta = None
        self.theta0 = np.asarray(cfg["theta0"], float)
        self.buffer = []  # 睡眠回放经验缓冲: (ctx, f, e_f, A)

    # ---- 求解：ExactBelief -> 扩展 -> BoxBelief ----
    def _solve(self, g, proven, cons):
        probs, box, solved_kind = None, None, "none"
        try:
            b = ExactBelief(g, proven, limit=400000, deadline=time.monotonic() + float(self.cfg["solve_budget"]))
            probs = b.probs; solved_kind = "exact"
        except Exception:
            probs = None
        if probs is None:
            try:
                b = ExactBelief(g, proven, limit=400000, deadline=time.monotonic() + float(self.cfg["ext_budget"]))
                probs = b.probs; solved_kind = "exact_ext"
            except Exception:
                probs = None
        try:
            from v18_boxbel import BoxBelief
            box = BoxBelief(g, set(proven), cons, limit=20000, deadline=time.monotonic() + 3.0)
        except Exception:
            box = None
        return probs, box, solved_kind

    # ---- 特征 ----
    def _features(self, g, cs, probs, box):
        n = len(cs)
        F = np.zeros((n, 4), dtype=np.float64)
        for i, (r, c) in enumerate(cs):
            p = None
            if probs is not None:
                p = probs.get((r, c))
            if p is None and box is not None:
                p = 1.0 - box.safety.get((r, c), box.off_edge_safety)
            if p is None or p <= 0:
                p = max(self.mines / (self.rows * self.cols), 1e-300)
            F[i, 0] = -math.log(p)
            hid = [q for q in ss.neighbors(r, c) if g[q] == -2]
            info = len(hid)
            if hid:
                info += 0.5 * sum(sum(1 for x in ss.neighbors(*q) if g[x] == -2) for q in hid) / len(hid)
            F[i, 1] = info
            F[i, 2] = sum(1 for q in ss.neighbors(r, c) if g[q] >= 0)
            if box is not None and (r, c) in box.dead:
                F[i, 3] = -1.0
        # 跨候选 z-score（std=0 -> 0），裁剪 ±3
        for j in range(4):
            col = F[:, j]; s = col.std()
            if s > 1e-12:
                F[:, j] = np.clip((col - col.mean()) / s, -3.0, 3.0)
            else:
                F[:, j] = 0.0
        return F

    # ---- 上下文 ----
    def _context(self, g, opened, target, proven):
        if self.nctx == 1:
            return 0
        rs = (target - opened) / max(target, 1)
        phase = 0 if rs > 0.5 else (1 if rs > 0.15 else 2)
        frontier = 0
        for r in range(self.rows):
            for c in range(self.cols):
                if g[r, c] == -2 and any(g[q] >= 0 for q in ss.neighbors(r, c)):
                    frontier += 1
        rem = self.mines - len(proven)
        d = 0 if rem / max(frontier, 1) < float(self.cfg["density_split"]) else 1
        return phase * 2 + d

    def _temperature(self):
        s = self.cfg["temp_scheme"]
        if s == "anneal":
            return float(self.cfg["T0"]) / (1.0 + self.guess_steps / float(self.cfg["tau"]))
        if s == "adaptive":
            w = self.win_hist[-int(self.cfg["win_window"]):]
            if len(w) >= 8 and sum(w) / len(w) < float(self.cfg["thr_low"]):
                return float(self.cfg["T_high"])
        return float(self.cfg["T0"])

    # ---- 决策 ----
    def guess(self, g, cs, proven, cons, opened, target):
        probs, box, kind = self._solve(g, proven, cons)
        pmin = None
        if probs is not None:
            pmin = min(probs[q] for q in cs)
            if pmin <= 1e-9:
                cells = [(a, b) for a, b in cs if probs[a, b] <= 1e-9]
                tr = {"kind": "exact_safe_wave", "cells": cells, "ctx": -1}
                return cells, tr, kind
        F = self._features(g, cs, probs, box)
        ctx = self._context(g, opened, target, proven)
        T = float(self.cfg["T_eval"]) if not self.learn else self._temperature()
        logits = F @ self.theta[ctx]
        pi = softmax(logits / T) if T > 1e-12 else None
        eval_mode = (T <= 0.02)
        if eval_mode:
            best = float(logits.max()); ties = [i for i in range(len(cs)) if logits[i] >= best - 1e-9]
            k = min(ties, key=lambda i: cs[i])  # 字典序平局，与基线一致
        else:
            k = int(self.rng.choice(len(cs), p=pi))
        entropy = float(-np.sum(pi * np.log(pi + 1e-300))) if pi is not None else 0.0
        pchosen = None
        if probs is not None:
            pchosen = float(probs[cs[k]])
        dev = bool(pchosen is None or pmin is None or pchosen > pmin + 1e-12)
        tr = {"kind": "guess", "ctx": int(ctx), "T": round(T, 4), "entropy": round(entropy, 4),
              "pmin": None if pmin is None else round(pmin, 8), "pchosen": pchosen,
              "chosen": list(cs[k]), "dev": dev, "f": [round(float(x), 4) for x in F[k]],
              "e_f": [round(float(x), 4) for x in (pi @ F)], "n": len(cs), "solve": kind}
        return [cs[k]], tr, kind

    # ---- 学习 ----
    def finish_game(self, result, traces):
        self.games += 1
        r = 1.0 if result == "win" else -1.0
        self.win_hist.append(1 if result == "win" else 0)
        if len(self.win_hist) > 500:
            self.win_hist = self.win_hist[-500:]
        gs = [t for t in traces if t["kind"] == "guess"]
        gate = self.cfg["gate"]
        if gate == "loss_only" and result != "loss":
            gs = []
        if gate == "win_only" and result != "win":
            gs = []
        if not gs:
            self.last_dtheta = 0.0
            return
        self.guess_steps += len(gs)
        T = len(gs); lam = float(self.cfg["lam"])
        grads = {}
        for t in range(T):
            tr = gs[t]
            if tr["ctx"] < 0:
                continue
            A = (r - self.b[tr["ctx"]]) * (lam ** (T - 1 - t))
            if result == "loss" and t == T - 1:
                A *= float(self.cfg["death_boost"])
            if float(self.cfg.get("dense_w", 0.0)) > 0.0 and "alive" in tr:
                s = 1.0 if tr["alive"] else -1.0
                A = A + float(self.cfg["dense_w"]) * (s - self.bs[tr["ctx"]]) * (lam ** (T - 1 - t))
            f = np.asarray(tr["f"], float); ef = np.asarray(tr["e_f"], float)
            grads.setdefault(tr["ctx"], []).append(A * (f - ef))
            # 入睡眠缓冲（含重放用的原始梯度）
            if int(self.cfg["sleep_every"]) > 0:
                self.buffer.append((int(tr["ctx"]), f, ef, A))
                cap = max(int(self.cfg["buffer_size"]), 1) * 8
                if len(self.buffer) > cap:
                    self.buffer = self.buffer[-cap:]
        dtheta_total = 0.0
        for c, gs_c in grads.items():
            g = np.mean(np.stack(gs_c), axis=0)
            if self.cfg["lr_scheme"] == "adagrad":
                self.g2[c] += g * g
            self.mom[c] = float(self.cfg["mu"]) * self.mom[c] + (1.0 - float(self.cfg["mu"])) * g
            eta = self._eta(c)
            d = eta * self.mom[c]
            self.theta[c] = self.theta[c] + d
            # 稳态：拖回先验 + 裁剪
            self.theta[c] -= float(self.cfg["kappa"]) * (self.theta[c] - self.theta0)
            self.theta[c] = np.clip(self.theta[c], -float(self.cfg["clip"]), float(self.cfg["clip"]))
            dtheta_total += float(np.abs(d).sum())
        # 基线更新（每出现过的上下文）
        for c in set(tr["ctx"] for tr in gs if tr["ctx"] >= 0):
            self.b[c] += float(self.cfg["beta"]) * (r - self.b[c])
        if float(self.cfg.get("dense_w", 0.0)) > 0.0:
            for tr in gs:
                if tr["ctx"] >= 0 and "alive" in tr:
                    s = 1.0 if tr["alive"] else -1.0
                    self.bs[tr["ctx"]] += float(self.cfg["beta"]) * (s - self.bs[tr["ctx"]])
        # 睡眠训练：局间离线巩固（回放重演 + 突触稳态）
        if int(self.cfg["sleep_every"]) > 0 and self.games % int(self.cfg["sleep_every"]) == 0:
            self._sleep()
        self.last_dtheta = dtheta_total

    def _sleep(self):
        """睡眠阶段：CLS 回放重演 + SHY 突触稳态下调。"""
        # (a) 回放：洗牌缓冲，小学习率重放梯度
        steps = int(self.cfg["sleep_replay"])
        eta_s = float(self.cfg["sleep_lr"])
        if steps > 0 and self.buffer:
            for _ in range(steps):
                self.rng.shuffle(self.buffer)
                for ctx, f, ef, A in self.buffer:
                    self.theta[ctx] += eta_s * A * (f - ef)
                    self.theta[ctx] = np.clip(self.theta[ctx],
                                              -float(self.cfg["clip"]), float(self.cfg["clip"]))
        # (b) 突触稳态下调
        mode = self.cfg["sleep_homeo"]
        if mode == "scale":
            self.theta *= (1.0 - float(self.cfg["sleep_scale"]))
        elif mode == "renorm":
            n0 = float(np.linalg.norm(self.theta0)) or 1.0
            for c in range(self.nctx):
                nc = float(np.linalg.norm(self.theta[c]))
                if nc > 1e-12:
                    self.theta[c] *= n0 / nc
        self.theta = np.clip(self.theta, -float(self.cfg["clip"]), float(self.cfg["clip"]))

    def _eta(self, ctx):
        s = self.cfg["lr_scheme"]; eta = float(self.cfg["eta"])
        if s == "decay":
            eta = eta / (1.0 + self.games / float(self.cfg["lr_gamma"]))
            return eta
        if s == "adagrad":
            return eta / np.sqrt(self.g2[ctx])
        return eta

def play_board(agent, b):
    rows, cols, mines = b["rows"], b["cols"], b["mines"]
    target = rows * cols - mines
    mine = np.zeros((rows, cols), bool)
    for x, y in b["mine_points"]:
        mine[y, x] = True
    assert int(mine.sum()) == mines and not mine[b["sy"], b["sx"]]
    grid = np.full((rows, cols), -2, dtype=np.int8)
    ss.set_spec(rows, cols, mines)
    assert flood_reveal(grid, mine, b["sy"], b["sx"])
    traces = []; actions = 0; status = "unknown"
    while True:
        opened = int((grid != -2).sum())
        if opened >= target:
            status = "win"; break
        safe, proven, cons = ss.logic_state(grid)
        if isinstance(cons, str):
            status = "error"; break
        if safe:
            for r, c in safe:
                if not flood_reveal(grid, mine, r, c):
                    status = "contradiction"; break
            if status != "unknown":
                break
            continue
        cs = ss.candidates(grid, proven)
        if not cs:
            status = "error"; break
        cells, tr, kind = agent.guess(grid, cs, proven, cons, opened, target)
        actions += 1
        if kind == "exact_safe_wave":
            traces.append(tr)
            for r, c in cells:
                if not flood_reveal(grid, mine, r, c):
                    status = "contradiction"; break
            if status != "unknown":
                break
        else:
            r, c = cells[0]
            tr["alive"] = not bool(mine[r, c])
            traces.append(tr)
            if mine[r, c]:
                status = "loss"; break
            flood_reveal(grid, mine, r, c)
        if actions >= 5000:
            status = "error"; break
    return {"result": status, "opened": int((grid != -2).sum()), "target": target,
            "actions": actions, "traces": traces}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default="expert_safe")
    ap.add_argument("--boards", type=int, default=1000)
    ap.add_argument("--train", type=int, default=-1, help="前 N 盘学习，其余冻结评估；-1 = 全部学习")
    ap.add_argument("--config", default="a1")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default=None)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    cfg = dict(PRESETS[a.config]); cfg["seed"] = a.seed
    outdir = Path(a.out) if a.out else (HERE / "bench" / "runs" / "v20")
    outdir.mkdir(parents=True, exist_ok=True)
    boards = load_text_corpus(CORPUS_DIR / (a.corpus + ".txt"))[:a.boards]
    n_train = len(boards) if a.train < 0 else min(a.train, len(boards))
    sp = SPECS[a.corpus]
    rng = np.random.default_rng(a.seed)
    agent = PlasticAgent(cfg, rng, sp["rows"], sp["cols"], sp["mines"])
    tag = a.tag or a.config
    outpath = outdir / f"v20_{a.corpus}_{tag}_s{a.seed}.jsonl"
    sumpath = outdir / f"v20_{a.corpus}_{tag}_s{a.seed}.summary.json"
    wins = {"train": 0, "eval": 0}; losses = {"train": 0, "eval": 0}; errs = {"train": 0, "eval": 0}
    t0 = time.perf_counter()
    with outpath.open("w", encoding="utf-8") as f:
        for bi, b in enumerate(boards):
            phase = "train" if bi < n_train else "eval"
            if bi == n_train:
                agent.learn = False
                print(f"[{tag} s{a.seed}] train done {n_train} boards t={time.perf_counter()-t0:.0f}s, freeze -> eval", flush=True)
            r = play_board(agent, b)
            if agent.learn:
                agent.finish_game(r["result"], r["traces"])
            if r["result"] == "win":
                wins[phase] += 1
            elif r["result"] == "loss":
                losses[phase] += 1
            else:
                errs[phase] += 1
            rec = {"corpus": a.corpus, "board_id": b["id"], "config": a.config, "seed": a.seed,
                   "phase": phase, "result": r["result"], "actions": r["actions"],
                   "traces": r["traces"],
                   "theta": [ [round(float(x), 4) for x in row] for row in agent.theta ],
                   "b": [round(float(x), 4) for x in agent.b],
                   "dtheta": round(float(agent.last_dtheta or 0.0), 6)}
            f.write(json.dumps(rec, separators=(",", ":")) + "\n"); f.flush()
            if (bi + 1) % 25 == 0:
                print(f"[{tag} s{a.seed}] {bi+1}/{len(boards)} w_tr={wins['train']} w_ev={wins['eval']} t={time.perf_counter()-t0:.0f}s", flush=True)
    summary = {"config": a.config, "seed": a.seed, "corpus": a.corpus, "boards": len(boards),
               "n_train": n_train, "wins": wins, "losses": losses, "errs": errs,
               "theta_final": [[round(float(x), 4) for x in row] for row in agent.theta],
               "b_final": [round(float(x), 4) for x in agent.b],
               "guess_steps": agent.guess_steps, "wall_s": round(time.perf_counter() - t0, 1),
               "cfg": cfg}
    sumpath.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"DONE [{tag} s{a.seed}] train {wins['train']}/{n_train} eval {wins['eval']}/{len(boards)-n_train} err {errs} wall {summary['wall_s']}s", flush=True)

if __name__ == "__main__":
    main()