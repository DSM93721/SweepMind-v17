//! Minesweeper anytime belief-space planner (v15).
//! Native core: bit-packed worlds, hidden-only state, exact flood transitions,
//! memoised expectimax, safe-closure macro and verified symmetry quotient.
//! No external crates; C ABI for ctypes.
use std::collections::HashMap;
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::time::{Duration, Instant};

const MAX_CELLS: usize = 512;
const CW: usize = MAX_CELLS / 64; // 8 words
const EPS: f64 = 1e-12;

#[derive(Clone, Copy, PartialEq, Eq, Hash, Default, Debug)]
struct Mask { w: [u64; CW] }

impl Mask {
    #[inline] fn get(&self, i: usize) -> bool { ((self.w[i >> 6] >> (i & 63)) & 1) != 0 }
    #[inline] fn set(&mut self, i: usize) { self.w[i >> 6] |= 1u64 << (i & 63); }
    #[inline] fn clear(&mut self, i: usize) { self.w[i >> 6] &= !(1u64 << (i & 63)); }
    #[inline] fn popcount(&self) -> usize { self.w.iter().map(|x| x.count_ones() as usize).sum() }
    #[inline] fn count_and(&self, o: &Mask) -> usize { let mut s = 0; for k in 0..CW { s += (self.w[k] & o.w[k]).count_ones() as usize; } s }
    fn iter(&self) -> MaskIter { MaskIter { w: self.w, wi: 0, bits: self.w[0] } }
}
struct MaskIter { w: [u64; CW], wi: usize, bits: u64 }
impl Iterator for MaskIter {
    type Item = usize;
    #[inline] fn next(&mut self) -> Option<usize> {
        loop {
            if self.bits != 0 {
                let tz = self.bits.trailing_zeros() as usize;
                self.bits &= self.bits - 1;
                return Some(self.wi * 64 + tz);
            }
            self.wi += 1;
            if self.wi >= CW { return None; }
            self.bits = self.w[self.wi];
        }
    }
}

#[inline] fn wb_count(s: &[u64]) -> u32 { s.iter().map(|x| x.count_ones()).sum() }
#[inline] fn wb_test(s: &[u64], i: usize) -> bool { ((s[i >> 6] >> (i & 63)) & 1) != 0 }
#[inline] fn wb_set(s: &mut [u64], i: usize) { s[i >> 6] |= 1u64 << (i & 63); }
#[inline] fn wb_and_count(s: &[u64], t: &[u64]) -> u32 { s.iter().zip(t.iter()).map(|(a,b)| (a & b).count_ones()).sum() }

fn world_indices(s: &[u64], f: &mut impl FnMut(usize)) {
    for (wi, word) in s.iter().enumerate() {
        let mut x = *word;
        while x != 0 {
            let tz = x.trailing_zeros() as usize;
            x &= x - 1;
            f(wi * 64 + tz);
        }
    }
}

#[derive(Clone, PartialEq, Eq, Hash)]
struct StateKey { worlds: Vec<u64>, hidden: Mask }

#[derive(Clone, Copy)]
struct ActionInfo { a: u16, safe: u32, degree: u16 }

struct Sym { map: Vec<u16> }

struct Solver {
    rows: usize,
    cols: usize,
    n: usize,
    mines: usize,
    n_worlds: usize,
    ww: usize,
    world_mines: Vec<Mask>,
    mine_worlds: Vec<u64>,
    neighbors: Vec<Mask>,
    syms: Vec<Sym>,
    sym_world_map: Vec<Vec<u32>>,
    deadline: Instant,
    node_limit: u64,
    nodes: u64,
    memo_hits: u64,
    memo: HashMap<StateKey, f64>,
    pruned: u64,
    symmetry_pruned: u64,
    closure_macros: u64,
    closure_cells: u64,
    actions_evaluated: u64,
}

#[derive(Debug)]
enum EvalOutcome { Complete(f64), Pruned, Aborted(f64) }
struct Abort;

