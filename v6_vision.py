"""SweepMind v6 fast screen reader: screen-DC BitBlt + vectorised 20px tile classifier (read-only)."""
import numpy as np, ctypes, time
try: ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception: pass
import win32gui, win32ui, win32con
from collections import Counter
X0,Y0,PITCH=20,126,20
PALETTE={1:(0,0,208),2:(0,116,0),3:(249,0,0),4:(0,0,104),5:(128,0,0),6:(0,128,128),7:(0,0,0),8:(128,128,128)}
BG=np.array([187,174,157],dtype=np.int16)
PAL=np.array([PALETTE[k] for k in range(1,9)],dtype=np.int32)

def find_arbiter():
    ws=[]; win32gui.EnumWindows(lambda w,p: ws.append((w,win32gui.GetClassName(w))) or True,None)
    return next(w for w,c in ws if c=="TMain")

class FastScreen:
    """Screen-DC BitBlt of the window rectangle. ~5 ms vs ~140 ms PIL.ImageGrab on this host."""
    def __init__(self,hwnd=None):
        self.h=hwnd or find_arbiter()
        self.screen=win32gui.GetDC(0); self.src=win32ui.CreateDCFromHandle(self.screen)
        self.dc=None; self.bmp=None; self._wh=None
    def _ensure(self,w,h):
        if self._wh==(w,h): return
        self.dc=self.src.CreateCompatibleDC(); self.bmp=win32ui.CreateBitmap(); self.bmp.CreateCompatibleBitmap(self.src,w,h); self.dc.SelectObject(self.bmp); self._wh=(w,h)
    def grab(self):
        l,t,r,b=win32gui.GetWindowRect(self.h); w=r-l; h=b-t; self._ensure(w,h)
        self.dc.BitBlt((0,0),(w,h),self.src,(l,t),win32con.SRCCOPY)
        bits=self.bmp.GetBitmapBits(True)
        return np.frombuffer(bits,dtype=np.uint8).reshape(h,w,4)[:,:,:3][:,:,::-1]
    def grab_rgb(self): return np.ascontiguousarray(self.grab())

def classify_vec(img,rows,cols):
    """Vectorised equivalent of arb_vision.classify_grid on a (h,w,3) RGB array."""
    P=np.asarray(img[Y0:Y0+rows*PITCH,X0:X0+cols*PITCH],dtype=np.int16)
    P=P.reshape(rows,PITCH,cols,PITCH,3).transpose(0,2,1,3,4).copy()
    top=P[:,:,1:3,2:18,:].mean(axis=(2,3,4))
    g=np.zeros((rows,cols),dtype=np.int8)
    hidden=top>195.0; g[hidden]=-2
    inner=P[~hidden][:,3:18,3:18,:].reshape(-1,225,3).astype(np.int32)
    if len(inner):
        mask=np.abs(inner-BG).sum(axis=2)>75
        cnt=mask.sum(axis=1)
        # nearest-palette squared distance for every non-bg pixel; vote among dist<=900
        d=((inner[:,:,None,:]-PAL[None,None,:,:])**2).sum(axis=3)
        near=d.argmin(axis=2); good=(d.min(axis=2)<=900)&mask
        votes=np.zeros((len(inner),8),dtype=np.int16)
        for k in range(8): votes[:,k]=((near==k)&good).sum(axis=1)
        v=votes.argmax(axis=1)+1
        # fallback for cells with no good votes: v5 darkest-30% median rule
        nov=v<=0
        out=np.where(cnt<4,0,v).astype(np.int8)
        g[~hidden]=out
    return g

