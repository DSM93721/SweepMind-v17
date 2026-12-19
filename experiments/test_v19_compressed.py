# -*- coding: utf-8 -*-
# Validate v19 compressed mixture DP vs the world-partition oracle (no-flood game).
import sys, os, time, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import sweep_solver as ss
from v19_compressed import Compressed, compressed_value, brute_force_value

def make_board(rows, cols, mines, seed):
    rng = random.Random(seed)
    cells = [(r, c) for r in range(rows) for c in range(cols)]
    rng.shuffle(cells)
    mc = set(cells[:mines])
    grid = np.full((rows, cols), -2, dtype=np.int8)
    if (0, 0) in mc:
        return None
    st = [(0, 0)]
    while st:
        r, c = st.pop()
        if grid[r, c] != -2:
            continue
        cnt = sum(1 for rr in range(max(0, r-1), min(rows, r+2))
                  for cc in range(max(0, c-1), min(cols, c+2))
                  if (rr, cc) in mc)
        grid[r, c] = cnt
        if cnt == 0:
            for rr in range(max(0, r-1), min(rows, r+2)):
                for cc in range(max(0, c-1), min(cols, c+2)):
                    if grid[rr, cc] == -2:
                        st.append((rr, cc))
    return grid, mc

def run(rows, cols, mines, seeds):
    fails = 0; tested = 0; t0 = time.perf_counter()
    for seed in range(seeds):
        out = make_board(rows, cols, mines, seed)
        if out is None:
            continue
        grid, mc = out
        ss.set_spec(rows, cols, mines)
        safe, proven, cons = ss.logic_state(grid)
        ov = brute_force_value(grid, proven, mines)
        cv = compressed_value(Compressed(grid, proven))
        tested += 1
        if abs(ov - cv) > 1e-9:
            fails += 1
            print('MISMATCH', rows, cols, mines, 'seed', seed, 'oracle', ov, 'compressed', cv, flush=True)
    print(f'{rows}x{cols} m={mines}: tested {tested}, fails {fails}, {time.perf_counter()-t0:.1f}s', flush=True)
    return fails

if __name__ == '__main__':
    total = 0
    total += run(3, 3, 2, 30)
    total += run(3, 3, 3, 30)
    total += run(4, 4, 3, 20)
    total += run(4, 4, 4, 15)
    print('TOTAL FAILS', total)