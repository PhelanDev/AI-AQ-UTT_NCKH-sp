"""Verify read/equivalence coverage. All outputs stay beside this TEMP script."""
import ast
import collections
import datetime
import hashlib
import json
import pathlib
import re
import subprocess

ROOT = pathlib.Path('D:/AQ')
OUT = pathlib.Path(__file__).resolve().parent
rows = json.loads((OUT / 'manifest-start.json').read_text(encoding='utf-8'))
unique = json.loads((OUT / 'unique-comparisons.json').read_text(encoding='utf-8'))
original = json.loads((OUT.parent / 'manifest-start.json').read_text(encoding='utf-8-sig'))
original_by_path = {r['Path']: r for r in original}
reads = collections.defaultdict(set)
for log, key in ((OUT.parent / 'read-coverage.jsonl', 'path'),
                 (OUT / 'explicit-reads.jsonl', 'file')):
    for line in log.read_text(encoding='utf-8').splitlines():
        r = json.loads(line)
        reads[r[key]].update(range(r['start'], r['end'] + 1))

def digest(data):
    return hashlib.sha256(data).hexdigest()

def textblock(lines):
    # This hash deliberately describes decoded, newline-normalized equal lines;
    # per-file hashes elsewhere always describe exact original bytes.
    return digest(('\n'.join(lines) + ('\n' if lines else '')).encode('utf-8'))

supporting = {}
for r in unique:
    name = r['current_path']
    data = (ROOT / name).read_bytes()
    lines = data.decode('utf-8-sig').splitlines()
    old_hash = original_by_path.get(name, {}).get('SHA256', r['current_sha256']).lower()
    assert digest(data) == r['current_sha256'] == old_hash, name
    missing = sorted(set(range(1, len(lines) + 1)) - reads[name])
    assert not missing, (name, missing)
    supporting[name] = {
        'path': name, 'sha256': digest(data), 'lines': len(lines),
        'fully_read_by_this_lane': True,
        'read_log': '../read-coverage.jsonl' if name in original_by_path else 'explicit-reads.jsonl',
    }

