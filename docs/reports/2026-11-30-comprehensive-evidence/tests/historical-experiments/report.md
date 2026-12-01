# Historical custom experiment/control source audit

Completed against D:\AQ on 2026-11-30. No source edits, imports of project scripts, model fitting, training, or numerical evaluation were performed. Saved evidence is confined to this TEMP historical-experiments directory.

## Scope and completed coverage

The initial inventory found25 .py/.snapshot files outside directories named source-snapshot, source_snapshot, source-snapshot-before and snapshots:5,371lines. Per the main agent's clarification,10of those files /4,184lines were already covered by Peirce's historical-snapshots/historical-readledger.json, with matching SHA-256 and all_lines_accounted_for=true. Those overlapping copied/baseline scripts were not reread as a second task.

This lane FULLY READ the remaining15custom scripts, totaling1,187lines. Each was inspected as original numbered source in chunks of at most120lines; every file has full1..EOF range coverage, line count, byte size, SHA-256 and semantic notes. Truncated outputs were reread. The15paths exactly match Peirce's other-run-source-handoff.json. A further250-line baseline test snapshot was also fully emitted/read before the ownership overlap was resolved; it is already Peirce-owned and is not counted as a custom script.

The final cross-lane join includes ALL55 .py/.snapshot files recursively under mlops/runs, including the30files in the excluded snapshot directories:15custom files from this lane plus40files from Peirce. All hashes match. **No uncovered .py/.snapshot source paths remain in this union.** This is a source-coverage join, not a claim that either lane executed historical scripts or validated their numeric output logs. Numeric logs/results remain assigned to the web agent. The main agent owns the broader frozen477 inventory union.

The semantic ledger is historical-readledger.md (15individual narratives) and semantic-readledger.json. historical-readledger.json provides simple path/hash/lines/ranges fields for joining to the main inventory. complete-runs-source-union.json lists all55files with coverage owner and gaps=[]. ownership-union.json explains the original25-file overlap.

## H1 - Medium / P2: evidence recorders can assert successful browser/EPA outcomes without measuring or checking them

1. `mlops/runs/2026-11-30-single-station/record_evidence.py:30-34` builds a literal dictionary containing browser version158.0.8127.88, status PASS, empty page_errors, blocked external dependencies and forecast_method damped_holt_single_station. The dictionary says its evidence is recorded stdout from a completed browser smoke invocation, but the recorder neither launches that invocation nor reads/validates its stdout. It writes browser-smoke.json from those literals and embeds the same dictionary into the report at57. The recorder does validate unrelated protected hashes, JUnit totals and candidate hashes; none establishes that a browser run succeeded.

Reproducible scenario: retain the other required artifacts, but provide no browser execution output, or allow a separate browser run to fail. The assignments at30-34 still produce the same PASS dictionary; no browser output is an input. AST-only inspection in literal-evidence-proof.json extracts every literal and confirms the imports are hashlib,json,pathlib,xml.etree.ElementTree. No training or browser execution is needed to prove the unconditional result. The literal forecast method also describes the historical statistical forecast, whereas the current smoke script reviewed earlier expects the GRU method. The historical value need not be deleted, but it cannot establish a fresh current browser pass.

2. `mlops/runs/2026-11-30-threshold-push/record_evidence.py:85-91` writes the literal status 'EPA thresholds passed by staged causal models; all-domain release remains blocked'. Its candidate assertions at54-55 require published=False and quality_passed=False. They do not require EPA R2 or MAE acceptance checks to pass. A correctly hash-bound evaluation with failing EPA checks can satisfy those predicates and still receive the successful EPA headline. Hash consistency proves which bytes were attached, not that this headline follows from their values. This is a source-confirmed conditional false claim; numeric historical results were not re-evaluated in this lane.

Impact: regenerating these evidence files can create a successful acceptance statement independently of the corresponding result. This is a report/evidence integrity flaw, not proof that the original browser run failed or that recorded historical EPA metrics were fabricated. Preserve literal historical observations as attributed records, and require parsed run output or explicit relevant acceptance predicates before emitting success.

## Remaining concrete evidence/interpretation limits

These are bounded limits of the reviewed historical scripts, not additional proved current runtime regressions.

