"""Read-only bounded validation of the 85 delegated historical JSON records.

Never imports project modules, loads checkpoints/joblib, runs tests, or writes
inside the project. Per-record interpretation was authored before this probe.
"""
import csv
import hashlib
import json
import math
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path('D:/AQ')
OUT = Path(__file__).resolve().parent
COVERAGE = Path('C:/Users/LEGION/AppData/Local/Temp/aq-comprehensive-20261130-docs/20261130T155859Z-cb87fac0/coverage.json')
VIEWS = Path('C:/Users/LEGION/AppData/Local/Temp/aq-comprehensive-20261130-main')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()

def strict_pairs(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError('duplicate JSON key: ' + k)
        d[k] = v
    return d

def reject_constant(value):
    raise ValueError('nonstandard JSON number: ' + value)

def parse(path):
    return json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=strict_pairs, parse_constant=reject_constant)

manifest = [x for x in parse(COVERAGE) if x['path'].endswith('.json') and x['path'].startswith(('mlops/runs/', 'docs/reports/')) and not x['path'].startswith('docs/reports/2026-11-30-comprehensive')]
assert len(manifest) == 85
notes = dict(line.split('\t', 1) for line in (OUT / 'record-interpretations.tsv').read_text(encoding='utf-8').splitlines())
assert set(notes) == {str(i) for i in range(85)}
sources = {x['path']: parse(ROOT / x['path']) for x in manifest}
checks = []

def check(path, field, name, condition, observed=None):
    checks.append(dict(path=path, field=field, check=name, passed=bool(condition), observed=observed))

def walk(v, pointer=''):
    yield pointer, v
    if isinstance(v, dict):
        for k, item in v.items():
            yield from walk(item, pointer + '/' + k)
    elif isinstance(v, list):
        for i, item in enumerate(v):
            yield from walk(item, pointer + '/' + str(i))

