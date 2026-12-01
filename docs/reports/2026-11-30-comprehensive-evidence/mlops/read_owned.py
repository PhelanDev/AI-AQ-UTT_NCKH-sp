import pathlib,sys,json,shutil,hashlib
ROOT=pathlib.Path('D:/AQ')
OUT=pathlib.Path(__file__).parent
if len(sys.argv)==1:
    manifest=json.loads((OUT/'manifest-start.json').read_text(encoding='utf-8-sig'))
    for item in manifest:
        src=ROOT/item['Path']; dst=OUT/'snapshot'/item['Path']
        dst.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(src,dst)
else:
    for spec in sys.argv[1:]:
        parts=spec.split('@'); rel=parts[0]
        lines=(OUT/'snapshot'/rel).read_text(encoding='utf-8-sig').splitlines()
        start,end=(1,len(lines)) if len(parts)==1 else map(int,parts[1].split(':'))
        print(f'FILE {rel} ({len(lines)} lines) [{start}:{min(end,len(lines))}]')
        for i in range(start-1,min(end,len(lines))):print(f'{i+1:4} {lines[i]}')
        with (OUT/'read-coverage.jsonl').open('a',encoding='utf-8') as f:
            f.write(json.dumps({'path':rel,'start':start,'end':min(end,len(lines))})+'\n')
