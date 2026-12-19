import sys,time,glob,os
sys.path.insert(0, r'deliverables/Minesweep_AI_v6')
import numpy as np
from v6_vision import classify_vec,classify_v5,FastScreen
fs=FastScreen(); im=fs.grab(); print('live shape',im.shape)
gv=classify_v5(im,16,30); gg=classify_vec(im,16,30); print('live equal',np.array_equal(gv,gg),'hidden',int((gg==-2).sum()),'hidden_v5',int((gv==-2).sum()))
if not np.array_equal(gv,gg): print([(tuple(i),int(gv[tuple(i)]),int(gg[tuple(i)])) for i in np.argwhere(gv!=gg)[:30]])
for fn,nm in [(classify_vec,'vec'),(classify_v5,'v5')]:
 t=time.perf_counter();
 for _ in range(30): fn(im,16,30)
 print(nm,'ms',round((time.perf_counter()-t)*1000/30,2))
for _ in range(3):
 t=time.perf_counter();
 for _ in range(100): im2=fs.grab()
 print('grab ms',round((time.perf_counter()-t)*1000/100,2))
t=time.perf_counter();
for _ in range(50): gg=classify_vec(fs.grab(),16,30)
print('grab+classify ms',round((time.perf_counter()-t)*1000/50,2))