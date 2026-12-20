# SweepMind-v17.1 Development Report

> A technical retrospective for people who will read this code: what this hybrid Minesweeper solver does,
> how it does it, why it does it that way, what it achieved, what it did not, and the judgments and limits it leaves behind.

**Author's perspective**: written by someone who lived through the local development. Over roughly six days,
from 2026-12-15 to 2026-12-20, this repository went from a toy that could barely win beginner games to the second-ranked
public open-source solver (behind only DavidNHill/JSMinesweeper). Every number and claim below traces to verifiable
evidence in the repository: the `REPORT_*.md` files under `reports/`, the SHA-256 freeze manifests in `FREEZE_*.json`,
and the compressed timeline in `DEVELOPMENT_HISTORY.md`. I try to explain *why*, not merely list *what*.

---

## Abstract

SweepMind-v17.1 is a Minesweeper auto-solver verified against Minesweeper Arbiter 0.52.3, and it is **not a single
neural network**. It is a pipeline: deterministic constraint closure (logic layer) → exact posterior probability
(belief layer) → a Rust anytime-POMDP endgame planner (decision layer) → a calibrated-MLP fallback (degradation layer).
On the bundled 1,000-board corpus it scores 51.0% on expert_zero (no-guess opening) and 35.6% on expert_safe, with
beginner ≈ 97.5%, intermediate ≈ 88.1%, and 100% on no-guess sets. On the separate official BoardHunter corpus it sits
between the two strongest public solvers: SweepMind V17+C 51.1% / 36.0%, asciibits 49.3% / 34.0%, DavidNHill 52.2% / 38.3%.

v17.1 adds two things on top of v17, neither of which touches the win-rate logic: first, reproducibility fixes (a silent
DLL fallback bug, bundling the official corpus, documentation and CI); second, an **optional efficiency layer**
(`v17_efficiency.py`) that ports DavidNHill's flag-then-chord and zero-first ideas, cutting mouse actions per game by
about 15% versus NF while **leaving the win rate structurally unchanged** — though it does not make wall-clock time
faster, because the real bottleneck is solver compute, not clicks.

More important is a body of **negative results**: the five 'learning-style' routes attempted in v18–v22 (a faithful
DavidNHill port, a compressed-state exact MDP, weight adaptation, Monte-Carlo deep value, and an LLM teacher) all failed
to beat the baseline. A full counterfactual audit squeezes the learnable headroom down to about +1.4pp; the overwhelming
majority of remaining losses are information-theoretic 50/50 coin flips. This report treats 'why learning did not help'
as its central thesis.

---

## 1. The problem and where this project sits

### 1.1 Why Minesweeper is this kind of problem

Standard Minesweeper (8-neighbourhood, rectangular board) requires solving three escalating sub-problems:

1. **Deterministic inference**: a revealed number equals the count of mines in its 8 neighbours. From this one can
   deduce that some cells are certainly safe and others are certainly mines. This is what a human does by intuition,
   and it is the foundation of every solver.
2. **Probabilistic inference**: in most positions, deterministic inference stalls — several mutually exclusive mine
   layouts all explain the board. You must then compute, over **all consistent layouts**, each cell's mine probability
   (its posterior), and click the least risky one.
3. **Decision-making (planning)**: even when two cells have equal mine probability, the positions that follow differ.
   One click may cascade open a large region; another may reveal a lone '4'. A truly optimal policy must reason about
   'can I still win after this click', which is a partially observable Markov decision process (POMDP): the true mine
   layout is a hidden state, observed only indirectly through revealed numbers.

Minesweeper's difficulty is not the rules but the **exponentially many consistent layouts**. Mid-game on an expert board
(16×30×99), the number of consistent layouts (`denom` in the code) has a median around 10^86. Any naive
'enumerate all layouts and average' approach fails on expert boards — and that is exactly the technical core of this project.

### 1.2 What this project is actually about

It is not asking 'how do you solve Minesweeper' (that has long been answered), but two sharper questions:

- **Under a real time budget, a real opening convention, and a real evaluation protocol, how far can a hybrid
  'exact probability + exact endgame planning' route go?**
- **Do the 'learning-style improvements' people expect (fitting a network, asking an LLM, porting a stronger solver's
  heuristics) actually carry real signal under paired statistical tests?**

The answer to the second question is the most valuable output of this codebase: it is not merely 'a decent solver was
built', but **a record of research routes that were rigorously falsified**, plus a method for what it means to *really*
get stronger.

---

## 2. System overview and workflow

### 2.1 The five-layer architecture

```
[Perception] Arbiter window BitBlt capture → classify_board → np.int8 grid (-2=hidden, 0..8=number)
   │   v6_vision.py / arb_vision.py / arbiter_player.py
   ▼
[Logic] sweep_solver.logic_state: single-cell rule + subset elimination + global mine-count closure
   │   emits the safe set / proven mines / constraint list
   ▼
[Belief] v11_belief.ExactBelief: connected-component decomposition → enumeration → exact marginals & denom
   ▼
[Decision] denom ≤ 8192 and pmin > 0 → Rust anytime-POMDP expectimax
   │      otherwise → tie policies (tie_zexact / tie_zdeg + one-step lookahead)
   │      enumeration fails → sweepnet_v3 + v12_1 calibrator fallback
   ▼
[Action] Win32 mouse: left-click / right-flag / middle-chord; wait_change stable frame → new grid → loop
```

