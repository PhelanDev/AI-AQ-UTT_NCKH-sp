from pathlib import Path
import sys,json,hashlib
out=Path(__file__).parent;chunks=json.loads((out/"chunks.json").read_text())
for i in range(int(sys.argv[1]),min(int(sys.argv[2]),len(chunks))):
 x=chunks[i];b=Path(x["path"]).read_bytes();h=hashlib.sha256(b).hexdigest();assert h==x["sha256"],"File changed: "+x["path"];a=b.decode("utf-8-sig").splitlines()
 print(f"\nCHUNK {i} {x['relative_path']}:{x['start']}-{x['end']} total={len(a)} sha256={h}")
 for n in range(x['start']-1,x['end']):print(f"{n+1}: {a[n]}")
 with (out/"reads.jsonl").open("a",encoding="utf-8") as f:f.write(json.dumps({**x,"chunk":i})+"\n")
