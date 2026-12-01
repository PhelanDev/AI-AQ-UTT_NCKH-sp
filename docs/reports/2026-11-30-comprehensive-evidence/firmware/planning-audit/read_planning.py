from pathlib import Path
import hashlib
import json
import sys

sys.stdout.reconfigure(encoding="utf-8")
out = Path(__file__).parent
root = Path("D:/AQ")

def decode_text(content):
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        return content.decode("utf-16")
    return content.decode("utf-8-sig")

manifest_path = out / "inventory.json"
if not manifest_path.exists():
    inventory = []
    for scope in ["plans", "docs/superpowers/plans", "docs/superpowers/specs", ".superpowers"]:
        base = root / scope
        for f in sorted(base.rglob("*")):
            if not f.is_file() or any(p in [".agents", ".git"] for p in f.relative_to(root).parts):
                continue
            content = f.read_bytes()
            rel = f.relative_to(root).as_posix()
            prose = f.suffix.lower() == ".md"
            inventory.append({
                "path": rel,
                "lines": len(decode_text(content).splitlines()),
                "bytes": len(content),
                "sha256": hashlib.sha256(content).hexdigest(),
                "classification": "authored planning prose" if prose else "auxiliary diff/config artifact",
                "coverage": "pending full read" if prose else "machine inventory only; not read semantically",
            })
            if prose:
                target = out / "snapshot" / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
    manifest_path.write_text(json.dumps(inventory, indent=2) + "\n", encoding="utf-8")

inventory = json.loads(manifest_path.read_text(encoding="utf-8"))
authored = [f for f in inventory if f["classification"] == "authored planning prose"]
chunks = []
for f in authored:
    lines = decode_text((out / "snapshot" / f["path"]).read_bytes()).splitlines()
    start = 0
    while start < len(lines):
        end = start
        chars = 0
        while end < len(lines) and end - start < 110:
            size = len(lines[end]) + 12
            if chars + size > 10000 and end > start:
                break
            chars += size
            end += 1
        chunks.append({"id": len(chunks) + 1, "path": f["path"], "start": start + 1, "end": end, "sha256": f["sha256"]})
        start = end
(out / "chunk-plan.json").write_text(json.dumps(chunks, indent=2) + "\n", encoding="utf-8")

if len(sys.argv) == 1:
    print(f"{len(authored)} prose files; {sum(f['lines'] for f in authored)} lines; {len(chunks)} bounded chunks; {len(inventory)-len(authored)} auxiliary inventory items")
    for c in chunks:
        print(f"{c['id']:02d} {c['path']}:{c['start']}-{c['end']}")
else:
    selected = [int(v) for v in sys.argv[1:]]
    for chunk_id in selected:
        c = chunks[chunk_id - 1]
        lines = decode_text((out / "snapshot" / c["path"]).read_bytes()).splitlines()
        text = f"READ CHUNK {chunk_id}: {c['path']} lines {c['start']}-{c['end']}\n"
        text += "\n".join(f"{i+1:4}: {lines[i]}" for i in range(c["start"]-1, c["end"])) + "\n"
        print(text)
        with (out / "chunks-displayed.jsonl").open("a", encoding="utf-8") as ledger:
            ledger.write(json.dumps(c) + "\n")
        with (out / "source-readthrough.txt").open("a", encoding="utf-8") as readthrough:
            readthrough.write(text + "\n")
