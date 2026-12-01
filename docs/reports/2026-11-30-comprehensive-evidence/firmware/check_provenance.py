from pathlib import Path
import json,hashlib,subprocess
out=Path(__file__).parent;root=Path('D:/AQ')
manifest=json.loads((out/'coverage.json').read_text(encoding='utf-8'))
changed=[]
for f in manifest:
    sha=hashlib.sha256((root/f['path']).read_bytes()).hexdigest().upper()
    if sha!=f['sha256']:changed.append(dict(path=f['path'],before=f['sha256'],after=sha))
print('disk changes since audit snapshot',changed)
for name,cmd in [('git-head-final',['git','rev-parse','HEAD']),('git-status-final',['git','status','--short']),('git-esp-diff',['git','diff','--no-ext-diff','--','esp']),('git-esp-staged-diff',['git','diff','--cached','--no-ext-diff','--','esp'])]:
    p=subprocess.run(cmd,cwd=root,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (out/(name+'.txt')).write_text(p.stdout.decode('utf-8',errors='replace'),encoding='utf-8')
(out/'disk-recheck.json').write_text(json.dumps(dict(changed_owned_files=changed,all_owned_hashes_unchanged=not changed),indent=2),encoding='utf-8')
results=json.loads((out/'test-results.json').read_text(encoding='utf-8'))
print('native:',[(r['tag'],r['returncode']) for r in results if r['tag'].endswith('-run')])
contracts=[r for r in results if r['tag'].startswith('contracts-') and not r['tag'].endswith('-build')]
print('contract cases',len(contracts),'pass',sum(r['returncode']==0 for r in contracts))
