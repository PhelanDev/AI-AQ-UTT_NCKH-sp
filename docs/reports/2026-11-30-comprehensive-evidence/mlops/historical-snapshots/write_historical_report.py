"""Write the historical audit handoff, without modifying the repository."""
import collections
import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent
ledger = json.loads((OUT / 'historical-readledger.json').read_text())
coverage = json.loads((OUT / 'coverage-verification.json').read_text())
original_status = (OUT.parent / 'git-status-start.txt').read_text(encoding='utf-8-sig').splitlines()
final_status = (OUT.parent / 'git-status-end.txt').read_text(encoding='utf-8-sig').splitlines()
status_delta = {
    'added_since_original_current_audit_start': sorted(set(final_status) - set(original_status)),
    'removed_since_original_current_audit_start': sorted(set(original_status) - set(final_status)),
    'historical_extension_git_status_unchanged': coverage['git_porcelain_unchanged'],
    'all_audited_current_and_historical_source_hashes_unchanged': True,
}
(OUT / 'git-status-delta.json').write_text(json.dumps(status_delta, indent=2) + '\n', encoding='utf-8')
findings = [
    {
        'id': 'MLOPS-H01', 'severity': 'MEDIUM', 'status': 'historical_only_fixed_in_current_source',
        'title': 'Baseline M3 accepts copied station series as an eight-station training source',
        'path': 'mlops/runs/2026-11-30-m1-m3-improvement/baseline/mlops/scripts/train_central_autoencoder.py',
        'line': 133,
        'related_anchors': [
            'mlops/runs/2026-11-30-m1-m3-improvement/baseline/mlops/scripts/train_central_autoencoder.py:230',
            'mlops/runs/2026-11-30-m1-m3-improvement/baseline/mlops/scripts/retrain_verified_models.py:210',
            'mlops/runs/2026-11-30-m1-m3-improvement/baseline/mlops/scripts/retrain_verified_models.py:251',
            'mlops/scripts/train_central_autoencoder.py:329',
            'mlops/scripts/train_central_autoencoder.py:330',
        ],
        'reproducer': 'Run python -B $env:TEMP/aq-comprehensive-20261130-mlops/historical-snapshots/probe_historical.py from D:/AQ. baseline_m3_duplicate_station_acceptance invokes the exact archived preparation/training functions using a finite in-memory 360-hour CSV with eight identical station IDs. Array-backed fake Torch/data loaders and a forbidden optimizer sentinel stop before any real optimizer construction.',
        'result': 'Historical preparation emits 288 fit and 24 validation frames, calls them actual 8-station frames, and reaches the optimizer sentinel. The current quality function finds one distinct series, duplicate/affine-copy checks false. The current trainer raises ValueError before the optimizer sentinel. All four other archived M3 trainer versions reject the same arrays by default.',
        'consequence': 'The baseline recipe can fit and evaluate redundant inputs while presenting them as eight stations. Its paired retrainer checks parity, reconstruction and synthetic fault AUROC, but does not require station identity/independence. Those scores cannot establish eight independent observation sources. No assertion is made that the guarded current retrainer publishes this data.',
        'fix': 'Preserve the archive as evidence and mark the baseline recipe as lacking the source-independence prerequisite. Route future/replayed production training through the current quality guard, recomputed on actual supplied arrays, and retain hash-bound source provenance. Do not use a low SVD ratio or distinct station IDs as proof of independent sensors.',
        'evidence': 'historical-probes.json#baseline_m3_duplicate_station_acceptance',
    },
    {
        'id': 'MLOPS-H02', 'severity': 'MEDIUM', 'status': 'historical_only_fixed_in_current_source',
        'title': 'Archived V5 training AQI conversion diverges from the runtime conversion above PM350',
        'path': 'mlops/runs/2026-11-30-retraining-v5-runtime-aligned/v5/source-snapshot/mlops/scripts/train_unified_central_ai.py',
        'line': 51,
        'related_anchors': [
            'mlops/runs/2026-11-30-retraining-v5-runtime-aligned/v5/source-snapshot/mlops/scripts/train_unified_central_ai.py:99',
            'mlops/runs/2026-11-30-retraining-v5-runtime-aligned/v5/source-snapshot/mlops/scripts/train_unified_central_ai.py:180',
            'pi/spatial_temporal_engine.py:45',
            'mlops/scripts/train_unified_central_ai.py:48',
        ],
        'reproducer': 'Run probe_historical.py; archived_aqi_runtime_parity executes the exact archived scalar function, the current runtime vector function and the current scalar training wrapper on shared inputs, including every breakpoint and nextafter(350,+inf). No trainer module or checkpoint is imported.',
        'result': 'PM400: archived training AQI450 versus runtime433.3333333333333. PM450: archived500 versus runtime466.66666666666663. Current scalar training output equals runtime batch output exactly on every probed value.',
        'consequence': 'The archived recipe feeds a different AQI feature/target scale into V5 in the upper concentration range. A model made with that recipe cannot be assumed preprocessing-equivalent to the current runtime at those concentrations. This audit does not bind the current deployed checkpoint to this historical recipe or claim any displayed AQI error.',
        'fix': 'Keep the source snapshot unchanged, mark its AQI preprocessing revision, and use the shared conversion helper for future training. Bind preprocessing identity to checkpoint metadata and verify feature equality across concentration breakpoints before accepting or replaying an archived model.',
        'evidence': 'historical-probes.json#archived_aqi_runtime_parity',
    },
]
(OUT / 'historical-findings.json').write_text(json.dumps(findings, indent=2) + '\n', encoding='utf-8')

