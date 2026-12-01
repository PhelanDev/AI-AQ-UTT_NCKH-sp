# Custom historical experiment semantic read ledger

All15custom sources below were fully read as numbered original text in chunks of at most120lines. No script was imported or executed. Interrupted/truncated chunks were reread completely. Files are unchanged. Hashes refer to the original dirty-tree bytes. Peirce separately covers the10overlapping baseline/copied sources in ownership-union.json.

## mlops/runs/2026-11-30-m1-m3-improvement/validation_experiment.py

Lines: 91; bytes: 4200; read ranges: [[1, 91]]; SHA-256: `71e31a3597159385f8672e72beedf9fbd755b6864ea4c37b633db5581830c2f7`.

Two train-only Lite experiments: identity versus log-transformed PM/difference/gas inputs.

Loads training CSV at16; shuffles simulation and takes last10 percent EPA rows at20-23. Fits scalers only on fit at39. Runs weighted PM/coefficient losses, quantized selection prediction and minimum simulation/EPA/wet R2 at56-82. Writes best checkpoint, scaler and per-epoch selection results at76-86.

Limits: No test CSV read or deployment write. EPA split uses existing row order without chronological lineage or48h purge. Saved log-transform scaler lacks its transform inside scaler JSON, although run result and filenames distinguish transform. Do not treat selection as blind acceptance.

Anchors: 16, 20, 23, 39, 68, 76, 84.

## mlops/runs/2026-11-30-single-station/boosted_diagnostic.py

Lines: 89; bytes: 4530; read ranges: [[1, 89]]; SHA-256: `aee7f513a4a930c38320983ea9f7aff5106b4bd6da653193672a4666296b1850`.

Four physical-channel HistGradientBoosting configurations with additional measured EPA fit rows.

Recovers EPA lineage and chronological fit/selection at23-25; extra rows exclude source indices already present and all timestamps at/after selection minus48h at31-49. Restricts model to PM,difference,temp,RH at51-54. Uses balanced normalized weights, three-domain minimum R2 selection and saves selected model plus experiment records at57-89.

Limits: No historical test read. Simulation selection is randomized within training. Early diagnostics overwrite existing study artifacts if rerun. Numerical outcomes were not inspected in this lane.

Anchors: 23, 31, 37, 51, 57, 76, 82.

## mlops/runs/2026-11-30-single-station/eight_feature_diagnostic.py

Lines: 50; bytes: 2525; read ranges: [[1, 50]]; SHA-256: `5286c171e9ceace750f07e63db86d7870309ab349313f5d8d79e7875d1392df4`.

Three tree sizes on legacy eight-feature calibrator inputs.

Chronological EPA and seeded random simulation fit/selection at17-25; balanced fit weights at26-27; minimum simulation/EPA/wet R2 at35-45; writes selected.joblib and selection JSON at45-50.

Limits: Explicit caveat at49 says EPA gases and PM ratio are proxies unavailable on prototype. No test CSV or active publication. Existing output directory is reused.

Anchors: 17, 21, 25, 34, 42, 49.

## mlops/runs/2026-11-30-single-station/evaluate_frozen_physical.py

Lines: 29; bytes: 1447; read ranges: [[1, 29]]; SHA-256: `dccd4cdeab706730d593a41a9ea8d5ddb62c2154f2dd03996c1346e7bfa8140d`.

Historical evaluation of the selected physical-source tree.

Reads recorded selection and hashes selected model/selection at15-17 before loading historical test at19; measures EPA tail, overall and wet at24-26; reports unpublished Python/Pi target at27.

Limits: Hashes identify current files at evaluation, but do not validate a model hash previously persisted by the selection script. Evaluation writes after test and can be repeated/overwritten; not proof of exactly one test access. Correctly discloses previously inspected historical scope at23.

Anchors: 15, 16, 18, 19, 22, 23, 28.

## mlops/runs/2026-11-30-single-station/record_evidence.py

Lines: 67; bytes: 4195; read ranges: [[1, 67]]; SHA-256: `b768d858389cef87df3299d341b0800dd32481bac8a352148b639d6c72e7dbaf`.

Assembles historical single-station release/report evidence.

Checks24 protected hashes at15-21; parses JUnit counts and asserts690tests/687passes at23-29; verifies frozen candidate hashes at36-39; hashes named files at41-63 and writes docs JSON at64-67.

Limits: H1: browser record is literal PASS, version and empty errors at30-34, not read from execution output. It labels historical statistical forecast method and not current GRU runtime. Numerical records are intentionally historical; fixed counts fail closed on different suite totals.

