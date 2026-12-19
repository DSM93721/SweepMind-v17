import ctypes,time,sys
ctypes.windll.shcore.SetProcessDpiAwareness(2)
import win32gui,win32ui,win32con,win32api
import numpy as np
from PIL import ImageGrab,Image
sys.path.insert(0, r'deliverables/Minesweep_AI_v6')
from arb_vision import classify_grid
ws=[]; win32gui.EnumWindows(lambda w,p: ws.append((w,win32gui.GetClassName(w))) or True,None); h=next(w for w,c in ws if c=='TMain')
print('before front fg',win32gui.GetForegroundWindow(),win32gui.GetWindowText(win32gui.GetForegroundWindow()))
win32gui.ShowWindow(h,win32con.SW_RESTORE); win32gui.SetWindowPos(h,win32con.HWND_TOPMOST,0,0,0,0,win32con.SWP_NOMOVE|win32con.SWP_NOSIZE); ctypes.windll.user32.SetForegroundWindow(h); time.sleep(.15)
print('after front fg',win32gui.GetForegroundWindow(),win32gui.GetWindowText(win32gui.GetForegroundWindow()))
rect=win32gui.GetWindowRect(h); l,t,r,b=rect; w=r-l; hh=b-t
im=ImageGrab.grab(bbox=rect,all_screens=True).convert('RGB'); arr=np.asarray(im).astype(np.int16); print('IG mean',arr.mean(),arr[30,30],arr[250,300]); im.save('deliverables/Minesweep_AI_v6/_ig2.png')
g,_=classify_grid(arr,16,30); print('IG grid hidden',int((g==-2).sum()),'opened',int((g>=0).sum()))
hdc=win32gui.GetWindowDC(h); mfc=win32ui.CreateDCFromHandle(hdc); dc=mfc.CreateCompatibleDC(); bmp=win32ui.CreateBitmap(); bmp.CreateCompatibleBitmap(mfc,w,hh); dc.SelectObject(bmp); dc.BitBlt((0,0),(w,hh),mfc,(0,0),win32con.SRCCOPY); print('bitmap attrs',[a for a in dir(bmp) if not a.startswith('_')]); bits=bmp.GetBitmapBits(True); print('bitslen',len(bits),w*hh*4); raw=np.frombuffer(bits,dtype=np.uint8).reshape(hh,w,4)
print('BB mean',raw[:,:,:3].mean(),raw[30,30],raw[250,300]); Image.fromarray(raw[:,:,:3],'RGB').save('deliverables/Minesweep_AI_v6/_bb2.png')
g2,_=classify_grid(raw[:,:,:3].astype(np.int16),16,30); print('BB grid hidden',int((g2==-2).sum()),'opened',int((g2>=0).sum()))
arr2=np.asarray(Image.open('deliverables/Minesweep_AI_v6/_ig2.png')).astype(int); print('diff IG vs BB',np.abs(arr2-raw[:,:,:3]).mean())