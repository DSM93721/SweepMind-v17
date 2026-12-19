import time,sys,json
import win32api,win32con,numpy as np
from v13_player import ArbiterIO
from v6_vision import classify_board
io=ArbiterIO(); print('hwnd',io.h,'origin',io.origin)
io.switch('beginner'); print('switched')
io.front(); arr=io.board.grab(); g=classify_board(arr,8,8); print('before hidden',int((g==-2).sum())); print(g.tolist())
r,c=4,4; x=io.origin[0]+20*c; y=io.origin[1]+20*r; win32api.SetCursorPos((x,y)); win32api.mouse_event(win32con.MOUSEEVENTF_RIGHTDOWN,0,0,0,0); win32api.mouse_event(win32con.MOUSEEVENTF_RIGHTUP,0,0,0,0); time.sleep(0.3)
arr2=io.board.grab(); g2=classify_board(arr2,8,8); print('after right click cell',int(g2[r,c]),'diff cells',[(int(i),int(j),int(g[i,j]),int(g2[i,j])) for i,j in zip(*np.where(g!=g2))]); print(g2.tolist())
io.full_img().save('_work/flag_probe_after_right.png')
# features for that cell top strip
p=arr2.reshape(8,20,8,20,3).transpose(0,2,1,3,4)[r,c].astype(np.int16); print('topmean',float(p[1:3,2:18].mean()),'cell mean',p.mean(axis=(0,1)))
win32api.mouse_event(win32con.MOUSEEVENTF_RIGHTDOWN,0,0,0,0); win32api.mouse_event(win32con.MOUSEEVENTF_RIGHTUP,0,0,0,0); time.sleep(0.2); arr3=io.board.grab(); g3=classify_board(arr3,8,8); print('after unflag',int(g3[r,c]))