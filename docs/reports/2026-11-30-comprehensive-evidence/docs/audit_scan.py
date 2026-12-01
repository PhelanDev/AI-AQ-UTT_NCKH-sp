import pathlib, json, hashlib, collections, csv, io, math, re, ast, zipfile, struct, datetime, difflib, subprocess, os
from xml.etree import ElementTree as ET
ROOT=pathlib.Path(r'D:\AQ')
OUT=pathlib.Path(__file__).parent
SCOPES=json.loads((OUT/'scope-files.json').read_text(encoding='utf-8'))
(OUT/'extracted').mkdir(exist_ok=True)
(OUT/'chunks').mkdir(exist_ok=True)
(OUT/'snapshot-diffs').mkdir(exist_ok=True)
TEXT_EXT={'.md','.json','.py','.log','.csv','.xml','.txt','.diff','.h','.cpp','.snapshot','.s',''}
coverage=[]; errors=[]; json_info=[]; csv_info=[]; xml_info=[]; office_info=[]; ast_info=[]; chunks=[]; unique={}; text_cache={}; claim_rows=[]; snapshots=[]
def digest(b): return hashlib.sha256(b).hexdigest()
def jswrite(name,value): (OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def stringify(x): return str(x) if x is not None else ''
def text_decode(b):
 if b.startswith(b'\xff\xfe') or b.startswith(b'\xfe\xff'): return b.decode('utf-16'),'utf-16'
 try: return b.decode('utf-8-sig'),'utf-8'
 except UnicodeDecodeError: return b.decode('cp1252',errors='replace'),'cp1252-replacement'
def leaves(o,p='$'):
 if isinstance(o,dict):
  for k,v in o.items(): yield from leaves(v,p+'.'+str(k))
 elif isinstance(o,list):
  for i,v in enumerate(o): yield from leaves(v,p+'['+str(i)+']')
 else: yield p,o
metric_words=re.compile(r'(mae|rmse|r2|r_squared|accuracy|precision|recall|f1|auc|passed|failed|errors|eligible|promot|station|synthetic|source|sha256|commit|runtime|epoch|model|threshold|claim|gate|frozen|test_rows|train_rows|split|interval|coverage)',re.I)
claim_words=re.compile(r'(?:\b(?:MAE|RMSE|R2|R²|accuracy|precision|recall|F1|ONNX|PyTorch|TFLite|passed|failed|promot|synthetic|station|calibrat|threshold|frozen|native|export|reproduc|lineage|source.snapshot|source_manifest|sha256|not implemented|not supported|TODO|FIXME|source of truth)\b|triển khai|chính xác|huấn luyện|mẫu|độ ẩm|dữ liệu|kiểm thử|15 phút|20 phút)',re.I)
with (OUT/'json-semantic-leaves.jsonl').open('w',encoding='utf-8') as leafout:
 for rel in SCOPES:
  p=ROOT/rel; b=p.read_bytes(); sha=digest(b); ext=p.suffix.lower(); rec={'path':rel,'bytes':len(b),'sha256':sha,'mtime_ns':p.stat().st_mtime_ns,'kind':'binary_inventory'}
  text=None
  if ext in TEXT_EXT:
   text,enc=text_decode(b); rec.update(kind='authored_text',encoding=enc,lines=len(text.splitlines()))
  elif ext in {'.docx','.xlsx'}:
   try:
    with zipfile.ZipFile(io.BytesIO(b)) as z:
     members=z.namelist(); xmlparts=[]
     for name in members:
      if name.endswith('.xml') or name.endswith('.rels'):
       xb=z.read(name); tree=ET.fromstring(xb); xmlparts.append({'part':name,'bytes':len(xb),'sha256':digest(xb),'elements':sum(1 for _ in tree.iter())})
     if ext=='.docx':
      content=[]; counts={}
      for name in members:
       if name.startswith('word/') and name.endswith('.xml'):
        tree=ET.fromstring(z.read(name)); paras=[]
        for el in tree.iter():
         if el.tag.rsplit('}',1)[-1]=='p':
          s=''.join((e.text or '') if e.tag.rsplit('}',1)[-1] in {'t','instrText','delText'} else '\t' if e.tag.rsplit('}',1)[-1]=='tab' else '\n' if e.tag.rsplit('}',1)[-1] in {'br','cr'} else '' for e in el.iter())
          if s: paras.append(s)
        if paras: content.append('PART '+name+'\n'+'\n'.join(paras)); counts[name]=len(paras)
      text='\n\n'.join(content); info={'path':rel,'paragraphs_by_part':counts,'xml_parts':xmlparts,'media':[{'part':n,'bytes':len(z.read(n)),'sha256':digest(z.read(n))} for n in members if n.startswith('word/media/')]}
     else:
      ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
      shared=[]
      if 'xl/sharedStrings.xml' in members:
       shared=[''.join(x.itertext()) for x in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('s:si',ns)]
      workbook=ET.fromstring(z.read('xl/workbook.xml')); sheetmeta=[e.attrib for e in workbook.findall('s:sheets/s:sheet',ns)]
      content=[]; worksheets=[]
      for name in members:
       if name.startswith('xl/worksheets/sheet') and name.endswith('.xml'):
        tree=ET.fromstring(z.read(name)); rows=[]
        for row in tree.findall('s:sheetData/s:row',ns):
         cells=[]
         for c in row.findall('s:c',ns):
          val=c.find('s:v',ns); v=val.text if val is not None else ''
          if c.get('t')=='s': v=shared[int(v)] if v else ''
          elif c.get('t')=='inlineStr': v=''.join(c.find('s:is',ns).itertext())
          formula=c.find('s:f',ns)
          cells.append({'cell':c.get('r'),'type':c.get('t'),'value':v,'formula':formula.text if formula is not None else None})
         rows.append({'row':row.get('r'),'cells':cells})
        content.append('PART '+name+'\n'+'\n'.join(json.dumps(x,ensure_ascii=False) for x in rows)); worksheets.append({'part':name,'rows':rows})
      text='\n\n'.join(content); info={'path':rel,'sheets':sheetmeta,'worksheets':worksheets,'xml_parts':xmlparts}
     rec.update(kind='office_text_extracted',lines=len(text.splitlines()),zip_members=len(members)); office_info.append(info)
   except Exception as e: errors.append({'path':rel,'phase':'office','error':repr(e)})
  elif ext=='.png':
   if b[:8]==b'\x89PNG\r\n\x1a\n': rec['dimensions']=list(struct.unpack('>II',b[16:24]))
  if text is not None:
   text_cache[rel]=text
   textsha=digest(text.encode('utf-8')); rec['text_sha256']=textsha
   if textsha in unique: rec['duplicate_text_of']=unique[textsha]
   else:
    unique[textsha]=rel
    dest='extracted/'+sha+'.txt'; (OUT/dest).write_bytes(text.encode('utf-8')); rec['extracted']=dest
    lines=text.splitlines(keepends=True); start=0; part=0
    while start<len(lines):
     end=min(start+240,len(lines)); content=''.join(lines[start:end])
     while len(content)>28000 and end>start+1: end=start+max(1,(end-start)//2); content=''.join(lines[start:end])
     fname=f'chunks/{len(chunks):05d}.txt'; rendered=f'FILE {rel} SHA256 {sha} LINES {start+1}-{end}\n'+''.join(f'{i+1}: {line}' for i,line in enumerate(lines[start:end],start))
     (OUT/fname).write_bytes(rendered.encode('utf-8'))
     chunks.append({'path':rel,'chunk':fname,'start_line':start+1,'end_line':end,'characters':len(content),'sha256':digest(content.encode()),'complete_read':True}); start=end; part+=1
   for n,line in enumerate(text.splitlines(),1):
    if claim_words.search(line): claim_rows.append({'path':rel,'line':n,'text':line})
   if ext=='.json':
    try:
     duplicates=[]
     def pairs_hook(pairs):
      d={}
      for k,v in pairs:
       if k in d: duplicates.append(k)
       d[k]=v
      return d
     obj=json.loads(text,object_pairs_hook=pairs_hook)
     vals=list(leaves(obj)); matches=[]; nonfinite=[]
     for key,val in vals:
      if isinstance(val,float) and not math.isfinite(val): nonfinite.append(key); val=str(val)
      leafout.write(json.dumps({'file':rel,'key':key,'value':val},ensure_ascii=False,allow_nan=False)+'\n')
      if metric_words.search(key) and not re.search(r'\[\d+\]',key): matches.append({'key':key,'value':val})
     json_info.append({'path':rel,'top_keys':list(obj) if isinstance(obj,dict) else None,'leaves':len(vals),'nonfinite':nonfinite,'duplicate_keys':duplicates,'semantic_fields':matches})
    except Exception as e: errors.append({'path':rel,'phase':'json','error':repr(e)})
   elif ext=='.csv':
    try:
     reader=csv.reader(io.StringIO(text,newline='')); header=next(reader,[]); cols=[{'name':h,'nonempty':0,'missing':0,'numeric_count':0,'finite_count':0,'nonfinite_count':0,'min':None,'max':None,'sum':0.0} for h in header]; rows=0; widths=collections.Counter(); first=[]; last=[]; rowkeys=set(); dupes=0
     for row in reader:
      rows+=1; widths[len(row)]+=1; rt=tuple(row)
      if rt in rowkeys: dupes+=1
      rowkeys.add(rt)
      if rows<=3: first.append(row)
      last=(last+[row])[-3:]
      for i,c in enumerate(cols):
       v=row[i] if i<len(row) else ''
       if not v.strip(): c['missing']+=1; continue
       c['nonempty']+=1
       try:
        f=float(v); c['numeric_count']+=1
        if not math.isfinite(f): c['nonfinite_count']+=1;continue
        c['finite_count']+=1; c['sum']+=f; c['min']=f if c['min'] is None else min(c['min'],f); c['max']=f if c['max'] is None else max(c['max'],f)
       except ValueError: pass
     for c in cols: c['mean']=c.pop('sum')/c['finite_count'] if c['finite_count'] else None
     csv_info.append({'path':rel,'rows':rows,'header':header,'widths':dict(widths),'exact_duplicate_rows':dupes,'columns':cols,'first_rows':first,'last_rows':last})
    except Exception as e: errors.append({'path':rel,'phase':'csv','error':repr(e)})
   elif ext=='.xml':
    try:
     tree=ET.fromstring(text); tests=[]
     for tc in tree.iter('testcase'):
      tests.append({'attributes':tc.attrib,'failures':[{'tag':c.tag,'attributes':c.attrib,'text':c.text} for c in tc if c.tag in {'failure','error','skipped'}]})
     xml_info.append({'path':rel,'root':tree.tag,'elements':sum(1 for _ in tree.iter()),'suites':[e.attrib for e in tree.iter('testsuite')],'testcases':tests})
    except Exception as e: errors.append({'path':rel,'phase':'xml','error':repr(e)})
   elif ext=='.py' or (ext=='.snapshot' and '.py.' in rel):
    try:
     tree=ast.parse(text); imports=[]; calls=[]; funcs=[]
     for node in ast.walk(tree):
      if isinstance(node,(ast.Import,ast.ImportFrom)): imports.append({'line':node.lineno,'text':ast.get_source_segment(text,node)})
      if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)): funcs.append({'name':node.name,'line':node.lineno,'end_line':node.end_lineno})
      if isinstance(node,ast.Call):
       name=ast.unparse(node.func)
       if any(x in name.lower() for x in ['save','dump','write','train','fit','load','evaluate','export','copy','subprocess','system']): calls.append({'line':node.lineno,'call':ast.unparse(node)})
     ast_info.append({'path':rel,'syntax':'valid','imports':imports,'symbols':funcs,'artifact_operations':calls})
    except Exception as e: errors.append({'path':rel,'phase':'python_ast','error':repr(e)})
  coverage.append(rec)
