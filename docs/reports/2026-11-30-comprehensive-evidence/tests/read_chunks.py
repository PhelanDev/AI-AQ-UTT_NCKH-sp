import pathlib,json,sys,hashlib
r=pathlib.Path(r"D:\AQ");o=pathlib.Path(__file__).parent
cs=json.loads((o/"chunks.json").read_text());ms={x["path"]:x for x in json.loads((o/"manifest.json").read_text())}
for n in range(int(sys.argv[1]),min(int(sys.argv[2]),len(cs))):
 c=cs[n];p=r/c["path"];b=p.read_bytes();h=hashlib.sha256(b).hexdigest();a=b.decode("utf-8-sig").splitlines()
 print(f"\nCHUNK {n} {c['path']}:{c['start']}-{c['end']} SHA256={h}"+(" CHANGED" if h!=ms[c['path']]['sha256'] else ""))
 for j in range(c["start"]-1,c["end"]): print(f"{j+1}: {a[j]}")
 with (o/"reads.jsonl").open("a",encoding="utf-8") as f:f.write(json.dumps({**c,"chunk":n,"sha256":h})+"\n")
