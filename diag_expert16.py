import json
s=json.load(open('official_v8_expert/status.json',encoding='utf-8')); rr=s['results']; print('n',len(rr),[(r['level_index'],r['result'],r['duration_s'],r.get('error')) for r in rr]); print('last keys',rr[-1])
ev=[json.loads(x) for x in open('official_v8_expert/events.jsonl',encoding='utf-8').read().splitlines()]
for e in ev[-12:]:
 print(e['type'],{k:v for k,v in e.items() if k not in ('trace','iso','epoch','mono')})