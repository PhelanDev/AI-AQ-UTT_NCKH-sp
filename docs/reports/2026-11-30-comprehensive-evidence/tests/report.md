# Read-only tests audit - 2026-11-30

HEAD: `31c72fee908cc21a1d01162e148d05a5651f4cc6`; reviewed the existing dirty working tree at `D:\AQ`.

All 100 files recursively under `tests/` were read: 52 Python sources, 11,269 lines, and 48 compiled caches. Sources were emitted in chunks of at most 160 lines; all 96 chunks are accounted for. Two truncated/encoding-affected reads were repeated completely. Every source and cache has SHA-256 and size recorded. The ignored 18-line stress wrapper under `.agents/teamwork/explorer_m4_r2_3/` was also read fully. No test/source was edited. Final hashes match the initial inventory for all 100 files. Saved evidence and source snapshots exist only in this unique TEMP directory.

The full suite was run by the main agent, not repeated here: 802 passed, 4 failed, 3 warnings, approximately 716.71 seconds. The main XML contains 806 cases, zero skips, and four failures. Its isolated map timing rerun passed (1 passed in 3.53s). This audit ran eight bounded, in-memory fault-injection probes and the five explicitly excluded DOCX tests. Fault injections change only temporary Python process memory; a probe passing means an original check accepted deliberately invalid behavior, not that the production artifact currently contains that injected fault.

## Verified test defects

### T1 - High / P1: the 155-case E2E suite accepts unavailable production modules

Anchors: `tests/e2e/__init__.py:26`, `tests/e2e/test_tier3_combinations.py:157`, `:183`, `:230`, `:242`; `tests/e2e/test_tier4_scenarios.py:143`; `tests/e2e/test_tier1_features.py:732`.

The package catches production import failures, then the scenarios primarily check their own mathematical oracles, dummy torch layers, or fixed answers. The ONNX pipeline adds noise to a PyTorch result (`y_sim_onnx = y_torch + ...`) without exporting or loading ONNX. Source localization checks a literal estimated coordinate; the hardware budget checks literal latency/memory values.

Reproduction: from `D:\AQ`, run `python -X utf8 -B <evidence-dir>\focused_probes.py e2e`. The probe blocks imports of production simulator, pipeline, spatial, forecasting, anomaly, central, exporter and benchmark modules. Because `pi/__init__.py:29` eagerly imports the simulator, blocked imports repeatedly fail there; the E2E package catches those failures. **All 155 original test cases pass, zero skipped.** Thus unavailable operational pipelines still receive the complete E2E pass count. This is especially misleading for export parity, physical localization, and hardware performance. Other default tests genuinely exercise production behavior; this finding concerns the E2E claims.

Evidence: `probe-e2e.json`, `probe-e2e.log`, immutable `source-snapshots/tests/e2e/`.

### T2 - High / P1: stress parity silently drops NaN comparisons

Anchors: `tests/test_challenger_m2_adversarial.py:247`-252; the same accumulator defect exists at `tests/test_m3_adversarial.py:184`-196.

`np.max(abs(...))` returns NaN when a runtime output contains NaNs. `if diff > max_diff` is false for NaN, so the failed batch never updates the finite maximum. The final scalar assertion can pass.

Reproduction: `python -X utf8 -B <evidence-dir>\focused_probes.py parity`. This uses the real checkpoint and real ONNX session, but replaces ONNX outputs with NaNs only for batch size 16. **The original 1,000-batch test passes:** 200 bad batches, 153,600 NaN output elements; it prints a maximum difference of `4.76837158e-07`. Batch-sensitive faults are the exact scenario the stress test advertises. A basic one-batch parity test is not an equivalent guard. The M3 sibling is source-confirmed, not separately rerun.

Evidence: `probe-parity.json`, `probe-parity-stdout.log`.

### T3 - Medium / P2: the EPA bin and chronology tests cannot fail on bad model quality or leakage

