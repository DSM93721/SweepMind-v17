import json,glob,statistics,sys
def summ(f):
 d=json.load(open(f)); rs=d['results']; w=[r for r in rs if r['result']=='win']
 def vals(r): return r['solver_s']+.18*(1+r['batch_calls']+r['guesses']+r['fallback'])+.055*r['moves']
 if not w: return (len(rs),0,None,None,None)
 ts=[vals(r) for r in w]; return (len(rs),len(w),round(statistics.mean(ts),2),round(statistics.mean(r['moves'] for r in w),1),round(statistics.mean(1+r['batch_calls']+r['guesses']+r['fallback'] for r in w),1))
for f in sorted(glob.glob('deliverables/Minesweep_AI_v6/*speed*.json')+glob.glob('deliverables/Minesweep_AI_v6/val_v6_*.json')+glob.glob('deliverables/Minesweep_AI_v6/r4_low_*.json')):
 if 'summary' in f: continue
 try:
  n,k,t,m,a=summ(f); print(f.split('\\')[-1].split('/')[-1],k,'/',n,'t_est2 mean',t,'moves',m,'acts',a)
 except Exception as e: print('err',f,e)