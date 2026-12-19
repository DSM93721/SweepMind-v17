import sys,time,numpy as np,win32gui,win32ui,win32con
from v6_vision import FastBoard,X0,Y0,PITCH,find_arbiter
h=find_arbiter(); fb=FastBoard(h); fb.set_rows=8; fb.set_shape(8,8); l,t,r,b=win32gui.GetWindowRect(h)
# warm
for _ in range(5): fb.grab()
def tm(name, fn, n=30):
 t=time.perf_counter()
 for _ in range(n): x=fn()
 print(name,round((time.perf_counter()-t)*1000/n,3)); return x
tm('GetWindowRect',lambda:win32gui.GetWindowRect(h))
tm('BitBlt',lambda:fb._dest.BitBlt((0,0),(160,160),fb.src,(l+X0,t+Y0),win32con.SRCCOPY))
bits=fb._bmp.GetBitmapBits(True); print('bits type len',type(bits),len(bits))
tm('GetBitmapBits',lambda:fb._bmp.GetBitmapBits(True))
buf=np.frombuffer(bits,dtype=np.uint8).reshape(160,160,4)
tm('frombuffer reshape',lambda:np.frombuffer(bits,dtype=np.uint8).reshape(160,160,4))
tm('bgr view tobytes',lambda:buf[:,:,:3].tobytes())
tm('rgb view tobytes',lambda:buf[:,:,:3][:,:,::-1].tobytes())
tm('copy rgb',lambda:np.ascontiguousarray(buf[:,:,:3][:,:,::-1]))
tm('grab',lambda:fb.grab(),20)