Anchors: `tests/adversarial_epa_m1_test.py:43`, `:65`, `:88`, `:173`, `:226`.

Both pytest-discovered functions print outcomes but contain no assertions. The chronology function prints exact shared train/test keys without rejecting any. It also evaluates the existing checkpoint on a sorted subset and calls those samples "unseen future samples" without establishing that the checkpoint excluded them; that printout is not proof of out-of-time training.

Reproduction: `python -X utf8 -B <evidence-dir>\focused_probes.py epa`. Replace only the coefficient-producing model in memory with a model that always emits zero, retaining the real test CSV, scaler and original test body. **The original EPA bin test returns successfully with R^2 -2.63025875381902 and MAE 10.026633262634277.** Every humidity bin is negative; it still passes.

The newer Lite/native release tests do enforce real quality and produced the main suite's three model-quality failures. This is not a claim that the entire suite lacks an M1 quality gate.

Evidence: `probe-epa.json`, `probe-epa-stdout.log`; assertion counts in `test-function-index.json`.

### T4 - Medium / P2: the 240,000-horizon interval stress check bypasses runtime interval generation

Anchors: `tests/test_challenger_m2_adversarial.py:147`, `:186`-195. Runtime: `pi/central_engine.py:196`-223.

The test runs an ONNX point forecaster, then creates/clamps P10/P90 inside the test using a copied symmetric `1.2816 * h_std` formula. Runtime now uses signed residual calibration and a calibrated median. The test proves ordering of its own construction, even if operational interval generation is broken.

Reproduction: `python -X utf8 -B <evidence-dir>\focused_probes.py intervals`. Make the real engine's `_prediction_intervals` raise `AssertionError` if called; execute the original 10,000-frame test. **It passes all 240,000 advertised horizons and invokes the runtime method zero times.**

`tests/test_central_runtime_contracts.py:61` genuinely checks signed intervals, and `tests/run_m2_10k_monotonicity_stress.py` calls runtime and checks finite values and lengths. Those checks must not be credited to this disconnected batched stress test.

Evidence: `probe-intervals.json`.

### T5 - Medium / P2: the central "quality lock" accepts below-contract and impossible metadata

Anchors: `tests/test_regression_locks.py:23`, `:26`, `:29`-45; related unbound training-log claims at `tests/test_m3_adversarial.py:68`-125.

The documented thresholds are overall validation R^2 >=0.45 and +6h R^2 >=0.50. Executable assertions use >=0.40 and >=0.45. The lock reads a JSON file without checkpoint/dataset binding or inference and performs no finite/range validation. Central parity checks establish numerical agreement between model formats, not holdout quality. The newer inventory explicitly discloses that central dataset quality is not re-evaluated (`tests/test_artifact_release_contracts.py:357`).

Reproduction: `python -X utf8 -B <evidence-dir>\focused_probes.py quality`. Redirect only this test's metadata read to evidence files. **The original test passes with overall R^2 0.41 and +6h R^2 0.46**, below its own documented acceptance contract. It also passes R^2=+Infinity at every horizon and reconstruction error=-Infinity. Both exact candidate files are saved. Retaining old satisfactory JSON after replacing a same-format model is also invisible to this quality test, because it never loads the model.

Evidence: `probe-quality.json`, `probe-quality-case-0.json`, `probe-quality-case-1.json`.

### T6 - Medium / P2: the PM10/gas regression checks accept a constant, always-fire engine

Anchors: `tests/test_audit_fixes.py:26`-40 and `:69`-84. Actual label: `pi/anomaly_engine.py:134`, `:160`.

The PM10 test constructs two materially different PM10 inputs but asserts only that both outputs are non-null. The gas test forbids the obsolete string `Fire / Biomass Burning`; production uses `Fire/Combustion`. Its positive case likewise checks only non-null output.