### 2.2 The full loop of one game

Every 'step' is the same loop:

1. Obtain the current board (from seeded ground truth offline, or from screen classification live).
2. Run `logic_state` for the deterministic closure; as long as any provably-safe cells remain, reveal (or flag)
   them in bulk and return to step 1.
3. Once deterministic inference stalls, run `ExactBelief` for the exact posterior within a time budget.
4. If the posterior succeeds and some cell is certainly safe (pmin ≈ 0), reveal them in bulk and loop.
5. If there is risk (pmin > 0), hand off to the decision layer: an anytime-POMDP planner when the state can be
   enumerated exactly, otherwise a tie rule plus one-step lookahead inside the exact-minimum-probability tie set.
6. If the posterior did **not** finish in budget (timeout/limit), v17 **unconditionally retries with the extended budget**
   (the gate-off change), and only falls back to calibrated-MLP intuition if that also fails.
7. Click, observe the outcome, and loop until win, loss, or a logical contradiction.

The loop's essence is **layered degradation**: determine what you can, be exact where you can, approximate when you
must, and fall back to learned intuition only when even approximation runs out of time. Each layer exists only for the
small fraction of positions the layer above cannot handle.

---

## 3. Layer-by-layer principles

### 3.1 Logic layer: `sweep_solver.logic_state`

This is the cheapest, most reliable layer, and the whole of the 'deterministic phase'. It does three things:

- **Single-cell rule**: for each revealed number v, let U be the unresolved neighbours and `known` the already-proven
  mines. U still needs need = v − known mines. If need = 0, all of U is safe; if need = |U|, all of U is mined.
- **Subset difference**: if constraint A ⊆ B, and the mine counts differ by nd = nb − na, then the difference B − A
  holds exactly nd mines; nd = 0 makes B − A all safe, nd = |B − A| makes it all mined.
- **Global mine-count closure**: use the single global constraint 'remaining mines'. If remaining mines equal remaining
  hidden cells, every hidden cell is mined; if remaining mines is 0, every hidden cell is safe.

These three iterate to a fixed point (capped at 80 rounds in the code), with a consistency check: the moment need < 0 or
need > |U|, it returns `contradiction` — the board was misread or a mine was actually hit.

**Why this layer matters**: it is free and zero-risk. Cells deduced deterministically can never be mines, so the solver
never guesses while it can still determine. It is also the input to everything downstream — `logic_state`'s constraint
list `cons` feeds directly into the belief layer.

### 3.2 Belief layer: `v11_belief.ExactBelief`

This is the heartbeat of the system, and the part repeatedly shown to be 'what actually works'. Its job: given the board,
compute each candidate cell's **exact** mine posterior, and the total number of consistent layouts `denom`.

The naive approach enumerates all consistent layouts, which is infeasible because denom is astronomically large on expert
boards. ExactBelief's key insight is **decomposition**:

1. **Connected-component decomposition**: view constraints as a graph — each unresolved cell is a vertex, cells sharing a
   numbered constraint are adjacent. Union-find splits the vertices into independent connected components. Components are
   **independent**, so each can be enumerated separately and then merged.
2. **Intra-component enumeration**: for each component, constraint propagation (propagate) prunes, then DFS backtracks to
   enumerate every mine layout satisfying the local constraints, and records a histogram of 'how many layouts have k mines
   in this component'. The enumeration cap is 400k, exceeding which raises `BeliefLimit`.
3. **Merge and convolution**: each component's mine-count histogram is convolved (polynomial convolution) with the
   hypergeometric distribution of mines over 'free cells' (cells in no constraint), giving the global distribution.
   `denom` is the coefficient where the total mine count equals the remaining mines — i.e., the number of consistent layouts.
4. **Marginals**: for each cell in a component, count 'layouts where this cell is a mine and the global count is right',
   divided by `denom`, giving the exact marginal mine probability. Free-cell probabilities come from the hypergeometric.

On top of this it supports three kinds of **conditional queries** used by the decision layer:

- `zero_prob_given_safe(q)`: P(q and its neighbours are all zero | q safe) — how likely clicking q opens a cascade.
- `clue_distribution(q)`: the exact distribution and entropy of the number revealed by clicking q, given q safe — how much
  information the click yields.
- `sample_worlds(n)`: draw n uniform consistent layouts from the exact posterior — for Monte-Carlo deep value and the ghost cloud.

**Performance note**: the v18 stage added a C bitset fast path for component enumeration (`v18_enum.enum_component_c`),
about 100× faster than pure Python — the precondition for 'exact probability within a 1-second budget' on most positions.

### 3.3 Decision layer: the anytime-POMDP planner (Rust)

ExactBelief gives 'the cell with the lowest immediate mine probability', but it does **not** answer 'can I still win
after this click'. That is the problem v14/v15's anytime belief-space planner solves.

**State definition**: a decision state is (consistent-layout subset S, hidden-cell mask H). Why is the layout subset
enough? Because every number revealed so far exactly partitions the initial consistent-layout set into the subset
'consistent with the observations', so S already encodes the entire observation history.

**Search**: from the root, expand every clickable cell a with expectimax — over the layouts where a is safe, group S by
the revealed number (observation), recurse into each group, and average. A zero flood (revealing 0 cascades open a large
region) depends on the whole layout, so zero observations are grouped per-world by (new hidden mask + new clue bytes).
Leaf value = win (1) or loss (0) probability.

