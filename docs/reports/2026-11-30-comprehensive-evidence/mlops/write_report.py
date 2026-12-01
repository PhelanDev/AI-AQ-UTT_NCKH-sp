"""Write the final read-only audit report from recorded evidence."""
import json,pathlib
OUT=pathlib.Path(__file__).resolve().parent
manifest=json.loads((OUT/'manifest-start.json').read_text(encoding='utf-8-sig'))
coverage=json.loads((OUT/'coverage-verification.json').read_text())
findings=[
{
'id':'MLOPS-01','severity':'HIGH','path':'mlops/scripts/train_unified_central_ai.py','line':555,'title':'Rejected unified training has already overwritten the active checkpoint',
'related_anchors':['mlops/scripts/train_unified_central_ai.py:585','mlops/scripts/train_all_lite.py:38'],
'reproducer':'Run probe_owned.py. Its unified_writes_before_quality_gate probe executes the exact best-checkpoint AST branch plus post-loop acceptance gate, with val_loss improving and horizon R2=-0.5/-2. All torch.save calls are intercepted in memory. It records a write to mlops/models/central_unified_ai.pt, then the expected quality assertion fails.',
'consequence':'The direct CLI/default output path can replace the deployed PT on a rejected run while ONNX, normalizer metadata and calibration still belong to the previous run. An interruption or export/calibration error has the same partial-bundle risk. train_all_lite invokes this trainer directly after its M1 step; only the dedicated guarded retrainer stages the central bundle.',
'fix':'Train and export every central artifact to a candidate directory, enforce finite quality/parity/calibration checks, then publish the complete bound group with rollback. Route direct/default wrappers through that implementation.',
'evidence':['probe_owned.py','probes.json#unified_writes_before_quality_gate']},
{
'id':'MLOPS-02','severity':'MEDIUM','path':'mlops/scripts/artifact_release.py','line':462,'title':'--all-models omits the default single-station forecaster',
'related_anchors':['mlops/scripts/artifact_release.py:581','mlops/scripts/artifact_release.py:590','pi/single_station_engine.py:27'],
'reproducer':'Run probe_followup.py; all_models_missing_single_station extracts the actual inventory specification AST. The only central stems are central_forecaster, central_autoencoder and central_unified_ai. system_artifact_report adds M1. The four single_station_forecaster PT/ONNX/params/calibration files exist and Pi declares this checkpoint as its default, yet it is absent.',
'consequence':'The advertised complete inventory never detects a missing, changed, mismatched or invalid artifact in the active single-station bundle. This is a coverage failure; the current bundle itself is not asserted to be corrupt. Main separately verified its current PT/ONNX parity.',
'fix':'Register the single-station architecture using metadata dimensions and include checkpoint, ONNX, normalizer and interval sidecar identity, finite/shape checks and batch 1/3 parity. Check expected runtime model coverage explicitly.',
'evidence':['probe_followup.py','followup-probes.json#all_models_missing_single_station']},
{
'id':'MLOPS-03','severity':'MEDIUM','path':'mlops/scripts/train_multisensor_resmlp.py','line':269,'title':'Full ResMLP trainer fails before creating its optimizer',
'related_anchors':['mlops/scripts/train_multisensor_resmlp.py:316','mlops/scripts/train_multisensor_resmlp.py:491','mlops/scripts/train_multisensor_resmlp.py:494'],
'reproducer':'Run probe_owned.py. full_trainer_before_optimizer calls the actual train_and_evaluate(epochs=1), replaces only the CSV loader with 20 finite rows, and forbids AdamW. It raises UnboundLocalError for X_test_raw at line269; the optimizer is never reached. After removing that print, line316 independently reads X_epa_te before its line494 assignment.',
'consequence':'The full trainer cannot start with any valid dataset. Opening the test set earlier to satisfy the log would also defeat the intended post-freeze test boundary.',
'fix':'Remove the premature test-statistic logs or move them to after the existing post-freeze test load. Keep test loading after checkpoint selection.',
'evidence':['probe_owned.py','probes.json#full_trainer_before_optimizer']},
{
'id':'MLOPS-04','severity':'MEDIUM','path':'mlops/scripts/train_and_plot_multinoise.py','line':61,'title':'Plotting trainer unpacks four values from a five-value anchor API',
'related_anchors':['mlops/scripts/train_multisensor_resmlp.py:141'],
'reproducer':'Run probe_owned.py. plot_trainer_before_optimizer supplies a finite mocked loader and forbids AdamW, then calls the real run_training_with_logging(epochs=1). It raises ValueError: too many values to unpack (expected 4). The actual helper returns five arrays: features, raw PM, reference, RH and CO2.',
'consequence':'The training/plotting entrypoint terminates before optimization or useful output.',
'fix':'Unpack the fifth CO2 array explicitly and use or deliberately ignore it, keeping the producer/consumer contract consistent.',
'evidence':['probe_owned.py','probes.json#plot_trainer_before_optimizer']},
{
'id':'MLOPS-05','severity':'MEDIUM','path':'mlops/scripts/fetch_external_datasets.py','line':128,'title':'Regional downloader joins weather to air quality by row number',
'related_anchors':['mlops/scripts/fetch_external_datasets.py:119','mlops/scripts/train_unified_central_ai.py:133','mlops/scripts/train_single_station_forecaster.py:99'],
'reproducer':'Run probe_owned.py. regional_timestamp_join supplies AQ at [00:00,01:00], weather at [01:00,00:00], weather temperatures [31,25]. The real downloader emits 00:00 with 31C; the timestamp-correct value is 25C. HTTP fetches are mocked, so there are no network requests.',
'consequence':'A reordered, missing or offset weather response silently pairs physical targets with the wrong meteorology in a CSV consumed by forecasting/data-fusion loaders.',
'fix':'Join both responses by validated timestamp and UTC offset, verify channel lengths and units, and fail on missing alignment. Reuse the stricter alignment contract already implemented in station_sources.grid_station_records.',
'evidence':['probe_owned.py','probes.json#regional_timestamp_join']},
{
'id':'MLOPS-06','severity':'MEDIUM','path':'mlops/scripts/station_sources.py','line':65,'title':'Grid exporter labels unconverted weather wind speeds as m/s',
'related_anchors':['mlops/scripts/fetch_real_hanoi_multistation.py:46','mlops/scripts/fetch_real_hanoi_multistation_extended.py:53'],
'reproducer':'Run probe_owned.py. grid_wind_units passes an otherwise valid response declaring hourly_units.wind_speed_10m=km/h with speed36. The real exporter returns wind_speed_mps=36 rather than10. Neither Hanoi downloader requests an explicit wind_speed_unit, and the mapper never inspects the returned unit.',
'consequence':'The generated grid-context CSV can have physically mislabeled wind features scaled by3.6. These newer files are context exports, not evidence that the existing M3 measured-data gate has been bypassed.',
'fix':'Request wind_speed_unit=ms in both downloaders and verify the returned unit, or convert from the declared supported unit and reject unknown units.',
'evidence':['probe_owned.py','probes.json#grid_wind_units']},
{
'id':'MLOPS-07','severity':'MEDIUM','path':'mlops/scripts/train_single_station_forecaster.py','line':136,'title':'Window preprocessing differs between trainer and runtime',
'related_anchors':['mlops/scripts/train_single_station_forecaster.py:139','pi/single_station_model.py:36','pi/single_station_engine.py:153'],
'reproducer':'Run probe_owned.py and probe_followup.py. The trainer computes PM differences once for a full segment before slicing windows. A noninitial window therefore starts with the PM difference from a row outside its history; runtime constructs features on exactly24 rows and forces that first difference to0. The synthetic window has19.78154 versus0. The current holdout has2200/2254 nonzero first differences; applying runtime-equivalent features changes forecasts by up to0.1569023 ug/m3.',
'consequence':'Training, selection, calibration and reported holdout predictions use a feature unavailable under the deployed history contract. On the current model the measured aggregate effect is small: MAE14.318300 becomes14.318304 and coverage69.485729% becomes69.483881%. This is a verified parity bug, not evidence of a large current accuracy collapse.',
'fix':'Build features for each history window or copy the slice and reset its first PM difference before normalization. Check feature-array equality between a trainer window and the runtime feature builder.',
'evidence':['probe_owned.py','probes.json#single_window_preprocessing_parity','probe_followup.py','followup-probes.json#fresh_single_station_holdout']},
{
'id':'MLOPS-08','severity':'MEDIUM','path':'mlops/scripts/train_single_station_forecaster.py','line':191,'title':'Per-source percentages produce a pooled holdout that is not forward in global time',
'related_anchors':['mlops/scripts/train_single_station_forecaster.py:57','mlops/scripts/train_single_station_forecaster.py:206'],
'reproducer':'Run probe_followup.py. The real loader and split helpers put HANOI_GROUND test at2024-01-22T10:00+07 through2024-03-08T00:00+07, but put each of the other three kept sources into training through2024-02-27T17:00+07. Each regional training fold contains872 timestamps inside the ground test period. The shared model pools these folds.',
'consequence':'The combined holdout includes dates whose surrounding-region observations are already in training; checkpoint selection and calibration also occur later than the ground holdout. Thus the reported combined score is not a strictly prospective time-backtest of a single frozen model, despite disjoint per-source rows. This demonstrates temporal contamination, not an identical target-row duplication claim.',
'fix':'Choose common timestamp boundaries across the pooled station collection, with elapsed-time purges before window construction; report any separate spatial/interpolation evaluation with an explicit different scope.',
'evidence':['probe_followup.py','followup-probes.json#fresh_single_station_holdout']},
{
'id':'MLOPS-09','severity':'MEDIUM','path':'mlops/scripts/train_multisensor_resmlp.py','line':240,'title':'Full ResMLP chronological selection is actually a random EPA row split',
'related_anchors':['mlops/scripts/train_multisensor_resmlp.py:222','mlops/scripts/data_fusion_multisensor.py:245','mlops/scripts/train_multisensor_resmlp.py:265'],
'reproducer':'Run probe_followup.py. recover_epa_training_lineage verifies all15000 historical EPA train rows against original source values and sampling identities. Passing their row indices to the actual split_selection_holdout yields12000 fit/3000 selection rows. Both folds span2021-01-01T01:00 through2023-02-15T16:00, sharing1296 clock timestamps; all12000 fit rows are at/after the earliest selection timestamp.',
'consequence':'The helper and training callsite do not establish chronological model-selection independence: the producer sampled EPA rows randomly before appending them, while the helper merely slices their order. Current full training is separately blocked by MLOPS-03; this defect remains in the independently executable split helper and matters when startup is repaired.',
'fix':'Use exact recovered source timestamp/sensor/site lineage and the elapsed-time purge helper already used by Lite. Keep simulation selection explicitly random and separate from the physical EPA domain.',
'evidence':['probe_followup.py','followup-probes.json#full_resmlp_epa_selection_time_overlap']},
{
'id':'MLOPS-10','severity':'MEDIUM','path':'mlops/scripts/train_central_forecaster.py','line':331,'title':'Direct exporters record numerical parity failures without rejecting them',
'related_anchors':['mlops/scripts/train_central_forecaster.py:332','mlops/scripts/train_central_forecaster.py:346','mlops/scripts/train_single_station_forecaster.py:295'],
'reproducer':'Run probe_publication_controls.py. It executes the exact M2 parity-to-return AST tail with PT output0 and ONNX output1, a no-op calibration stub and in-memory metadata output. It prints difference1 against the stated1e-4 tolerance, serializes parity_diff=1 and returns successfully. AST inspection confirms neither M2 nor the single-station trainer ever branches/asserts on their parity_diff.',
'consequence':'Direct training/export can report success for an incompatible ONNX bundle. The current deployed PT/ONNX files are not asserted to fail parity; Main verified them. The separate guarded retrainer has an independent check, but direct exporter paths do not enforce it.',
'fix':'Require a finite parity error within tolerance on representative batches before candidate acceptance or any active publication, including the single-station export path.',
'evidence':['probe_publication_controls.py','publication-controls.json']}
]
(OUT/'findings.json').write_text(json.dumps(findings,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
parts=[
'Read-only MLOps comprehensive audit — November 30, 2026\n',
'Current disk: D:\\AQ, HEAD `'+coverage['head']+'`, dirty before and after review. All 35 owned files were read fully (9,019 lines), including every Python/bat recursively under mlops/scripts, both mlops/data/*.py, mlops/README.md and requirements-experiments.txt. The read ledger covers every line; current hashes equal the starting manifest for all35 files. Git porcelain status is unchanged. No training, optimizer steps, model export, publication, repository edits or artifact changes were performed. All evidence is contained in this TEMP directory.\n',
'Found10 verified findings:1 HIGH,9 MEDIUM. Findings cover the complete owned surface, including pre-existing code; they are not restricted to the working-tree diff. Exact source snapshots are under snapshot/. Source and executable probes are the primary evidence; no conclusion relies on the old E:\\AQ GitNexus index.\n'
]
for f in findings:
    parts.append(f"**{f['id']} · {f['severity']} · {f['path']}:{f['line']} — {f['title']}**\n")
    parts.append('Related anchors: '+', '.join('`'+a+'`' for a in f['related_anchors'])+'.\n')
    parts.append('Reproducer: '+f['reproducer']+'\n')
    parts.append('Consequence: '+f['consequence']+'\n')
    parts.append('Fix: '+f['fix']+'\n')
    parts.append('Executable/recorded evidence: '+', '.join('`'+e+'`' for e in f['evidence'])+'.\n')
parts.extend([
'**Checks and results**\n',
'- AST syntax parse:32/32 Python files passed. No bytecode was written.\n- Read coverage and final hashes:35/35 paths accounted for, all9,019 lines covered, zero changed owned hashes, zero added or removed owned paths; final HEAD matches the supplied commit and Git status is unchanged. See coverage-verification.json and both manifests.\n- probe_owned.py completed:8 recorded checks, including two intentional trainer startup exceptions before the optimizer, exact in-memory unified gate ordering, timestamp/unit fixtures, synthetic feature/model parity, M2 control-flow inspection and a finite safe-runner smoke probe.\n- probe_followup.py completed:3 recorded checks for real single-station holdout inference, exact EPA source-lineage/time-split recovery and all-model inventory coverage. Initial harness output formatting used numpy min on strings; corrected to Python min/max and the completed rerun exited0. No production code changed.\n- probe_publication_controls.py completed:1 recorded synthetic parity-failure acceptance check; metadata writes stayed in memory. No optimizer/model export calls exist in this probe.\n- Fresh single-station inference reproduced all overall neural metadata metrics exactly on2254 windows: MAE14.3183002472, RMSE22.0266113281, R2.4283485067, independent interval coverage.6948572907. It kept4 sources and confirmed2 duplicate-source exclusions; all4 bundle hashes remained unchanged. Runtime-equivalent preprocessing coverage=.6948388051. Undercoverage versus nominal80% is reported as an observed data/model limitation, not an additional fabricated code defect.\n- No full pytest or artifact_release --all-models run was repeated: Main owns those checks. Main reported802 passing tests/4 failures (timing test passes alone), and release verification exit1 because all4 Lite quality gates fail. These are coordination facts, not checks rerun in this lane.\n- No dependent owned callsites of pi.forecasting_engine.calculate_metrics were found; owned trainers use independent metrics. Main owns that zero-variance bug and the custom-weights/global-ONNX mismatch. Neither is duplicated here.\n- Main scanned all20 CSV files; this lane did not repeat that inventory or report NaNs as bugs without a reachable misuse. M3 data readiness rejects the existing non-independent station collection; no new bypass was demonstrated here.\n',
'**Replay commands (PowerShell, from D:\\AQ)**\n',
'```powershell\n$evidence = Join-Path $env:TEMP "aq-comprehensive-20261130-mlops"\n$env:PYTHONIOENCODING = "utf-8"\npython -B (Join-Path $evidence "probe_owned.py")\npython -B (Join-Path $evidence "probe_followup.py")\npython -B (Join-Path $evidence "probe_publication_controls.py")\npython -B (Join-Path $evidence "verify_coverage.py")\n```\n',
'The first two executable probes block filesystem writes outside the evidence directory, set Matplotlib/temp caches inside it and prohibit optimizer creation where real trainer entrypoints are invoked. Follow-up inference explicitly blocks AdamW and ONNX export. Replays read the current disk; compare hashes to manifest-start.json when interpreting changed code. These are bounded inference/contract checks, not end-to-end training acceptance or a guarantee that historical training executions were valid.\n',
'**Full-read ledger**\n',
'Every entry below was read from line1 through its listed line count. SHA256 is the exact byte hash, not a normalized-text hash. All end hashes match. read-coverage.jsonl preserves individual read ranges and coverage-verification.json independently checks every required line.\n',
'| File | Lines fully read | SHA256 |\n|---|---:|---|'
])
for item in manifest:
    parts.append('| `'+item['Path']+'` | '+str(item['Lines'])+' | `'+item['SHA256']+'` |')
parts.append('\nEvidence inventory: audit-report.md; findings.json; manifest-start.json; manifest-end.json; read-coverage.jsonl; coverage-verification.json; git-status-start.txt; git-status-end.txt; source snapshot/; probe_owned.py/probes.json/probes.log; probe_followup.py/followup-probes.json/followup-probes.log; probe_publication_controls.py/publication-controls.json/publication-controls.log; verify_coverage.py.\n')
(OUT/'audit-report.md').write_text('\n'.join(parts)+'\n',encoding='utf-8')
print(json.dumps({'report':str(OUT/'audit-report.md'),'findings':len(findings),'severity_counts':{'HIGH':1,'MEDIUM':9},'owned_files':len(manifest),'owned_lines':sum(i['Lines'] for i in manifest),'report_bytes':(OUT/'audit-report.md').stat().st_size}))
