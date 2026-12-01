"""Recheck owned-file hashes, full-read ranges, and syntax without writes to AQ."""
import ast, collections, datetime, hashlib, json, pathlib, subprocess
ROOT=pathlib.Path('D:/AQ')
OUT=pathlib.Path(__file__).resolve().parent
start=json.loads((OUT/'manifest-start.json').read_text(encoding='utf-8-sig'))
end=[]
for old in start:
    p=ROOT/old['Path'];data=p.read_bytes()
    end.append({'Path':old['Path'],'SHA256':hashlib.sha256(data).hexdigest().upper(),'Lines':len(data.decode('utf-8-sig').splitlines()),'Bytes':len(data)})
owned={p.relative_to(ROOT).as_posix() for p in (ROOT/'mlops/scripts').rglob('*') if p.is_file() and p.suffix.lower() in ('.py','.bat')}
owned|={p.relative_to(ROOT).as_posix() for p in (ROOT/'mlops/data').glob('*.py')}
owned|={'mlops/README.md','mlops/requirements-experiments.txt'}
ranges=collections.defaultdict(set)
for line in (OUT/'read-coverage.jsonl').read_text(encoding='utf-8').splitlines():
    entry=json.loads(line);ranges[entry['path']].update(range(entry['start'],entry['end']+1))
coverage=[];syntax=[]
for old,new in zip(start,end):
    path=old['Path']
    missing=sorted(set(range(1,old['Lines']+1))-ranges[path])
    coverage.append({'path':path,'lines':old['Lines'],'all_lines_read':not missing,'missing_lines':missing,'hash_unchanged':old['SHA256']==new['SHA256']})
    if path.endswith('.py'):
        ast.parse((ROOT/path).read_text(encoding='utf-8-sig'),filename=path);syntax.append(path)
status=subprocess.run(['git','status','--porcelain=v1'],cwd=ROOT,text=True,capture_output=True,check=True).stdout
(OUT/'git-status-end.txt').write_text(status,encoding='utf-8')
head=subprocess.run(['git','rev-parse','HEAD'],cwd=ROOT,text=True,capture_output=True,check=True).stdout.strip()
summary={'checked_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'root':str(ROOT),'head':head,'owned_files':len(start),'owned_lines':sum(x['Lines'] for x in start),'python_parse_count':len(syntax),'all_owned_paths_accounted_for':owned=={x['Path'] for x in start},'new_owned_files':sorted(owned-{x['Path'] for x in start}),'removed_owned_files':sorted({x['Path'] for x in start}-owned),'all_lines_read':all(x['all_lines_read'] for x in coverage),'all_owned_hashes_unchanged':all(x['hash_unchanged'] for x in coverage),'git_porcelain_unchanged':status==(OUT/'git-status-start.txt').read_text(encoding='utf-8-sig'),'coverage':coverage,'parsed_python_files':syntax}
(OUT/'manifest-end.json').write_text(json.dumps(end,indent=2)+'\n',encoding='utf-8')
(OUT/'coverage-verification.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in summary.items() if k not in ('coverage','parsed_python_files')},indent=2))