for path, data in sources.items():
    for field, v in walk(data):
        if isinstance(v, float):
            check(path, field, 'finite_number', math.isfinite(v))
        if not isinstance(v, dict):
            continue
        if {'r2', 'mae', 'rmse'} <= v.keys():
            check(path, field, 'metric_arithmetic_bounds', v['r2'] <= 1.000001 and 0 <= v['mae'] <= v['rmse'] + 0.0001)
        if 'synthetic_fault_auroc' in v:
            check(path, field, 'AUROC_bounds', 0 <= v['synthetic_fault_auroc'] <= 1)
        if 'release_decision' in v and 'published' in v:
            decision = v['release_decision']
            check(path, field, 'publication_decision_consistency', v.get('published') is (decision == 'published'))
        if 'optimizer_started' in v and v.get('optimizer_started') is False:
            decision = v.get('release_decision', v.get('decision', ''))
            check(path, field, 'preoptimization_rejection', v.get('published', False) is False and decision.startswith('rejected'))
        for low, high in [('x_min', 'x_max'), ('feat_min', 'feat_max'), ('min_48', 'max_48')]:
            if low in v and high in v:
                check(path, field, 'normalizer_dimension_and_order', len(v[low]) == len(v[high]) and all(a <= b for a, b in zip(v[low], v[high])), len(v[low]))
        if 'residual_q10' in v:
            arrays = [v[k] for k in ['horizon_hours', 'residual_q10', 'residual_q50', 'residual_q90', 'calibration_coverage_by_horizon']]
            check(path, field, 'interval_shape_quantile_order', all(len(a) == 24 for a in arrays) and arrays[0] == list(range(1, 25)) and all(a <= b <= c for a, b, c in zip(*arrays[1:4])))
            check(path, field, 'calibration_coverage_mean', abs(sum(arrays[4])/24 - v['calibration_coverage']) < 1e-12 and all(0 <= a <= 1 for a in arrays[4]))
            fc = v.get('provenance', {}).get('fold_counts', {})
            if 'calibration' in fc:
                check(path, field, 'calibration_fold_count', fc['calibration'] == v['sample_count'])
        if 'interval_test_coverage_by_horizon' in v:
            a = v['interval_test_coverage_by_horizon']
            check(path, field, 'heldout_coverage_shape_mean', len(a) == 24 and all(0 <= q <= 1 for q in a) and abs(sum(a)/24 - v['interval_test_coverage']) < 1e-12)
        if 'max_coefficient_error' in v and 'coefficient_atol' in v:
            ok = v['max_coefficient_error'] <= v['coefficient_atol'] and v['max_pm_error'] <= v['pm_atol']
            check(path, field, 'native_parity_flag', v['passed'] == ok)
        if 'max_absolute_errors' in v and 'atol' in v:
            ok = max(v['max_absolute_errors'].values()) <= v['atol']
            check(path, field, 'ONNX_parity_flag', v['passed'] == ok)
        domains = v.get('domains', v.get('candidate_domains'))
        if isinstance(domains, dict) and {'overall', 'epa'} <= domains.keys() and ('wet' in domains or 'wet_season' in domains):
            wet = domains.get('wet', domains.get('wet_season'))
            expected = [domains['overall']['r2'] >= .8, domains['epa']['r2'] >= .795, domains['epa']['mae'] <= 3, wet['r2'] >= .8]
            quality = v.get('quality', v.get('quality_checks', v.get('checks')))
            if quality:
                reported = quality.get('checks', quality)
                if isinstance(reported, dict) and len(reported) == 4:
                    check(path, field, 'four_quality_gates_recomputed', list(reported.values()) == expected, expected)
                passed = quality.get('passed', v.get('quality_passed'))
                if passed is not None:
                    check(path, field, 'quality_conjunction', passed == all(expected))
            if 'simulation' in domains and all('samples' in domains[k] for k in ['overall', 'epa', 'simulation']):
                check(path, field, 'domain_count_partition', domains['overall']['samples'] == domains['epa']['samples'] + domains['simulation']['samples'])
        if 'candidate_test' in v and 'baseline_test' in v and isinstance(v.get('checks'), dict):
            c, b, flags = v['candidate_test'], v['baseline_test'], v['checks']
            if 'all_24_horizons' in c:
                expected = {'all_horizon_test_rmse_not_worse': c['all_24_horizons']['rmse'] <= b['all_24_horizons']['rmse'], '24h_test_rmse_not_worse': c['+24h']['rmse'] <= b['+24h']['rmse'], 'short_horizon_r2_ge_0_65': c['+1h']['r2'] >= .65, 'all_horizon_r2_positive': c['all_24_horizons']['r2'] > 0, 'beats_persistence_all_horizons': c['all_24_horizons']['rmse'] < v['persistence_test']['all_24_horizons']['rmse']}
                check(path, field, 'forecast_release_flags_recomputed', all(flags[k] == q for k, q in expected.items()), expected)
            elif 'clean' in c:
                check(path, field, 'M3_release_flags_recomputed', flags['clean_test_mse_not_worse'] == (c['clean']['normalized_mse'] <= b['clean']['normalized_mse']) and flags['synthetic_fault_auroc_not_worse'] == (c['synthetic_fault_auroc'] >= b['synthetic_fault_auroc']))
        if 'records' in v and isinstance(v['records'], list) and v['records'] and 'score' in v['records'][0]:
            a = v['records']
            check(path, field, 'epoch_scores_minimum_domain', all(abs(r['score'] - min(r[k]['r2'] for k in ['simulation','epa','wet'])) < 1e-6 for r in a))
            best = max(a, key=lambda r: r['score'])
            declared = v.get('best_epoch', v.get('selection', {}).get('epoch'))
            check(path, field, 'best_epoch_matches_score', declared == best['epoch'], {'declared': declared, 'best': best['epoch'], 'epochs': len(a)})
        if 'selected' in v and 'experiments' in v and isinstance(v['experiments'], list):
            a, selected = v['experiments'], v['selected']
            if a and all('score' in r for r in a):
                check(path, field, 'selected_maximum_score', selected == max(a, key=lambda r: r['score']))
            elif a and all(isinstance(r.get('metrics'), dict) and 'r2' in r['metrics'] for r in a):
                check(path, field, 'selected_maximum_R2', selected == max(a, key=lambda r: r['metrics']['r2']))
        if 'components' in v and isinstance(v['components'], list) and v['components']:
            weights = [r['weight'] for r in v['components']]
            check(path, field, 'convex_ensemble_weights', min(weights) >= -1e-12 and abs(sum(weights)-1) < 1e-10, weights)

# Validate each compact exact-subtree reference against the actual JSON sources.
dedup = []
def resolve_ref(ref):
    n = ref.index('.json') + 5
    path, tail = ref[:n], ref[n:]
    obj = sources[path]
    for key, idx in re.findall(r'\.([^\.\[]+)|\[(\d+)\]', tail):
        obj = obj[key] if key else obj[int(idx)]
    return path, obj

view_paths = []
for i in range(10):
    vp = VIEWS / ('compact-numeric-review-%02d.txt' % i)
    text = vp.read_text(encoding='utf-8-sig')
    dec, offset = json.JSONDecoder(), 0
    while offset < len(text):
        while offset < len(text) and text[offset].isspace(): offset += 1
        if offset == len(text): break
        record, offset = dec.raw_decode(text, offset)
        path = record['path']
        view_paths.append(path)
        for pointer, node in walk(record['data']):
            if isinstance(node, dict) and '_identical_content_already_shown' in node:
                _, resolved = resolve_ref(node['_identical_content_already_shown'])
                original = sources[path]
                for piece in pointer.split('/')[1:]:
                    original = original[int(piece)] if isinstance(original, list) else original[piece]
                same = original == resolved
                check(path, pointer, 'compact_exact_subtree_reference', same)
                dedup.append(dict(path=path, field=pointer, reference=node['_identical_content_already_shown'], exact=same))
