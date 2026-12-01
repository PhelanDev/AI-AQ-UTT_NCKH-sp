import argparse
import bisect
import json
from pathlib import Path
from datetime import datetime, timezone

OUT = Path(__file__).resolve().parent
PREVIOUS = Path(r'C:\Users\LEGION\AppData\Local\Temp\aq-comprehensive-20261130-docs\20261130T155859Z-cb87fac0')
REPO = Path(r'D:\AQ')


def dump(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def initialize():
    coverage = {x['path']: x for x in json.loads((PREVIOUS / 'coverage.json').read_text(encoding='utf-8-sig'))}
    selected, excluded = [], []
    for path in (PREVIOUS / 'remaining-docs.txt').read_text(encoding='utf-8-sig').splitlines():
        if not path:
            continue
        if path.startswith(('docs/generators/', 'docs/superpowers/')) or path.lower().endswith('.json'):
            excluded.append(path)
        else:
            selected.append(path)
    documents, chunks = [], []
    for number, path in enumerate(selected, 1):
        row = coverage[path]
        office = path.lower().endswith(('.docx', '.xlsx'))
        source = PREVIOUS / row['extracted'] if office else REPO / path
        text = source.read_text(encoding='utf-8-sig')
        old_text = (PREVIOUS / row['extracted']).read_text(encoding='utf-8-sig')
        starts = [0] + [i + 1 for i, c in enumerate(text) if c == '\n']
        doc = dict(id=number, path=path, source=str(source), kind='existing_office_extraction' if office else 'current_authored_markdown', lines=len(text.splitlines()), characters=len(text), coverage_extracted=row['extracted'], inventory_text_sha256=row.get('text_sha256'), matches_existing_extraction=text == old_text, chunks=[])
        start = 0
        while start < len(text):
            end = min(start + 11000, len(text))
            if end < len(text):
                newline = text.rfind('\n', start, end)
                if newline >= start + 3000:
                    end = newline + 1
            chunk = dict(id=len(chunks) + 1, document=number, path=path, source=str(source), start_offset=start, end_offset_exclusive=end, first_line=bisect.bisect_right(starts, start), last_line=bisect.bisect_right(starts, max(start, end - 1)), characters=end-start)
            chunks.append(chunk)
            doc['chunks'].append(chunk['id'])
            start = end
        documents.append(doc)
    dump('manifest.json', dict(scope='remaining-docs.txt after requested exclusions', reused_inventory=str(PREVIOUS / 'coverage.json'), documents=documents, chunks=chunks, excluded=excluded, office_limit='Existing extracted text only; no claim of Office visual, formula recalculation, image or hidden-content coverage.'))
    dump('observed-read-ledger.json', dict(observed_chunks=[], note='Only chunks explicitly acknowledged after untruncated tool output are marked observed. Metadata loading, hashing and extraction do not count as semantic reading.'))
    print(json.dumps(dict(documents=len(documents), chunks=len(chunks), lines=sum(x['lines'] for x in documents), characters=sum(x['characters'] for x in documents), markdown_matches_snapshot=all(x['matches_existing_extraction'] for x in documents if x['kind']=='current_authored_markdown')), indent=2))
    for d in documents:
        print(f"DOC {d['id']:02d} | {d['path']} | {d['lines']} lines | chunks {d['chunks']}")


def acknowledge(ids):
    ledger = json.loads((OUT / 'observed-read-ledger.json').read_text(encoding='utf-8'))
    manifest = json.loads((OUT / 'manifest.json').read_text(encoding='utf-8'))
    for cid in ids:
        if not any(c['id'] == cid for c in ledger['observed_chunks']):
            chunk = dict(manifest['chunks'][cid-1])
            chunk['acknowledged_utc'] = datetime.now(timezone.utc).isoformat()
            ledger['observed_chunks'].append(chunk)
    ledger['observed_chunks'].sort(key=lambda c: c['id'])
    dump('observed-read-ledger.json', ledger)


def show(cid):
    manifest = json.loads((OUT / 'manifest.json').read_text(encoding='utf-8'))
    chunk = manifest['chunks'][cid-1]
    text = Path(chunk['source']).read_text(encoding='utf-8-sig')
    start, end = chunk['start_offset'], chunk['end_offset_exclusive']
    print(f"CHUNK {cid} | {chunk['path']} | lines {chunk['first_line']}-{chunk['last_line']} | character offsets [{start},{end})")
    line = chunk['first_line']
    column = start - (text.rfind('\n', 0, start) + 1) + 1
    for fragment in text[start:end].splitlines(keepends=True):
        print(f'{line}:{column}: {fragment}', end='' if fragment.endswith('\n') else '\n')
        if fragment.endswith('\n'):
            line += 1
            column = 1
    print(f'END CHUNK {cid}; {end-start} characters emitted')


parser = argparse.ArgumentParser()
parser.add_argument('command', choices=['init', 'show', 'ack', 'status'])
parser.add_argument('ids', nargs='*', type=int)
parser.add_argument('--ack', nargs='*', type=int, default=[])
args = parser.parse_args()
if args.command == 'init':
    initialize()
else:
    acknowledge(args.ack + (args.ids if args.command == 'ack' else []))
    if args.command == 'show':
        for cid in args.ids:
            show(cid)
    if args.command == 'status':
        manifest = json.loads((OUT / 'manifest.json').read_text(encoding='utf-8'))
        ledger = json.loads((OUT / 'observed-read-ledger.json').read_text(encoding='utf-8'))
        observed = {c['id'] for c in ledger['observed_chunks']}
        print(json.dumps(dict(observed_chunks=len(observed), total_chunks=len(manifest['chunks']), unread=[c['id'] for c in manifest['chunks'] if c['id'] not in observed], completed_documents=[d['path'] for d in manifest['documents'] if set(d['chunks']) <= observed]), ensure_ascii=False, indent=2))
