import ast,collections,difflib,hashlib,json,pathlib,re,subprocess
ROOT=pathlib.Path('D:/AQ');OUT=pathlib.Path(__file__).resolve().parent
previous=json.loads((OUT.parent/'manifest-start.json').read_text(encoding='utf-8-sig'))
known={r['Path']:r for r in previous}
rows=[];excluded=[]
for p in sorted((ROOT/'mlops/runs').rglob('*')):
    if not p.is_file():continue
    rel=p.relative_to(ROOT).as_posix();parts=p.relative_to(ROOT).parts
    snap=next((i for i,x in enumerate(parts) if re.fullmatch(r'source[-_]*snapshot',x,re.I)),None)
    source=p.suffix.lower() in ('.py','.bat','.cpp','.cc','.c','.h','.hpp','.snapshot')
    target=None;kind=None
    if source and snap is not None:target='/'.join(parts[snap+1:]);kind='source-snapshot'
    elif source and 'baseline' in parts:
        target='/'.join(parts[parts.index('baseline')+1:]);kind='baseline'
        if target.endswith('.snapshot'):target=target[:-9]
    elif source and '/mlops/scripts/' in rel:
        target='mlops/scripts/'+rel.rsplit('/mlops/scripts/',1)[1];kind='copied-training-source'
    elif source and '/esp/include/' in rel:
        target='esp/include/'+rel.rsplit('/esp/include/',1)[1];kind='historical-generated-header'
    elif source:excluded.append({'path':rel,'owner':'tests agent: other run/experiment sources'});continue
    else:continue
    b=p.read_bytes();text=b.decode('utf-8-sig');cp=ROOT/target
    cb=cp.read_bytes() if cp.exists() else None
    item={'path':rel,'kind':kind,'sha256':hashlib.sha256(b).hexdigest(),'lines':len(text.splitlines()),'bytes':len(b),'current_path':target,'current_exists':cp.exists(),'current_sha256':hashlib.sha256(cb).hexdigest() if cb is not None else None,'current_lines':len(cb.decode('utf-8-sig').splitlines()) if cb is not None else None,'identical_to_current':b==cb,'current_read_by_this_lane':target in known and known[target]['SHA256'].lower()==hashlib.sha256(cb).hexdigest()}
    rows.append(item)
    dest=OUT/'source-copies'/rel;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(b)
unique={}
for r in rows:
    if r['sha256'] not in unique:unique[r['sha256']]=r
    r['content_representative']=unique[r['sha256']]['path']
for r in unique.values():
    if not r['current_exists']:continue
    a=(ROOT/r['path']).read_text(encoding='utf-8-sig').splitlines();b=(ROOT/r['current_path']).read_text(encoding='utf-8-sig').splitlines()
    matcher=difflib.SequenceMatcher(a=a,b=b,autojunk=False)
    r['line_equivalence']=[{'operation':tag,'historical':[i+1,j],'current':[k+1,l]} for tag,i,j,k,l in matcher.get_opcodes()]
    dif='\n'.join(difflib.unified_diff(b,a,fromfile=r['current_path'],tofile=r['path'],n=12))+'\n'
    dd=OUT/'diffs'/f"{r['sha256'][:16]}.diff";dd.parent.mkdir(exist_ok=True);dd.write_text(dif,encoding='utf-8')
    r['diff_file']=dd.relative_to(OUT).as_posix()
(OUT/'manifest-start.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
(OUT/'unique-comparisons.json').write_text(json.dumps(list(unique.values()),indent=2)+'\n',encoding='utf-8')
(OUT/'other-run-source-handoff.json').write_text(json.dumps(excluded,indent=2)+'\n',encoding='utf-8')
(OUT/'git-status-start.txt').write_text(subprocess.run(['git','status','--porcelain=v1'],cwd=ROOT,check=True,capture_output=True,text=True).stdout,encoding='utf-8')
print(json.dumps({'files':len(rows),'lines':sum(r['lines'] for r in rows),'unique_contents':len(unique),'identical_to_current':sum(r['identical_to_current'] for r in rows),'unique_changed':sum(not r['identical_to_current'] for r in unique.values()),'other_run_sources_for_tests':len(excluded)},indent=2))
for i,r in enumerate(unique.values(),1):print(f"{i:02} {r['sha256'][:12]} {'SAME' if r['identical_to_current'] else 'DIFF'} {r['lines']:4} {r['current_path']} ({sum(x['sha256']==r['sha256'] for x in rows)} copies)" )
