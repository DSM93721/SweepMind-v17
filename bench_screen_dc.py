import ctypes,time,sys
ctypes.windll.shcore.SetProcessDpiAwareness(2)
import win32gui,win32ui,win32con,win32api
import numpy as np
from PIL import ImageGrab
sys.path.insert(0, r'deliverables/Minesweep_AI_v6')
from arb_vision import classify_grid
ws=[]; win32gui.EnumWindows(lambda w,p: ws.append((w,win32gui.GetClassName(w))) or True,None); h=next(w for w,c in ws if c=='TMain')
win32gui.ShowWindow(h,win32con.SW_RESTORE); win32gui.SetWindowPos(h,win32con.HWND_TOPMOST,0,0,0,0,win32con.SWP_NOMOVE|win32con.SWP_NOSIZE); ctypes.windll.user32.SetForegroundWindow(h); time.sleep(.1)
rect=win32gui.GetWindowRect(h); l,t,r,b=rect; w=r-l; hh=b-t
arr=np.asarray(ImageGrab.grab(bbox=rect,all_screens=True).convert('RGB')).astype(np.int16)
g,_=classify_grid(arr,16,30); print('IG hidden',int((g==-2).sum()),'opened',int((g>=0).sum()))
# screen DC BitBlt
for mode in ['screenDC','windowDC_printwindow']:
 st=time.perf_counter();
 if mode=='screenDC':
  src=win32gui.GetDC(0); sdc=win32ui.CreateDCFromHandle(src); dc=sdc.CreateCompatibleDC(); bmp=win32ui.CreateBitmap(); bmp.CreateCompatibleBitmap(sdc,w,hh); dc.SelectObject(bmp); dc.BitBlt((0,0),(w,hh),sdc,(l,t),win32con.SRCCOPY)
 else:
  src=win32gui.GetWindowDC(h); sdc=win32ui.CreateDCFromHandle(src); dc=sdc.CreateCompatibleDC(); bmp=win32ui.CreateBitmap(); bmp.CreateCompatibleBitmap(sdc,w,hh); dc.SelectObject(bmp); ok=ctypes.windll.user32.PrintWindow(h,dc.GetSafeHdc(),2); print('PrintWindow',ok)
 bits=bmp.GetBitmapBits(True); raw=np.frombuffer(bits,dtype=np.uint8).reshape(hh,w,4)[:,:,:3]; print(mode,'ms',round((time.perf_counter()-st)*1000,2),'raw sample',raw[30,30],raw[250,300])
 for nm,x in [('direct',raw),('bgr',raw[:,:,::-1]),('flipud',raw[::-1]),('flipud_bgr',raw[::-1,:,::-1])]:
  gg,_=classify_grid(x.astype(np.int16),16,30); print('   ',nm,'hidden',int((gg==-2).sum()),'opened',int((gg>=0).sum()),'diff mean',round(float(np.abs(arr-x.astype(int)).mean()),2))