impl Solver {
    fn new(rows: usize, cols: usize, mines: usize, n_worlds: usize,
           world_bits: &[u64], _hidden: Mask, time_ms: f64, node_limit: u64) -> Result<Self, String> {
        let n = rows * cols;
        if rows == 0 || cols == 0 || n > MAX_CELLS { return Err("invalid board dimensions".into()); }
        let ww = (n_worlds + 63) / 64;
        let cw_in = (n + 63) / 64;
        if n_worlds == 0 || world_bits.len() != n_worlds * cw_in { return Err("world_bits shape mismatch".into()); }
        let mut world_mines = Vec::with_capacity(n_worlds);
        for wi in 0..n_worlds {
            let mut m = Mask::default();
            for k in 0..cw_in { m.w[k] = world_bits[wi * cw_in + k]; }
            if m.popcount() != mines { return Err(format!("world {} has {} mines, expected {}", wi, m.popcount(), mines)); }
            world_mines.push(m);
        }
        let mut mine_worlds = vec![0u64; n * ww];
        for (wi, m) in world_mines.iter().enumerate() {
            for c in m.iter().take_while(|c| *c < n) {
                mine_worlds[c * ww + (wi >> 6)] |= 1u64 << (wi & 63);
            }
        }
        let mut neighbors = vec![Mask::default(); n];
        for r in 0..rows { for c in 0..cols {
            let idx = r * cols + c;
            for dr in -1i32..=1 { for dc in -1i32..=1 {
                if dr == 0 && dc == 0 { continue; }
                let rr = r as i32 + dr; let cc = c as i32 + dc;
                if rr >= 0 && rr < rows as i32 && cc >= 0 && cc < cols as i32 {
                    neighbors[idx].set(rr as usize * cols as usize + cc as usize);
                }
            }}
        }}
        let transforms: Vec<fn(usize,usize,usize,usize)->(usize,usize)> = if rows == cols {
            vec![
                |r,c,_,_| (r,c),
                |r,c,_,cols| (r, cols-1-c),
                |r,_,rows,c| (rows-1-r, c),
                |r,c,rows,cols| (rows-1-r, cols-1-c),
                |r,c,_,_| (c,r),
                |r,c,rows,_| (c, rows-1-r),
                |r,c,_,cols| (cols-1-c, r),
                |r,c,rows,cols| (cols-1-c, rows-1-r),
            ]
        } else {
            vec![
                |r,c,_,_| (r,c),
                |r,c,_,cols| (r, cols-1-c),
                |r,_,rows,c| (rows-1-r, c),
                |r,c,rows,cols| (rows-1-r, cols-1-c),
            ]
        };
        let mut syms = Vec::new();
        for (ti, tf) in transforms.iter().enumerate() {
            if ti == 0 { continue; }
            let mut map = vec![0u16; n];
            for r in 0..rows { for c in 0..cols {
                let (rr, cc) = tf(r, c, rows, cols);
                map[r * cols + c] = (rr * cols + cc) as u16;
            }}
            syms.push(Sym { map });
        }
        let mut sym_world_map = Vec::new();
        let mut index: HashMap<Mask, u32> = HashMap::with_capacity(n_worlds);
        for (wi, m) in world_mines.iter().enumerate() { index.entry(*m).or_insert(wi as u32); }
        let unique = index.len() == n_worlds;
        if unique {
            for sym in &syms {
                let mut wm = vec![u32::MAX; n_worlds];
                for (wi, m) in world_mines.iter().enumerate() {
                    let mut t = Mask::default();
                    for c in m.iter().take_while(|c| *c < n) { t.set(sym.map[c] as usize); }
                    if let Some(&j) = index.get(&t) { wm[wi] = j; }
                }
                sym_world_map.push(wm);
            }
        } else {
            syms.clear();
        }
        let deadline = if time_ms <= 0.0 { Instant::now() } else { Instant::now() + Duration::from_secs_f64(time_ms / 1000.0) };
        Ok(Solver { rows, cols, n, mines, n_worlds, ww,
            world_mines, mine_worlds, neighbors, syms, sym_world_map,
            deadline, node_limit, nodes: 0, memo_hits: 0,
            memo: HashMap::new(), pruned: 0, symmetry_pruned: 0,
            closure_macros: 0, closure_cells: 0, actions_evaluated: 0 })
    }

