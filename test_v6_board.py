import sys,time,numpy as np
sys.path.insert(0,r'deliverables/Minesweep_AI_v6')
from v6_vision import *
h=find_arbiter(); fb=FastBoard(h); fb.set_shape(16,30)
for i in range(3):
 t=time.perf_counter(); g=fb.grid(); print('board grab+grid ms',round((time.perf_counter()-t)*1000,2),'hidden',int((g==-2).sum()))
im=fb.grab(); print('board shape',im.shape)
# compare against full window capture classification
fs=FastScreen(h); gg=fs.grab(); print('equal to full classify',np.array_equal(classify_vec(gg,16,30),g))
for i in range(3):
 t=time.perf_counter();
 for _ in range(20): g=fb.grid()
 print('steady grid ms',round((time.perf_counter()-t)*1000/20,2),'hidden',int((g==-2).sum()))