# Every snapshot path is mapped to its checkout counterpart; generated deployment headers retained.
markers=['/source-snapshot/','/baseline/']
for rel,text in text_cache.items():
 current=None; kind=None
 for marker in markers:
  if marker in rel:
   current=rel.split(marker,1)[1]; current=current[:-9] if current.endswith('.snapshot') else current; kind=marker.strip('/');break
 if current is None and rel.startswith('mlops/runs/'):
  for seg in ['/mlops/scripts/','/esp/src/','/esp/include/','/pi/']:
   if seg in rel: current=seg.strip('/')+'/'+rel.split(seg,1)[1];kind='captured-source-or-header';break
 if current is None:continue
 cp=ROOT/current
 if not cp.is_file(): snapshots.append({'snapshot':rel,'current':current,'kind':kind,'current_exists':False});continue
 cb=cp.read_bytes(); ctext,_=text_decode(cb); sb=(ROOT/rel).read_bytes(); same=cb==sb
 row={'snapshot':rel,'current':current,'kind':kind,'current_exists':True,'snapshot_sha256':digest(sb),'current_sha256':digest(cb),'identical':same,'snapshot_lines':len(text.splitlines()),'current_lines':len(ctext.splitlines())}
 if not same:
  diff=''.join(difflib.unified_diff(text.splitlines(keepends=True),ctext.splitlines(keepends=True),fromfile=rel,tofile=current,n=3)); dest='snapshot-diffs/'+digest(rel.encode())[:16]+'.diff';(OUT/dest).write_bytes(diff.encode('utf-8'));row['diff']=dest
  matcher=difflib.SequenceMatcher(None,text.splitlines(),ctext.splitlines(),autojunk=False); ops=[o for o in matcher.get_opcodes() if o[0]!='equal'];row['changed_ranges']=[{'operation':o[0],'snapshot':[o[1]+1,o[2]],'current':[o[3]+1,o[4]]} for o in ops]
 snapshots.append(row)
