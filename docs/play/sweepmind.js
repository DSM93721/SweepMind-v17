/* SweepMind — browser Minesweeper game engine + exact-probability solver (JS port).
 *
 * Self-contained port of the core of SweepMind v17:
 *   sweep_solver.logic_state   -> logicState()      (single-point + subset + global mine count)
 *   v11_belief.ExactBelief     -> exactBelief()     (component enumeration + free-cell hypergeometric)
 *   v11_policy baseline (pmin) -> analyze().chosen  (min mine probability; row-major tie break)
 *
 * It does NOT include the Rust anytime-POMDP planner or the calibrated MLP fallback
 * (the real v17 solver uses those on top of this core).
 *
 * Works in browser: window.SweepMind = { Game, SweepMindSolver, ... }
 * Works in Node:    require('./sweepmind.js')
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.SweepMind = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  // ---------------------------------------------------------------- utils
  function now() {
    if (typeof performance !== 'undefined' && performance.now) return performance.now();
    return Date.now();
  }

  function buildNeighbors(rows, cols) {
    const NB = new Array(rows * cols);
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const a = [];
        for (let dr = -1; dr <= 1; dr++) {
          for (let dc = -1; dc <= 1; dc++) {
            if (!dr && !dc) continue;
            const rr = r + dr, cc = c + dc;
            if (rr >= 0 && rr < rows && cc >= 0 && cc < cols) a.push(rr * cols + cc);
          }
        }
        NB[r * cols + c] = a;
      }
    }
    return NB;
  }

  function convolve(a, b) {
    const out = new Array(a.length + b.length - 1).fill(0);
    for (let i = 0; i < a.length; i++) {
      if (!a[i]) continue;
      for (let j = 0; j < b.length; j++) {
        if (!b[j]) continue;
        out[i + j] += a[i] * b[j];
      }
    }
    return out;
  }

  function binomRow(n) {
    const r = new Array(n + 1);
    r[0] = 1;
    for (let k = 1; k <= n; k++) r[k] = r[k - 1] * (n - k + 1) / k;
    return r;
  }

  function binom(n, k) {
    if (k < 0 || k > n) return 0;
    k = Math.min(k, n - k);
    let r = 1;
    for (let i = 0; i < k; i++) r = r * (n - i) / (i + 1);
    return r;
  }

  function coeff(poly, k) {
    return (k >= 0 && k < poly.length) ? poly[k] : 0;
  }

  // ------------------------------------------------------------ logic layer
  // Port of sweep_solver.logic_state (single-point + subset elimination + global mine count).
  function logicState(grid, rows, cols, mines, NB) {
    const n = rows * cols;
    const mineSet = new Set();
    const safeSet = new Set();
    for (let iter = 0; iter < 80; iter++) {
      let changed = false;
      const cons = [];
      const consKeys = new Set();
      for (let i = 0; i < n; i++) {
        const v = grid[i];
        if (v <= 0) continue;
        let known = 0;
        const U = [];
        for (const j of NB[i]) {
          if (grid[j] === -2) {
            if (mineSet.has(j)) known++; else U.push(j);
          }
        }
        if (!U.length) continue;
        const need = v - known;
        if (need < 0 || need > U.length) return { contradiction: true };
        if (need === 0) {
          for (const p of U) if (!safeSet.has(p)) { safeSet.add(p); changed = true; }
        } else if (need === U.length) {
          for (const p of U) if (!mineSet.has(p)) { mineSet.add(p); changed = true; }
        } else {
          const key = U.slice().sort((a, b) => a - b).join(',');
          if (!consKeys.has(key)) { consKeys.add(key); cons.push({ cells: U, need }); }
        }
      }
      for (const s of Array.from(safeSet)) if (mineSet.has(s)) safeSet.delete(s);
      if (changed) continue;
      // subset elimination: A subset B  =>  B\A has (needB - needA) mines
      for (let i = 0; i < cons.length; i++) {
        const A = cons[i];
        for (let j = 0; j < cons.length; j++) {
          if (i === j) continue;
          const B = cons[j];
          if (B.cells.length <= A.cells.length) continue;
          const bset = new Set(B.cells);
          let sub = true;
          for (const x of A.cells) if (!bset.has(x)) { sub = false; break; }
          if (!sub) continue;
          const aset = new Set(A.cells);
          const d = B.cells.filter(x => !aset.has(x));
          const nd = B.need - A.need;
          if (nd < 0 || nd > d.length) return { contradiction: true };
          if (nd === 0) {
            for (const p of d) if (!safeSet.has(p)) { safeSet.add(p); changed = true; }
          } else if (nd === d.length) {
            for (const p of d) if (!mineSet.has(p)) { mineSet.add(p); changed = true; }
          }
        }
      }
      for (const s of Array.from(safeSet)) if (mineSet.has(s)) safeSet.delete(s);
      if (changed) continue;
      // global mine-count inference
      const rem = mines - mineSet.size;
      let avail = 0;
      for (let i = 0; i < n; i++) if (grid[i] === -2 && !mineSet.has(i)) avail++;
      if (rem < 0 || rem > avail) return { contradiction: true };
      if (rem === 0) {
        for (let i = 0; i < n; i++) if (grid[i] === -2 && !mineSet.has(i) && !safeSet.has(i)) { safeSet.add(i); changed = true; }
      } else if (rem === avail) {
        for (let i = 0; i < n; i++) if (grid[i] === -2 && !mineSet.has(i)) { mineSet.add(i); changed = true; }
      }
      for (const s of Array.from(safeSet)) if (mineSet.has(s)) safeSet.delete(s);
      if (!changed) break;
    }
    // final live constraints
    const cons = [];
    for (let i = 0; i < n; i++) {
      const v = grid[i];
      if (v <= 0) continue;
      let known = 0;
      const U = [];
      for (const j of NB[i]) {
        if (grid[j] === -2) {
          if (mineSet.has(j)) known++; else U.push(j);
        }
      }
      if (U.length) {
        const need = v - known;
        if (need >= 0 && need <= U.length) cons.push({ cells: U, need });
      }
    }
    return { contradiction: false, safe: Array.from(safeSet), mine: Array.from(mineSet), cons };
  }

  // ---------------------------------------------- exact belief (marginal probs)
  // Enumerate all satisfying assignments of one constraint component.
  function enumerateComponent(m, lc, limit) {
    const hist = new Array(m + 1).fill(0);
    const ones = [];
    for (let i = 0; i < m; i++) ones.push(new Array(m + 1).fill(0));
    let nodes = 0;
    let aborted = false;

    function propagate(arr) {
      let changed = true;
      while (changed) {
        changed = false;
        for (const c of lc) {
          let onesCnt = 0;
          const unk = [];
          for (const v of c.cells) {
            if (arr[v] === 1) onesCnt++;
            else if (arr[v] < 0) unk.push(v);
          }
          const rem = c.need - onesCnt;
          if (rem < 0 || rem > unk.length) return false;
          if (unk.length && (rem === 0 || rem === unk.length)) {
            const val = rem === unk.length ? 1 : 0;
            for (const v of unk) arr[v] = val;
            changed = true;
          }
        }
      }
      return true;
    }

    function dfs(arr) {
      if (aborted) return;
      nodes++;
      if (nodes > limit) { aborted = true; return; }
      if (!propagate(arr)) return;
      let best = null;
      for (const c of lc) {
        let onesCnt = 0;
        const unk = [];
        for (const v of c.cells) {
          if (arr[v] === 1) onesCnt++;
          else if (arr[v] < 0) unk.push(v);
        }
        if (unk.length) {
          const rem = c.need - onesCnt;
          const slack = Math.min(rem, unk.length - rem);
          if (!best || slack < best.slack || (slack === best.slack && unk.length < best.unk.length)) {
            best = { slack, unk };
          }
        }
      }
      if (!best) {
        let k = 0;
        for (let i = 0; i < m; i++) if (arr[i] === 1) k++;
        hist[k]++;
        for (let i = 0; i < m; i++) if (arr[i] === 1) ones[i][k]++;
        return;
      }
      const v = best.unk[best.unk.length - 1];
      const a1 = arr.slice(); a1[v] = 1;
      dfs(a1);
      if (aborted) return;
      const a0 = arr.slice(); a0[v] = 0;
      dfs(a0);
    }

    dfs(new Int8Array(m).fill(-1));
    if (aborted) return null;
    return { hist, ones, nodes };
  }

  // Exact marginal mine probability for every candidate cell.
  // Mirrors v11_belief.ExactBelief: decompose constraints into connected components,
  // enumerate each component, convolve component mine-count histograms with the
  // free-cell hypergeometric distribution.
  function exactBelief(grid, rows, cols, mines, NB, lr, nodeLimit) {
    nodeLimit = nodeLimit || 120000;
    const n = rows * cols;
    const mineSet = new Set(lr.mine);
    const cons = lr.cons;
    const used = new Set();
    for (const c of cons) for (const x of c.cells) used.add(x);

    // union-find over constraint variables
    const parent = new Map();
    for (const x of used) parent.set(x, x);
    function find(x) {
      while (parent.get(x) !== x) { parent.set(x, parent.get(parent.get(x))); x = parent.get(x); }
      return x;
    }
    for (const c of cons) {
      for (let i = 1; i < c.cells.length; i++) {
        const a = find(c.cells[0]), b = find(c.cells[i]);
        if (a !== b) parent.set(b, a);
      }
    }
    const groups = new Map();
    for (const x of used) {
      const r = find(x);
      if (!groups.has(r)) groups.set(r, []);
      groups.get(r).push(x);
    }

    const comps = [];
    for (const [, vars] of groups) {
      const vset = new Set(vars);
      const idx = new Map();
      vars.forEach((x, i) => idx.set(x, i));
      const lc = [];
      for (const c of cons) {
        if (vset.has(c.cells[0])) lc.push({ cells: c.cells.map(x => idx.get(x)), need: c.need });
      }
      const res = enumerateComponent(vars.length, lc, nodeLimit);
      if (!res) return { ok: false, reason: 'enum_limit', nodes: nodeLimit };
      comps.push({ vars, hist: res.hist, ones: res.ones });
    }

    const usedCount = used.size;
    let candCount = 0, F = 0;
    for (let i = 0; i < n; i++) {
      if (grid[i] !== -2 || mineSet.has(i)) continue;
      candCount++;
      if (!used.has(i)) F++;
    }
    const R = mines - mineSet.size;
    if (R < 0 || R > candCount) return { ok: false, reason: 'bad_R' };

    let compsPoly = [1];
    for (const c of comps) compsPoly = convolve(compsPoly, c.hist);
    const freePoly = binomRow(F);
    const total = coeff(convolve(compsPoly, freePoly), R);
    if (!(total > 0)) return { ok: false, reason: 'zero_total' };

    const probs = new Map();
    const compCount = comps.length;
    const prefix = new Array(compCount + 1);
    prefix[0] = [1];
    for (let i = 0; i < compCount; i++) prefix[i + 1] = convolve(prefix[i], comps[i].hist);
    const suffix = new Array(compCount + 1);
    suffix[compCount] = [1];
    for (let i = compCount - 1; i >= 0; i--) suffix[i] = convolve(comps[i].hist, suffix[i + 1]);

    for (let ci = 0; ci < compCount; ci++) {
      const c = comps[ci];
      const others = convolve(convolve(prefix[ci], suffix[ci + 1]), freePoly);
      const m = c.vars.length;
      for (let i = 0; i < m; i++) {
        let num = 0;
        for (let k = 0; k <= m; k++) {
          const w = c.ones[i][k];
          if (!w) continue;
          const j = R - k;
          if (j >= 0 && j < others.length) num += w * others[j];
        }
        probs.set(c.vars[i], num / total);
      }
    }
    // free cells share one probability: P(free cell is a mine)
    let numFree = 0;
    for (let k = 0; k < compsPoly.length; k++) {
      if (!compsPoly[k]) continue;
      const j = R - k - 1;
      if (j >= 0 && j <= F - 1) numFree += compsPoly[k] * binom(F - 1, j);
    }
    const pfree = numFree / total;
    let freeCount = 0;
    for (let i = 0; i < n; i++) {
      if (grid[i] === -2 && !mineSet.has(i) && !used.has(i)) { probs.set(i, pfree); freeCount++; }
    }

    return {
      ok: true, probs, total, F, R, pfree,
      comps: compCount, used: usedCount, freeCells: freeCount,
    };
  }

  // ------------------------------------------------------------- the solver
  class SweepMindSolver {
    constructor(rows, cols, mines) {
      this.rows = rows; this.cols = cols; this.mines = mines;
      this.n = rows * cols;
      this.NB = buildNeighbors(rows, cols);
    }

    // Full analysis of a visible board state.
    // grid: Int8Array/Array of length rows*cols: -2 hidden, 0..8 revealed.
    analyze(grid, opts) {
      opts = opts || {};
      const t0 = now();
      const rows = this.rows, cols = this.cols, n = this.n, NB = this.NB;
      const lr = logicState(grid, rows, cols, this.mines, NB);
      if (lr.contradiction) return { contradiction: true, ms: now() - t0 };

      let eb = null;
      try { eb = exactBelief(grid, rows, cols, this.mines, NB, lr, opts.nodeLimit || 120000); }
      catch (e) { eb = null; }

      const out = {
        contradiction: false,
        safe: lr.safe, mines: lr.mine, cons: lr.cons.length,
        exact: !!(eb && eb.ok),
        denom: eb && eb.ok ? eb.total : null,
        probs: eb && eb.ok ? eb.probs : null,
        freeCells: eb && eb.ok ? eb.freeCells : null,
        comps: eb && eb.ok ? eb.comps : null,
        pmin: null, pminCell: null, chosen: null,
        fallbackReason: null,
        ms: 0,
      };

      // candidate indices in row-major order (hidden, not a proven mine)
      const cands = [];
      for (let i = 0; i < n; i++) if (grid[i] === -2 && !lr.mine.includes(i)) cands.push(i);

      if (out.exact) {
        let bestP = Infinity, bestIdx = -1;
        for (const i of cands) {
          const p = out.probs.get(i);
          if (p === undefined) continue;
          if (p < bestP - 1e-15) { bestP = p; bestIdx = i; }
        }
        out.pmin = bestP;
        out.pminCell = bestIdx;
      }

      if (lr.safe.length) {
        out.chosen = { kind: 'safe', cells: lr.safe.slice() };
      } else if (out.exact && out.pmin <= 1e-9) {
        // exact belief found certain-safe cells (p == 0)
        const zs = [];
        for (const i of cands) if ((out.probs.get(i) || 0) <= 1e-9) zs.push(i);
        out.chosen = { kind: 'exact_safe', cells: zs };
      } else if (out.exact && out.pminCell >= 0) {
        out.chosen = { kind: 'guess', cell: out.pminCell, pmin: out.pmin };
      } else {
        // fallback heuristic (enumeration too large / failed): 1-step local risk average
        out.fallbackReason = eb && eb.reason ? eb.reason : 'enum_unavailable';
        const R = this.mines - lr.mine.length;
        let avail = 0;
        for (let i = 0; i < n; i++) if (grid[i] === -2 && !lr.mine.includes(i)) avail++;
        const pfree = avail ? R / avail : 0;
        const riskSum = new Map(), riskCnt = new Map();
        for (const c of lr.cons) {
          const r = c.need / c.cells.length;
          for (const x of c.cells) {
            riskSum.set(x, (riskSum.get(x) || 0) + r);
            riskCnt.set(x, (riskCnt.get(x) || 0) + 1);
          }
        }
        let best = -1, bestRisk = Infinity;
        for (const i of cands) {
          const risk = riskCnt.get(i) ? riskSum.get(i) / riskCnt.get(i) : pfree;
          if (risk < bestRisk - 1e-15) { bestRisk = risk; best = i; }
        }
        out.pmin = bestRisk;
        out.pminCell = best;
        out.chosen = { kind: 'fallback', cell: best, pmin: bestRisk };
      }
      out.ms = now() - t0;
      return out;
    }
  }

  // ------------------------------------------------------------- game engine
  // Board generation, reveal/flood, flags, chord, win/loss, timer, 3BV.
  class Game {
    constructor(rows, cols, mines, rng) {
      this.rows = rows; this.cols = cols; this.mines = mines;
      this.n = rows * cols;
      this.NB = buildNeighbors(rows, cols);
      this.rng = rng || Math.random;
      this.reset();
    }

    reset() {
      const n = this.n;
      this.grid = new Int8Array(n).fill(-2);   // visible board: -2 hidden, 0..8 revealed
      this.mine = new Uint8Array(n);           // true layout (hidden from the solver)
      this.adj = new Int8Array(n);
      this.flag = new Uint8Array(n);           // player flags
      this.state = 'idle';                     // idle | playing | won | lost
      this.opened = 0;
      this.startedAt = null;
      this.endedAt = null;
      this.exposedMine = -1;
      this.firstMode = 'zero';
      this.threeBV = 0;
      this.flagCount = 0;
    }

    _shuffle(a) {
      for (let i = a.length - 1; i > 0; i--) {
        const j = Math.floor(this.rng() * (i + 1));
        const t = a[i]; a[i] = a[j]; a[j] = t;
      }
      return a;
    }

    // begin the game with a first click at (r,c); firstMode: 'zero' (3x3 clear) | 'safe' (cell only)
    start(r, c, firstMode) {
      const idx = r * this.cols + c;
      const forbidden = new Set([idx]);
      this.firstMode = firstMode || 'zero';
      if (this.firstMode === 'zero') for (const j of this.NB[idx]) forbidden.add(j);
      const pool = [];
      for (let i = 0; i < this.n; i++) if (!forbidden.has(i)) pool.push(i);
      this._shuffle(pool);
      for (let k = 0; k < this.mines; k++) this.mine[pool[k]] = 1;
      for (let i = 0; i < this.n; i++) {
        if (this.mine[i]) { this.adj[i] = -1; continue; }
        let cnt = 0;
        for (const j of this.NB[i]) if (this.mine[j]) cnt++;
        this.adj[i] = cnt;
      }
      this.state = 'playing';
      this.startedAt = now();
      this.threeBV = compute3BV(this.mine, this.rows, this.cols, this.NB);
      return this.reveal(r, c);
    }

    // reveal a cell; flood-fills zeroes. Returns {ok, hitMine, openedNow, won}
    reveal(r, c) {
      if (this.state !== 'playing') return { ok: false };
      const idx = r * this.cols + c;
      if (this.flag[idx]) return { ok: false };
      if (this.grid[idx] !== -2) return { ok: false };
      if (this.mine[idx]) {
        this.state = 'lost';
        this.endedAt = now();
        this.exposedMine = idx;
        this.grid[idx] = -3; // exposed mine
        return { ok: true, hitMine: true, openedNow: 0, won: false };
      }
      let openedNow = 0;
      const stack = [idx];
      while (stack.length) {
        const i = stack.pop();
        if (this.grid[i] !== -2 || this.mine[i]) continue;
        this.grid[i] = this.adj[i];
        this.opened++;
        openedNow++;
        if (this.adj[i] === 0) {
          for (const j of this.NB[i]) {
            if (this.grid[j] === -2 && !this.mine[j]) stack.push(j);
          }
        }
      }
      if (this.opened >= this.n - this.mines) {
        this.state = 'won';
        this.endedAt = now();
        return { ok: true, openedNow, won: true };
      }
      return { ok: true, openedNow, won: false };
    }

    toggleFlag(r, c) {
      if (this.state !== 'playing') return false;
      const idx = r * this.cols + c;
      if (this.grid[idx] !== -2) return false;
      this.flag[idx] = this.flag[idx] ? 0 : 1;
      this.flagCount += this.flag[idx] ? 1 : -1;
      return true;
    }

    // chord: click a revealed number whose adjacent flags == its value -> reveal hidden neighbours
    chord(r, c) {
      if (this.state !== 'playing') return { ok: false };
      const idx = r * this.cols + c;
      const v = this.grid[idx];
      if (v <= 0) return { ok: false };
      const hid = [];
      let flagged = 0;
      for (const j of this.NB[idx]) {
        if (this.grid[j] === -2) {
          if (this.flag[j]) flagged++; else hid.push(j);
        }
      }
      if (!hid.length || flagged !== v) return { ok: false };
      let openedNow = 0;
      for (const j of hid) {
        if (this.mine[j]) {
          this.state = 'lost';
          this.endedAt = now();
          this.exposedMine = j;
          this.grid[j] = -3;
          return { ok: true, hitMine: true, openedNow, won: false };
        }
        const res = this.revealAt(j);
        openedNow += res;
      }
      if (this.opened >= this.n - this.mines) {
        this.state = 'won';
        this.endedAt = now();
        return { ok: true, openedNow, won: true };
      }
      return { ok: true, openedNow, won: false };
    }

    // helper used by chord: flood-reveal at flat index; returns cells opened
    revealAt(idx) {
      let openedNow = 0;
      const stack = [idx];
      while (stack.length) {
        const i = stack.pop();
        if (this.grid[i] !== -2 || this.mine[i]) continue;
        this.grid[i] = this.adj[i];
        this.opened++;
        openedNow++;
        if (this.adj[i] === 0) {
          for (const j of this.NB[i]) {
            if (this.grid[j] === -2 && !this.mine[j]) stack.push(j);
          }
        }
      }
      return openedNow;
    }
  }

  // 3BV for a full mine layout: zero-region count + non-zero safe cells not adjacent to a zero.
  function compute3BV(mine, rows, cols, NB) {
    const n = rows * cols;
    const adj = new Int8Array(n);
    for (let i = 0; i < n; i++) {
      if (mine[i]) { adj[i] = -1; continue; }
      let cnt = 0;
      for (const j of NB[i]) if (mine[j]) cnt++;
      adj[i] = cnt;
    }
    const vis = new Uint8Array(n);
    let comps = 0;
    for (let i = 0; i < n; i++) {
      if (mine[i] || adj[i] !== 0 || vis[i]) continue;
      comps++;
      vis[i] = 1;
      const st = [i];
      while (st.length) {
        const x = st.pop();
        for (const j of NB[x]) {
          if (!mine[j] && adj[j] === 0 && !vis[j]) { vis[j] = 1; st.push(j); }
        }
      }
    }
    const covered = new Uint8Array(n);
    for (let i = 0; i < n; i++) {
      if (!mine[i] && adj[i] === 0) {
        covered[i] = 1;
        for (const j of NB[i]) covered[j] = 1;
      }
    }
    let rest = 0;
    for (let i = 0; i < n; i++) if (!mine[i] && !covered[i]) rest++;
    return comps + rest;
  }

  return {
    Game, SweepMindSolver,
    logicState, exactBelief, enumerateComponent,
    compute3BV, buildNeighbors, convolve, binomRow, binom, coeff,
    now,
  };
});
