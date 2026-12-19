import ctypes,time,numpy as np,win32gui,win32ui,win32con
from v6_vision import find_arbiter,X0,Y0
h=find_arbiter(); l,t,r,b=win32gui.GetWindowRect(h); w,hg=160,160
screen=win32gui.GetDC(0); sd=win32ui.CreateDCFromHandle(screen); wdc=win32ui.CreateDCFromHandle(win32gui.GetDC(h))
def mk(dc):
 d=dc.CreateCompatibleDC(); b=win32ui.CreateBitmap(); b.CreateCompatibleBitmap(dc,w,hg); d.SelectObject(b); return d,b
sdst,sbmp=mk(sd); wdst,wbmp=mk(wdc)
def tm(name,fn,n=20):
 t=time.perf_counter()
 for _ in range(n): x=fn()
 print(name,round((time.perf_counter()-t)*1000/n,3)); return x
tm('screen blt',lambda:sdst.BitBlt((0,0),(w,hg),sd,(l+X0,t+Y0),win32con.SRCCOPY))
tm('window blt',lambda:wdst.BitBlt((0,0),(w,hg),wdc,(X0,Y0),win32con.SRCCOPY))
print('screen bits head',np.frombuffer(sbmp.GetBitmapBits(True),np.uint8)[:12]); print('wnd bits head',np.frombuffer(wbmp.GetBitmapBits(True),np.uint8)[:12])
user32=ctypes.windll.user32; PW_CLIENTONLY=1; PW_RENDERFULLCONTENT=2
for flag in [0,PW_CLIENTONLY,PW_RENDERFULLCONTENT]:
 print('PrintWindow flag',flag,tm('pw'+str(flag),lambda:user32.PrintWindow(h,wdst.GetSafeHdc(),flag),10))