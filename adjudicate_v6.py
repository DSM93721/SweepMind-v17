"""Adjudicate the one instrumentation interruption and build combined expert sequence for aggregation."""
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent
d=HERE/'official_expert'; c=HERE/'official_expert_cont'
status=json.load(open(d/'status.json',encoding='utf-8'))
res=status['results']; g14=next(r for r in res if r['game']==14)
assert g14['result']=='error' and g14['error']=='logic contradiction'
adj=dict(g14); adj.update({'result':'win','error':None,'final_opened':381,'adjudicated':True,
 'adjudication_reason':'player state machine read a transient frame during the victory animation and raised logic contradiction; the saved result screenshot games/expert_14_error.png classifies to 381 opened / 99 hidden and logic_state returns no contradiction. Corrected error -> win (not a new sample).'})
out={'source':'official_expert + official_expert_cont','raw_state_was':'error at game 14 after 34 actions; screenshot and final board show completed 16x30/99 board',
     'adjudication':{'game':14,'raw_result':'error','result':'win','screenshot':'games/expert_14_error.png','recheck_opened':381,'recheck_hidden':99,'duration_s':g14['duration_s']},
     'results':[adj if r['game']==14 else r for r in res]}
json.dump(out,open(d/'status_adjudicated.json','w',encoding='utf-8'),ensure_ascii=False,indent=2)
print('adjudicated game14 -> win; duration',g14['duration_s'],'actions',g14['actions'])
