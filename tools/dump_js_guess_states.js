// Dump guess states (grid + JS probabilities) for cross-check against Python ExactBelief.
const path = require('path');
const fs = require('fs');
const SM = require(path.join(__dirname, '..', 'docs', 'play', 'sweepmind.js'));

function mulberry32(a) {
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const rows = 16, cols = 30, mines = 99;
const out = [];
const rng0 = mulberry32(424242);
for (let bi = 0; bi < 6; bi++) {
  const game = new SM.Game(rows, cols, mines, rng0);
  const solver = new SM.SweepMindSolver(rows, cols, mines);
  game.start(Math.floor(rng0() * rows), Math.floor(rng0() * cols), 'safe');
  let moves = 0;
  while (game.state === 'playing' && moves < 500) {
    const a = solver.analyze(game.grid);
    if (a.contradiction || !a.chosen) break;
    const ch = a.chosen;
    if ((ch.kind === 'guess' || ch.kind === 'fallback') && out.length < 25) {
      const probs = [];
      if (a.probs) for (const [i, p] of a.probs) probs.push([i, p]);
      out.push({ board: bi, grid: Array.from(game.grid), js_pmin: a.pmin, js_chosen: a.pminCell, js_exact: a.exact, js_denom: a.denom, js_probs: probs });
    }
    if (ch.kind === 'safe' || ch.kind === 'exact_safe') {
      for (const idx of ch.cells) { if (game.state !== 'playing') break; if (game.grid[idx] === -2) game.reveal(Math.floor(idx / cols), idx % cols); }
    } else { game.reveal(Math.floor(ch.cell / cols), ch.cell % cols); }
    moves++;
  }
}
fs.writeFileSync(path.join(__dirname, 'js_guess_states.json'), JSON.stringify(out));
console.log('dumped', out.length, 'guess states');
