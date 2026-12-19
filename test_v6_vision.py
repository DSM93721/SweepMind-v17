import sys,time,glob,os
sys.path.insert(0, r'deliverables/Minesweep_AI_v6')
import numpy as np
from PIL import Image
from v6_vision import classify_vec,classify_v5,FastScreen
files=glob.glob(r'deliverables/Minesweep_AI_v5/official_*/games/*.png')+glob.glob(r'deliverables/Minesweep_AI_v5/pilot_*/games/*.png')
files=[f for f in files if f.endswith('.png')]
print('n files',len(files))
bad=0; t0=time.perf_counter(); n=0
for f in files:
 im=np.asarray(Image.open(f).convert('RGB'))
 # infer board shape from image dims: board width=(w-38?) /20 ; try both
 cands=[]
 for rows,cols in [(8,8),(16,16),(16,30)]:
  if im.shape[0]>=126+20*rows and im.shape[1]>=20+20*cols: cands.append((rows,cols))
 # choose based on filename level
 if 'beginner' in f or 'beg' in os.path.basename(f).lower(): rows,cols=8,8
 elif 'intermediate' in f: rows,cols=16,16
 else: rows,cols=16,30
 try:
  gv=classify_v5(im,rows,cols); gg=classify_vec(im,rows,cols); n+=1
  if not np.array_equal(gv,gg): bad+=1; print('MISMATCH',os.path.basename(f),int((gv!=gg).sum()),[(tuple(i),int(gv[tuple(i)]),int(gg[tuple(i)])) for i in np.argwhere(gv!=gg)[:8]])
 except Exception as e: print('ERR',f,type(e).__name__,e)
print('tested',n,'bad',bad,'elapsed',round(time.perf_counter()-t0,2))
fs=FastScreen(); im=fs.grab(); print('live shape',im.shape)
gv=classify_v5(im,16,30); gg=classify_vec(im,16,30); print('live equal',np.array_equal(gv,gg),'hidden',int((gg==-2).sum()))
for fn,nm in [(classify_vec,'vec'),(classify_v5,'v5')]:
 t=time.perf_counter();
 for _ in range(20): fn(im,16,30)
 print(nm,'ms',round((time.perf_counter()-t)*1000/20,2))
for _ in range(2):
 t=time.perf_counter();
 for _ in range(50): im2=fs.grab()
 print('grab ms',round((time.perf_counter()-t)*1000/50,2))