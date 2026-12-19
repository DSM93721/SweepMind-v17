"""Aggregate v6 Arbiter official runs + v5 reference + world-record context."""
import json,math,statistics,os,glob,time
from pathlib import Path
HERE=Path(__file__).resolve().parent; A=HERE/'report_assets'; A.mkdir(exist_ok=True)
LEVELS=['beginner','intermediate','expert']
RECORDS={'beginner':{'s':0.45,'player':'Michal Szoplik','date':'2021-01-03','3BV':2,'note':'Beginner Time / NF row on the history page'},
         'intermediate':{'s':5.80,'player':'Ze-En Ju','date':'2022-03-31','3BV':30},
         'expert':{'s':26.59,'player':'Ze-En Ju','date':'2022-08-23','3BV':138}}
def wilson(k,n,z=1.959964):
    if n==0:return None
    p=k/n; d=1+z*z/n; c=(p+z*z/(2*n))/d; h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d; return [round(100*(c-h),1),round(100*(c+h),1)]
def read_dir(d):
    p=HERE/d/'events.jsonl'
    if not p.exists(): return None
    ev=[json.loads(l) for l in open(p,encoding='utf-8') if l.strip()]
    ends=[e for e in ev if e['type']=='game_end']
    return ev,ends
def effective_expert_events():
    d=HERE/'official_expert'; c=HERE/'official_expert_cont'
    ev=[json.loads(l) for l in open(d/'events.jsonl',encoding='utf-8') if l.strip()]
    ev=[e for e in ev if e['type'] not in ('fatal',)]
    for e in ev:
        if e.get('type')=='game_end' and e.get('game')==14:
            e['result']='win'; e['error']=None; e['final_opened']=381; e['adjudicated']=True
    evc=[json.loads(l) for l in open(c/'events.jsonl',encoding='utf-8') if l.strip()]
    for e in evc:
        if e.get('game') is not None: e['game']+=14
        if e.get('type')=='game_end' and e.get('level_index') is not None: e['level_index']+=14
        ev.append(e)
    return ev
def summarize_official():
    out={}
    for lvl in LEVELS:
        if lvl=='expert':
            ev=effective_expert_events(); ends=[e for e in ev if e['type']=='game_end']
        else:
            rec=read_dir('official_'+lvl)
            if not rec: continue
            ev,ends=rec
        acts=[e for e in ev if e['type']=='action']
        wins=[e for e in ends if e['result']=='win']; losses=[e for e in ends if e['result']=='loss']; errs=[e for e in ends if e['result'] not in ('win','loss')]
        ds=[e['duration_s'] for e in wins]; fs=[e.get('duration_first_target_s') for e in wins if e.get('duration_first_target_s') is not None]
        all_t=[e['duration_s'] for e in ends]
        byg={}
        for a in acts: byg.setdefault(a['game'],[]).append(a)
        win_acts=sum(len(byg.get(e['game'],[])) for e in wins); all_acts=len(acts)
        clicks=sum(a.get('clicks',0) for a in acts); clicks_win=sum(sum(x.get('clicks',0) for x in byg.get(e['game'],[])) for e in wins)
        solve=sum(a.get('solve_s',0) or 0 for a in acts); wait=sum(a.get('wait_s',0) for a in acts); ck=sum(a.get('click_s',0) for a in acts)
        risk=sum(e.get('risky',0) for e in ends); fb=sum(e.get('fallback',0) for e in ends); sc=sum(e.get('safe_clicks',0) for e in ends)
        out[lvl]={'n':len(ends),'wins':len(wins),'losses':len(losses),'errors':len(errs),'winrate':round(100*len(wins)/len(ends),1) if ends else None,'ci95':wilson(len(wins),len(ends)),
            'duration_sum_all':round(sum(all_t),2),'duration_mean_win':round(statistics.mean(ds),3) if ds else None,'duration_median_win':round(statistics.median(ds),3) if ds else None,'duration_min_win':min(ds) if ds else None,'duration_max_win':max(ds) if ds else None,
            'first_target_mean_win':round(statistics.mean(fs),3) if fs else None,'first_target_median_win':round(statistics.median(fs),3) if fs else None,'first_target_min_win':min(fs) if fs else None,
            't_per_win':round(sum(all_t)/len(wins),2) if wins else None,
            'actions_mean_win':round(win_acts/len(wins),1) if wins else None,'actions_all':all_acts,'clicks_all':clicks,'clicks_mean_win':round(clicks_win/len(wins),1) if wins else None,
            'risky':risk,'fallback':fb,'safe_clicks':sc,'solve_s_sum':round(solve,2),'wait_s_sum':round(wait,2),'click_dispatch_s_sum':round(ck,2),
            'wins_le_record_duration_s':sum(1 for d in ds if d<=RECORDS[lvl]['s']),'wins_le_record_first_target_s':sum(1 for f in fs if f<=RECORDS[lvl]['s']),
            'game_durations':all_t,'win_durations':ds,'win_first':fs,'record':RECORDS[lvl],
            'games':[{'game':e['game'],'index':e.get('level_index'),'result':e['result'],'duration_s':e['duration_s'],'first_target_s':e.get('duration_first_target_s'),'actions':e.get('actions'),'risky':e.get('risky'),'fallback':e.get('fallback'),'opened':e.get('final_opened'),'adjudicated':bool(e.get('adjudicated'))} for e in sorted(ends,key=lambda z:z['game'])]}
    tot={'n':sum(out[l]['n'] for l in out),'wins':sum(out[l]['wins'] for l in out),'losses':sum(out[l]['losses'] for l in out),'errors':sum(out[l]['errors'] for l in out)}
    if tot['n']:
        tot['winrate']=round(100*tot['wins']/tot['n'],1); tot['ci95']=wilson(tot['wins'],tot['n']); tot['duration_sum_all']=round(sum(out[l]['duration_sum_all'] for l in out),2); tot['t_per_win']=round(tot['duration_sum_all']/tot['wins'],2) if tot['wins'] else None
    out['total']=tot
    return out
