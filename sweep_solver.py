import numpy as np
from functools import lru_cache
ROWS,COLS,MINES=16,30,99
def set_spec(rows, cols, mines):
    global ROWS,COLS,MINES
    ROWS,COLS,MINES=int(rows),int(cols),int(mines)
NB=[(-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)]
def neighbors(r,c):
    for dr,dc in NB:
        rr,cc=r+dr,c+dc
        if 0<=rr<ROWS and 0<=cc<COLS: yield rr,cc
def logic_state(grid):
    # grid: -2 hidden, 0..8 revealed. Returns safe set, proven-mine set, constraint list.
    hidden={(r,c) for r in range(ROWS) for c in range(COLS) if grid[r,c]==-2}
    mines=set(); safes=set()
    for _ in range(80):
        changed=False; cons={}
        for r in range(ROWS):
            for c in range(COLS):
                v=int(grid[r,c])
                if v<=0: continue
                U=frozenset(p for p in neighbors(r,c) if grid[p]==-2 and p not in mines)
                if not U: continue
                known=sum(1 for p in neighbors(r,c) if p in mines)
                need=v-known
                if need<0 or need>len(U): return set(),set(),'contradiction'
                if need==0:
                    for p in U:
                        if p not in safes: safes.add(p); changed=True
                elif need==len(U):
                    for p in U:
                        if p not in mines: mines.add(p); changed=True
                else:
                    if U not in cons: cons[U]=need
        # remove inferred mines from safe candidates and hidden; safe cannot be mine
        safes-=mines
        if changed: continue
        items=list(cons.items())
        for i in range(len(items)):
            A,na=items[i]; lb=len(A)
            for j in range(len(items)):
                if i==j: continue
                B,nb=items[j]
                if len(B)>lb: continue
                if A.issubset(B):
                    d=B-A; nd=nb-na
                    if nd<0 or nd>len(d): return set(),set(),'contradiction'
                    if nd==0:
                        for p in d:
                            if p not in safes: safes.add(p); changed=True
                    elif nd==len(d):
                        for p in d:
                            if p not in mines: mines.add(p); changed=True
        safes-=mines
        if changed: continue
        # global mine-count inference
        rem_mines=MINES-len(mines); avail=len(hidden-mines)
        if rem_mines<0 or rem_mines>avail: return set(),set(),'contradiction'
        if rem_mines==0:
            add=(hidden-mines)-safes
            if add: safes|=add; changed=True
        elif rem_mines==avail:
            add=(hidden-mines)-mines
            if add: mines|=add; changed=True
        safes-=mines
        if not changed: break
    # final live constraints after closure
    cons=[]
    for r in range(ROWS):
        for c in range(COLS):
            v=int(grid[r,c])
            if v<=0: continue
            U=frozenset(p for p in neighbors(r,c) if grid[p]==-2 and p not in mines)
            if U:
                need=v-sum(1 for p in neighbors(r,c) if p in mines)
                if 0<=need<=len(U): cons.append((U,need))
    return safes,mines,cons
def choose_safe(safes,grid,cursor=None):
    # prefer a safe frontier cell with many hidden neighbours (more information per click)
    def key(p):
        r,c=p; deg=sum(1 for q in neighbors(r,c) if grid[q]==-2); return (-deg,r,c)
    return sorted(safes,key=key)[0]
def encode_features(grid,r,c,rad=3):
    # 7x7 local patch: outside=0, hidden=.1, revealed v=.2+.1*v
    out=np.zeros((2*rad+1,2*rad+1),dtype=np.float32)
    for i,dr in enumerate(range(-rad,rad+1)):
        for j,dc in enumerate(range(-rad,rad+1)):
            rr,cc=r+dr,c+dc
            if 0<=rr<ROWS and 0<=cc<COLS:
                v=int(grid[rr,cc]); out[i,j]=.1 if v==-2 else .2+.1*v
    return out.reshape(-1)
def candidates(grid,mines):
    return [(r,c) for r in range(ROWS) for c in range(COLS) if grid[r,c]==-2 and (r,c) not in mines]
