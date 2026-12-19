import ctypes,time,sys
ctypes.windll.shcore.SetProcessDpiAwareness(2)
import win32gui,win32ui,win32con
import numpy as np
from PIL import ImageGrab,Image
ws=[]; win32gui.EnumWindows(lambda w,p: ws.append((w,win32gui.GetClassName(w))) or True,None); h=next(w for w,c in ws if c=='TMain')
rect=win32gui.GetWindowRect(h); l,t,r,b=rect; w=r-l; hh=b-t
im=ImageGrab.grab(bbox=rect,all_screens=True).convert('RGB'); im.save('deliverables/Minesweep_AI_v6/_ig.png')
hdc=win32gui.GetWindowDC(h); mfc=win32ui.CreateDCFromHandle(hdc); dc=mfc.CreateCompatibleDC(); bmp=win32ui.CreateBitmap(); bmp.CreateCompatibleBitmap(mfc,w,hh); dc.SelectObject(bmp); dc.BitBlt((0,0),(w,hh),mfc,(0,0),win32con.SRCCOPY); bits=bmp.GetBitmapBits(True); raw=np.frombuffer(bits,dtype=np.uint8).reshape(hh,w,4)
Image.fromarray(raw[:,:,:3],'RGB').save('deliverables/Minesweep_AI_v6/_bb.png')
print(rect,raw[0,0],raw[250,300],raw[30,30],np.asarray(im)[0,0],np.asarray(im)[250,300],np.asarray(im)[30,30])