**Why Rust**: v14 enumerated at most 256 layouts and ran a world-by-world expectimax in Python — slow and small. v15 moves
the search core into Rust (`native/src/lib.rs`): each layout is bit-packed into 8 u64 words (≤512 cells), a cell→layouts
transpose is precomputed, and state compresses to (layout subset, hidden mask). Four engineering accelerations:

- **Memoization**: `(layout subset, hidden mask)` → value, avoiding repeated expansion.
- **Branch-and-bound**: candidate actions sort by descending 'safe layout count'; once an action's P(safe) cannot beat the
  incumbent, prune.
- **Safe-closure macro**: if any cells are safe in *all* layouts, reveal them all at once and group, instead of expanding
  one cell at a time.
- **Symmetry quotient**: detect board/layout-set invariance under reflection/rotation (4 symmetries for rectangles, D4's 8
  for squares), evaluating one representative per orbit.

**Anytime semantics**: it may stop at any point within the time/node budget. Each fully evaluated root action yields a
**certified lower bound** on win rate; when the budget runs out it returns the current best and marks `exact=0` (only a
partial lower bound). v17 by default does **not** commit such an unfinished incumbent, falling back safely to the frozen
v14 tie policy — on development seeds the unfinished solution was worse.

**Trigger condition**: the planner only runs when `denom ≤ 8192` and risk exists (pmin > 0). States beyond 8192 layouts
get no exact optimum. This is an honest compute boundary: on expert boards about 79% of guess points have denom > 65536
(median ~10^86), and exact depth-1 value there costs 30–60 s per guess — impossible for a 1,000-board benchmark.

### 3.4 Tie policies and one-step lookahead

When the planner cannot run (denom too large), the policy falls back to 'exact minimum probability + a tie rule': lock
onto the set of cells whose mine probability equals the minimum (the tie set), then rank inside that set by some signal.

These tie signals form the v11/v13/v14 policy families, all sharing one idea: **pick a more informative cell without
increasing immediate risk**:

- `tie_zexact` / `tie_zdeg`: prefer cells whose 'opens a zero cascade when safe' probability (`zero_prob_given_safe`) is
  high and whose hidden-neighbour count is large.
- `tie_entropy`: prefer cells whose revealed-number distribution has high entropy (information = observation uncertainty).
- `look1_*`: one-step lookahead — for each tied cell, use `clue_distribution` to imagine 'after revealing this number', run
  `logic_state` to see how many safe cells become determined, and pick the highest expected count.
- `look2_*` (secondary safety): more expensive — after the number, rebuild the exact posterior to estimate 'probability
  the *next* guess survives'.

**The key discipline**: all these tie rules choose only inside the exact-pmin set, so `pchosen == pmin` always holds — they
never trade information for extra immediate risk. This discipline is what makes the tie experiments cleanly ablatable.

### 3.5 Fallback layer: the calibrator and SweepNet

When ExactBelief fails to finish in budget (timeout/limit), the system needs a 'fast but coarse' guess. This degradation
chain rests on two learned components:

- **SweepNet-v2/v3**: a small MLP over a 7×7 local texture plus constraint features (73 dims; v3 can add loopy belief-
  propagation features), outputting a 'this is a mine' score. It is pure heuristic, **not** a constraint-conditioned exact
  posterior (on diagnostic states its argmin has mean exact mine probability ≈ 0.246 while the true pmin ≈ 0.182 — that
  6-point gap is exactly why the calibrator exists).
- **IntuitionCalibrator (v12_1)**: a small candidate-level model (29 dims → 32→16→1 MLP), trained with Adam + soft BCE to
  **predict the exact posterior mine probability**, with teacher labels from ExactBelief on virtual states. Features
  include the fast field's logit (explicit prior), cheap constraint features (deterministic evidence), and ghost-cloud
  moments (latent uncertainty). It learns to *correct the fast field's bias*, not to reinvent a heuristic.
- **Ghost cloud (LatentCloud)**: 64 'phantom board' particles. Hidden cells stay unlabelled; each particle draws 'mine
  (label 9) or a hypothetical number 0..8' from the posterior. With an exact posterior it samples exactly; otherwise it
  seeds from the SweepNet+BP mean field. The cloud supplies `p_zero_cond`, `zdeg`, `ghost_entropy` moments — the latent
  state features for the calibrator and intuitive guesses.

**Positioning**: the fallback only appears when 'exact' cannot finish, and after v17 its frequency was sharply reduced by
gate-off (intuition actions: expert_zero 130→40, expert_safe 117→68).

### 3.6 Perception and action layer (live path)

The live player (`v17_player.py`) is an optional path: fast Win32 `BitBlt` screen capture, `classify_board` converts the
screenshot to a grid using fixed 20px cells and a fixed palette, then mouse events play the moves (left reveal, right flag,
middle chord). Two engineering details deserve mention:

- **Stable-frame gate (wait_change)**: after each move, wait for the screen to 'change then settle' for a quiet period
  before reading, avoiding mid-animation frames.
- **Terminal-confirmation gate (v16)**: a win triggers an explosion animation; a transient frame must not be taken as the
  verdict. v16 adds a conservative terminal confirmation to prevent mistaking a loss for a win.

Offline evaluation (`v17_engine.py` / `bench/bench.py`) does not depend on this live path at all — it is self-contained and
portable, which is precisely what makes reproducibility possible.