Reproduction: `python -X utf8 -B <evidence-dir>\focused_probes.py auditfixes`. Replace the engine with one that ignores all channels and always returns `Fire/Combustion`, class 1. **Both original tests pass**, including the dust case with normal gas readings. The four submitted input arrays are recorded. Newer `test_central_runtime_contracts.py:22` protects PM-only non-fire behavior with class IDs, so this finding describes ineffective older regression evidence rather than a total absence of protection.

Evidence: `probe-auditfixes.json`.

### T7 - Medium / P2: missing native payload output passes the firmware wire-contract checker

Anchors: `tests/test_firmware_audit_contracts.py:34`-40 and `:125`-131.

The helper validates only lines beginning `PAYLOAD ` and never requires such a line. A native process that exits 0 but emits no serialized packet therefore bypasses all JSON key/value, sensor-fault and correction-mode assertions.

Reproduction: `python -X utf8 -B <evidence-dir>\focused_probes.py empty_payload`. Supply an in-memory subprocess result with return code 0 and empty stdout/stderr to the original parametrized test for `s8_only_fallback` and `sgp41_crc_fault`. **Both original tests pass.** No native build was run by this probe. Separate round-trip tests require payloads for other cases; they do not exercise these two partial-gas cases.

Evidence: `probe-empty_payload.json`.

### T8 - Medium / P2: the backfill "packet parsing" test accepts payloads the gateway rejects

Anchor: `tests/test_store_and_forward_sync.py:23`-60. Consumer: `pi/telemetry_store.py:26`-30, `:56`-62.

The function never calls its `app_state` fixture or a parser. It asserts only booleans/bits in its own literal dictionaries. Both payloads target `esp32s3_node_01` rather than the installed `STATION_01`, and omit required PM10. It can pass while its advertised wire payload cannot be delivered.

Reproduction: `python -X utf8 -B <evidence-dir>\focused_probes.py backfill_fixture`. Pass an object that raises on any gateway access. **The original test passes with zero gateway accesses.** Extract both exact dictionaries and call the real `validate_packet`: each raises `Unknown station_id; this gateway serves STATION_01`; changing only the ID then raises `Missing required channel: pm10`.

The companion server test at line 62 and newer HTTP/SQLite round trips use valid payloads and are meaningful. The backfill bit 0x02 itself is current (`esp/include/display_mqtt_hal.h:80`) and is not a finding.

Evidence: `probe-backfill_fixture.json`.

### T9 - Medium / P2: the excluded DOCX acceptance check is disconnected and does not match the current report

Anchors: `pytest.ini:3`; `tests/test_docx_report_verification.py:28`-38, `:90`, `:132`, `:240`, `:275`.

The default full suite excludes all five verifier cases. Explicit execution, without changing repository config, gives **four failures and one pass**: 154 paragraphs versus a >400 requirement; zero expected figure captions versus four; two occurrences of a forbidden phrase; and missing `Magnus-Tetens`. The forbidden phrase is in a sentence explaining why solar power cannot support a high-power alternative, and the same occurrence is counted again from raw XML. This lexical check rejects contextual discussion rather than establishing a design violation. Other hardcoded required values include a 19,297-parameter historical model, 112,117 samples and a 55% gate; they are not bound to the deployed release.

Reproduction used:

```powershell
python -X utf8 -B -m pytest tests/test_docx_report_verification.py -o addopts= -p no:cacheprovider -s --basetemp <evidence-dir>\docx-pytest-temp --junitxml <evidence-dir>\docx-pytest.xml
```

These results establish that the current DOCX verifier cannot be counted as current passing acceptance evidence. They do not establish four substantive document defects; the docs auditor owns document requirements. Simply enabling the old check would also enforce stale content requirements.

Evidence: `docx-pytest.xml`, `docx-pytest.log`.

## Coverage of defects already verified by main

These are coverage mappings, not duplicate probe runs or additional independent discoveries.

