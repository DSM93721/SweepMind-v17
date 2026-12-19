import numpy as np, math, time
import sweep_solver as ss
class EnumLimit(Exception): pass
def component_solutions(vars_list, cons, limit=400000, deadline=None):
    # vars_list: list of cell tuples; cons: list of (frozenset cells, need)
    idx={p:i for i,p in enumerate(vars_list)}; m=len(vars_list)
    lc=[]
    for U,need in cons:
        vs=tuple(idx[p] for p in U if p in idx)
        if vs: lc.append((vs,int(need)))
    nodes=0; hist={}; marg=[[0]*(m+1) for _ in range(m)]
    def propagate(a):
        changed=True
        while changed:
            changed=False
            for vs,need in lc:
                ones=0; un=[]
                for i in vs:
                    v=a[i]
                    if v==1: ones+=1
                    elif v<0: un.append(i)
                rem=need-ones; L=len(un)
                if rem<0 or rem>L: return False
                if L and (rem==0 or rem==L):
                    val=1 if rem==L else 0
                    for i in un: a[i]=val
                    changed=True
        return True
    freq={}
    for vs,need in lc:
        for i in vs: freq[i]=freq.get(i,0)+1
    def dfs(a):
        nonlocal nodes
        nodes+=1
        if nodes>limit or (deadline is not None and time.monotonic()>deadline): raise EnumLimit()
        if not propagate(a): return
        best=None
        for vs,need in lc:
            ones=0; un=[]
            for i in vs:
                v=a[i]
                if v==1: ones+=1
                elif v<0: un.append(i)
            if un:
                rem=need-ones; slack=min(rem,len(un)-rem); key=(slack,len(un))
                if best is None or key<best[0]: best=(key,un)
        if best is None:
            ones=sum(1 for x in a if x==1); r=sum(1 for x in a if x<0)
            if r==0:
                hist[ones]=hist.get(ones,0)+1
                for i,x in enumerate(a):
                    if x==1: marg[i][ones]+=1
            else:
                for t in range(r+1):
                    w=math.comb(r,t); total=ones+t; hist[total]=hist.get(total,0)+w
                    for i,x in enumerate(a):
                        if x==1: marg[i][total]+=w
                        elif x<0: marg[i][total]+= (math.comb(r-1,t-1) if t>0 else 0)
            return
        # pick most frequent var in tightest constraint
        v=max(best[1],key=lambda i:freq.get(i,0)); a2=a.copy(); a2[v]=1; dfs(a2); a3=a.copy(); a3[v]=0; dfs(a3)
    dfs([-1]*m)
    return hist,marg,nodes
def exact_mine_probs(grid,proven=None,limit=400000,time_budget=None):
    deadline=time.monotonic()+time_budget if time_budget is not None else None
    if proven is None: proven=set()
    cons0=ss.logic_state(grid)[2]
    if isinstance(cons0,str): return None,0
    cand=ss.candidates(grid,proven)
    # union-find over constrained vars
    used=sorted({p for U,n in cons0 for p in U}); par={p:p for p in used}
    def find(a):
        while par[a]!=a: par[a]=par[par[a]]; a=par[a]
        return a
    def union(a,b):
        a=find(a); b=find(b)
        if a!=b: par[b]=a
    for U,n in cons0:
        us=list(U); a=us[0]
        for u in us[1:]: union(a,u)
    groups={}
    for p in used: groups.setdefault(find(p),[]).append(p)
    results=[]; total_nodes=0
    for g in groups.values():
        gs=set(g); cs=[(U,n) for U,n in cons0 if next(iter(U)) in gs]
        h,m,nd=component_solutions(g,cs,limit=limit,deadline=deadline); total_nodes+=nd; results.append((g,h,m))
    usedall={p for g,_,_ in results for p in g}; free=[p for p in cand if p not in usedall]; f=len(free)
    # component hist polynomials times free binomial
    def conv(a,b):
        c=[0]*(len(a)+len(b)-1)
        for i,x in enumerate(a):
            if x:
                for j,y in enumerate(b):
                    if y: c[i+j]+=x*y
        return c
    polys=[]
    for g,h,m in results:
        L=len(g); arr=[0]*(L+1)
        for k,w in h.items(): arr[k]=w
        polys.append(arr)
    freepoly=[math.comb(f,k) for k in range(f+1)]
    pre=[[1]]; 
    for a in polys: pre.append(conv(pre[-1],a))
    allpoly=conv(pre[-1],freepoly)
    R=ss.MINES-len(proven)
    denom=allpoly[R] if 0<=R<len(allpoly) else 0
    if denom==0: return None,0
    probs={}
    # suffix polys of components
    suff=[[1] for _ in range(len(polys)+1)]
    for i in range(len(polys)-1,-1,-1): suff[i]=conv(polys[i],suff[i+1])
    for ci,(g,h,m) in enumerate(results):
        other=conv(pre[ci],suff[ci+1]); other=conv(other,freepoly)
        for i,p in enumerate(g):
            num=sum(m[i][k]*(other[R-k] if 0<=R-k<len(other) else 0) for k in range(len(m[i])))
            probs[p]=num/denom
    if f:
        # exchangeable free cells: ways_components[k]*C(f-1,R-k-1) / denom
        num=0
        for k,w in enumerate(pre[-1]):
            if w and 0<=R-k-1<len(freepoly): num+=w*math.comb(f-1,R-k-1)
        pfree=num/denom; probs.update({p:pfree for p in free})
    # all candidates outside constraints or free? every unknown should be in probs?
    for p in cand: probs.setdefault(p,None)
    return probs,total_nodes
def choose_by_exact(grid,proven=None):
    probs,nodes=exact_mine_probs(grid,proven or set())
    if probs is None: return None,None,nodes
    p=min(probs,key=lambda q: probs[q]); return p,probs,nodes