representatives = {}
for r in unique:
    p = ROOT / r['path']
    hb = p.read_bytes()
    historical = hb.decode('utf-8-sig').splitlines()
    current = (ROOT / r['current_path']).read_text(encoding='utf-8-sig').splitlines()
    assert digest(hb) == r['sha256']
    direct = set(range(1, len(historical) + 1)).issubset(reads[r['path']])
    equal_lines = set()
    blocks = []
    for op in r['line_equivalence']:
        if op['operation'] != 'equal':
            continue
        hs, he = op['historical']
        cs, ce = op['current']
        assert historical[hs-1:he] == current[cs-1:ce]
        equal_lines.update(range(hs, he + 1))
        blocks.append({
            'historical_lines': [hs, he], 'current_path': r['current_path'],
            'current_lines': [cs, ce], 'normalized_line_block_sha256': textblock(historical[hs-1:he]),
        })
    diff_info = None
    added_read = set()
    diff_historical_read = set()
    if not r['identical_to_current'] and not direct:
        diff_path = OUT / r['diff_file']
        diff_bytes = diff_path.read_bytes()
        diff_lines = diff_bytes.decode('utf-8').splitlines()
        covered = reads['TEMP:' + r['diff_file']]
        assert set(range(1, len(diff_lines) + 1)).issubset(covered), r['diff_file']
        old_pos = new_pos = None
        for number, line in enumerate(diff_lines, 1):
            hunk = re.match(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@', line)
            if hunk:
                old_pos, new_pos = int(hunk[1]), int(hunk[3])
                continue
            if old_pos is None or not line or line.startswith(('--- ', '+++ ')):
                continue
            if line[0] in ' +':
                assert historical[new_pos-1] == line[1:], (r['path'], number, new_pos)
                if number in covered:
                    diff_historical_read.add(new_pos)
                if line[0] == '+' and number in covered:
                    added_read.add(new_pos)
                new_pos += 1
            if line[0] in ' -':
                assert current[old_pos-1] == line[1:], (r['current_path'], number, old_pos)
                old_pos += 1
        missing = sorted(set(range(1, len(historical) + 1)) - equal_lines - diff_historical_read)
        assert not missing, (r['path'], missing)
        diff_info = {'path': r['diff_file'], 'sha256': digest(diff_bytes),
                     'lines': len(diff_lines), 'all_diff_lines_read': True,
                     'historical_added_lines_read': sorted(added_read),
                     'historical_changed_lines_read': sorted(diff_historical_read - equal_lines),
                     'historical_lines_read_in_diff_including_context': sorted(diff_historical_read)}
    mode = ('direct_full_read' if direct else 'exact_byte_equivalence_to_fully_read_current'
            if r['identical_to_current'] else 'complete_changed_diff_plus_exact_equal_lines')
    representatives[r['sha256']] = {
        'representative_path': r['path'], 'sha256': r['sha256'], 'lines': r['lines'],
        'coverage_mode': mode, 'current_fully_read_source': supporting[r['current_path']],
        'equal_line_blocks': blocks, 'diff_read': diff_info,
        'changed_historical_ranges': [op for op in r['line_equivalence'] if op['operation'] != 'equal'],
        'all_lines_accounted_for': True,
    }

ledger = []
end = []
parsed = []
for r in rows:
    data = (ROOT / r['path']).read_bytes()
    h = digest(data)
    assert h == r['sha256']
    assert (OUT / 'source-copies' / r['path']).read_bytes() == data
    if r['path'].endswith(('.py', '.py.snapshot')):
        ast.parse(data.decode('utf-8-sig'), filename=r['path'])
        parsed.append(r['path'])
    ref = representatives[h]
    ledger.append({
        'path': r['path'], 'kind': r['kind'], 'sha256': h, 'lines': r['lines'], 'bytes': len(data),
        'hash_unchanged': True, 'exact_source_copy_verified': True,
        'content_representative': ref['representative_path'],
        'duplicate_of_read_representative': r['path'] != ref['representative_path'],
        'coverage_mode': ref['coverage_mode'],
        'current_fully_read_source': supporting[r['current_path']],
        'coverage_details_file': 'representative-coverage.json',
        'representative_coverage_sha256': digest(json.dumps(ref, sort_keys=True).encode()),
        'all_lines_accounted_for': True,
    })
    end.append({'path': r['path'], 'sha256': h, 'lines': r['lines'], 'bytes': len(data)})

enumerated = set()
for p in (ROOT / 'mlops/runs').rglob('*'):
    if not p.is_file() or p.suffix.lower() not in ('.py', '.bat', '.cpp', '.cc', '.c', '.h', '.hpp', '.snapshot'):
        continue
    rel = p.relative_to(ROOT).as_posix()
    parts = p.relative_to(ROOT).parts
    if (any(re.fullmatch(r'source[-_]*snapshot', x, re.I) for x in parts)
            or 'baseline' in parts or '/mlops/scripts/' in rel or '/esp/include/' in rel):
        enumerated.add(rel)
assert enumerated == {r['path'] for r in rows}
status = subprocess.run(['git', 'status', '--porcelain=v1'], cwd=ROOT, capture_output=True, text=True, check=True).stdout
head = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
summary = {
    'checked_at': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'root': str(ROOT), 'head': head,
    'historical_files': len(rows), 'historical_lines': sum(r['lines'] for r in rows),
    'distinct_byte_contents': len(unique), 'byte_identical_to_current_files': sum(r['identical_to_current'] for r in rows),
    'distinct_changed_contents': sum(not r['identical_to_current'] for r in unique),
    'representative_coverage_modes': dict(collections.Counter(r['coverage_mode'] for r in representatives.values())),
    'file_coverage_modes': dict(collections.Counter(r['coverage_mode'] for r in ledger)),
    'supporting_current_sources': list(supporting.values()),
    'all_paths_accounted_for': True, 'all_lines_accounted_for': True,
    'all_historical_hashes_unchanged': True, 'all_current_counterpart_hashes_unchanged': True,
    'exact_source_copies_verified': True, 'python_syntax_parse_count': len(parsed), 'parsed_python_files': parsed,
    'git_porcelain_unchanged': status == (OUT / 'git-status-start.txt').read_text(encoding='utf-8'),
    'excluded_other_run_sources': json.loads((OUT / 'other-run-source-handoff.json').read_text()),
    'method': 'Literal full reads are claimed only for direct_full_read. Changed versions use every changed line in fully read complete unified diffs plus block-verified equality to the named fully read current source. Duplicate historical copies inherit coverage only through exact byte SHA256 identity.',
}
for name, value in (('historical-readledger.json', ledger), ('representative-coverage.json', list(representatives.values())),
                    ('manifest-end.json', end), ('coverage-verification.json', summary)):
    (OUT / name).write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
(OUT / 'git-status-end.txt').write_text(status, encoding='utf-8')
md = ['Historical source read/equivalence ledger', '', summary['method'], '',
      '| Historical file | Lines | SHA256 | Coverage | Fully read current source |',
      '|---|---:|---|---|---|']
for r in ledger:
    md.append(f"| `{r['path']}` | {r['lines']} | `{r['sha256']}` | {r['coverage_mode']} | `{r['current_fully_read_source']['path']}` |")
(OUT / 'historical-readledger.md').write_text('\n'.join(md) + '\n', encoding='utf-8')
print(json.dumps({k:v for k,v in summary.items() if k not in ('supporting_current_sources', 'parsed_python_files', 'excluded_other_run_sources')}, indent=2))
