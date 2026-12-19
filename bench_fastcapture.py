import ctypes,time,sys
ctypes.windll.shcore.SetProcessDpiAwareness(2)
import win32gui,win32ui,win32con,win32api
import numpy as np
from PIL import ImageGrab
sys.path.insert(0, r'deliverables/Minesweep_AI_v6')
from arb_vision import classify_grid,capture,X0,Y0,PITCH
h=next(w for w in [win32gui.GetForegroundWindow()] if 0) if 0 else None
ws=[]; win32gui.EnumWindows(lambda w,p: ws.append((w,win32gui.GetClassName(w))) or True,None)
h=next(w for w,c in ws if c=='TMain')
rect=win32gui.GetWindowRect(h); print('rect',rect,win32gui.GetWindowText(h),win32gui.GetClassName(h))
l,t,r,b=rect; w=r-l; hh=b-t
# ImageGrab baseline
for i in range(3):
 st=time.perf_counter(); im=ImageGrab.grab(bbox=rect,all_screens=True).convert('RGB'); arr=np.asarray(im).astype(np.int16); print('ImageGrab',round((time.perf_counter()-st)*1000,2),'ms',arr.shape)
st=time.perf_counter(); g,_=classify_grid(arr,16,30); print('classify v5',round((time.perf_counter()-st)*1000,2),'ms hidden',int((g==-2).sum()),'opened',int((g>=0).sum()))
# win32 BitBlt
hdc=win32gui.GetWindowDC(h); mfc=win32ui.CreateDCFromHandle(hdc); dc=mfc.CreateCompatibleDC(); bmp=win32ui.CreateBitmap(); bmp.CreateCompatibleBitmap(mfc,w,hh); dc.SelectObject(bmp)
for i in range(3):
 st=time.perf_counter(); dc.BitBlt((0,0),(w,hh),mfc,(0,0),win32con.SRCCOPY); bits=bmp.GetBitmapBits(True); arr2=np.frombuffer(bits,dtype=np.uint8).reshape(hh,w,4)[:,:,:3]; print('BitBlt',round((time.perf_counter()-st)*1000,2),'ms',arr2.shape)
print('diff RGB vs flipped Brgx', int(np.abs(arr.astype(int)-arr2[:,:,::-1].astype(int)).mean()), 'max',np.abs(arr.astype(int)-arr2[:,:,::-1].astype(int)).max())
print('diff RGB vs direct', int(np.abs(arr.astype(int)-arr2.astype(int)).mean()))
g2,_=classify_grid(arr2[:,:,::-1].astype(np.int16),16,30); print('grid equal',np.array_equal(g,g2), 'hidden',int((g2==-2).sum()),'opened',int((g2>=0).sum()))
# multiple timings
for k in range(3):
 st=time.perf_counter(); dc.BitBlt((0,0),(w,hh),mfc,(0,0),win32con.SRCCOPY); bits=bmp.GetBitmapBits(True); print('bitblt+bits',round((time.perf_counter()-st)*1000,2))