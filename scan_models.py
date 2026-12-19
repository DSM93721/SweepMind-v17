from pathlib import Path
import hashlib,collections,json
root=Path('..')
all=npz=list(root.rglob('*.npz'))
w=[p for p in all if any(k in p.name.lower() for k in ('weight','calibrator'))]
bysha=collections.defaultdict(list)
for p in w: bysha[hashlib.sha256(p.read_bytes()).hexdigest()].append(str(p))
out={'total_npz':len(all),'model_like_copies':len(w),'unique_model_sha':len(bysha),'models':[]}
for sha,ps in sorted(bysha.items(),key=lambda kv:kv[1][0]):
  p=Path(ps[0]); out['models'].append({'sha256':sha,'bytes':p.stat().st_size,'primary':str(p),'copies':len(ps),'names':sorted(set(Path(x).name for x in ps))})
Path('report_assets/history_model_inventory.json').write_text(json.dumps(out,ensure_ascii=False,indent=1),encoding='utf-8')
print('total_npz',len(all),'model_like_copies',len(w),'unique_sha',len(bysha))
for m in out['models']: print(m['copies'],m['bytes'],Path(m['primary']).name,m['sha256'][:12],'|',m['primary'])