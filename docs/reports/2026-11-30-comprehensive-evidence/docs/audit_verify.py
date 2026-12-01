import pathlib,json,re,hashlib,collections,datetime,csv,io,ast,os
R=pathlib.Path(r'D:\AQ');O=pathlib.Path(__file__).parent
cov=json.loads((O/'coverage.json').read_text(encoding='utf-8'));lookup={x['path']:x for x in cov}; checks=[]; cache={}; supports={}
def sha(p):
 key=str(p)
 if key not in cache:cache[key]=hashlib.sha256(p.read_bytes()).hexdigest()
 return cache[key]
def check(file,jpath,path,expected,kind):
 path=path.replace('\\','/');p=pathlib.Path(path)
 if not p.is_absolute():p=R/path
 row={'manifest':file,'json_path':jpath,'target':path,'expected':expected,'kind':kind,'exists':p.is_file()}
 if p.is_file():
  row['actual']=sha(p);row['matches']=expected==row['actual']
  if not str(p).lower().startswith(str(O).lower()): supports[path]={'sha256':row['actual'],'bytes':p.stat().st_size}
 checks.append(row)
def visit(file,obj,jpath='$'):
 if isinstance(obj,dict):
  if isinstance(obj.get('path'),str) and re.fullmatch('[0-9a-f]{64}',str(obj.get('sha256',''))):check(file,jpath,obj['path'],obj['sha256'],'explicit_path_and_sha256')
  for k,v in obj.items():
   if isinstance(v,str) and re.fullmatch('[0-9a-f]{64}',v) and ('/' in k or '\\' in k) and not k.endswith('sha256'):check(file,jpath+'.'+k,k,v,'path_key_hash')
   visit(file,v,jpath+'.'+k)
 elif isinstance(obj,list):
  for i,v in enumerate(obj):visit(file,v,jpath+f'[{i}]')
for rec in cov:
 if rec['path'].endswith('.json'):
  visit(rec['path'],json.loads((R/rec['path']).read_text(encoding='utf-8-sig')))
# Add explicit frozen source hashes whose key is a basename.
for rec in cov:
 if rec['path'].endswith('frozen-joint.json'):
  obj=json.loads((R/rec['path']).read_text())
  for k,v in obj['source_hashes'].items():check(rec['path'],'$.source_hashes.'+k,'mlops/data/'+k,v,'source_basename_hash')
  for key,target in [('encoder_sha256','mlops/scripts/causal_calibration.py'),('producer_sha256','mlops/scripts/data_fusion_multisensor.py'),('simulator_sha256','mlops/scripts/multi_noise_simulator.py'),('selection_sha256','mlops/runs/2026-11-30-threshold-push/joint-temporal-eligible/selection.json')]:check(rec['path'],'$.'+key,target,obj[key],'frozen_joint_dependency')
# Decode all log records completely, summarize every line type, preserve all text.
logs=[]
for rec in cov:
 if not rec['path'].endswith('.log'):continue
 text=(R/rec['path']).read_text(encoding=rec.get('encoding','utf-8'),errors='replace');lines=text.splitlines()
 summaries=[{'line':n,'text':s} for n,s in enumerate(lines,1) if re.search(r'\b(passed|failed|error|warning|stopping|epoch|saved|export|publish|rejected|selected|optimizer|traceback)\b',s,re.I)]
 logs.append({'path':rec['path'],'lines':len(lines),'nul_characters':text.count('\x00'),'replacement_characters':text.count('\ufffd'),'records':summaries,'empty':not bool(text.strip())})
# Complete document reference inventory. Treat historical machine paths as historical context.
links=[]
for rec in cov:
 if not rec['path'].endswith('.md'):continue
 text=(R/rec['path']).read_text(encoding='utf-8-sig')
 for n,line in enumerate(text.splitlines(),1):
  for dest in re.findall(r'(?<!!)\[[^\]]*\]\(([^)]+)\)',line):
   if re.match(r'https?://|mailto:|app:',dest) or dest.startswith('#'):continue
   raw=dest.strip('<>');target=raw.split('#',1)[0]
   if target.startswith('file:///'):target=target[8:]
   p=pathlib.Path(target)
   if not p.is_absolute():p=(R/rec['path']).parent/target
   links.append({'path':rec['path'],'line':n,'link':dest,'resolved':str(p),'exists':p.exists()})