Anchors: 15, 23, 29, 30, 34, 36, 57, 64.

## mlops/runs/2026-11-30-single-station/source_boosted_diagnostic.py

Lines: 76; bytes: 3468; read ranges: [[1, 76]]; SHA-256: `5823ca390581aa4fb80a16beb3498d7af36473c71d5de4b842423a2630ef4a82`.

Physical EPA-only source model selection among two boosted trees, ExtraTrees and RandomForest.

Parses real source with finite/positive validity filtering at19-27. Sorts timestamps, retains first75percent cutoff and purges48h before final10percent selection at28-42. Uses only PM,difference,temp,RH at40. Selects R2 and saves tree/metadata at59-76.

Limits: No historical benchmark CSV or active deployment writes. Does read raw source including later records to construct date cutoffs. Model selection JSON does not store selected.joblib hash; evaluation later computes current hash rather than checking selection-time binding.

Anchors: 19, 24, 28, 34, 40, 61, 66, 69, 71.

## mlops/runs/2026-11-30-source-remediation/expanded_fit_diagnostic.py

Lines: 59; bytes: 5405; read ranges: [[1, 59]]; SHA-256: `ec3234b452594093a155115f374f7ee6d7a044189abfabd7645bad2b83733646`.

Fit-expanded unchanged Lite experiment with extra measured EPA PM labels.

Joins lineage and chronological folds at10-21; constructs PM ratio and random CO2/gas proxies at25-34. Fit-only scaler at36 and restored best selection checkpoint at42-53; historical test read occurs after checkpoint/scaler save at54-56.

Limits: Explicitly reports random gas proxies and previously inspected historical test at57; not native deployment evidence. Imports use repository path but CSV reads are relative to CWD. No training was run.

Anchors: 10, 15, 21, 25, 33, 36, 43, 52, 55, 57.

## mlops/runs/2026-11-30-source-remediation/source_diagnostic.py

Lines: 57; bytes: 3070; read ranges: [[1, 57]]; SHA-256: `9c46b3b197f92efc93e12acb4b4f2e7b39febdf9a8dfb394f18576723e7da182`.

Bounded versus unbounded4-64-64-1 physical-channel neural source diagnostics.

Loads raw source at12-18; sorts, truncates at75percent cutoff, takes chronological10percent selection with48h gap at19-24; fit-only mean/std at30. Trains coefficient-bound or softplus direct PM heads at34-56 and writes best selection metric record.

Limits: Saves selected metric JSON but no corresponding neural weights or scaler. These are diagnostic scores, not reusable frozen candidates or deployment artifacts. No benchmark test CSV. CSV paths require repository CWD.

Anchors: 12, 19, 24, 28, 30, 34, 43, 49, 52, 53.

## mlops/runs/2026-11-30-threshold-push/evaluate_joint_temporal.py

Lines: 120; bytes: 6923; read ranges: [[1, 120]]; SHA-256: `6b890a6799a63e7aee073b4fa61ad61a84ec78bed77766770552ad7fef0016c3`.

Freeze a selected joint causal candidate and evaluate reconstructed historical streams.

Rejects outputs under esp/pi/active model/data directories at24-27; requires3selection experiment entries and hashes chosen model, selection, encoder, producer and sources at28-43. Reproduces all simulation test numeric fields exactly at57-77. Replays raw streams using CausalFeatures and exact EPA lineage at79-102. Applies saved baseline plus residual model and acceptance_checks at103-120.

Limits: Uses previously inspected historical periods and admits no native deployment at112-117. Completion condition is experiment-list length rather than verification of model-to-selection hash from training. No re-running inference or reading numerical outputs here.

Anchors: 24, 29, 32, 42, 71, 76, 86, 93, 101, 107, 110, 117.

## mlops/runs/2026-11-30-threshold-push/joint_study.py

Lines: 73; bytes: 3583; read ranges: [[1, 73]]; SHA-256: `0642d26c2f2e4aa489916de06b4cf73044472090ef5a30c3f6a7437315dffbc8`.

Three weighting exponents for joint EPA/simulation physical residual CatBoost.

Loads source folds plus training-only simulation at17-26; feature transforms at27-29; uses EPA-fit affine baseline at30. Fits trees for each exponent and selects tree count100..1800 using minimum four-gate margin at40-59. Saves shrunk models and selection metadata at64-73.

Limits: No benchmark test read. Selection metrics are tuned by tree count and exponent; not independent evaluation. Inputs source_folds.npz are trusted without hash validation.

Anchors: 17, 18, 26, 28, 30, 36, 41, 50, 52, 59, 64.

## mlops/runs/2026-11-30-threshold-push/joint_temporal_study.py

