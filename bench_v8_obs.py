import sys,time,numpy as np
from v6_vision import *
h=find_arbiter(); fb=FastBoard(h); fb.set_shape(8,8)
for i in range(5):
 t=time.perf_counter(); a=fb.grab(); t1=time.perf_counter(); g=classify_board(a,8,8); t2=time.perf_counter(); print('iter',i,'grab_ms',round((t1-t)*1000,2),'class_ms',round((t2-t1)*1000,2),'total',round((t2-t)*1000,2))
for i in range(3):
 t=time.perf_counter(); a=fb.grab(); print('grab_only',round((time.perf_counter()-t)*1000,2))