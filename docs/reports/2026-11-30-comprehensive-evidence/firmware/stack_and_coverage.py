from pathlib import Path
import subprocess,json
out=Path(__file__).parent
cmd=['C:/msys64/ucrt64/bin/g++.exe','-std=c++17','-O3','-fstack-usage',str(out/'probes/stack_canary.cpp'),'-o',str(out/'probes/stack_canary.exe')]
p=subprocess.run(cmd,cwd=out/'probes',capture_output=True,text=True); (out/'probe-stack-build.log').write_text(p.stdout+p.stderr,encoding='utf-8')
results=[dict(tag='probe-stack-build',command=cmd,cwd=str(out/'probes'),returncode=p.returncode)]
if p.returncode==0:
    cmd=[str(out/'probes/stack_canary.exe')]; p=subprocess.run(cmd,capture_output=True,text=True); print(p.stdout)
    (out/'probe-stack-run.log').write_text(p.stdout+p.stderr,encoding='utf-8');results.append(dict(tag='probe-stack-run',command=cmd,returncode=p.returncode))
(out/'stack-probe-results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
reads=[json.loads(x) for x in (out/'read-coverage.jsonl').read_text(encoding='utf-8').splitlines()]
manifest=json.loads((out/'manifest-initial.json').read_text(encoding='utf-8-sig'))
for f in manifest:
    indices=set()
    for r in reads:
        if r['path'].lower()==f['path'].lower():
            assert r['sha256'].upper()==f['sha256'];indices.update(range(r['start'],r['end']+1))
    f['read_lines']=len(indices);f['read_complete']=len(indices)==f['lines'];assert f['read_complete'],f
(out/'coverage.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
print('FILES',len(manifest),'LINES',sum(f['lines'] for f in manifest),'ALL FULLY READ',all(f['read_complete'] for f in manifest))