    #[inline] fn budget_ok(&self) -> bool { self.nodes <= self.node_limit && Instant::now() < self.deadline }

    fn reveal_hidden(&self, w: usize, hidden: Mask, a: usize) -> Mask {
        let mines = self.world_mines[w];
        if mines.get(a) { return hidden; }
        let mut revealed = Mask::default();
        let mut stack: Vec<u16> = vec![a as u16];
        while let Some(c16) = stack.pop() {
            let c = c16 as usize;
            if revealed.get(c) || !hidden.get(c) || mines.get(c) { continue; }
            revealed.set(c);
            let clue = mines.count_and(&self.neighbors[c]);
            if clue == 0 {
                for nb in self.neighbors[c].iter() {
                    if hidden.get(nb) && !mines.get(nb) && !revealed.get(nb) { stack.push(nb as u16); }
                }
            }
        }
        let mut h2 = hidden;
        for k in 0..CW { h2.w[k] &= !revealed.w[k]; }
        h2
    }

    fn clue_bytes(&self, w: usize, revealed: &Mask) -> Vec<u8> {
        let mines = self.world_mines[w];
        let mut out = Vec::with_capacity(revealed.popcount());
        for c in revealed.iter() { out.push(mines.count_and(&self.neighbors[c]) as u8); }
        out
    }

    fn build_actions(&self, s: &[u64], hidden: &Mask) -> (Vec<ActionInfo>, u32, Vec<usize>) {
        let active = wb_count(s);
        let mut actions = Vec::new();
        let mut safe_cells = Vec::new();
        for a in hidden.iter() {
            let mwc = &self.mine_worlds[a * self.ww..(a + 1) * self.ww];
            let safe = active - wb_and_count(s, mwc);
            if safe == 0 { continue; }
            let degree = hidden.count_and(&self.neighbors[a]) as u16;
            actions.push(ActionInfo { a: a as u16, safe, degree });
            if safe == active { safe_cells.push(a); }
        }
        (actions, active, safe_cells)
    }

    fn sort_actions(actions: &mut Vec<ActionInfo>) {
        actions.sort_by(|x, y| y.safe.cmp(&x.safe)
            .then_with(|| y.degree.cmp(&x.degree))
            .then_with(|| x.a.cmp(&y.a)));
    }

    fn state_symmetries(&self, s: &[u64], hidden: &Mask) -> Vec<usize> {
        let mut valid = Vec::new();
        if self.syms.is_empty() { return valid; }
        for (si, sym) in self.syms.iter().enumerate() {
            let mut ok = true;
            for c in 0..self.n {
                if hidden.get(c) != hidden.get(sym.map[c] as usize) { ok = false; break; }
            }
            if !ok { continue; }
            let wmap = &self.sym_world_map[si];
            world_indices(s, &mut |w| {
                if !ok { return; }
                let t = wmap[w];
                if t == u32::MAX || !wb_test(s, t as usize) { ok = false; }
            });
            if ok { valid.push(si); }
        }
        valid
    }

    fn is_nonrep(&self, a: usize, valid_syms: &[usize]) -> bool {
        for &si in valid_syms {
            let b = self.syms[si].map[a] as usize;
            if b < a { return true; }
        }
        false
    }

    fn eval_safe_closure(&mut self, s: &[u64], hidden: Mask, safe_cells: &[usize], active: u32) -> Result<f64, Abort> {
        self.closure_macros += 1;
        self.closure_cells += safe_cells.len() as u64;
        let mut groups: HashMap<(Mask, Vec<u8>), Vec<u64>> = HashMap::new();
        world_indices(s, &mut |w| {
            let mut h = hidden;
            for &a in safe_cells { if h.get(a) { h = self.reveal_hidden(w, h, a); } }
            let mut newly = Mask::default();
            for k in 0..CW { newly.w[k] = hidden.w[k] & !h.w[k]; }
            let clues = self.clue_bytes(w, &newly);
            let e = groups.entry((h, clues)).or_insert_with(|| vec![0u64; self.ww]);
            wb_set(e, w);
        });
        let mut items: Vec<(usize, Vec<u64>, Mask)> = groups.into_iter()
            .map(|((h, _clues), ws)| (wb_count(&ws) as usize, ws, h)).collect();
        items.sort_by(|a, b| b.0.cmp(&a.0));
        let mut total = 0.0f64;
        let denom = active as f64;
        for (cnt, ws, h2) in items {
            match self.value(&ws, h2) {
                Ok(v) => total += v * (cnt as f64 / denom),
                Err(_) => return Err(Abort),
            }
        }
        Ok(total)
    }