def v5_reference():
    base=HERE.parent/'Minesweep_AI_v5'; out={}
    for lvl,dirs in {'beginner':['official_beginner'],'intermediate':['official_intermediate','official_intermediate_cont'],'expert':['official_expert']}.items():
        ev=[]
        for dd in dirs:
            p=base/dd/'events.jsonl'
            if p.exists(): ev+= [json.loads(l) for l in open(p,encoding='utf-8') if l.strip()]
        ends=[e for e in ev if e['type']=='game_end']; wins=[e for e in ends if e['result']=='win']; ds=[e['duration_s'] for e in wins]
        out[lvl]={'wins':len(wins),'n':len(wins)+(1 if lvl=='expert' and False else 0),'duration_mean_win':round(statistics.mean(ds),3) if ds else None,'duration_sum_win':round(sum(ds),2),'duration_min_win':min(ds) if ds else None,'duration_median_win':round(statistics.median(ds),3) if ds else None,'durations':ds,'raw_ends':len(ends)}
    return out
def main():
    o=summarize_official(); v5=v5_reference(); res={'generated':time.strftime('%Y-%m-%d %H:%M:%S'),'official_v6':o,'v5_reference':v5,'records':RECORDS}
    # speed ratios by level for wins
    for l in LEVELS:
        if l in o and o[l]['duration_mean_win'] and v5[l]['duration_mean_win']:
            res.setdefault('speedup_vs_v5_winmean',{})[l]=round(v5[l]['duration_mean_win']/o[l]['duration_mean_win'],2)
    json.dump(res,open(A/'v6_metrics.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
    # csv
    lines=['level,game,index,result,duration_s,first_target_s,actions,risky,fallback,final_opened']
    for l in LEVELS:
        if l in o:
            for g in o[l]['games']: lines.append(','.join(str(g.get(k,'')) for k in ['level','game','index','result','duration_s','first_target_s','actions','risky','fallback','opened']).replace('level,','',0) if False else ','.join([l]+[str(g.get(k,'')) for k in ['game','index','result','duration_s','first_target_s','actions','risky','fallback','opened']]))
    Path(A/'official_games.csv').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    for l in LEVELS:
        if l in o:
            x=o[l]; print(l,x['wins'],'/',x['n'],x['winrate'],'CI',x['ci95'],'winmean',x['duration_mean_win'],'median',x['duration_median_win'],'min',x['duration_min_win'],'firstmean',x['first_target_mean_win'],'firstmin',x['first_target_min_win'],'t/win',x['t_per_win'],'actions',x['actions_mean_win'],'clicks',x['clicks_mean_win'],'risky',x['risky'],'fb',x['fallback'],'le record',x['wins_le_record_duration_s'],x['wins_le_record_first_target_s'])
    print('TOTAL',o['total']); print('V5',v5); print('SPEEDUP',res.get('speedup_vs_v5_winmean'))
if __name__=='__main__': main()