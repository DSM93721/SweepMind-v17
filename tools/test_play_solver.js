// Node test harness for docs/play/sweepmind.js
const path = require('path');
const SM = require(path.join(__dirname, '..', 'docs', 'play', 'sweepmind.js'));

function mulberry32(a) {
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function playOne(rows, cols, mines, firstMode, rng) {
  const game = new SM.Game(rows, cols, mines, rng);
  const solver = new SM.SweepMindSolver(rows, cols, mines);
  // random first cell (uniform over the board)
  let r = Math.floor(rng() * rows), c = Math.floor(rng() * cols);
  game.start(r, c, firstMode);
  let moves = 0, guesses = 0, fallbacks = 0;
  while (game.state === 'playing' && moves < 2000) {
    const a = solver.analyze(game.grid);
    if (a.contradiction || !a.chosen) break;
    const ch = a.chosen;
    if (ch.kind === 'safe' || ch.kind === 'exact_safe') {
      for (const idx of ch.cells) {
        if (game.state !== 'playing') break;
        if (game.grid[idx] === -2) game.reveal(Math.floor(idx / cols), idx % cols);
      }
    } else {
      guesses++;
      if (ch.kind === 'fallback') fallbacks++;
      const idx = ch.cell;
      game.reveal(Math.floor(idx / cols), idx % cols);
    }
    moves++;
  }
  return { won: game.state === 'won', state: game.state, moves, guesses, fallbacks, opened: game.opened, target: rows * cols - mines };
}

function bench(name, rows, cols, mines, firstMode, n, baseSeed) {
  let wins = 0, movesSum = 0, guessesSum = 0, fallbackSum = 0, errs = 0;
  let t0 = Date.now();
  for (let i = 0; i < n; i++) {
    const rng = mulberry32(baseSeed + i * 7919);
    try {
      const r = playOne(rows, cols, mines, firstMode, rng);
      if (r.won) wins++;
      movesSum += r.moves; guessesSum += r.guesses; fallbackSum += r.fallbacks;
      if (r.state !== 'won' && r.state !== 'lost') errs++;
    } catch (e) { errs++; console.error('ERR', e && e.stack || e); }
  }
  const dt = (Date.now() - t0) / 1000;
  console.log(`${name}: ${wins}/${n} = ${(wins / n * 100).toFixed(1)}%  avgMoves=${(movesSum / n).toFixed(1)} avgGuesses=${(guessesSum / n).toFixed(1)} avgFallback=${(fallbackSum / n).toFixed(2)} errs=${errs}  ${dt.toFixed(1)}s`);
  return wins / n;
}

if (require.main === module) {
  const which = process.argv[2] || 'all';
  const n = parseInt(process.argv[3] || '100', 10);
  if (which === 'mini') {
    // quick tiny-board sanity: 1x2 with 1 mine -> probabilities 0.5/0.5
    const S = new SM.SweepMindSolver(1, 2, 1);
    // grid: both hidden; no constraints (no revealed numbers) -> pfree = R/avail = 1/2
    const g = new Int8Array([-2, -2]);
    const a = S.analyze(g);
    console.log('tiny 1x2 pmin', a.pmin, 'denom', a.denom, 'chosen', a.chosen);
  } else {
    bench('beginner zero  ', 9, 9, 10, 'zero', n, 1234);
    bench('intermediate zero', 16, 16, 40, 'zero', n, 2345);
    bench('expert safe    ', 16, 30, 99, 'safe', n, 3456);
    bench('expert zero    ', 16, 30, 99, 'zero', n, 4567);
  }
}