    fn eval_action(&mut self, s: &[u64], hidden: Mask, a: usize, safe_count: u32, active: u32, cutoff: f64) -> EvalOutcome {
        self.actions_evaluated += 1;
        let ww = self.ww;
        let mut clue_groups: [Vec<u64>; 9] = std::array::from_fn(|_| Vec::new());
        let mut zero_groups: HashMap<(Mask, Vec<u8>), Vec<u64>> = HashMap::new();
        let mut aborted = false;
        let mut processed = 0u32;
        world_indices(s, &mut |w| {
            if aborted { return; }
            if processed % 4096 == 0 && !self.budget_ok() { aborted = true; return; }
            processed += 1;
            if self.world_mines[w].get(a) { return; }
            let clue = self.world_mines[w].count_and(&self.neighbors[a]);
            if clue == 0 {
                let h2 = self.reveal_hidden(w, hidden, a);
                let mut newly = Mask::default();
                for k in 0..CW { newly.w[k] = hidden.w[k] & !h2.w[k]; }
                let clues = self.clue_bytes(w, &newly);
                let e = zero_groups.entry((h2, clues)).or_insert_with(|| vec![0u64; ww]);
                wb_set(e, w);
            } else {
                let g = &mut clue_groups[clue];
                if g.is_empty() { *g = vec![0u64; ww]; }
                wb_set(g, w);
            }
        });
        if aborted { return EvalOutcome::Aborted(0.0); }
        let mut h_nz = hidden; h_nz.clear(a);
        let mut groups: Vec<(u32, Mask, Vec<u64>)> = Vec::new();
        for clue in 1..=8usize {
            let g = std::mem::take(&mut clue_groups[clue]);
            if !g.is_empty() { groups.push((wb_count(&g), h_nz, g)); }
        }
        for ((h2, _clues), ws) in zero_groups.into_iter() { groups.push((wb_count(&ws), h2, ws)); }
        groups.sort_by(|a, b| b.0.cmp(&a.0));
        let mut total = 0.0f64;
        let mut remaining = safe_count;
        let denom = active as f64;
        for (cnt, h2, ws) in groups {
            if cutoff >= 0.0 && total + (remaining as f64) / denom <= cutoff + EPS {
                self.pruned += 1;
                return EvalOutcome::Pruned;
            }
            if !self.budget_ok() { return EvalOutcome::Aborted(total); }
            match self.value(&ws, h2) {
                Ok(v) => total += v * (cnt as f64 / denom),
                Err(_) => return EvalOutcome::Aborted(total),
            }
            remaining = remaining.saturating_sub(cnt);
        }
        EvalOutcome::Complete(total)
    }

    fn value(&mut self, s: &[u64], hidden: Mask) -> Result<f64, Abort> {
        self.nodes += 1;
        if self.nodes > self.node_limit || Instant::now() >= self.deadline { return Err(Abort); }
        if hidden.popcount() <= self.mines { return Ok(1.0); }
        let key = StateKey { worlds: s.to_vec(), hidden };
        if let Some(&v) = self.memo.get(&key) { self.memo_hits += 1; return Ok(v); }
        let (mut actions, active, safe_cells) = self.build_actions(s, &hidden);
        if active == 0 { return Ok(0.0); }
        let value;
        if !safe_cells.is_empty() {
            value = self.eval_safe_closure(s, hidden, &safe_cells, active)?;
        } else if actions.is_empty() {
            value = 1.0;
        } else {
            Self::sort_actions(&mut actions);
            let valid_syms = self.state_symmetries(s, &hidden);
            let mut best = -1.0f64;
            for ai in &actions {
                if (ai.safe as f64) / (active as f64) <= best + EPS {
                    self.pruned += 1;
                    break;
                }
                if self.is_nonrep(ai.a as usize, &valid_syms) {
                    self.symmetry_pruned += 1;
                    continue;
                }
                match self.eval_action(s, hidden, ai.a as usize, ai.safe, active, best) {
                    EvalOutcome::Complete(v) => { if v > best { best = v; } }
                    EvalOutcome::Pruned => {}
                    EvalOutcome::Aborted(_) => return Err(Abort),
                }
                if best >= 1.0 - EPS { break; }
            }
            value = best.max(0.0);
        }
        self.memo.insert(key, value);
        Ok(value)
    }

