import sys, pathlib, hashlib, json, datetime
ROOT=pathlib.Path('D:/AQ')
OUT=pathlib.Path(__file__).parent
for spec in sys.argv[1:]:
    path, span=spec.rsplit(':',1)
    a,b=map(int,span.split('-'))
    raw=(ROOT/path).read_bytes()
    lines=raw.decode('utf-8-sig').splitlines()
    assert 1 <= a <= b <= len(lines), (path,a,b,len(lines))
    print(f'FILE {path} LINES {a}-{b} of {len(lines)} SHA256 {hashlib.sha256(raw).hexdigest()}')
    chunk='\n'.join(f'{i}: {lines[i-1]}' for i in range(a,b+1))
    print(chunk)
    with (OUT/'read-coverage.jsonl').open('a',encoding='utf-8') as f:
        f.write(json.dumps(dict(path=path,start=a,end=b,lines=len(lines),sha256=hashlib.sha256(raw).hexdigest()))+'\n')
    with (OUT/'source-readthrough.txt').open('a',encoding='utf-8') as f:
        f.write(f'FILE {path} LINES {a}-{b}\n'+chunk+'\n')
