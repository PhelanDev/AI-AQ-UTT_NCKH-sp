import json,pathlib,sys
ROOT=pathlib.Path('D:/AQ');OUT=pathlib.Path(__file__).resolve().parent
for spec in sys.argv[1:]:
    ptext,rr=spec.rsplit('@',1);start,end=map(int,rr.split(':'))
    if ptext.startswith('HIST:'):
        entries=json.loads((OUT/'unique-comparisons.json').read_text());ptext=next(e['path'] for e in entries if e['sha256'].startswith(ptext[5:]))
    p=(OUT/ptext[5:]) if ptext.startswith('TEMP:') else ROOT/ptext
    if not p.exists() and ptext.startswith('TEMP:diffs/'):
        p=next((OUT/'diffs').glob(p.stem[:12]+'*.diff'));ptext='TEMP:'+p.relative_to(OUT).as_posix()
    lines=p.read_text(encoding='utf-8-sig').splitlines();end=min(end,len(lines))
    print(f'FILE {ptext} [{start}:{end}] total={len(lines)}')
    for i in range(start-1,end):print(f'{i+1:4}: {lines[i]}')
    with (OUT/'explicit-reads.jsonl').open('a',encoding='utf-8') as handle:handle.write(json.dumps({'file':ptext,'start':start,'end':end,'total_lines':len(lines)})+'\n')