    fn safe_prob(&self, s: &[u64], a: usize) -> f64 {
        let active = wb_count(s) as f64;
        if active <= 0.0 || a >= self.n { return 0.0; }
        let mwc = &self.mine_worlds[a * self.ww..(a + 1) * self.ww];
        1.0 - (wb_and_count(s, mwc) as f64) / active
    }

    fn solve(&mut self, root_s: &[u64], hidden: Mask) -> SolveResult {
        let t0 = Instant::now();
        let mut out = SolveResult::default();
        if hidden.popcount() <= self.mines {
            out.action = -1; out.status = 0; out.root_value = 1.0; out.value = 1.0; out.exact = 1;
            out.elapsed_ms = t0.elapsed().as_secs_f64() * 1000.0; return out;
        }
        let (mut actions, active, safe_cells) = self.build_actions(root_s, &hidden);
        out.actions_total = actions.len() as i32;
        if actions.is_empty() {
            out.action = -1; out.status = 0; out.root_value = 1.0; out.value = 1.0; out.exact = 1;
            out.elapsed_ms = t0.elapsed().as_secs_f64() * 1000.0; return out;
        }
        if !safe_cells.is_empty() {
            let _ = self.eval_safe_closure(root_s, hidden, &safe_cells, active);
        }
        Self::sort_actions(&mut actions);
        let valid_syms = self.state_symmetries(root_s, &hidden);
        let mut best = -1.0f64;
        let mut best_action: i32 = -1;
        let mut exact_value = false;
        let mut stopped = false;
        for ai in &actions {
            if (ai.safe as f64) / (active as f64) <= best + EPS {
                self.pruned += 1;
                continue;
            }
            if self.is_nonrep(ai.a as usize, &valid_syms) {
                self.symmetry_pruned += 1;
                continue;
            }
            match self.eval_action(root_s, hidden, ai.a as usize, ai.safe, active, best) {
                EvalOutcome::Complete(v) => {
                    if best_action < 0 || v > best + EPS {
                        if v > best { best = v; }
                        best_action = ai.a as i32;
                        exact_value = true;
                    }
                }
                EvalOutcome::Pruned => {}
                EvalOutcome::Aborted(partial) => {
                    if partial > best + EPS || best_action < 0 {
                        if partial > best { best = partial; }
                        best_action = ai.a as i32;
                        exact_value = false;
                    }
                    stopped = true;
                    break;
                }
            }
            if best >= 1.0 - EPS { break; }
        }
        if best_action < 0 {
            best_action = actions.first().map(|x| x.a as i32).unwrap_or(-1);
            best = 0.0; stopped = true; exact_value = false;
        }
        out.action = best_action;
        out.status = if stopped { 1 } else { 0 };
        out.root_value = best;
        out.value = best;
        out.exact = if !stopped && exact_value { 1 } else { 0 };
        out.value_is_lb = if exact_value { 0 } else { 1 };
        if out.action >= 0 { out.safe_prob = self.safe_prob(root_s, out.action as usize); }
        out.nodes = self.nodes;
        out.elapsed_ms = t0.elapsed().as_secs_f64() * 1000.0;
        out.actions_evaluated = self.actions_evaluated as i32;
        out.actions_pruned = self.pruned as i32;
        out.memo_hits = self.memo_hits;
        out.memo_states = self.memo.len() as u64;
        out.closure_macros = self.closure_macros;
        out.closure_cells = self.closure_cells;
        out.symmetry_pruned = self.symmetry_pruned;
        out.aborted = if stopped { 1 } else { 0 };
        out
    }
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
pub struct SolveResult {
    pub action: i32,
    pub status: i32,
    pub exact: i32,
    pub value_is_lb: i32,
    pub actions_total: i32,
    pub actions_evaluated: i32,
    pub actions_pruned: i32,
    pub aborted: i32,
    pub symmetry_pruned: u64,
    pub closure_macros: u64,
    pub closure_cells: u64,
    pub nodes: u64,
    pub memo_states: u64,
    pub memo_hits: u64,
    pub value: f64,
    pub root_value: f64,
    pub safe_prob: f64,
    pub elapsed_ms: f64,
}

#[no_mangle]
pub unsafe extern "C" fn sweep_solve(
    rows: i32, cols: i32, mines: i32, n_worlds: i32,
    world_bits: *const u64, hidden_bits: *const u64,
    time_ms: f64, node_limit: u64, out: *mut SolveResult,
) -> i32 {
    if out.is_null() || world_bits.is_null() || hidden_bits.is_null() { return 2; }
    *out = SolveResult::default();
    if rows <= 0 || cols <= 0 || mines < 0 || n_worlds <= 0 { return 3; }
    let rows = rows as usize; let cols = cols as usize; let n = rows * cols;
    if n > MAX_CELLS { return 3; }
    let mines = mines as usize; let n_worlds = n_worlds as usize;
    let ww = (n_worlds + 63) / 64;
    let cw_in = (n + 63) / 64;
    let wb = unsafe { std::slice::from_raw_parts(world_bits, n_worlds * cw_in) };
    let hb = unsafe { std::slice::from_raw_parts(hidden_bits, CW) };
    let mut hidden = Mask::default();
    for k in 0..CW { hidden.w[k] = hb[k]; }
    let res = catch_unwind(AssertUnwindSafe(|| {
        let mut solver = Solver::new(rows, cols, mines, n_worlds, wb, hidden, time_ms, node_limit)?;
        let mut root = vec![0u64; ww];
        for w in 0..n_worlds { wb_set(&mut root, w); }
        let mut r = solver.solve(&root, hidden);
        r.nodes = solver.nodes;
        Ok::<SolveResult, String>(r)
    }));
    match res {
        Ok(Ok(r)) => { unsafe { *out = r; } 0 }
        Ok(Err(e)) => { eprintln!("sweep_solve error: {}", e); unsafe { (*out).status = 4; (*out).action = -1; } 1 }
        Err(p) => { eprintln!("sweep_solve panic: {:?}", p.downcast_ref::<String>()); unsafe { (*out).status = 4; (*out).action = -1; } 1 }
    }
}

#[no_mangle]
pub extern "C" fn sweep_version() -> i32 { 15001 }

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hidden_mask_and_world_set_detect_mirror_symmetry() {
        // 1x3 board, one mine, three worlds: 100, 010, 001.  The hidden mask and
        // world set are invariant under the left-right mirror (0 <-> 2).
        let wb = [1u64, 2u64, 4u64];
        let mut hidden = Mask::default();
        hidden.set(0); hidden.set(1); hidden.set(2);
        let solver = Solver::new(1, 3, 1, 3, &wb, hidden, 1000.0, 10000).unwrap();
        let root = [0b111u64];
        let valid = solver.state_symmetries(&root, &hidden);
        assert!(!valid.is_empty());
        let s = solver.syms[valid[0]].map.clone();
        assert_eq!((s[0], s[1], s[2]), (2, 1, 0));
    }

    #[test]
    fn reveal_and_value_match_small_known_case() {
        // 1x2, one mine: two worlds, each action safe in one world, then win.
        let wb = [1u64, 2u64];
        let mut hidden = Mask::default(); hidden.set(0); hidden.set(1);
        let mut solver = Solver::new(1, 2, 1, 2, &wb, hidden, 1000.0, 10000).unwrap();
        let root = [0b11u64];
        let r = solver.solve(&root, hidden);
        assert_eq!(r.exact, 1);
        assert!((r.value - 0.5).abs() < 1e-12);
    }
}
