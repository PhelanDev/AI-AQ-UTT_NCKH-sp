import pathlib,sys,hashlib,json
out=pathlib.Path(__file__).parent;p=pathlib.Path(sys.argv[1]);p=p if p.is_absolute() else pathlib.Path(r"D:\AQ")/p
b=p.read_bytes();lines=b.decode("utf-8-sig").splitlines();start=int(sys.argv[2]) if len(sys.argv)>2 else 1;end=min(len(lines),int(sys.argv[3])) if len(sys.argv)>3 else len(lines)
print(f"FILE {p}:{start}-{end} total_lines={len(lines)} sha256={hashlib.sha256(b).hexdigest()}")
for n in range(start-1,end):print(f"{n+1}: {lines[n]}")
with (out/"auxiliary-reads.jsonl").open("a",encoding="utf-8") as f:f.write(json.dumps({"path":str(p),"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest(),"lines":len(lines),"read_range":[start,end]})+"\n")
