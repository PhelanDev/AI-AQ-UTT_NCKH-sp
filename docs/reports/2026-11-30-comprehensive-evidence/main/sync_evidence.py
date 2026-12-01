from pathlib import Path
import json, shutil, hashlib

ROOT=Path(r'D:\AQ')
TMP=Path(r'C:\Users\LEGION\AppData\Local\Temp')
MAIN=TMP/'aq-comprehensive-20261130-main'
DEST=ROOT/'docs/reports/2026-11-30-comprehensive-evidence'
old=json.loads((DEST/'evidence-files.json').read_text(encoding='utf-8'))
origins={x['path']:x['origin'] for x in old}

def copy(source, rel):
    source=Path(source)
    if not source.is_file():
        return
    target=DEST/rel
    target.parent.mkdir(parents=True,exist_ok=True)
    if not target.exists() or hashlib.sha256(target.read_bytes()).digest()!=hashlib.sha256(source.read_bytes()).digest():
        shutil.copy2(source,target)
    origins[target.relative_to(ROOT).as_posix()]=str(source)

def directory(source, rel, skip=()):
    source=Path(source)
    if not source.is_dir():return
    for p in source.rglob('*'):
        if not p.is_file():continue
        parts=p.relative_to(source).parts
        if any(x in skip for x in parts) or p.suffix.lower() in ['.pyc','.exe','.o','.bin','.elf']:
            continue
        copy(p,Path(rel)/p.relative_to(source))

# Refresh the originally selected compact evidence only.
for entry in old:
    p=Path(entry['origin'])
    copy(p,Path(entry['path']).relative_to('docs/reports/2026-11-30-comprehensive-evidence'))
for name in ['main-read-ledger.json','supplemental-csv.json','historical-junit-review.json',
             'archive-members-review.json','epa-data-dictionary.txt','build_coverage.py',
             'sync_evidence.py','integrity-final.json','verification-final.json',
             'finalize_audit.py','critic-resolution.json','critic-resolution.diff',
             'integrity-all-inputs-preclosure.json']:
    copy(MAIN/name,'main/'+name)

docs=TMP/'aq-comprehensive-20261130-docs/20261130T155859Z-cb87fac0'
for name in ['coverage.json','generator-read-ledger.json','generator-report.md',
             'megaset-doc-provenance-check.json','office-semantics.json','docx-tables.json',
             'bom-formula-checks.json','csv-semantics.json','hash-checks.json',
             'metric-recalculation.json','parse-errors.json','scan-summary.json',
             'npz-semantics.json','local-link-checks.json','audit_verify.py','audit_scan.py']:
    copy(docs/name,'docs/'+name)
copy(docs/'review-ledger.json','docs/original-review-ledger.json')

fw=TMP/'aq-comprehensive-20261130-firmware/20261130T155825221Z-47091d78'
directory(fw/'planning-audit','firmware/planning-audit')
ml=TMP/'aq-comprehensive-20261130-mlops'
directory(ml/'historical-snapshots','mlops/historical-snapshots',('__pycache__',))
tests=TMP/'aq-comprehensive-20261130-tests/06c7be09-6109-451f-8354-21954ecfa3d3'
directory(tests/'historical-experiments','tests/historical-experiments',('__pycache__',))
web=TMP/'aq-comprehensive-20261130-web'
directory(web/'documents','web/documents',('__pycache__',))
num=TMP/'aq-historical-numeric-20261130-m6rh_yan'
directory(num,'numeric',('__pycache__',))

records=[]
for p in sorted(DEST.rglob('*')):
    if not p.is_file() or p.name=='evidence-files.json':continue
    key=p.relative_to(ROOT).as_posix()
    b=p.read_bytes()
    records.append({'path':key,'origin':origins.get(key),'sha256':hashlib.sha256(b).hexdigest(),'bytes':len(b)})
(DEST/'evidence-files.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'evidence_files':len(records),'bytes':sum(x['bytes'] for x in records)},indent=2))
