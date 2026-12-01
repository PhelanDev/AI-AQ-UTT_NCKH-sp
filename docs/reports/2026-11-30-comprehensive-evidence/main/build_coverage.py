from pathlib import Path
import json, hashlib, collections, datetime, subprocess

ROOT = Path(r'D:\AQ')
TMP = Path(r'C:\Users\LEGION\AppData\Local\Temp')
MAIN = TMP / 'aq-comprehensive-20261130-main'
DOCS = TMP / 'aq-comprehensive-20261130-docs/20261130T155859Z-cb87fac0'
FW = TMP / 'aq-comprehensive-20261130-firmware/20261130T155825221Z-47091d78'
ML = TMP / 'aq-comprehensive-20261130-mlops'
TESTS = TMP / 'aq-comprehensive-20261130-tests/06c7be09-6109-451f-8354-21954ecfa3d3'
WEB = TMP / 'aq-comprehensive-20261130-web'
NUM = TMP / 'aq-historical-numeric-20261130-m6rh_yan'

def read(path):
    b = Path(path).read_bytes()
    return json.loads(b.decode('utf-16' if b.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig'))

def jsonl(path):
    return [json.loads(s) for s in Path(path).read_text(encoding='utf-8-sig').splitlines() if s.strip()]

def relative(path):
    p = str(path).replace('\\', '/')
    return p[len('D:/AQ/'):] if p.lower().startswith('d:/aq/') else p

inventory = read(MAIN / 'inventory.json')
files = {}
for x in inventory['files']:
    files[x['path']] = {**x, 'initial_rg_inventory': True, 'reviews': []}
for x in read(DOCS / 'coverage.json'):
    if x['path'] not in files:
        files[x['path']] = {k: x.get(k) for k in ['path', 'bytes', 'sha256', 'lines']}
        files[x['path']].update(initial_rg_inventory=False, reviews=[])
    files[x['path']]['initial_machine_extraction'] = {
        'kind': x['kind'], 'encoding': x.get('encoding'),
        'extracted_lines': x.get('lines'), 'extracted_text_sha256': x.get('text_sha256'),
    }

def add(path, method, evidence, details=None, semantic=False):
    path = relative(path)
    if path not in files:
        p = ROOT / path
        if not p.is_file():
            return
        b = p.read_bytes()
        files[path] = {'path': path, 'bytes': len(b), 'sha256': hashlib.sha256(b).hexdigest(),
                       'lines': None, 'initial_rg_inventory': False, 'reviews': []}
    entry = {'method': method, 'semantic_review': semantic, 'evidence': evidence}
    if details is not None:
        entry['details'] = details
    if entry not in files[path]['reviews']:
        files[path]['reviews'].append(entry)

for x in read(MAIN / 'main-read-ledger.json'):
    add(x['path'], x['method'], 'main/main-read-ledger.json', x.get('note'), True)
for x in read(FW / 'coverage.json'):
    if x['read_complete']:
        add(x['path'], 'full_source_or_text_semantic_read', 'firmware/coverage.json',
            {'lines': x['read_lines'], 'sha256': x['sha256'].lower()}, True)
for x in read(ML / 'coverage-verification.json')['coverage']:
    if x['all_lines_read']:
        add(x['path'], 'full_source_or_text_semantic_read', 'mlops/coverage-verification.json',
            {'lines': x['lines'], 'missing_lines': x['missing_lines']}, True)
for x in read(TESTS / 'manifest.json'):
    if x['kind'] == 'text':
        add(x['path'], 'full_source_semantic_read', 'tests/coverage.md', {'lines': x['lines']}, True)
for x in read(WEB / 'source-manifest-start.json'):
    add(x['path'], 'full_source_semantic_read', 'web/audit-report.md', {'lines': x['lines']}, True)

for x in read(DOCS / 'review-ledger.json'):
    if x.get('full_semantic_read'):
        add(x['path'], 'full_source_or_text_semantic_read', 'docs/original-review-ledger.json',
            x.get('interpretive_status'), True)
for x in read(DOCS / 'generator-read-ledger.json')['files']:
    if x['full_semantic_read']:
        add(x['path'], 'full_source_semantic_read', 'docs/generator-read-ledger.json',
            {'read_ranges': x['read_ranges_inclusive'], 'notes': x['semantic_review_notes']}, True)
for x in jsonl(FW / 'planning-audit/read-ledger.jsonl'):
    if x['full_semantic_read']:
        add(x['path'], 'full_text_semantic_read', 'firmware/planning-audit/read-ledger.jsonl',
            {'read_ranges': x['read_ranges'], 'classification': x['classification']}, True)
    else:
        add(x['path'], 'auxiliary_inventory_hash_only', 'firmware/planning-audit/read-ledger.jsonl')
for x in read(ML / 'historical-snapshots/historical-readledger.json'):
    add(x['path'], x['coverage_mode'], 'mlops/historical-snapshots/historical-readledger.json',
        {'all_lines_accounted_for': x['all_lines_accounted_for'],
         'current_fully_read_source': x['current_fully_read_source'],
         'content_representative': x['content_representative']}, True)
for x in read(NUM / 'ledger.json'):
    add(x['path'], 'structured_record_semantic_and_machine_review', 'numeric/ledger.json',
        {'interpretation': x['interpretation'], 'full_parse': x['full_parse'],
         'all_fields_traversed': x['all_fields_traversed'],
         'large_arrays_inventories': 'exhaustive machine inspection; not individual human reading'}, True)

# Observed chunk coverage is provisional until the lane's final ledger confirms closure.
dm = read(WEB / 'documents/manifest.json')
observed = {x['id'] for x in read(WEB / 'documents/observed-read-ledger.json')['observed_chunks']}
for x in dm['documents']:
    if set(x['chunks']) <= observed:
        add(x['path'], 'full_extracted_office_text_semantic_read' if x['kind'] == 'existing_office_extraction'
            else 'full_text_semantic_read', 'web/documents/observed-read-ledger.json',
            {'all_chunks_observed': x['chunks'], 'lines': x['lines'],
             'office_limit': dm['office_limit'] if x['kind'] == 'existing_office_extraction' else None}, True)

# Current historical-experiment closure ledger is read only when produced.
ep = TESTS / 'historical-experiments'
for filename in ['semantic-readledger.json']:
    p = ep / filename
    if not p.exists():
        continue
    data = read(p)
    rows = data if isinstance(data, list) else data.get('files', data.get('coverage', []))
    for x in rows:
        path = x.get('relative_path', x.get('path'))
        complete = x.get('full_semantic_read', x.get('read_complete', x.get('all_lines_read', x.get('fully_read', False))))
        if path and complete:
            add(path, 'full_historical_experiment_source_semantic_read',
                'tests/historical-experiments/' + filename, x, True)

for name in ['datasets.json', 'supplemental-csv.json']:
    for x in read(MAIN / name):
        add(x['path'], 'complete_csv_all_cells_parsed_and_summarized', 'main/' + name,
            {'rows': x['rows'], 'malformed_rows': x['malformed_rows'],
             'manual_row_by_row_read': False})
for x in read(MAIN / 'historical-junit-review.json'):
    add(x['path'], 'complete_xml_all_case_nodes_and_failure_messages_reviewed',
        'main/historical-junit-review.json', {'case_count': x['testcase_count']}, True)
for name, method in [('models.json', 'active_artifact_structure_and_tensor_finite_check'),
                     ('historical-checkpoints.json', 'historical_weights_only_tensor_finite_check'),
                     ('all-onnx-integrity.json', 'onnx_full_checker_validation'),
                     ('image-integrity.json', 'PNG_decode_integrity_and_contact_sheet_visual_review'),
                     ('archives.json', 'zip_all_members_CRC_checked')]:
    for x in read(MAIN / name):
        add(x['path'], method, 'main/' + name, {k:v for k,v in x.items() if k in ['status','checker','dimensions','invalid_member']})
for name, method in [('npz.jsonl', 'all_npz_arrays_no_pickle_shape_dtype_finite_inspected'),
                     ('joblib-inspection.jsonl', 'all_joblib_deserialized_and_structure_inspected')]:
    for x in jsonl(MAIN / name):
        add(x['path'], method, 'main/' + name)
add('mlops/data/epa_national_50pairs.zip', 'all_archive_CSV_members_parsed_and_embedded_dictionary_read',
    'main/archive-members-review.json', {'CSV_members': 5, 'dictionary_paragraphs': 68})
add('.vscode/settings.json', 'full_configuration_semantic_read', 'main/main-read-ledger.json',
    'Ignored editor configuration read in the initial main lane.', True)

for path, x in files.items():
    if not x['reviews'] and path.startswith(('.agents/', '.superpowers/')):
        add(path, 'auxiliary_machine_extraction_parse_hash_only', 'docs/coverage.json',
            'Internal assistant collaboration history/scratch artifacts; not claimed semantically read.')
    x['treatment'] = 'reviewed' if x['reviews'] else 'PENDING'
    x['semantic_review'] = any(r['semantic_review'] for r in x['reviews'])
    if path.startswith('.agents/'):
        x['scope_category'] = 'auxiliary_internal_assistant_history'
    elif path.startswith('.superpowers/') and not x['semantic_review']:
        x['scope_category'] = 'auxiliary_saved_diffs_or_configuration'
    else:
        x['scope_category'] = 'project_authored_or_supplied_content'

missing = [x for x in files.values() if x['initial_rg_inventory'] and x['treatment'] == 'PENDING']
summary = {
    'initial_inventory_files': len(inventory['files']),
    'initial_inventory_bytes': sum(x['bytes'] for x in inventory['files']),
    'initial_inventory_treatment_counts': dict(collections.Counter(r['reviews'][0]['method'] if r['reviews'] else 'PENDING'
                                            for r in files.values() if r['initial_rg_inventory'])),
    'initial_inventory_pending': [x['path'] for x in missing],
    'all_recorded_files': len(files),
    'all_treatment_counts': dict(collections.Counter(x['scope_category'] for x in files.values())),
    'semantic_review_count': sum(x['semantic_review'] for x in files.values()),
    'all_pending': [x['path'] for x in files.values() if x['treatment']=='PENDING'],
}
result = {'schema_version':1, 'audit_date_local':'2026-11-30', 'timezone':'Asia/Saigon',
          'root':str(ROOT), 'head':inventory['head'],
          'scope': 'Frozen 477 rg-visible files plus explicit planning/internal-history extension. Newly created audit outputs are not recursively treated as input.',
          'method_warning':'Hashing/AST/extraction does not prove semantic reading. Numeric datasets and tensors receive complete machine inspection, with individual methods recorded. Equivalent source is distinguished from direct reading. Internal assistant scratch histories and saved review diffs are auxiliary, machine inspected only.',
          'summary':summary, 'files': sorted(files.values(),key=lambda x:x['path'])}
(MAIN / 'coverage-draft.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False,indent=2))