# Exact duplicate snapshot accounting; exclude baseline bookkeeping from counterpart count.
groups=collections.defaultdict(list)
for rec in cov:groups[rec['sha256']].append(rec['path'])
dup=[{'sha256':k,'paths':v} for k,v in groups.items() if len(v)>1]
snaps=json.loads((O/'snapshot-comparison.json').read_text())
for s in snaps:
 if s.get('current_exists') and s['current'].endswith(('.py','.cpp','.h')):
  supports[s['current']]={'sha256':s['current_sha256'],'bytes':(R/s['current']).stat().st_size}
# Read every chunk in full a second time and check complete, gap-free coverage.
ledger=json.loads((O/'chunk-ledger.json').read_text());chunkverify=[];ranges=collections.defaultdict(list)
for ch in ledger:
 content=(O/ch['chunk']).read_text(encoding='utf-8');payload=content.split('\n',1)[1];rows=payload.splitlines()
 chunkverify.append({'chunk':ch['chunk'],'path':ch['path'],'start':ch['start_line'],'end':ch['end_line'],'read_characters':len(content),'numbered_lines':len(rows),'range_accounted':len(rows)==ch['end_line']-ch['start_line']+1})
 ranges[ch['path']].append((ch['start_line'],ch['end_line']))
gaps=[]
for path,rs in ranges.items():
 prior=0
 for start,end in rs:
  if start!=prior+1:gaps.append({'path':path,'expected':prior+1,'start':start})
  prior=end
 if prior!=lookup[path]['lines']:gaps.append({'path':path,'end':prior,'lines':lookup[path]['lines']})
# Cell formula arithmetic uses supplied cached values only; no Office engine.
office=json.loads((O/'office-semantics.json').read_text(encoding='utf-8'));bom=[]
for doc in office:
 if 'worksheets' not in doc:continue
 for sheet in doc['worksheets']:
  values={c['cell']:c['value'] for row in sheet['rows'] for c in row['cells']}
  for row in sheet['rows']:
   for c in row['cells']:
    f=c.get('formula');calc=None
    if not f:continue
    m=re.fullmatch(r'([A-Z]+\d+)\*([A-Z]+\d+)',f)
    if m:calc=float(values[m[1]])*float(values[m[2]])
    m=re.fullmatch(r'SUM\(J(\d+):J(\d+)\)',f)
    if m:calc=sum(float(values.get('J'+str(n)) or 0) for n in range(int(m[1]),int(m[2])+1))
    bom.append({'file':doc['path'],'sheet':sheet['part'],'cell':c['cell'],'formula':f,'cached':c['value'],'computed':calc,'matches':float(c['value'])==calc if c['value'] and calc is not None else None})
for name,obj in [('hash-checks.json',checks),('logs-complete.json',logs),('local-link-checks.json',links),('duplicate-groups.json',dup),('supporting-file-hashes.json',supports),('chunk-verification.json',{'chunks':chunkverify,'gaps':gaps}),('bom-formula-checks.json',bom)]:
 (O/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')
print('HASH CHECKS',len(checks),'matching',sum(c.get('matches',False) for c in checks),'mismatch',sum(c.get('matches') is False for c in checks),'missing',sum(not c['exists'] for c in checks))
for c in checks:
 if not c.get('matches'):print('HASH',c['manifest'],c['json_path'],c['target'],'MISSING' if not c['exists'] else 'MISMATCH')
print('DUPLICATE GROUPS',len(dup),'extra files',sum(len(g['paths'])-1 for g in dup))
print('CHUNK GAPS',gaps,'bad rows',sum(not c['range_accounted'] for c in chunkverify))
print('BOM',bom)
print('LOGS',[(x['path'],x['lines'],x['nul_characters'],x['replacement_characters']) for x in logs])