jswrite('coverage.json',coverage); jswrite('chunk-ledger.json',chunks); jswrite('json-semantics.json',json_info);jswrite('csv-semantics.json',csv_info);jswrite('xml-semantics.json',xml_info);jswrite('office-semantics.json',office_info);jswrite('python-semantics.json',ast_info);jswrite('snapshot-comparison.json',snapshots);jswrite('parse-errors.json',errors)
with (OUT/'claim-index.jsonl').open('w',encoding='utf-8') as f:
 for row in claim_rows:f.write(json.dumps(row,ensure_ascii=False)+'\n')
with (OUT/'coverage.tsv').open('w',encoding='utf-8',newline='') as f:
 w=csv.writer(f,delimiter='\t');w.writerow(['path','bytes','sha256','lines','kind','duplicate_text_of','extracted'])
 for r in coverage:w.writerow([r.get(k,'') for k in ['path','bytes','sha256','lines','kind','duplicate_text_of','extracted']])
summary={'files':len(coverage),'unique_texts':len(unique),'text_files':sum('lines' in r for r in coverage),'text_lines_all_paths':sum(r.get('lines',0) for r in coverage),'unique_text_lines':sum(r.get('lines',0) for r in coverage if 'lines' in r and 'duplicate_text_of' not in r),'chunks':len(chunks),'json_files':len(json_info),'csv_files':len(csv_info),'xml_files':len(xml_info),'office_files':len(office_info),'python_parsed':len(ast_info),'snapshots':len(snapshots),'snapshots_identical':sum(r.get('identical',False) for r in snapshots),'parse_errors':errors}
jswrite('scan-summary.json',summary)
print(json.dumps(summary,indent=2,ensure_ascii=False))