- **Selection-to-model binding is not persisted by the early tree study.** source_boosted_diagnostic.py:66-76 writes selected.joblib plus selected metrics without storing the model hash in the selection record. evaluate_frozen_physical.py:15-22 hashes whatever selection/model files exist at evaluation time and labels the JSON selection as selected_before_test. Replacing selected.joblib after selection but before evaluation is not detected by a selection-time hash comparison. The resulting report identifies the current file but cannot independently establish that it is the file that earned the recorded selection score. The evaluator correctly discloses a previously inspected historical test at23; it is not a claim of blind field acceptance. It also overwrites its report and does not enforce exactly one historical test access despite the module's 'One historical-test read' wording.
- **The earliest validation EPA split is an unpurged file-order split.** validation_experiment.py:20-23 shuffles simulation and holds out the last10percent of EPA rows without source lineage sorting or a48h purge. Its min-domain selection R2 at68-75 therefore cannot be treated as the later chronological EPA validation guarantee. Later boosted_diagnostic.py:23-37 and expanded_fit_diagnostic.py:11-21 do use explicit lineage/boundaries; do not conflate the stages.
- **Some apparent quality numbers are fitted selection scores.** local_study.py:55-64 optimizes convex ensemble weights directly against selection labels and reports metrics on those same labels. residual_study.py:52-69, joint_study.py:52-67, temporal_study.py:73-82 and joint_temporal_study.py:118-129 also select model/iteration using their selection metrics. These scripts label historical_test_opened=False and unpublished; their numbers are selection evidence, not an independent test guarantee.
- **A saved diagnostic score is not always a saved candidate.** source_diagnostic.py:50-53 saves best epoch/metrics JSON but never the corresponding network parameters or normalization arrays. That particular diagnostic cannot be used as a frozen-loadable candidate. The separate tree and Lite scripts do save model artifacts.
- **Physical-input fidelity differs by study.** expanded_fit_diagnostic.py:25-34 creates a proxy PM ratio and seeded random CO2/gas channels, and explicitly discloses them in its report at57. eight_feature_diagnostic.py:49 likewise warns that legacy EPA gas/ratio inputs are proxies unavailable on the installed prototype. The four-channel source/tree and temporal studies use PM, dual-sensor difference, temperature and RH. Their results are not interchangeable ESP release evaluations.
- **Random simulation selection is not an unseen-time simulation holdout.** joint_temporal_study.py:81-99 first builds causal physical history and then randomly assigns10percent of simulation rows to selection. It restores exact source rows and excludes target history, but this split should not be described as a chronological unseen-period holdout. The historical evaluator is separate and explicitly marks its previously inspected scope.
- **Historical recorders are version-specific.** single-station record_evidence.py:29 requires690tests/687passes; threshold-push record_evidence.py:38 requires762tests/759passes and72new contracts. These are deliberate recorded-stage expectations and will reject today's806-case suite. They are not current full-suite runners. The current main run remains802passed/4failed.
- **Frozen input files are often assumed rather than verified on read.** joint_study.py:17 and joint_temporal_study.py:91,102 consume precomputed folds/baseline arrays without comparing an expected hash. The later evaluator hashes selected code/model/source files before reading the benchmark and checks exact source reconstruction, which materially improves evaluation attribution. It does not retrospectively supply selection-time binding for every upstream fold file.

## Positive controls traced in source

The review found real safeguards, not only limitations:

- expanded_fit_diagnostic.py:47-56 restores its selected state and saves checkpoint/scaler before opening the historical benchmark. It does not select an epoch on that benchmark in its loop.
- boosted_diagnostic.py:31-49 excludes already represented source rows and excludes all extra labels at/after selection_start minus48hours.
- source_boosted_diagnostic.py:28-42 sorts source dates and purges48hours before selection; its inputs contain four physical channels, not site/date/gas regressors.
- temporal_study.py:39-60 uses sensor identity only to route causal raw state, resets gaps>24hours, does not advance EWMA twice for an exact duplicate timestamp, and excludes target labels from features. Raw history can legitimately cross the label purge; this is not target leakage.
- joint_temporal_study.py:75-79 demands exact equality to legacy simulation training fields rather than an approximate join; evaluate_joint_temporal.py:72-77 does the equivalent for historical simulation test rows and at101-102 checks current physical inputs.
- local_study.py:17-18 and residual_study.py:20-21 refuse to overwrite frozen studies. Joint/temporal output directories use exist_ok=False; selected evaluation paths under active esp/pi/model/data directories are rejected.
- evaluate_joint_temporal.py:110-117 derives quality_checks and quality_passed from acceptance_checks and explicitly reports unpublished, native_verified=False and previously inspected historical scope. The literal summary problem is in the recorder, not this computed quality result.
- threshold-push record_evidence.py:45-53 verifies manifest/model/encoder/source hashes and at106 verifies saved evidence hashes again. Those checks should be retained while replacing literal success claims with predicates.

## Files and handoff

- historical-readledger.json:15custom paths with full read ranges, SHA-256, sizes and line counts.
- historical-readledger.md and semantic-readledger.json: purpose, control flow, fit/selection/test boundaries, writes, concrete limits and source anchors for every custom file.
- complete-runs-source-union.json: all55 .py/.snapshot paths; tests versus MLOps ownership; zero gaps.
- ownership-union.json: original25-path inventory split into15custom plus10matching Peirce records, with external ledger path/hash.
- inventory.json: complete initial discovery and exact excluded directory names/paths.
- reads.jsonl and chunks.json: actual numbered read ranges; rereads are retained. Machine read coverage alone is not used as semantic review; the per-file narratives record that review.
- reviewed-source/: exact original copies of the15custom scripts saved in TEMP.
- literal-evidence-proof.json: non-executing AST extraction supporting H1.

No evidence logs or training outcomes were regenerated. No further custom source coverage gaps remain after joining Peirce's ledger; unresolved work is historical numeric-output interpretation assigned elsewhere and any desired remediation, which this read-only task did not authorize.
