# -*- coding: utf-8 -*-
"""V18 50/50 detection (mirrors DavidNHill FiftyFiftyHelper core idea).

An "unavoidable 2-tile 50/50" is a constraint (witness) with need==1 and exactly 2
unassigned cells, where neither cell has a hidden neighbour that is adjacent to only
one of the pair (i.e. no external cell can ever resolve which is the mine).
"""
import sweep_solver as ss

def _adj(y, z):
    return z in ss.neighbors(*y)

def find_unavoidable_5050(grid, cons, proven):
    """Return (dead, living).
    dead   = set of cells that form an unavoidable 2-tile 50/50 (avoid clicking).
    living = set of hidden non-proven cells adjacent to a 50/50 cell that could resolve it.
    """
    dead = set(); living = set()
    for U, n in cons:
        U = list(U)
        if n == 1 and len(U) == 2:
            a, b = U
            unavoidable = True
            for x in (a, b):
                other = b if x == a else a
                for y in ss.neighbors(*x):
                    if y == a or y == b: continue
                    if grid[y] != -2: continue
                    if y in proven: continue
                    if not _adj(y, other):
                        unavoidable = False
                        living.add(y)
            if unavoidable:
                dead.add(a); dead.add(b)
    return dead, living