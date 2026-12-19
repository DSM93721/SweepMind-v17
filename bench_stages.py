import sys,time,ctypes
sys.path.insert(0,r'deliverables/Minesweep_AI_v6')
import numpy as np
from v6_vision import FastScreen
import win32con,win32gui
fs=FastScreen(); fs.grab(); w,h=fs._wh; print('wh',w,h)
l,t,r,b=win32gui.GetWindowRect(fs.h)
ts=[[],[],[]]
for i in range(20):
 t0=time.perf_counter(); fs.dc.BitBlt((0,0),(w,h),fs.src,(l,t),win32con.SRCCOPY); t1=time.perf_counter(); bits=fs.bmp.GetBitmapBits(True); t2=time.perf_counter(); arr=np.frombuffer(bits,dtype=np.uint8).reshape(h,w,4)[:,:,::-1]; t3=time.perf_counter(); ts[0].append(t1-t0); ts[1].append(t2-t1); ts[2].append(t3-t2)
print('bitblt',round(np.median(ts[0])*1000,2),'getbits',round(np.median(ts[1])*1000,2),'np',round(np.median(ts[2])*1000,2))
for _ in range(3):
 t=time.perf_counter()
 for i in range(17): fs.grab()
 print('full grab',round((time.perf_counter()-t)*1000/17,2))