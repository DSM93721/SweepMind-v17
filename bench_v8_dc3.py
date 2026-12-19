import time,numpy as np,win32gui,win32ui,win32con,ctypes
from v6_vision import find_arbiter,FastBoard,X0,Y0
h=find_arbiter(); win32gui.ShowWindow(h,win32con.SW_RESTORE); win32gui.SetWindowPos(h,win32con.HWND_TOPMOST,0,0,0,0,win32con.SWP_NOMOVE|win32con.SWP_NOSIZE); ctypes.windll.user32.SetForegroundWindow(h); time.sleep(.2)
print('fg',win32gui.GetForegroundWindow()==h,'rect',win32gui.GetWindowRect(h))
fb=FastBoard(h); fb.set_shape(8,8); sb=fb.grab(); l,t,r,b=win32gui.GetWindowRect(h); cx,cy=win32gui.ClientToScreen(h,(0,0)); cw,ch=win32gui.GetClientRect(h)[2:]; print('rect',l,t,r,b,'client origin',cx,cy,'client wh',cw,ch,'offset',X0-(cx-l),Y0-(cy-t))
wdc=win32ui.CreateDCFromHandle(win32gui.GetDC(h)); dest=wdc.CreateCompatibleDC(); bmp=win32ui.CreateBitmap(); bmp.CreateCompatibleBitmap(wdc,160,160); dest.SelectObject(bmp)
for ox,oy in [(X0-(cx-l),Y0-(cy-t)),(X0,Y0)]:
 dest.BitBlt((0,0),(160,160),wdc,(ox,oy),win32con.SRCCOPY); wb=np.frombuffer(bmp.GetBitmapBits(True),np.uint8).reshape(160,160,4)[:,:,:3][:,:,::-1]
 print('offset',ox,oy,'equal',np.array_equal(sb,wb),'maxdiff',int(np.abs(sb.astype(int)-wb.astype(int)).max()),'mean',float(np.abs(sb.astype(int)-wb.astype(int)).mean()),'first',sb[0,0].tolist(),wb[0,0].tolist())
from PIL import Image; Image.fromarray(sb).save('diag/screenboard2.png'); Image.fromarray(wb).save('diag/windowboard2.png')