Lines: 138; bytes: 7419; read ranges: [[1, 138]]; SHA-256: `d0690a72ccfc3b8c8f5ca49a2905f4595e0b21db17c60140e57a0acf3733d7bb`.

Joint EPA plus simulation causal-history CatBoost selection.

Output isolation at31-34. Reproduces fusion values exactly, failing approximate lineage at56-79. Replays physical channels by stream at81-89; EPA-fold and seeded simulation fit mask at91-100. Trains3exponents and searches tree counts100..2200 on four-gate margin at106-129. Records trainingCSV hash at137.

Limits: No benchmark test CSV opened. Uses upstream folds and baseline without saved-hash validation. Simulation fit/selection is random after causal raw-history feature creation, not a temporal unseen-period holdout. Double ag prefix is only a state-key spelling difference and is not a regression feature or proved defect.

Anchors: 31, 56, 75, 78, 81, 84, 91, 95, 102, 116, 118, 128, 137.

## mlops/runs/2026-11-30-threshold-push/local_study.py

Lines: 67; bytes: 3471; read ranges: [[1, 67]]; SHA-256: `ddb79a96b2c9d375a7e607d3e625c5bbaaa1f63db2c11df6e0a44aadbfa5147c`.

Six local affine residual estimators and convex blending with earlier models.

Refuses overwrite if selection exists at17-18. Builds fit-only neighbor tree at28 and evaluates k32/128/512 at30-43. Measures prior RandomForest on same fold at49-53. Fits constrained SLSQP weights on selection predictions at54-64 and saves selection JSON.

Limits: Combined ensemble score is in-sample to optimized selection labels and must not be promoted to holdout score. Local affine individual fitted estimators are not persisted here; their predictions and named metrics support selection, not a standalone deployable artifact. No benchmark test read.

Anchors: 17, 28, 29, 30, 39, 42, 50, 55, 57, 60, 64.

## mlops/runs/2026-11-30-threshold-push/record_evidence.py

Lines: 109; bytes: 6786; read ranges: [[1, 109]]; SHA-256: `4303dace63bde596e70a894df17e74de06e28b79f7938a139132d008f9f1b8c8`.

Hash-bound historical threshold-push report assembly.

Checks24protected artifact hashes at19-25; reads JUnit and warnings at27-38; validates candidate, source and manifest digests at40-53; requires both overall quality flags false at54-55; counts22configurations at57-65; collects bytes/hashes and rereads output to verify evidence hashes at67-109.

Limits: H1: headline EPA thresholds passed at86 is a literal; assertions do not require underlying EPA acceptance booleans to pass. Literal no-native-deployment fields are not execution measurements. Historical warning/suite counts expected; reads numeric results assigned to web lane, not this review.

Anchors: 19, 27, 38, 45, 54, 55, 65, 85, 86, 88, 95, 104, 106.

## mlops/runs/2026-11-30-threshold-push/residual_study.py

Lines: 74; bytes: 3703; read ranges: [[1, 74]]; SHA-256: `450130ac3b7da06dbecb2e2ee518ddea15aa9480e721f8906e0762e64519ee1f`.

Seven EPA residual models:3CatBoost,3XGBoost and1RandomForest.

Guards frozen output at20-21; obtains source folds at22; fits Ridge baseline only on fit at27. Saves inputs/masks/baseline, learns residual models and uses selection early stopping at35-57. Saves models, validation predictions and best selection record at58-74.

Limits: No historical test CSV or active model load. Selection R2 is used for model/epoch choice, not blind quality. Hardcoded output parent intentionally preserves one study.

Anchors: 20, 22, 27, 29, 35, 40, 46, 52, 58, 67, 70.

## mlops/runs/2026-11-30-threshold-push/temporal_study.py

Lines: 88; bytes: 4275; read ranges: [[1, 88]]; SHA-256: `9e43051e729d42a7bfaf4dab232e459d1c0f06b4feb12a5b3ca712138e45df2c`.

EPA causal19-feature history experiment with3CatBoost depths.

Restricts source to prior train cutoff at20-28; routes per-sensor state, resets gaps>24h and treats exact duplicate times without update at39-53. Updates history from raw physical channels before excluding bad labels/purged labels at54-60. Saves folds and trains selection-stopped residuals at62-88.

Limits: No targets enter history features; sensor identity is state routing only. Strict conflict check may stop on repeated timestamps with small physical differences; later production tolerances are not silently assumed here. No benchmark test CSV or deployment writes.

Anchors: 20, 27, 31, 39, 41, 46, 54, 57, 59, 62, 73, 80, 83.