assert set(view_paths) == set(sources)

# Exhaustively bind all lineage rows to actual source CSV identities and values.
lp = 'mlops/runs/2026-11-30-source-remediation/verified-run/m1/mlops/models/epa_training_lineage.json'
lineage = sources[lp]
with (ROOT/'mlops/data/real_collocation_hourly.csv').open(encoding='utf-8-sig', newline='') as f: source_rows = list(csv.DictReader(f))
with (ROOT/'mlops/data/multisensor_training_set.csv').open(encoding='utf-8-sig', newline='') as f: fused_rows = list(csv.DictReader(f))
rows, split = lineage['rows'], lineage['provenance']['split']
identity_errors, numeric_errors = [], []
numeric_max = Counter()
times = []
for r in rows:
    sr, fr = source_rows[r['source_row_index']], fused_rows[r['fused_row_index']]
    st, lt = datetime.fromisoformat(sr['date2']), datetime.fromisoformat(r['timestamp'])
    times.append(lt)
    if st != lt or sr['sensor_index'] != r['sensor_id'] or sr['AQSID'] != r['site_id']: identity_errors.append(r['fused_row_index'])
    expected = {'pm_avg': float(sr['A_B_Avg']), 'diff_pm': abs(float(sr['pm2.5_cf_1_a'])-float(sr['pm2.5_cf_1_b'])), 'temp':float(sr['temp_Celsius']), 'rh':float(sr['humidity_a']), 'ref_pm25':float(sr['conc'])}
    for key, value in expected.items():
        err = abs(float(fr[key])-value)
        numeric_max[key] = max(numeric_max[key],err)
        # Fused PM mean/difference are serialized at two decimal places.
        tolerance = .005000001 if key in ('pm_avg','diff_pm') else 1e-9
        if err > tolerance: numeric_errors.append([r['fused_row_index'],key,err])
fit_end, select_start = datetime.fromisoformat(split['fit_end']), datetime.fromisoformat(split['selection_start'])
counts = dict(fit=sum(t<=fit_end for t in times),selection=sum(t>=select_start for t in times),purged=sum(fit_end<t<select_start for t in times))
lineage_result = dict(rows=len(rows), source_rows=len(source_rows),fused_rows=len(fused_rows),contiguous_fused_suffix=sorted(r['fused_row_index'] for r in rows)==list(range(88541,103541)),unique_source_indices=len({r['source_row_index'] for r in rows}), identity_errors=identity_errors,numeric_errors=numeric_errors,numeric_max_errors=dict(numeric_max),numeric_scope='PM mean/difference, temperature, RH, reference target; proxies and derived dewpoint deliberately excluded',fold_counts=counts,elapsed_gap_hours=(select_start-fit_end).total_seconds()/3600,sensors=len({r['sensor_id'] for r in rows}),sites=len({r['site_id'] for r in rows}), source_hash_matches=sha(ROOT/'mlops/data/real_collocation_hourly.csv')==lineage['provenance']['source_sha256'],fused_hash_matches=sha(ROOT/'mlops/data/multisensor_training_set.csv')==lineage['provenance']['fused_train_sha256'])
check(lp,'/rows','lineage_all_row_identity',not identity_errors)
check(lp,'/rows','lineage_all_row_numeric_reconstruction',not numeric_errors)
check(lp,'/rows','lineage_full_suffix_unique_sources',lineage_result['contiguous_fused_suffix'] and lineage_result['unique_source_indices']==15000)
check(lp,'/provenance/split','lineage_temporal_counts',counts==dict(fit=13442,selection=1501,purged=57) and lineage_result['elapsed_gap_hours']>48)
check(lp,'/provenance','lineage_hash_binding',lineage_result['source_hash_matches'] and lineage_result['fused_hash_matches'])

sp = 'mlops/runs/2026-11-30-m1-m3-improvement/complete-source-station-audit.json'
with (ROOT/'mlops/data/hanoi_thanhxuan_multistation_real.csv').open(encoding='utf-8-sig',newline='') as f:
    stations = {}
    for r in csv.DictReader(f):
        stations.setdefault(r['station_id'], []).append(tuple(r[k] for k in ['time','pm25','pm10','temperature_c','relative_humidity','co','no2']))
