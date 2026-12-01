Read-only MLOps comprehensive audit — November 30, 2026

Current disk: D:\AQ, HEAD `31c72fee908cc21a1d01162e148d05a5651f4cc6`, dirty before and after review. All 35 owned files were read fully (9,019 lines), including every Python/bat recursively under mlops/scripts, both mlops/data/*.py, mlops/README.md and requirements-experiments.txt. The read ledger covers every line; current hashes equal the starting manifest for all35 files. Git porcelain status is unchanged. No training, optimizer steps, model export, publication, repository edits or artifact changes were performed. All evidence is contained in this TEMP directory.

Found10 verified findings:1 HIGH,9 MEDIUM. Findings cover the complete owned surface, including pre-existing code; they are not restricted to the working-tree diff. Exact source snapshots are under snapshot/. Source and executable probes are the primary evidence; no conclusion relies on the old E:\AQ GitNexus index.

**MLOPS-01 · HIGH · mlops/scripts/train_unified_central_ai.py:555 — Rejected unified training has already overwritten the active checkpoint**

Related anchors: `mlops/scripts/train_unified_central_ai.py:585`, `mlops/scripts/train_all_lite.py:38`.

Reproducer: Run probe_owned.py. Its unified_writes_before_quality_gate probe executes the exact best-checkpoint AST branch plus post-loop acceptance gate, with val_loss improving and horizon R2=-0.5/-2. All torch.save calls are intercepted in memory. It records a write to mlops/models/central_unified_ai.pt, then the expected quality assertion fails.

Consequence: The direct CLI/default output path can replace the deployed PT on a rejected run while ONNX, normalizer metadata and calibration still belong to the previous run. An interruption or export/calibration error has the same partial-bundle risk. train_all_lite invokes this trainer directly after its M1 step; only the dedicated guarded retrainer stages the central bundle.

Fix: Train and export every central artifact to a candidate directory, enforce finite quality/parity/calibration checks, then publish the complete bound group with rollback. Route direct/default wrappers through that implementation.

Executable/recorded evidence: `probe_owned.py`, `probes.json#unified_writes_before_quality_gate`.

**MLOPS-02 · MEDIUM · mlops/scripts/artifact_release.py:462 — --all-models omits the default single-station forecaster**

Related anchors: `mlops/scripts/artifact_release.py:581`, `mlops/scripts/artifact_release.py:590`, `pi/single_station_engine.py:27`.

Reproducer: Run probe_followup.py; all_models_missing_single_station extracts the actual inventory specification AST. The only central stems are central_forecaster, central_autoencoder and central_unified_ai. system_artifact_report adds M1. The four single_station_forecaster PT/ONNX/params/calibration files exist and Pi declares this checkpoint as its default, yet it is absent.

Consequence: The advertised complete inventory never detects a missing, changed, mismatched or invalid artifact in the active single-station bundle. This is a coverage failure; the current bundle itself is not asserted to be corrupt. Main separately verified its current PT/ONNX parity.

Fix: Register the single-station architecture using metadata dimensions and include checkpoint, ONNX, normalizer and interval sidecar identity, finite/shape checks and batch 1/3 parity. Check expected runtime model coverage explicitly.

Executable/recorded evidence: `probe_followup.py`, `followup-probes.json#all_models_missing_single_station`.

**MLOPS-03 · MEDIUM · mlops/scripts/train_multisensor_resmlp.py:269 — Full ResMLP trainer fails before creating its optimizer**

Related anchors: `mlops/scripts/train_multisensor_resmlp.py:316`, `mlops/scripts/train_multisensor_resmlp.py:491`, `mlops/scripts/train_multisensor_resmlp.py:494`.

Reproducer: Run probe_owned.py. full_trainer_before_optimizer calls the actual train_and_evaluate(epochs=1), replaces only the CSV loader with 20 finite rows, and forbids AdamW. It raises UnboundLocalError for X_test_raw at line269; the optimizer is never reached. After removing that print, line316 independently reads X_epa_te before its line494 assignment.

Consequence: The full trainer cannot start with any valid dataset. Opening the test set earlier to satisfy the log would also defeat the intended post-freeze test boundary.

Fix: Remove the premature test-statistic logs or move them to after the existing post-freeze test load. Keep test loading after checkpoint selection.

Executable/recorded evidence: `probe_owned.py`, `probes.json#full_trainer_before_optimizer`.

**MLOPS-04 · MEDIUM · mlops/scripts/train_and_plot_multinoise.py:61 — Plotting trainer unpacks four values from a five-value anchor API**

Related anchors: `mlops/scripts/train_multisensor_resmlp.py:141`.

Reproducer: Run probe_owned.py. plot_trainer_before_optimizer supplies a finite mocked loader and forbids AdamW, then calls the real run_training_with_logging(epochs=1). It raises ValueError: too many values to unpack (expected 4). The actual helper returns five arrays: features, raw PM, reference, RH and CO2.

Consequence: The training/plotting entrypoint terminates before optimization or useful output.

Fix: Unpack the fifth CO2 array explicitly and use or deliberately ignore it, keeping the producer/consumer contract consistent.

Executable/recorded evidence: `probe_owned.py`, `probes.json#plot_trainer_before_optimizer`.

**MLOPS-05 · MEDIUM · mlops/scripts/fetch_external_datasets.py:128 — Regional downloader joins weather to air quality by row number**

Related anchors: `mlops/scripts/fetch_external_datasets.py:119`, `mlops/scripts/train_unified_central_ai.py:133`, `mlops/scripts/train_single_station_forecaster.py:99`.

Reproducer: Run probe_owned.py. regional_timestamp_join supplies AQ at [00:00,01:00], weather at [01:00,00:00], weather temperatures [31,25]. The real downloader emits 00:00 with 31C; the timestamp-correct value is 25C. HTTP fetches are mocked, so there are no network requests.

Consequence: A reordered, missing or offset weather response silently pairs physical targets with the wrong meteorology in a CSV consumed by forecasting/data-fusion loaders.

Fix: Join both responses by validated timestamp and UTC offset, verify channel lengths and units, and fail on missing alignment. Reuse the stricter alignment contract already implemented in station_sources.grid_station_records.

Executable/recorded evidence: `probe_owned.py`, `probes.json#regional_timestamp_join`.

**MLOPS-06 · MEDIUM · mlops/scripts/station_sources.py:65 — Grid exporter labels unconverted weather wind speeds as m/s**

Related anchors: `mlops/scripts/fetch_real_hanoi_multistation.py:46`, `mlops/scripts/fetch_real_hanoi_multistation_extended.py:53`.

Reproducer: Run probe_owned.py. grid_wind_units passes an otherwise valid response declaring hourly_units.wind_speed_10m=km/h with speed36. The real exporter returns wind_speed_mps=36 rather than10. Neither Hanoi downloader requests an explicit wind_speed_unit, and the mapper never inspects the returned unit.

Consequence: The generated grid-context CSV can have physically mislabeled wind features scaled by3.6. These newer files are context exports, not evidence that the existing M3 measured-data gate has been bypassed.

Fix: Request wind_speed_unit=ms in both downloaders and verify the returned unit, or convert from the declared supported unit and reject unknown units.

Executable/recorded evidence: `probe_owned.py`, `probes.json#grid_wind_units`.

**MLOPS-07 · MEDIUM · mlops/scripts/train_single_station_forecaster.py:136 — Window preprocessing differs between trainer and runtime**

Related anchors: `mlops/scripts/train_single_station_forecaster.py:139`, `pi/single_station_model.py:36`, `pi/single_station_engine.py:153`.

Reproducer: Run probe_owned.py and probe_followup.py. The trainer computes PM differences once for a full segment before slicing windows. A noninitial window therefore starts with the PM difference from a row outside its history; runtime constructs features on exactly24 rows and forces that first difference to0. The synthetic window has19.78154 versus0. The current holdout has2200/2254 nonzero first differences; applying runtime-equivalent features changes forecasts by up to0.1569023 ug/m3.

Consequence: Training, selection, calibration and reported holdout predictions use a feature unavailable under the deployed history contract. On the current model the measured aggregate effect is small: MAE14.318300 becomes14.318304 and coverage69.485729% becomes69.483881%. This is a verified parity bug, not evidence of a large current accuracy collapse.

Fix: Build features for each history window or copy the slice and reset its first PM difference before normalization. Check feature-array equality between a trainer window and the runtime feature builder.

Executable/recorded evidence: `probe_owned.py`, `probes.json#single_window_preprocessing_parity`, `probe_followup.py`, `followup-probes.json#fresh_single_station_holdout`.

**MLOPS-08 · MEDIUM · mlops/scripts/train_single_station_forecaster.py:191 — Per-source percentages produce a pooled holdout that is not forward in global time**

Related anchors: `mlops/scripts/train_single_station_forecaster.py:57`, `mlops/scripts/train_single_station_forecaster.py:206`.

Reproducer: Run probe_followup.py. The real loader and split helpers put HANOI_GROUND test at2024-01-22T10:00+07 through2024-03-08T00:00+07, but put each of the other three kept sources into training through2024-02-27T17:00+07. Each regional training fold contains872 timestamps inside the ground test period. The shared model pools these folds.

Consequence: The combined holdout includes dates whose surrounding-region observations are already in training; checkpoint selection and calibration also occur later than the ground holdout. Thus the reported combined score is not a strictly prospective time-backtest of a single frozen model, despite disjoint per-source rows. This demonstrates temporal contamination, not an identical target-row duplication claim.

Fix: Choose common timestamp boundaries across the pooled station collection, with elapsed-time purges before window construction; report any separate spatial/interpolation evaluation with an explicit different scope.

Executable/recorded evidence: `probe_followup.py`, `followup-probes.json#fresh_single_station_holdout`.

**MLOPS-09 · MEDIUM · mlops/scripts/train_multisensor_resmlp.py:240 — Full ResMLP chronological selection is actually a random EPA row split**

Related anchors: `mlops/scripts/train_multisensor_resmlp.py:222`, `mlops/scripts/data_fusion_multisensor.py:245`, `mlops/scripts/train_multisensor_resmlp.py:265`.

Reproducer: Run probe_followup.py. recover_epa_training_lineage verifies all15000 historical EPA train rows against original source values and sampling identities. Passing their row indices to the actual split_selection_holdout yields12000 fit/3000 selection rows. Both folds span2021-01-01T01:00 through2023-02-15T16:00, sharing1296 clock timestamps; all12000 fit rows are at/after the earliest selection timestamp.

Consequence: The helper and training callsite do not establish chronological model-selection independence: the producer sampled EPA rows randomly before appending them, while the helper merely slices their order. Current full training is separately blocked by MLOPS-03; this defect remains in the independently executable split helper and matters when startup is repaired.

Fix: Use exact recovered source timestamp/sensor/site lineage and the elapsed-time purge helper already used by Lite. Keep simulation selection explicitly random and separate from the physical EPA domain.

Executable/recorded evidence: `probe_followup.py`, `followup-probes.json#full_resmlp_epa_selection_time_overlap`.

**MLOPS-10 · MEDIUM · mlops/scripts/train_central_forecaster.py:331 — Direct exporters record numerical parity failures without rejecting them**

Related anchors: `mlops/scripts/train_central_forecaster.py:332`, `mlops/scripts/train_central_forecaster.py:346`, `mlops/scripts/train_single_station_forecaster.py:295`.

Reproducer: Run probe_publication_controls.py. It executes the exact M2 parity-to-return AST tail with PT output0 and ONNX output1, a no-op calibration stub and in-memory metadata output. It prints difference1 against the stated1e-4 tolerance, serializes parity_diff=1 and returns successfully. AST inspection confirms neither M2 nor the single-station trainer ever branches/asserts on their parity_diff.

Consequence: Direct training/export can report success for an incompatible ONNX bundle. The current deployed PT/ONNX files are not asserted to fail parity; Main verified them. The separate guarded retrainer has an independent check, but direct exporter paths do not enforce it.

Fix: Require a finite parity error within tolerance on representative batches before candidate acceptance or any active publication, including the single-station export path.

Executable/recorded evidence: `probe_publication_controls.py`, `publication-controls.json`.

**Checks and results**

- AST syntax parse:32/32 Python files passed. No bytecode was written.
- Read coverage and final hashes:35/35 paths accounted for, all9,019 lines covered, zero changed owned hashes, zero added or removed owned paths; final HEAD matches the supplied commit and Git status is unchanged. See coverage-verification.json and both manifests.
- probe_owned.py completed:8 recorded checks, including two intentional trainer startup exceptions before the optimizer, exact in-memory unified gate ordering, timestamp/unit fixtures, synthetic feature/model parity, M2 control-flow inspection and a finite safe-runner smoke probe.
- probe_followup.py completed:3 recorded checks for real single-station holdout inference, exact EPA source-lineage/time-split recovery and all-model inventory coverage. Initial harness output formatting used numpy min on strings; corrected to Python min/max and the completed rerun exited0. No production code changed.
- probe_publication_controls.py completed:1 recorded synthetic parity-failure acceptance check; metadata writes stayed in memory. No optimizer/model export calls exist in this probe.
- Fresh single-station inference reproduced all overall neural metadata metrics exactly on2254 windows: MAE14.3183002472, RMSE22.0266113281, R2.4283485067, independent interval coverage.6948572907. It kept4 sources and confirmed2 duplicate-source exclusions; all4 bundle hashes remained unchanged. Runtime-equivalent preprocessing coverage=.6948388051. Undercoverage versus nominal80% is reported as an observed data/model limitation, not an additional fabricated code defect.
- No full pytest or artifact_release --all-models run was repeated: Main owns those checks. Main reported802 passing tests/4 failures (timing test passes alone), and release verification exit1 because all4 Lite quality gates fail. These are coordination facts, not checks rerun in this lane.
- No dependent owned callsites of pi.forecasting_engine.calculate_metrics were found; owned trainers use independent metrics. Main owns that zero-variance bug and the custom-weights/global-ONNX mismatch. Neither is duplicated here.
- Main scanned all20 CSV files; this lane did not repeat that inventory or report NaNs as bugs without a reachable misuse. M3 data readiness rejects the existing non-independent station collection; no new bypass was demonstrated here.

**Replay commands (PowerShell, from D:\AQ)**

```powershell
$evidence = Join-Path $env:TEMP "aq-comprehensive-20261130-mlops"
$env:PYTHONIOENCODING = "utf-8"
python -B (Join-Path $evidence "probe_owned.py")
python -B (Join-Path $evidence "probe_followup.py")
python -B (Join-Path $evidence "probe_publication_controls.py")
python -B (Join-Path $evidence "verify_coverage.py")
```

The first two executable probes block filesystem writes outside the evidence directory, set Matplotlib/temp caches inside it and prohibit optimizer creation where real trainer entrypoints are invoked. Follow-up inference explicitly blocks AdamW and ONNX export. Replays read the current disk; compare hashes to manifest-start.json when interpreting changed code. These are bounded inference/contract checks, not end-to-end training acceptance or a guarantee that historical training executions were valid.

**Full-read ledger**

Every entry below was read from line1 through its listed line count. SHA256 is the exact byte hash, not a normalized-text hash. All end hashes match. read-coverage.jsonl preserves individual read ranges and coverage-verification.json independently checks every required line.

| File | Lines fully read | SHA256 |
|---|---:|---|
| `mlops/data/align_field_co_location.py` | 174 | `DC4B6B1BFF547048B7AA29F3652A508C5014E5F650EE37D403B80671AB064F4C` |
| `mlops/data/data_fusion_megaset.py` | 291 | `ABF2CE81CE993C013E5184B4DE242726258149D2C7F61D77626DBD0E66877ECC` |
| `mlops/README.md` | 78 | `13DB79DC850E8C555220203C7CEEDF7935A9B966D299200058A63ED3464F7FFB` |
| `mlops/requirements-experiments.txt` | 6 | `8E913E346781680554E8C7C385D82A197053C0A35A803D332CE9339F22973CFB` |
| `mlops/scripts/artifact_release.py` | 602 | `1101786EBFE8CBBC1B88F5D7F1CC885EE0CD60DD5536272116F8A6F03654553F` |
| `mlops/scripts/calibrate_prediction_intervals.py` | 210 | `3BD215F9438AD6202A0BDD913028C3DC38DD44DB009251DBE3BA0395DAACC016` |
| `mlops/scripts/causal_calibration.py` | 189 | `2C30C72E13C09F3600EB568FED0C5B2287B493DE059D7818B0CBB97EAEBE2919` |
| `mlops/scripts/collocation_lineage.py` | 118 | `335DFBE5E649EA7E168ACC26954AEA731832F76C108E1784F714E8D8308C5390` |
| `mlops/scripts/compare_physical_calibrators.py` | 154 | `DA64C9C9B3A141708A0700A80F16229190DB5024DB265214EA2FC74101138A58` |
| `mlops/scripts/data_fusion_multisensor.py` | 554 | `BF65F268AC72A08C6C7FD8EC125EEFE00AC262392BF6663BDD77FC738CD92814` |
| `mlops/scripts/evaluate_causal_calibrator.py` | 179 | `6399501EA3A6B39D7A3B05009CA2F852378069403C2A3FBAED1AF91C16FE599A` |
| `mlops/scripts/fetch_external_datasets.py` | 202 | `D628F0DC37D9AD56C9E7F43443B3749661797FE37113ECC6CB8BE3BB30032BB0` |
| `mlops/scripts/fetch_massive_multicity_dataset.py` | 182 | `475DCD5C8542D7DCAF4213EE8D6FF5229E6C3AFB3A373C236B1321A31987E57C` |
| `mlops/scripts/fetch_real_hanoi_multistation.py` | 82 | `FC46FEF9007CDDAD41DEAD25A7F863AF67DAF8A33563B472FEEEF7B8DE44A18A` |
| `mlops/scripts/fetch_real_hanoi_multistation_extended.py` | 86 | `1D5C848FFAC8C0AEE6E631E60983D42B2401FE4729683C10D3C3F981DE31EABE` |
| `mlops/scripts/generate_publication_figures.py` | 582 | `E937DC31F98EBE66F2F75C8C09CD213FFA6C75598DE77DAF8BDF418CD5CABBF9` |
| `mlops/scripts/multi_noise_simulator.py` | 275 | `FAD8C5BD2EF70F8E7B0AC82771EFA92F611F3BEB959F99247E9619BE0FE28043` |
| `mlops/scripts/process_beijing_jakarta_data.py` | 186 | `D29C1FDA02B2E3C81C2A4B6B54FE38D835A04CD3A399F5C9E56D1EF19C6198F1` |
| `mlops/scripts/quantize_19k_int8.py` | 141 | `3A2152498F8BD29178BAAB1626457197B8F1BE1BCCB14FBF5711806C6C484E30` |
| `mlops/scripts/quantize_multisensor_int8.py` | 186 | `F0C6D4BA08D37AB8B639356B30475BB43ED8C43304746FBED5A30BFC3CE5EC36` |
| `mlops/scripts/quantize_tinyml_int8.py` | 16 | `F826633382269247DA5C7E552687D3202945B24C4138B6B3B61351B8F06C7363` |
| `mlops/scripts/retrain_verified_models.py` | 453 | `383300C8445F7CF9B255C58F26CF841595FF5CD65B90D38D761FA354766FA329` |
| `mlops/scripts/run_training.bat` | 5 | `194BC8F0F6C60D9B857DE5D2059C3CFFD7F26DD635FC084A58B79AF899496398` |
| `mlops/scripts/station_sources.py` | 212 | `0E50FD1BC57EBE0128E41B6E5F72FB52B61E185CB35A27CF9D6E294384F98615` |
| `mlops/scripts/train_all.py` | 15 | `C0CE98A8F627C38955FC0C8CD2D54D639AAD7AFACB40F5FA8519A23C41B9B5DA` |
| `mlops/scripts/train_all_lite.py` | 57 | `566AFFC6A0D5F58BC2933A85019EE4915F6F61A070D5EBD66D47C28FAE34E825` |
| `mlops/scripts/train_and_plot_multinoise.py` | 379 | `2591B830183F282D536CB537D893D6566C3C64402F8AFF59DF8BFBBE663D2B2C` |
| `mlops/scripts/train_and_quantize_standard_mlp_lite.py` | 618 | `67FB02C4F20268A0AD72662EFACA4026C6DF443BDBFCB74CF315973481E455A8` |
| `mlops/scripts/train_central_autoencoder.py` | 468 | `F780F123A5100DE8170145BDC49D3E19BE6624673657AB354E2F7FA8D9DEEB63` |
| `mlops/scripts/train_central_forecaster.py` | 356 | `9A8BCC353796A65F9B4FD6B132289C78786203658C12DCE3E45862A7744B318D` |
| `mlops/scripts/train_lite_central_models.py` | 57 | `B318380B6D332F5446FF50C430C6A68565BA8B5084833C5B1B51238F3A17AFFC` |
| `mlops/scripts/train_multisensor_resmlp.py` | 562 | `5488DDE95ACEB6819A38C3EB9753CFC1F22D4B7EA560E55526F21C4E25F9F3C5` |
| `mlops/scripts/train_robust_resmlp_19k.py` | 293 | `81223D93246B22525EF069CC6728437517B21504E601F4D65EB1D891061E2263` |
| `mlops/scripts/train_single_station_forecaster.py` | 385 | `65B494E9BADEAAAA614893E303E2F72DEF10A26CC6FED1CD86BEE495101E52C3` |
| `mlops/scripts/train_unified_central_ai.py` | 666 | `D7E894ED444BA1F40206F64164F64484401477A83CB261E73DBC0B7B37B000D7` |

Evidence inventory: audit-report.md; findings.json; manifest-start.json; manifest-end.json; read-coverage.jsonl; coverage-verification.json; git-status-start.txt; git-status-end.txt; source snapshot/; probe_owned.py/probes.json/probes.log; probe_followup.py/followup-probes.json/followup-probes.log; probe_publication_controls.py/publication-controls.json/publication-controls.log; verify_coverage.py.

