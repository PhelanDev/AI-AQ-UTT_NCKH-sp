from pathlib import Path
import csv, json, math, hashlib, os, zipfile, collections
root=Path.cwd(); out=Path(os.environ['TEMP'])/'aq-comprehensive-20261130-main'; reports=[]
for p in sorted((root/'mlops/data').glob('*.csv')):
 with p.open(encoding='utf-8-sig',newline='') as f:
  rd=csv.reader(f); header=next(rd); n=len(header)
  stats=[{'blank':0,'numeric':0,'nonfinite':0,'text':0,'min':None,'max':None} for _ in header]
  count=bad=0; first=last=None; ids=collections.defaultdict(set)
  for row in rd:
   count+=1
   if first is None: first=row
   last=row
   if len(row)!=n: bad+=1
   for i,v in enumerate(row[:n]):
    s=stats[i]
    if v.strip()=='': s['blank']+=1; continue
    try:
     x=float(v)
     if not math.isfinite(x): s['nonfinite']+=1; continue
     s['numeric']+=1
     s['min']=x if s['min'] is None else min(s['min'],x)
     s['max']=x if s['max'] is None else max(s['max'],x)
    except ValueError: s['text']+=1
    if any(k in header[i].lower() for k in ('station','source','device','site','domain')) and len(ids[header[i]])<10000: ids[header[i]].add(v)
 reports.append({'path':p.relative_to(root).as_posix(),'rows':count,'columns':header,'malformed_rows':bad,'stats':dict(zip(header,stats)),'ids':{k:sorted(v) for k,v in ids.items()},'first':first,'last':last})
 print(p.name,count,'rows',n,'columns','bad=',bad,flush=True)
(out/'datasets.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2),encoding='utf-8')
archive=[]
for p in (root/'mlops/data').glob('*.zip'):
 with zipfile.ZipFile(p) as z:
  archive.append({'path':p.relative_to(root).as_posix(),'invalid_member':z.testzip(),'members':z.namelist()})
(out/'archives.json').write_text(json.dumps(archive,indent=2),encoding='utf-8')