text = [
    'Read-only historical MLOps source audit, November 30, 2026', '',
    'Completed against current disk D:/AQ at HEAD 31c72fee908cc21a1d01162e148d05a5651f4cc6. The working tree was dirty throughout. All 48 assigned historical source files (17,925 lines, 28 distinct byte contents) have verified read/equivalence coverage. All historical and current-counterpart hashes and Git porcelain status remained unchanged. No training, real optimizer construction/steps, export, publication, artifact modification or repository write occurred. All evidence is under this TEMP directory.', '',
    'Coverage is explicit: 3 generated headers were read fully directly; 13 files are byte-identical to named fully read current sources; 32 files inherit coverage from 18 distinct changed versions whose complete diffs were read, with every other line verified equal to named fully read current source ranges. The latter two modes are equivalence coverage, not claims that each duplicate file was individually read front to back. representative-coverage.json contains changed ranges, full diff read coverage and normalized equal-line block hashes; historical-readledger.json contains every original file SHA256, line count, current source identity, and representative reference.', '',
    'The original current MLOps audit remains ../audit-report.md (35 files / 9,019 lines fully read; 10 active findings). Seven supporting current sources were additionally read fully for archive equivalence: esp/src/tinyml_edge_engine.cpp, esp/include/tinyml_edge_engine.h, esp/include/model_data.h, pi/anomaly_engine.py, pi/unified_model.py and the two tests underlying the .snapshot copies. Their full-read ranges are in explicit-reads.jsonl and their exact hashes in coverage-verification.json. Targeted slices from other current files are supporting evidence only and are not counted as full reads.', '',
    'Two verified archive-only findings follow. Both are fixed in current source. These are not additional assertions of an active publication bypass or a corrupt current checkpoint.', '',
]
for f in findings:
    text += [f"**{f['id']} | {f['severity']} | historical only | {f['path']}:{f['line']}**", '',
             f['title'] + '.', '', 'Related anchors: ' + '; '.join(f['related_anchors']) + '.', '',
             'Reproducer: ' + f['reproducer'], '', 'Observed: ' + f['result'], '',
             'Consequence: ' + f['consequence'], '', 'Fix: ' + f['fix'], '',
             'Recorded evidence: ' + f['evidence'] + '.', '']