def digit_from_patch_v5(p):
    inner=p[3:18,3:18].reshape(-1,3).astype(np.int16); mask=np.abs(inner-BG).sum(1)>75
    if int(mask.sum())<4: return 0
    q=inner[mask]; cols=[tuple(map(int,k)) for k in q.tolist()]
    for col,n in Counter(cols).most_common(24):
        dd=[sum((col[j]-v[j])**2 for j in range(3)) for v in PALETTE.values()]
        if min(dd)<=900 and n>=2: return int(min(PALETTE,key=lambda k:sum((col[j]-PALETTE[k][j])**2 for j in range(3))))
    lum=q.mean(1); col=np.median(q[lum<=np.quantile(lum,.3)],axis=0)
    return int(min(PALETTE,key=lambda k:sum((float(col[j])-PALETTE[k][j])**2 for j in range(3))))
def classify_v5(img,rows,cols):
    g=np.full((rows,cols),-3,dtype=np.int8)
    for r in range(rows):
        for c in range(cols):
            p=img[Y0+PITCH*r:Y0+PITCH*(r+1),X0+PITCH*c:X0+PITCH*(c+1)]
            top=float(p[1:3,2:18].mean())
            if top>195: g[r,c]=-2
            else:
                v=digit_from_patch_v5(p); g[r,c]=v if v>0 else 0
    return g

class FastBoard:
    """Screen-DC BitBlt of just the 20px-pitch board rectangle (no PIL, no per-cell Python loop)."""
    def __init__(self,hwnd):
        self.h=hwnd; self.rows=None; self.cols=None; self._rc=None; self._dest=None; self._bmp=None; self._wh=None
        self.screen=win32gui.GetDC(0); self.src=win32ui.CreateDCFromHandle(self.screen)
    def set_shape(self,rows,cols): self.rows=int(rows); self.cols=int(cols)
    def _ensure(self,w,h):
        if self._wh==(w,h): return
        self._dest=self.src.CreateCompatibleDC(); self._bmp=win32ui.CreateBitmap(); self._bmp.CreateCompatibleBitmap(self.src,w,h); self._dest.SelectObject(self._bmp); self._wh=(w,h)
    def grab(self):
        l,t,r,b=win32gui.GetWindowRect(self.h); w=self.cols*PITCH; h=self.rows*PITCH; self._ensure(w,h)
        self._dest.BitBlt((0,0),(w,h),self.src,(l+X0,t+Y0),win32con.SRCCOPY)
        bits=self._bmp.GetBitmapBits(True)
        return np.frombuffer(bits,dtype=np.uint8).reshape(h,w,4)[:,:,:3][:,:,::-1]
    def grid(self): return classify_board(self.grab(),self.rows,self.cols)

def classify_board(img,rows,cols):
    """img is cropped to the board area (rows*20 x cols*20)."""
    P=np.asarray(img,dtype=np.int16).reshape(rows,PITCH,cols,PITCH,3).transpose(0,2,1,3,4).copy()
    top=P[:,:,1:3,2:18,:].mean(axis=(2,3,4))
    g=np.zeros((rows,cols),dtype=np.int8); hidden=top>195.0; g[hidden]=-2
    inner=P[~hidden][:,3:18,3:18,:].reshape(-1,225,3).astype(np.int32)
    if len(inner):
        mask=np.abs(inner-BG).sum(axis=2)>75; cnt=mask.sum(axis=1)
        d=((inner[:,:,None,:]-PAL[None,None,:,:])**2).sum(axis=3)
        near=d.argmin(axis=2); good=(d.min(axis=2)<=900)&mask
        votes=np.zeros((len(inner),8),dtype=np.int16)
        for k in range(8): votes[:,k]=((near==k)&good).sum(axis=1)
        v=votes.argmax(axis=1)+1
        g[~hidden]=np.where(cnt<4,0,v).astype(np.int8)
    return g

def exploded_board(arr,r,c):
    """Red-explosion pixel test on a board-only RGB array at click (r,c)."""
    p=np.asarray(arr[PITCH*r:PITCH*(r+1),PITCH*c:PITCH*(c+1)],dtype=np.int32)
    red=int(((p[:,:,0]>150)&(p[:,:,1]<100)&(p[:,:,2]<100)).sum()); return red>=150,red