---

## 4. v17 and v17.1: what this release actually changed (the core)

### 4.1 v17 = a single 'gate-off' fix

v17 differs from v16 by **one** algorithmic change — but it is the most worth recording from the late development period.

Background: when the first ExactBelief solve fails within the 1-second budget (timeout/limit), v16 first looks at the
calibrator's confidence `confident` — if the calibrator says 'this cell is low-risk (`pbest ≤ fast_accept_p=0.12`)', it
**skips** the 8-second extended solve and guesses quickly with the calibrator; only 'not confident enough' escalates to the
extended solve. This confidence gate's intent was 'guess fast when risk looks low, saving time'.

But the ablation showed the gate is **harmful**: it wrongly blocked a batch of 'in fact exactly solvable' positions from
the extended solve, manufacturing 'false fallbacks'. So v17 turned the gate off:

```python
# v16:  if (not confident) and ext > 0:  escalate   # confidence-gate short-circuit
# v17:  if ext > 0:  escalate                      # always retry on timeout, no short-circuit
```

Effect (same-board paired McNemar, 1,000 boards × 2 corpora): intuition actions dropped sharply (zero 130→40, safe 117→68),
no-guess sets reached 100%, and the random corpora combined went 863→866 (+0.15pp, nominally insignificant).
The cost is higher latency on extreme boards (e.g. easy#359 has a state needing 54.7 s and 248k nodes to enumerate) —
that is a pure time-budget issue, not a logic gap.

**The lesson of this change**: it is not 'smarter', it is 'more honest' — replacing an implicit policy ('let the calibrator
decide whether to compute hard') with an explicit one ('compute hard, and only degrade when hard fails'). For win rate,
it is better to be slow than to let an imprecise confidence level skip the exact answer for you.

### 4.2 v17.1 = reproducibility fixes + an optional efficiency layer

v17.1 is a *wrap-up and clarification* release. It deliberately does not touch the win-rate logic (win rate is unchanged,
verified). It contains two things:

**(A) Reproducibility fixes**

1. **The silent DLL fallback bug (most important)**: the Rust planner loads through `native/target/release/sweep_core.dll`.
   When a public snapshot lacked this file, `v15_native.available()` returned False and the planner **silently fell back**
   to the degraded path — no error anywhere, but the scores were already wrong. Fix: `bench.py` now verifies up front that
   the DLL exists and its SHA-256 equals `4f6b7732...d11c24` (420,911 bytes); missing → fail-fast, and only an explicit
   `--allow-fallback-without-planner` permits that ablation.
2. **Bundled official corpus**: the public-comparison BoardHunter corpus (expert_rand_zero / expert_rand_safe, 1,000 boards
   each) is now in-repo, so the 'vs asciibits, vs DavidNHill' table is reproducible offline.
3. **Docs and CI**: added `QUICKSTART.md`, `requirements.txt`, a static GitHub Pages replay demo (`docs/demo/`), and a
   Windows CI smoke workflow.
4. **Calibre corrections**: separated the 'bundled corpus' from the 'external official corpus' numbers, and fixed the
   511/1000 = 51.1% rounding.

**(B) The optional efficiency layer (`v17_efficiency.py`)**

This is v17.1's only new algorithmic code, and the object this report promises to explain in full. Its design intent in
one sentence: **change only *how* moves are executed (left-click vs flag+chord), never *which* move (the decision).**

It borrows only two **deterministic** ideas from DavidNHill/JSMinesweeper's `EfficiencyHelper` (MIT):

1. **flag-then-chord**: when a revealed number's neighbouring mines are **all** proven, the efficient play is not to left-
   click its remaining safe neighbours one by one, but to flag those mines first, then chord (middle-click) the number —
   Minesweeper's chord semantics is 'when surrounding flags equal the number, auto-reveal all other non-flag neighbours'.
   This is only worth it when it reveals ≥2 safe cells (otherwise a plain left-click is cheaper).
2. **zero-first NF ordering**: in no-flag (NF) play, click cells that are *provably zero* first, so their floods reveal
   the neighbourhood for free, approaching the exact 3BV (minimum left-clicks) bound.

**The five modes** (`plan_deterministic`):

| Mode | Meaning |
|---|---|
| `nf` | current NF: `order_safe` left-clicks safe cells one by one |
| `nf_3bv` | zero-first NF: click provable zeros first (`order_safe_3bv`) |
| `f` | control: flag everything + chord everything (actions actually +32%, a cautionary example) |
| `f_eff` | efficiency: greedy flag-then-chord (`best_chord`) |
| `f_eff_batched` | batched: merge non-overlapping beneficial chords into one flag round + one chord round (`plan_f_eff_batched`) |

Only four core functions, all short:

- `order_safe_3bv(safe, proven, g)`: split safe cells into 'certainly zero' and 'other', zeros first.
- `chord_candidates(g, proven, flagged)`: enumerate numbers whose mines are all proven, returning (net gain, coords, mines
  to flag, safe cells to reveal).
- `best_chord(...)`: greedily take the chord with the largest net gain (`len(safe_hidden)−1`).
- `plan_deterministic(mode, ...)`: compose the above into 'waves' (three action-round kinds: `click` / `flag` / `chord`).

**Why the win rate is strictly unchanged (the nicest argument in the whole layer)**:
the deterministic phase only ever touches two kinds of cells — `safe` (provably safe) and `proven` (provably mined).
Both are **uniquely** derived from the board by `logic_state`, regardless of how you play them (left-click vs flag+chord).
Therefore every board *before a guess* is identical → the guesses are identical → the outcome is identical. The efficiency
layer only re-encodes the *execution* of these already-decided cells from 'click one by one' into 'flag+chord';
**the decision sequence does not change by a single byte**.

**Verification**: a 60-board deterministic replay with fixed enumeration caps and no time limit gives nf = f = f_eff =
24/60, with 0 pairwise disagreements. (The one earlier 200-board difference of nf 74 vs f 73 was confirmed as ExactBelief's
time-limit timing jitter, not a bug.)

**Data (200 boards expert_rand_safe, same corpus, with time limits)**:

| Mode | actions/game | vs nf | win rate |
|---|---:|---:|---:|
| nf | 129.4 | — | 74/200 (37.0%) |
| nf_3bv | 128.4 | −0.8% | 74/200 |
| f (control) | 170.8 | +32% | 73/200 (36.5%) |
| **f_eff** | **107.8** | **−16.7%** | 73/200 (36.5%) |

Note: 3BV/game = 172.7, yet f_eff's 107.8 is **below** 3BV — because a chord reveals multiple cells at once, total
actions can drop below the pure left-click 3BV lower bound.

**But 'speed' did not improve (the most honest conclusion)**: an automated player's wall-clock time has three parts —
(a) solver compute (0.3–8 s per guess), (b) action rounds × settle wait (~0.09 s/round), (c) mouse actions (~0.01 s each).
The efficiency layer only touched (c), and flag+chord *increases* the number of action rounds (deep games: f_eff ~110–117
rounds vs nf ~37–41), so the extra settle wait gives back the saved click time. A small live-Arbiter trial confirmed f_eff
genuinely completes games (4 wins) but is likely neutral-to-slightly-slower in wall-clock time.

**Final verdict on the efficiency layer**: if 'speed' means **dexterity / 3BV efficiency** (fewer clicks = higher 3BV/s),
f_eff is clearly better; if it means **wall-clock time for the program to finish**, it is not. The real time bottleneck is
guess-quality compute, unrelated to this layer.

### 4.3 v17.1 reproduction data

On 2026-12-20 the NF baseline was re-run over 4 expert corpora × 1,000 boards with 0 errors, matching the published records
(the few-board differences are time-limit jitter, within the Wilson interval):

| Corpus | this run | published | diff |
|---|---:|---:|---:|
| expert_zero (bundled) | 514 (51.4%) | 510 (51.0%) | +4 |
| expert_safe (bundled) | 356 (35.6%) | 356 (35.6%) | 0 |
| expert_rand_zero (official) | 511 (51.1%) | 511 (51.1%) | 0 |
| expert_rand_safe (official) | 358 (35.8%) | 360 (36.0%) | −2 |

---

## 5. Development history and the decisive findings

### 5.1 Six days, twenty-two versions

`DEVELOPMENT_HISTORY.md` compresses the 2026-12-15 to 12-19 iteration into one table. The main line reads as a climb
'from toy to runner-up':

| Phase | Theme | Key result |
|---|---|---|
| v1–v5 | constraint closure + guess network → exact posterior wired in + Arbiter three-level live play | 0 wins → beginner/intermediate/expert 10/8/5 |
| v6–v8 | BitBlt fast screen-read, speed specialization, latency limits | speedrun records keep refreshing |
| v9–v10 | SweepNet-v3 fallback, feedback-budget ablation | real three-level 41/60 |
| v11 | ExactBelief full posterior (conditional zero probability, posterior sampling) | Expert 35/100; exact probability becomes the core |
| v12.x | latent-state probability cloud + intuition calibrator + confidence-gate dual process | probability calibrator (29 dims) |
| v13 | corner first-click, tie_zexact, stop-at-terminal | three-level 202/300 (67.33%) |
| v14 | small-world exact POMDP endgame planning | accuracy 92/122 → v15 all correct |
| v15 | Rust anytime belief-space planner | 400 independent 168/400 = 42%, NS |
| v16 | terminal-confirmation gate + web anonymous live test | expert_safe 350/1000 |
| **v17** | **gate-off fix** | **expert_safe 356/1000 (local best), no-guess 100%** |
| v18–v22 | systematic falsification of learning-style routes (below) | none beat the baseline |

### 5.2 The decisive finding: what works is 'exactness', not 'learning'

After v17, the developer (me) systematically tried five 'learning-style / porting-style' routes to break expert_safe's
356/1000. They **all failed** — and that set of failures is this repository's most valuable scientific output:

| Version | Method | Result (official expert_rand_safe, 1,000-board paired) |
|---|---|---|
| v18 | line-by-line DavidNHill port (50/50, secondary safety, BoxBelief, lookahead) | 339 (−17); lookahead weights ≈ zero correlation with real outcomes |
| v19 | compressed-state exact MDP, depth-1 | 342 (−14); value gap **anti-correlates** with outcome, P=0.339 |
| v20 | weight adaptation + environment context + sleep training | 32.6%, neutral/negative |
| v21 | Monte-Carlo deep value + full counterfactual audit | no signal; headroom corrected to +1.4pp |
| v22 | LLM-as-teacher blind test | 2/11 hits, no signal |

### 5.3 The counterfactual audit: why 'learning' could not help

v21 ran a full counterfactual structural audit (`counterfactual_analysis.py` / `v22_quantify2.py`): for the 644 losses in
1,000 boards, replay 'what if, at some step, we had picked a different tied cell — could we have won?'. 151 losses were
flippable (23.4%), but among them:

| Type | Count | Share | Nature |
|---|---:|---:|---|
| opened==1 (single-clue symmetric opening) | 122 | 80.8% | candidates are the clue's symmetric neighbours/free cells → coin flip |
| opened 2–15 (low information) | 4 | 2.6% | near-symmetric |
| **opened 16–378 (structured)** | **14** | **9.3%** | **the only possibly-signal-bearing part** |
| opened ≥379 (endgame 50/50) | 11 | 7.3% | 1-of-2 → coin flip |

Conclusion: **learnable headroom ≤ 14/644 losses ≈ +1.4pp (356 → 370)**. 83% of 'flippable losses' are information-
theoretic 50/50s — an opening that lands on a symmetric position gives no algorithm any signal to distinguish win from
loss at guess time; it is pure luck.

This audit **unifies** the 'no signal' of v18–v22: most 'flips' are luck to begin with, so any 'value gap' drowns in
noise plus outcome-conditioned selection bias. The apparent 'anti-correlation' is not real anti-correlation but 'no signal'.

---

## 6. Evaluation methodology: what it means to 'really get stronger'

The most painful lesson of these six days is 'numbers are not directly comparable'. It crystallized into three
non-negotiable disciplines:

1. **Same-board pairing + McNemar, not just win rate**: picking the best of K configs on a fixed 1,000-board set is free
   best-of-N bias — 1,000 boards have σ≈1.5pp, and best-of-10 picks up ~+2.3pp for free. A GitHub 'strongest' win rate
   without a paired + held-out protocol may be exactly that artifact.
2. **Report confidence intervals and flip counts**: 356/1000 has a Wilson 95% interval ≈ [32.7, 38.6] (±3pp); detecting a
   1pp effect needs ~14k boards, 2pp ~3.5k, 3pp ~1.6k.
3. **Pre-registered metrics + report all attempts + ablation**: reporting only 'the best run' is an overestimate;
   reporting 'what I tried and what happened' is what makes a result believable.

One must also separate three kinds of 'luck':

- **Per-game uncontrollable luck**: a symmetric tie is game randomness, not model strength; model strength = the expected
  win rate μ over the game distribution.
- **Benchmark selection bias**: picking boards, configs, or opening conventions can move numbers by >10pp.
- **Insufficient sample**: a '0.700 AUC' on a small sample can be an 18-board artifact (v18 route A's GBDT hit AUC 0.700 at
  250 boards, then regressed to 0.487 over the full 388, 5-fold CV 0.513±0.030).

This is also why the reports keep repeating 'do not mix the two corpora': the bundled corpus and the official BoardHunter
corpus have different board distributions and different opening conventions (Arbiter guarantees only that the first click
is mine-free, not a safe 3×3), and mixing them produces an illusion of improvement.

---

## 7. Difficulties encountered and how they were handled

Ordered by 'what cost me the most time', six classes of difficulty:

1. **Expert-board denom is astronomical; exact computation does not finish** (the hard constraint throughout). Median denom
   ~10^86 makes naive enumeration impossible. Solution: connected-component decomposition + per-component enumeration +
   convolution merge, reducing 'enumerate the whole board' to 'enumerate the components'; then a C bitset fast path.
   But even so, states beyond 8192 layouts fall back to greedy — that is a compute ceiling, not something clever can route
   around.

2. **The silent DLL fallback bug**. With the planner DLL missing, the system did not error, quietly used the degraded path,
   and the scores quietly worsened without a visible cause. Solution: fail-fast verification (SHA-256 pinned), and the
   'allow no-planner ablation' only via an explicit flag.

3. **ExactBelief's timing jitter**. Using a time limit as the cutoff, the same board run twice can win once and lose once
   (enumerated within budget vs not). Solution: drop the time limit in deterministic replays to remove jitter; in the
   statistical regime, accept ±1–2pp fluctuation and report Wilson intervals.

4. **The 'no signal' trap of learning-style routes**. Five routes were falsified one by one, each step moving from 'I
   thought it would help' to 'a paired test proves it does not'. Solution: pre-register test criteria (e.g. MC deep value
   falsified at P≤0.5), and treat 'no signal' itself as a publishable conclusion rather than piling on more models.

5. **Live-perception reliability**. Screenshots can catch mid-animation frames; the explosion animation can misread a loss
   as a win; popups can cover the window. Solution: stable-frame gate + terminal-confirmation gate + popup dismissal +
   logical-consistency recovery (`recover_contradiction`).

6. **Aligning opening conventions and corpus calibre**. Arbiter guarantees only a mine-free first click (not a safe 3×3),
   and different solvers use different opening rules, so direct number comparison moves >10pp. Solution: separate the
   bundled and official corpora, clarify the V17 vs V17+C difference, and warn repeatedly in the docs.

---

## 8. Results and external standing

### 8.1 Results at a glance

- Bundled corpus: expert_zero 51.0% (510), expert_safe 35.6% (356); beginner ≈ 97.5%, intermediate ≈ 88.1%, no-guess
  (easy/hard_ng) 100%.
- Official BoardHunter corpus (same set, reproducible offline): V17+C 51.1% (511) / 36.0% (360).
- Fresh 10,000-board held-out validation: expert_safe 36.29% (Wilson [35.35, 37.24]), expert_zero 50.45%
  ([49.47, 51.43]), 0 errors.

### 8.2 World ranking (same BoardHunter corpus)

| Solver | expert_rand_zero | expert_rand_safe |
|---|---:|---:|
| **DavidNHill / JSMinesweeper** (Java) | **52.2% (522)** | **38.3% (383)** |
| **SweepMind V17.1** | 51.1% (511) | 35.8% (358) |
| asciibits/minesweeper_solver (Rust) | 49.3% (493) | 34.0% (340) |
| jesper-olsen/minesweeper-rs | 44.8% (448) | 30.0% (300) |
| Starwort / Tatham / TinyAI | 14.4% / 13.9% / 5.0% | 3.0% / 3.0% / 1.0% |

**Ranked 2nd among public open-source solvers on the same corpus** (after DavidNHill, before asciibits).
To be clear: other calibres are not directly comparable — TRIMS 2025's 73.1% has an undisclosed opening/board-generation
convention; Omori & Inoue 2012 is 49.4%; Wang & Lei 2025's DQN 93.3% is on a tiny 6×6×4 board.

### 8.3 The assets actually delivered

More than the win-rate numbers, I would count these as the real 'results':

- An **offline-reproducible** benchmark and corpus (`bench/` + 7 fixed board sets + SHA-256 pinning).
- A **traceable** exact solver: every logic-layer conclusion can be traced to a constraint, and ExactBelief's denom can be
  cross-checked against its world enumeration.
- A set of **falsified routes + methodology**: the counterfactual replay engine, the paired-test protocol, the dissection
  of 'three kinds of luck'.
- An honest capability boundary: which positions are exact, which fall back to greedy, which are 50/50 luck.

---

## 9. Future directions: possibilities and judgments

Based on the evidence above, here are evidence-backed judgments on where to go next. **Core thesis: the win-rate line has
tiny, expensive headroom left; continuing to 'go big' on win rate has low expected return. More valuable is to change the
evaluation protocol, change the objective, and publish the falsified routes.**

### 9.1 Win-rate headroom is squeezed to +1.4pp

Evidence: the counterfactual audit shows only 14/644 losses are learnable (+1.4pp), and these 14 are 'structured', needing
**true multi-step exact value** to discriminate. v18/v19 already proved that one-step exact value (including the compressed
state), DavidNHill's heuristics, and their learnable combinations carry no discriminative signal. Judgment: to eat this
1.4pp needs depth ≥2 exact value (solving the POMDP deeper), which costs 30–60 s per guess on a 4C/8T machine — impossible
for a 1,000-board benchmark. **Until 'compute density' improves by an order of magnitude (a better enumeration core /
tensor-contraction counting / better symmetry reduction), this route is a dead end.**

### 9.2 Change the objective: 3BV / efficiency has more real-world value

Evidence: the v17.1 efficiency layer already proved that **without touching decisions** one can cut actions per game by
15% with zero win-rate risk, while the 'wall-clock' bottleneck is solver compute, not clicks. Judgment: if the objective
shifts from 'win rate' to '3BV efficiency / dexterity', the deterministic phase has far more headroom than the win-rate
line, with low risk and easy measurability. This direction is supported by current evidence yet hidden by the win-rate
narrative.

### 9.3 Fix the evaluation protocol before any new model

Evidence: the v18–v22 lesson is 'without a protocol, any +2pp may be best-of-N bias'. Judgment: any future model must
pre-register 'same-board pairing + McNemar + held-out set + power analysis' and commit to reporting all attempts.
**Until a protocol exists, 'stronger' is undecidable.**

### 9.4 The systematic lesson of learning-style routes

Evidence: five routes (porting, compressed MDP, weight adaptation, MC deep value, LLM teacher) all showed no signal; the
LLM blind test hit 2/11, slightly worse than random. Judgment: under the constraint of 'information available at guess
time', the outcome of a tied cell **may be fundamentally unpredictable** (in an information-theoretic sense); the marginal
value of 'fitting a stronger model' on this problem is overestimated. This is a negative conclusion worth stating clearly,
not a case of 'just not tuned well enough'.

### 9.5 The technical increment actually worth attempting

If the 1.4pp is still wanted, the only evidence-backed path I see is to **compute the deep value of those 14 structured
tie boards precisely**: offline, run depth-2 exact value with a large budget as an 'oracle' label and see whether it can
separate wins from losses on those 14 boards — if it can, then discuss distillation / C acceleration / tensor networks;
if it cannot, declare the objective information-theoretically unreachable. This is the minimal 'test first, compute only
if it matters' experiment.

---

## 10. Limitations (honest statement)

### 10.1 My own limitations (as developer/author)

- **Conclusions are bounded by local compute**: every 'infeasible' judgment (depth ≥2 too expensive, denom >8192 falls back
  to greedy) assumes a 4C/8T machine; stronger hardware or GPU-ized enumeration could move the boundary.
- **My falsification of learning-style routes is 'under the current features and sample sizes'**, not a claim that the
  direction is impossible in principle.
- **Six days of intense iteration means much intermediate work was not individually archived**: `reports/` keeps the main
  line, but many 'tried-and-deleted' parameter combinations exist only in the FREEZE snapshots and git history, so this
  narrative may carry survivor bias — I have only systematically described the line that was kept.
- **Small live-path samples**: the live-Arbiter trials are 5 boards per mode, enough to say 'it works', not enough for any
  statistical claim.

### 10.2 The project's own boundaries

- Only standard 8-neighbourhood rectangular Minesweeper, ≤512 cells (8×8 / 16×16 / 16×30 and small custom boards); no
  50×50 or larger.
- States beyond 8192 layouts get no exact optimum, falling back to greedy pmin + calibrated MLP (≈79% of expert guess
  points fall here).
- Large-denom guessing remains the bottleneck; depth ≥2 exact value is infeasible on this machine.
- Remaining headroom ≈ +1.4pp; the rest of the losses are mostly information-theoretic 50/50.
- Win-rate conclusions are sensitive to opening convention, corpus calibre, and time budget, and need recalibration in a
  different environment.

---

## 11. Conclusion

1. **SweepMind-v17.1's competitiveness comes from 'exactness', not 'bigger models'**: the hybrid route of logic closure +
   exact posterior + anytime-POMDP endgame planning + calibrated fallback ranks 2nd among public open-source solvers
   (expert_zero 51.1%, expert_safe 35.8%, same official corpus).
2. **v17's gate-off and v17.1's efficiency layer together demonstrate the value of restraint**: the former replaces
   'confidence-gate compute-saving' with 'retry on timeout', the latter replaces 'change the decision' with 'change only
   the execution' — for a zero-risk 15% action reduction. Neither chases 'looking stronger'; both chase 'more correct, more
   reproducible'.
3. **The hardest conclusion is a negative one**: five learning-style routes show no signal under paired tests, the learnable
   space is squeezed to +1.4pp, and the rest is mostly information-theoretic 50/50. This says the marginal value of
   'learning' on this kind of 'exact probability + exact planning' problem is broadly overestimated, and that 'report all
   attempts' gets closer to the truth than 'report only the best run'.
4. **To whoever comes next**: if you remember one thing, remember this — **fix the evaluation protocol (pairing + held-out +
   power) before any new model; otherwise '+2pp' is probably luck.**

---

## Appendix A: Glossary

| Term | Meaning |
|---|---|
| constraint closure | iteratively deriving 'certainly safe / certainly mine' from number-and-mine-count constraints to a fixed point |
| subset difference | when A ⊆ B, derive the difference set from the two constraints' mine-count difference |
| exact posterior | mine probability computed exactly over all consistent layouts |
| component | an independent sub-problem in the constraint graph |
| hypergeometric | the combinatorial distribution of mines over free cells |
| denom | the total number of mine layouts consistent with the current board |
| POMDP | partially observable Markov decision process: hidden state inferred only through observations |
| anytime planning | planning that may stop at any budget point and return the current best lower bound |
| expectimax | search maximizing expected win rate under stochastic observations |
| branch-and-bound | pruning via the P(safe) upper bound |
| symmetry quotient | merging equivalent actions under reflection/rotation symmetry |
| pmin | the lowest mine probability among current candidate cells |
| tie | a position where several cells share pmin |
| chord | middle-click: when surrounding flags equal the number, reveal the other non-flag neighbours |
| 3BV | the minimum left-clicks needed to complete a board (Minesweeper speed metric) |
| NF / F | no-flag play / flag play |
| flag-then-chord | flag first, then chord, as an efficient execution |
| gate-off | turning off the 'confidence gate'; unconditionally retry the extended solve on timeout |
| ghost cloud / LatentCloud | a latent-state particle cloud supplying uncertainty features |
| calibrator | a small MLP that learns to correct the fast probability field |
| loopy BP | loopy belief propagation, approximate inference |
| Wilson interval | confidence interval for a binomial proportion |
| McNemar test | a paired two-class difference test |
| counterfactual audit | replaying 'what if a different decision had been made' analysis |
| headroom | the theoretically remaining win-rate improvement |
| 50/50 | a position information-theoretically indistinguishable, a coin flip |
| Arbiter | Minesweeper Arbiter, the authoritative timing/recording program |
| BoardHunter | the program/format that generates the official benchmark corpus |
| BitBlt | the Windows fast screen-copy API |

## Appendix B: Key file index

- Logic: `sweep_solver.py`
- Belief: `v11_belief.py` (`v18_enum.py` is the C enumeration fast path)
- Decision: `v17_policy.py`, `v14_policy.py`, `v14_endgame.py`, `v15_planner.py`, `v15_native.py`, `native/src/lib.rs`
- Tie policies: `v11_policy.py`, `v13_policy.py`
- Fallback: `v12_latent.py`, `v12_1_calibrator.py`, `sweepnet.py`, `sweepnet_v3.py`
- Efficiency: `v17_efficiency.py`
- Perception/action: `v5_engine.py`, `v6_vision.py`, `arb_vision.py`, `arbiter_player.py`, `v16_terminal.py`, `v17_player.py`
- Engine/eval: `v17_engine.py`, `v17_eval.py`, `v17_web_worker.py`, `bench/bench.py`
- Reports and freezes: `reports/REPORT_v17.md`, `reports/REPORT_v17.1_efficiency.md`, `reports/REPORT_v21.md`, `FREEZE_v17.1_efficiency.json`, `DEVELOPMENT_HISTORY.md`, `ARCHITECTURE.md`




