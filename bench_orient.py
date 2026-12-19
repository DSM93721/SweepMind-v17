import ctypes,time,sys
ctypes.windll.shcore.SetProcessDpiAwareness(2)
import win32gui,win32ui,win32con
import numpy as np
from PIL import ImageGrab
ws=[]; win32gui.EnumWindows(lambda w,p: ws.append((w,win32gui.GetClassName(w))) or True,None); h=next(w for w,c in ws if c=='TMain')
rect=win32gui.GetWindowRect(h); l,t,r,b=rect; w=r-l; hh=b-t
arr=np.asarray(ImageGrab.grab(bbox=rect,all_screens=True).convert('RGB')).astype(np.int16)
hdc=win32gui.GetWindowDC(h); mfc=win32ui.CreateDCFromHandle(hdc); dc=mfc.CreateCompatibleDC(); bmp=win32ui.CreateBitmap(); bmp.CreateCompatibleBitmap(mfc,w,hh); dc.SelectObject(bmp); dc.BitBlt((0,0),(w,hh),mfc,(0,0),win32con.SRCCOPY); bits=bmp.GetBitmapBits(True); raw=np.frombuffer(bits,dtype=np.uint8).reshape(hh,w,4)[:,:,:3]
for name,x in [('direct',raw),('flipud',raw[::-1]),('fliplr',raw[:,::-1]),('flipboth',raw[::-1,::-1])]:
 for order,y in [('rgb',x),('bgr',x[:,:,::-1])]:
  dd=np.abs(arr.astype(int)-y.astype(int)); print(name,order,round(float(dd.mean()),3),int(dd.max()),round(float((dd>3).mean()),4))
print('samples ImageGrab',arr[5,5],arr[40,40],arr[130,35],arr[250,250]); print('raw',raw[5,5],raw[40,40],raw[130,35],raw[250,250]); print('raw flipud',raw[::-1][5,5])