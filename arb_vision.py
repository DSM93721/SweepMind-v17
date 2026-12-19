"""Read-only Arbiter screen reader: fixed-pitch 20px skin, no process-memory access."""
from PIL import ImageGrab
import numpy as np
from collections import Counter
X0,Y0,PITCH=20,126,20
PALETTE={1:(0,0,208),2:(0,116,0),3:(249,0,0),4:(0,0,104),5:(128,0,0),6:(0,128,128),7:(0,0,0),8:(128,128,128)}
BG=np.array([187,174,157],dtype=np.int16)
def capture(rect,path=None):
    im=ImageGrab.grab(bbox=rect,all_screens=True).convert('RGB')
    if path: im.save(path)
    return np.asarray(im).astype(np.int16)
def digit_from_patch(p):
    inner=p[3:18,3:18].reshape(-1,3).astype(np.int16)
    mask=np.abs(inner-BG).sum(1)>75
    if int(mask.sum())<4: return 0
    q=inner[mask]
    # use the most saturated/dark ink; exact palette core dominates anti-aliased halos
    cols=[tuple(map(int,k)) for k in q.tolist()]
    for col,n in Counter(cols).most_common(24):
        # skip pure bg-like and anti-aliased blends: nearest palette core score
        dd=[sum((col[j]-v[j])**2 for j in range(3)) for v in PALETTE.values()]
        if min(dd)<=900 and n>=2:
            return int(min(PALETTE,key=lambda k:sum((col[j]-PALETTE[k][j])**2 for j in range(3))))
    # fallback nearest mean of darkest 30% pixels
    lum=q.mean(1); col=np.median(q[lum<=np.quantile(lum,.3)],axis=0)
    return int(min(PALETTE,key=lambda k:sum((float(col[j])-PALETTE[k][j])**2 for j in range(3))))
def classify_grid(img,rows,cols):
    g=np.full((rows,cols),-3,dtype=np.int8)
    details={}
    for r in range(rows):
        for c in range(cols):
            p=img[Y0+PITCH*r:Y0+PITCH*(r+1),X0+PITCH*c:X0+PITCH*(c+1)]
            # hidden raised tile: bright two-row top bevel; opened cells have dark top rule
            top=float(p[1:3,2:18].mean())
            if top>195: g[r,c]=-2
            else:
                v=digit_from_patch(p)
                g[r,c]=v if v>0 else 0
                if v>0: details[(r,c)]=v
    return g,details
def fresh_stats(g):
    return {'hidden':int((g==-2).sum()),'opened':int((g>=0).sum())}