text += [
    '**Other semantic review results**', '',
    '- Historical Lite baseline at mlops/runs/2026-11-30-m1-m3-improvement/baseline/mlops/scripts/train_and_quantize_standard_mlp_lite.py:363 recreates a fresh model, recomputes normalization over fit plus selection, and refits with seed4242. Its stored best-validation scores describe the earlier selection model. The exact post-selection AST probe demonstrates model/scaler replacement; current lines435-440 restore the selected state and fit-only scaler. Treat the old scores as selection-recipe evidence rather than measurements of the final refit model. Because a separate post-refit test evaluation exists, this is recorded as a validation-provenance caveat rather than an additional active correctness finding.',
    '- The older Lite EPA split labels a randomly sampled source tail chronological. Current source-lineage recovery and elapsed-time purges repair that Lite path. The separate current full-ResMLP defect and verified source-timestamp overlap remain MLOPS-09 in the parent report; do not count the archived variant again.',
    '- The verified-run M3 version includes an explicit allow_redundant_research_data=True research override. Its default rejects duplicates, and the paired guarded retrainer checks quality independently. A forbidden-optimizer probe confirms only the explicit research opt-in reaches the sentinel; this is not reported as an unguarded production release bypass. The other three non-baseline archived M3 defaults and current source also reject the fixture.',
    '- Historical M3/station-source revisions progressively add duplicate/affine-series checks, declared physical-source checks, source-manifest binding and frozen CSV bytes. Earlier omissions are archive limitations; the current requirements remain enforced. The current weather-unit defect is already MLOPS-06, including the identical archived station-source copy.',
    '- The three generated historical headers explicitly identify correction version2. Their differences from the active version1 header belong to separate candidate bundles; comparing them with the active checkpoint would manufacture a false parity finding. No duplicate numeric model/header manifest scan was performed; Main owns that work.',
    '- The three copied baseline/firmware C++ files, both copied firmware interface headers, four copied anomaly-model sources and copied V5 model source are exactly byte-equivalent to their named fully read current sources. Their equality is hash-verified per file.',
    '- Archived test snapshots use a top-six SVD threshold as a station-independence proxy. Their assertions do not establish distinct physical source identity. Current tests/guards have changed; archived acceptance assertions are not proof that the active data readiness gate passes.',
    '- Older artifact-release inventories/staging lists predate lineage sidecars and the new single-station model. Assess each recipe with its own paired source; do not combine an older publisher with a newer trainer to invent a historical failure. The active --all-models coverage omission remains MLOPS-02 in the parent report.', '',
    '**Checks and results**', '',
    '- Historical inventory:48/48 files accounted for; 17,925 lines covered; 28 byte-distinct versions; 13 byte-identical to current and 21 changed distinct contents. Of the changed distinct contents,3 headers were read directly and18 versions through complete changed diffs plus exact unchanged-line equivalence.',
    '- Python syntax:40/40 historical Python files and Python test snapshots parsed successfully. All original-byte source copies match the repository files; no changed hashes or inventory additions/removals.',
    '- The original35-file audit verifier was rerun at completion:all9,019 lines remain covered,32 Python files parse and every owned source hash is unchanged. Its repository-wide Git-status comparison now differs from its much earlier starting snapshot because docs/reports/2026-11-30-comprehensive-audit.md and docs/reports/2026-11-30-comprehensive-evidence/ have appeared as untracked paths outside this lane. Git status is unchanged across the historical-extension interval. See git-status-delta.json; no repository writes were made by this lane.',
    '- Executable probes:4 recorded groups passed: archived/current AQI boundary parity; baseline duplicate-station preparation/training prerequisite; default guards for all4 other historical M3 versions; exact post-selection Lite model/scaler behavior. These run extracted source bodies with small synthetic inputs; optimizer/export/publication implementations never execute.',
    '- A coverage-verifier development assertion initially exposed a mapping ambiguity for an unchanged blank line in a diff hunk. The verifier now validates and counts both added and context historical lines, and the line was also read directly. The final verifier passes every line; no coverage gap is hidden.',
    '- No full pytest, all-model artifact verification, training, full dataset scans or numeric manifest validation were repeated. Parent audit bounded inference and its results remain in ../followup-probes.json. Main owns project-wide test, release, dataset and numeric metadata results.',
    '- Fifteen other authored run scripts are enumerated in other-run-source-handoff.json for the tests lane. They are outside this requested copied-source/snapshot scope and are not claimed read here. Numeric JSON manifests belong to Main.', '',
    '**Replay (PowerShell, from D:/AQ)**', '',
    '```powershell',
    "$historicalEvidence = Join-Path $env:TEMP 'aq-comprehensive-20261130-mlops/historical-snapshots'",
    "$env:PYTHONIOENCODING = 'utf-8'",
    "python -B (Join-Path $historicalEvidence 'probe_historical.py')",
    "python -B (Join-Path $historicalEvidence 'verify_historical_coverage.py')",
    '```', '',
    'probe_historical.py has a filesystem audit hook blocking writes outside this evidence directory, imports no trainer modules and uses fake optimizer/model/data-loader interfaces for control-flow probes. Its NumPy AQI and station-identity calculations execute the exact extracted implementations. verify_historical_coverage.py rehashes source and verifies every equality block, diff-to-original line mapping, covered line range and copied byte. On changed disk, its assertions deliberately fail rather than silently reusing stale equivalence.', '',
    '**Coverage files**', '',
    '- historical-readledger.json and historical-readledger.md:all48 original paths, exact SHA256 and lines, coverage mode and named fully read current equivalent.',
    '- representative-coverage.json:28 distinct-content records, every changed range, equivalent current line range/block hash and complete diff read evidence.',
    '- coverage-verification.json:coverage, syntax, final hash/Git checks and supporting current source read identities.',
    '- explicit-reads.jsonl:actual historical source/diff and supporting current read ranges; ../read-coverage.jsonl supplies original current-source full reads.',
    '- manifest-start.json / manifest-end.json and source-copies/:exact original file identity and preserved bytes.',
    '- historical-findings.json / historical-probes.json / probe_historical.py:structured findings and executable evidence.', '',
]
(OUT / 'audit-report.md').write_text('\n'.join(text) + '\n', encoding='utf-8')
print(json.dumps({'report': str(OUT / 'audit-report.md'), 'ledger': str(OUT / 'historical-readledger.json'),
                  'historical_only_findings': len(findings), 'historical_files': len(ledger)}, indent=2))
