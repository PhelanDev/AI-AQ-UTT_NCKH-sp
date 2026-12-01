# Coverage inventory

All 52 Python sources were fully reviewed. Counts below come from the main agent's single full pytest run; scripts/support files with zero cases were reviewed but not collected. This is a contract map, not measured line coverage or a claim of exhaustive correctness. Findings T1?T9 are proved in report.md.

| File | Lines | Main cases / failures | Actual checks and concrete limitations |
| --- | ---: | ---: | --- |
| `tests/adversarial_epa_m1_test.py` | 238 | 2 / 0 | EPA bins and chronological diagnostics; T3: both discovered tests print without assertions. |
| `tests/adversarial_m4_stress_harness.py` | 364 | 0 / 0 | Standalone continuity, EPA, quantile, SVD and station-fault challenges; not collected. Uses historical SVD<0.90 criterion; not run. |
| `tests/dashboard_browser_smoke.py` | 82 | 0 / 0 | Optional real Chromium: CDN outage, telemetry, backfill, four-channel forecast, mobile width, token error. Not part of default pytest; not run here. |
| `tests/e2e/__init__.py` | 241 | 0 / 0 | Reference oracles and optional production imports; T1 catches unavailable operational modules. |
| `tests/e2e/test_runner.py` | 238 | 0 / 0 | Custom unittest reporting/runner; T1 acceptance is based on detached E2E cases. Skips are reported separately but do not fail tiers. |
| `tests/e2e/test_tier1_features.py` | 915 | 100 / 0 | 100 feature cases; T1 literal/dummy/oracle evidence; local R2 formula does not call production calculate_metrics. |
| `tests/e2e/test_tier2_boundaries.py` | 258 | 30 / 0 | 30 oracle/dummy-layer boundary cases; T1 passes with production unavailable. |
| `tests/e2e/test_tier3_combinations.py` | 248 | 7 / 0 | 7 claimed integration pipelines; T1 dummy forecast/AE, formula calibration and simulated ONNX parity. |
| `tests/e2e/test_tier4_scenarios.py` | 200 | 18 / 0 | 18 atmospheric/fire/drift scenarios; T1 literal localization/confidence and test-local classification. |
| `tests/measure_m3_2_metrics.py` | 102 | 0 / 0 | Standalone diagnostic prints for fault ratios, cold starts and fire; no acceptance assertions, not collected or run. |
| `tests/run_m2_10k_monotonicity_stress.py` | 205 | 0 / 0 | Standalone real runtime monotonicity: lengths, finite values, counts and exceptions; stronger than copied batched test T4. Not run here. |
| `tests/test_15min_duty_cycle_sync.py` | 226 | 10 / 0 | Duty timing constants, heatmap physics/shape/speed, periodic central cycle and compatibility. |
| `tests/test_adversarial_m3_2_sensitivity.py` | 205 | 40 / 0 | Real multi/single-station spikes, cold history windows and combustion discrimination. |
| `tests/test_artifact_release_contracts.py` | 419 | 28 / 0 | Native scalar/batch parity, measured hash-bound release report, failed quality rejection, staged publication/rollback. Central inventory explicitly reports metadata-only quality. |
| `tests/test_audit_fixes.py` | 132 | 5 / 0 | CWD weights, marker/forecast consistency and HTTP ingestion; T6 PM10/gas assertions accept always-fire output. |
| `tests/test_benchmark_memory_contracts.py` | 232 | 30 / 0 | Absolute peak RSS, transient sampling, finite limits, failure cleanup and actual host/model measurement contracts. |
| `tests/test_causal_calibration.py` | 202 | 53 / 0 | Causal stream/batch state, exact gap boundaries, duplicate idempotency, physical input validation, unrounded quality requirements. |
| `tests/test_causal_calibrator_evaluation.py` | 121 | 19 / 0 | Evaluation path isolation, lineage join, frozen hashes and ensemble/feature contracts. |
| `tests/test_central_engine_init.py` | 13 | 1 / 0 | Initialization and ring buffer only; no custom checkpoint runtime/backend binding. |
| `tests/test_central_runtime_contracts.py` | 167 | 24 / 0 | Fail-closed weights; measured gas/PM channels; timestamp phases; signed intervals, bad binding/metadata rejection, four-channel parity. Protects behavior missing in T4/T6. |
| `tests/test_challenger_adversarial.py` | 287 | 6 / 0 | Real calibration/swelling/condensation, smoke/fog and test-set performance comparisons. |
| `tests/test_challenger_m1_deeplearning.py` | 260 | 16 / 0 | Humidity/CO2 continuity, extreme inputs and native Lite grid parity. |
| `tests/test_challenger_m1_r2_adversarial.py` | 330 | 30 / 1 | Native release boundary/extreme tests and EPA holdout gate; main failure at line309 is real measured low quality. |
| `tests/test_challenger_m2_adversarial.py` | 301 | 23 / 0 | Real surges, 500 runtime interval frames and short history robustness; T2 NaN parity false pass, T4 detached 10k interval check. |
| `tests/test_challenger_m3_phase4_adversarial.py` | 222 | 4 / 0 | Independent/copy station contracts, seed stability, natural-wind false alarms and anomaly positive control. |
| `tests/test_challenger_m4_r2_multiseed_stress.py` | 280 | 8 / 0 | Multi-seed spatial matrices, forecast bounds/surges, anomaly controls, NaN inputs and deliquescence boundaries. |
| `tests/test_deep_learning_upgrade_4phases.py` | 151 | 6 / 2 | Native M1 quality, single-station GRU continuity, calibrated intervals, temporal anomaly; main two failures measure low Lite quality. |
| `tests/test_docx_report_verification.py` | 291 | 0 / 0 | Five hardcoded DOCX format/content gates excluded by config; explicit run1pass4fail; T9 details stale criteria/contextual lexical rejection. |
| `tests/test_firmware_audit_contracts.py` | 236 | 42 / 0 | Native C++ cases and firmware?HTTP?SQLite round trips; T7 missing PAYLOAD output skips partial-gas assertions. |
| `tests/test_gateway_event_contracts.py` | 333 | 44 / 0 | Real event-time/durable HTTP contracts: invalid input atomicity, retry/restart, gaps/staleness, faults, auth and inference failure. Missing confirmed demo?live provenance boundary. |
| `tests/test_idw_unified.py` | 15 | 1 / 0 | IDW unified heatmap smoke/shape check. |
| `tests/test_m1_adversarial.py` | 318 | 13 / 0 | Simulator extremes, real finite dataset, temporal split/scaler isolation, AQI/cliff/broadcast regressions. |
| `tests/test_m1_simulation.py` | 466 | 24 / 0 | Real simulator/config/dewpoint/sensor filter/calibration/AQI, chronological data pipeline and reproducibility. |
| `tests/test_m3_adversarial.py` | 257 | 5 / 0 | Training log claims, actual format parity/latency/dropout; T2 nonfinite parity accumulator; historical logs are not model-bound quality evaluation. |
| `tests/test_model_improvement_contracts.py` | 200 | 32 / 0 | Domain loss weights, worst-domain selection, restoration, exact affine-copy/ULP tests, dataset readiness and no invalid-data writes. Constant-target test concerns weights, not production R2. |
| `tests/test_multisensor_training.py` | 123 | 4 / 0 | Fusion schema, calibration discrimination, model parity/reconstruction; forecaster-convergence name/doc does not constitute fresh holdout R2 evaluation. |
| `tests/test_physical_calibrator_experiments.py` | 75 | 18 / 0 | Physical features, precision, chronology, source/gap errors and active-deployment write isolation. |
| `tests/test_regression_locks.py` | 81 | 2 / 0 | T5 accepts weaker-than-documented and nonfinite quality metadata; separate real format parity does not prove quality. |
| `tests/test_retraining_contracts.py` | 253 | 26 / 0 | Correction versions, training/native parity, temporal folds, publication rollback, restored artifacts/receipt and test-label isolation. |
| `tests/test_shallow_autoencoder.py` | 33 | 2 / 0 | AE architecture and adaptive anomaly MSE behavior. |
| `tests/test_single_station_exhibition.py` | 166 | 18 / 0 | Installed single station, four-channel invariants, deterministic temporal detector, threshold nextafter, missing weights/calibration, parity and surge continuity. |
| `tests/test_single_station_neural_forecaster.py` | 133 | 4 / 0 | Feature clock/channel contract, custom model dimensions/batch parity, exact duplicates/fold gaps, artifact binding/parity and stored holdout metrics. |
| `tests/test_source_remediation_contracts.py` | 273 | 27 / 0 | EPA lineage and purge boundaries, timestamp joins, physical device identity, manifest/hash binding, context isolation and atomic export rollback. |
| `tests/test_standard_mlp_lite_training_contract.py` | 29 | 2 / 0 | Balanced domain selection score and EPA-vs-simulation selection tradeoff. |
| `tests/test_store_and_forward_sync.py` | 79 | 2 / 0 | T8 literal packet self-check never parses invalid wire fixtures; companion real server test verifies ordered backfill/insufficient history. |
| `tests/test_tinyml_mlp_verification.py` | 37 | 2 / 0 | Lite parameter/INT8 header bounds and multiplier behavior; not standalone holdout quality evidence. |
| `tests/test_training_data_contracts.py` | 303 | 22 / 0 | Station grouping, channels/time order, gas proxies, fold/test-label isolation, signed quantiles, postprocessing and exact model/normalizer binding. |
| `tests/test_unified_central_ai.py` | 47 | 1 / 0 | Unified architecture and actual ONNX/checkpoint format parity; no standalone dataset-quality evaluation. |
| `tests/test_v5_multitier_dynamic_stations.py` | 302 | 9 / 1 | N1/N2/N8/N12 spatial validity, multistep compatibility and central scaling. Main 3.948ms timing failure; focused rerun passes. |
| `tests/test_v5_prototype_and_heatmap.py` | 209 | 6 / 0 | Single-station plume, anisotropy, scale adaptation and forecast physical scale. |
| `tests/test_vn_aqi_consistency.py` | 134 | 27 / 0 | VN-AQI across scalar/vector/native boundary nextafter, telemetry current/history/store and explicit EPA compatibility. |
| `tests/test_web_server.py` | 237 | 13 / 0 | Live HTTP responses and forecast fan after96 real fixture packets; many frontend checks inspect HTML strings. Optional browser smoke supplies DOM behavior separately; no demo transition coverage. |

The ignored `.agents/teamwork/explorer_m4_r2_3/test_with_challenger_stress.py` (18 lines) imports a vectorized replacement and an old `pi.test_challenger_m4_2_pi5_stress` harness. It is agent scratch code excluded by .gitignore and is not part of the default test run. Its contents and hash are included in the full read ledger.

For the complete 100-file tests tree including all48 caches, see all-files-read.md and manifest.json.