groups = {}
for station, series in stations.items():
    groups.setdefault(tuple(sorted(series)),[]).append(station)
observed_groups = sorted(sorted(g) for g in groups.values() if len(g)>1)
station_result = dict(station_rows={k:len(v) for k,v in stations.items()}, distinct_series=len(groups),duplicate_groups=observed_groups,comparison='All source timestamps and all six PM/weather/gas-source columns compared as recorded CSV values')
check(sp,'/station_row_counts','complete_source_station_counts',station_result['station_rows']==sources[sp]['station_row_counts'])
check(sp,'/distinct_station_series_count','complete_source_distinct_series',len(groups)==sources[sp]['distinct_station_series_count'])
check(sp,'/duplicate_groups','complete_source_duplicate_groups',observed_groups==sources[sp]['duplicate_groups'])

# Validate logical contents of historical inventory structures without claiming
# to reread every external file or rerun the recorded historical binary checks.
rp = 'docs/reports/2026-11-30-project-readthrough.json'
report = sources[rp]
check(rp,'/inventory','category_count_sum',sum(report['inventory']['categories'].values())==report['inventory']['files'])
for r in report['dataset_scans']:
    n = r['rows']
    check(rp,'/dataset_scans/'+r['path'],'recorded_scan_counts',all(0<=q<=n for q in r['missing'].values()) and all(0<=q<=n for q in r['numeric_cells_by_column'].values()) and (not r['station_counts'] or sum(r['station_counts'].values())==n))
for r in report['model_structure_checks']:
    if 'tensors' in r:
        check(rp,'/model_structure_checks/'+r['path'],'recorded_tensor_parameter_count',sum(math.prod(t['shape']) for t in r['tensors'].values())==r['parameter_count'])
for bucket in ['core_source_files','other_direct_reads']:
    check(rp,'/coverage/'+bucket,'historical_coverage_entries',len({r['path'] for r in report['coverage'][bucket]})==len(report['coverage'][bucket]))

ledger = []
for i, rec in enumerate(manifest):
    path = rec['path']
    b = (ROOT/path).read_bytes()
    current = hashlib.sha256(b).hexdigest()
    own = [x for x in checks if x['path']==path]
    ledger.append(dict(index=i,path=path,bytes=len(b),sha256=current,initial_sha256=rec['sha256'],initial_hash_matches=current==rec['sha256'],review_type='full strict JSON parse; human semantic review through compact views and targeted original subtrees; structured machine inspection of numeric arrays/inventories',full_parse=True,all_fields_traversed=True,prose_review='compact views 00..09, with original readthrough metadata and referenced subtrees inspected separately; exact dedup references validated against originals',checks=len(own),failed_checks=[x for x in own if not x['passed']],interpretation=notes[str(i)]))

result = dict(schema_version=1,reviewed_at_utc=datetime.now(timezone.utc).isoformat(),root=str(ROOT),head_supplied='31c72fee908cc21a1d01162e148d05a5651f4cc6',target='85 initial-coverage JSON historical records only; preexisting dirty tree',coverage_sha256=sha(COVERAGE),records=len(ledger),full_parse_count=sum(x['full_parse'] for x in ledger),original_hashes_unchanged=sum(x['initial_hash_matches'] for x in ledger),checks=len(checks),failed_checks=[x for x in checks if not x['passed']],compact_exact_subtree_references=len(dedup),lineage=lineage_result,complete_station_source=station_result,limitations=['No retraining, checkpoint or joblib deserialization, pytest rerun, current-source audit, field validation, or source writes.','Existing main-agent evidence of 651 document hash checks (605 matches, 46 historical drift) and 32 NPZ metric checks was supplied and is not represented as freshly rerun here.','Numeric arrays, hashes, data lineage and inventory lists were fully machine processed, not individually human-read.','Historical record consistency is not independent validation of historical training or field quality.'])
for filename, obj in [('ledger.json',ledger),('checks.json',checks),('audit-results.json',result),('compact-reference-checks.json',dedup)]:
    (OUT/filename).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
md = ['Historical numeric-record audit: 85 original records','', 'All records were strictly parsed from actual source JSON, bound to initial coverage hashes, and given individual semantic interpretations. Numeric arrays/inventories/lineage received structural machine inspection. Human review used the ten compact views plus targeted original subtrees; exact dedup references were checked against original content.','', '| # | Path | SHA-256 | Parse/review | Meaningful interpretation |','|---|---|---|---|---|']
for x in ledger:
    md.append('| {index} | {path} | {sha256} | Full parse; semantic + structural machine inspection | {interpretation} |'.format(**x))
(OUT/'ledger.md').write_text('\n'.join(md)+'\n',encoding='utf-8')
print(json.dumps(result,ensure_ascii=True,indent=2))