- **Demo data becomes live after persistence/restart.** Main's `runtime-probes.json` records 96 synthetic rows reused by a non-demo instance, `data_status=LIVE`, `demo_mode=false`, forecast `COMPLETED`. Relevant production: `pi/web_server.py:79`-86 and `:90`-118. `tests/test_gateway_event_contracts.py:33` checks empty ordinary startup; `:84` checks restart of real data, but neither crosses demo-to-non-demo with the same persistent DB. No test source references `demo_mode`. Existing startup/restart assertions therefore do not test the confirmed provenance failure.
- **Constant-target R^2 reports perfection for arbitrary errors.** Main recorded `calculate_metrics(zeros(24), full(24,100))` -> R^2 1.0, MAE/RMSE 100. Production branch: `pi/forecasting_engine.py:120`. No test source calls `calculate_metrics`. The apparent R^2 unit check at `tests/e2e/test_tier1_features.py:544` computes its own formula only on nonconstant perfect predictions. `test_model_improvement_contracts.py:45` tests loss weights for constant targets, not this metric. These do not catch the confirmed numerical contract defect.

## Existing failures and genuine guarantees

The main suite correctly rejects deployed Lite quality at `tests/test_challenger_m1_r2_adversarial.py:309` and `tests/test_deep_learning_upgrade_4phases.py:44`, `:57`: measured EPA R^2 `0.07873088121414185` against >=0.795, overall `0.7388366460800171`, wet-season `0.5248355865478516` against >=0.80. The first two failures share the same EPA result, not independent datasets.

The fourth failure is the 20-iteration map benchmark at `tests/test_v5_multitier_dynamic_stations.py:146`, 3.94843ms against <2.5ms. Main's single focused rerun passes. This is load-sensitive timing evidence, not a reproduced persistent map correctness defect.

Several recent contract families provide real assertions: measured-channel preservation; strict HTTP payload validation; delivery acknowledgement after durable commit and inference failures; idempotent retries and restart persistence; firmware producer->HTTP->SQLite round trips; scalar/batch/native parity; model/scaler hashes; signed calibration and its exact zero boundary; disjoint train/selection/calibration/holdout windows; copied-station rejection; source lineage; publication rollback; absolute RSS rather than delta-only memory reporting. The file-by-file inventory identifies these so they are not confused with the false passes above.

## Scope and evidence index

- `all-files-read.md` / `all-files-read.json`: complete file list, SHA-256, size, line count and actual read ranges; includes 100 tests files, ignored wrapper, targeted source/config and main evidence.
- `manifest.json`, `chunks.json`, `reads.jsonl`: initial recursive inventory and complete 96-chunk source read ledger.
- `coverage.md`: one row for every Python source, concrete coverage and identified limitations; main-run case/failure counts.
- `test-function-index.json`: every test function with source line and Python `assert` count. `unittest` assertions are method calls, so zero AST `assert` nodes alone is not a defect.
- `source-snapshots/`: exact reviewed copies of all 52 test sources, ignored wrapper, pytest.ini and .gitignore.
- `focused_probes.py` with eight `probe-*.json` result files: reproducible bounded fault-injection evidence. Run from `D:\AQ` with `python -X utf8 -B`, not pytest.
- `main-suite-observed.json`: all main suite failure records; `docx-pytest.xml` and log: separately executed excluded cases.
- `integrity-after-probes.json`: all 100 initial tests files unchanged, same HEAD.

Browser smoke and standalone M4/full M2 stress scripts were fully reviewed but not independently executed; the explicit batched interval test was executed as the bounded probe above. This tests audit lane had access to a stale GitNexus snapshot pointing to E:\AQ; its query returned only E2E definitions, so this lane relied on current D:\AQ files and exact original test bodies. The main agent separately rebuilt and used the correct index, AQ-comprehensive-20261130. This snapshot limitation applies only to the tests audit lane. No index refresh was performed by this lane.
