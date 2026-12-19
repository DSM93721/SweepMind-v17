"""Summarise v6 virtual speed-candidate evals. Est. player seconds = solver_s + COST_OBS*actions.
actions = 1 (opening) + batch_calls + guesses + fallback (v5_engine counters).
"""
import json,glob,math,statistics,os,sys
COST=.25
def wilson(k,n,z=1.959964):
    if n==0:return (None,None)
    p=k/n; d=1+z*z/n; c=(p+z*z/(2*n))/d; h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d; return (c-h,c+h)
def summarize(path,cost=COST):
    d=json.load(open(path,encoding='utf-8')); rs=d['results']
    for r in rs: r['_a']=1+r['batch_calls']+r['guesses']+r['fallback']; r['_t']=r['solver_s']+cost*r['_a']
    w=[r for r in rs if r['result']=='win']; ts=[r['_t'] for r in w]
    lo,hi=wilson(len(w),len(rs))
    return {'name':os.path.basename(path),'params':d['params'],'n':len(rs),'wins':len(w),'winrate':len(w)/len(rs) if rs else 0,'wilson_lo':lo,'wilson_hi':hi,
            'actions_win_mean':round(statistics.mean(r['_a'] for r in w),2) if w else None,'solver_win_mean':round(statistics.mean(r['solver_s'] for r in w),3) if w else None,
            't_win_mean':round(statistics.mean(ts),2) if w else None,'t_win_median':round(statistics.median(ts),2) if w else None,'t_win_min':round(min(ts),2) if w else None,'t_win_max':round(max(ts),2) if w else None,
            't_total':round(sum(r['_t'] for r in rs),2),'t_per_win':round(sum(r['_t'] for r in rs)/len(w),2) if w else None,'fallback':sum(r['fallback'] for r in rs),
            'wins_le_record':{k:(sum(1 for t in ts if t<=v)) for k,v in {'0.45':.45,'5.80':5.8,'26.59':26.59}.items()},'seeds_win':[r['seed'] for r in w]}
if __name__=='__main__':
    paths=sys.argv[1:] or sorted(glob.glob('deliverables/Minesweep_AI_v6/train_speed_*.json'))
    rows=[summarize(p) for p in paths]
    rows.sort(key=lambda x:(x['t_per_win'] is None, x['t_per_win']))
    print('name n win wr% actions winMean_t med min total perWin fallback')
    for r in rows: print(f"{r['name']:<28} {r['wins']:>2}/{r['n']:<2} {100*r['winrate']:5.1f}% act={r['actions_win_mean']} mean={r['t_win_mean']} med={r['t_win_median']} min={r['t_win_min']} tot={r['t_total']} perWin={r['t_per_win']} fb={r['fallback']}")
    json.dump(rows,open('deliverables/Minesweep_AI_v6/speed_training_summary.json','w',encoding='utf-8'),indent=1)
