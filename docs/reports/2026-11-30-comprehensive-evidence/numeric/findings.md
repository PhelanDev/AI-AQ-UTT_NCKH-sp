Completed historical numeric-record audit: all 85 original JSON files

No additional numeric/status contradiction or unsupported publication was established in this delegated record set. This is a conclusion about the consistency of the recorded evidence, not a model-quality approval. The known quality limitations remain substantial.

Confirmed historical limitations for integration into the main review:

- Active native M1 fails all four release gates. Its overall R2 is 0.738836646, EPA R2 0.078730881 with MAE 3.875922918, and wet R2 0.524835587. Native/checkpoint parity and metadata agreement pass independently. Anchor: mlops/runs/2026-11-30-threshold-push/active-native-verification.json:145; metric block starts at line 50. Later files named current/final verification refer to staged correction-v2 checkpoint paths and must not be mistaken for active-weight replacement.
- The two threshold-push candidates pass pooled EPA R2/MAE but fail overall and wet gates and remain unpublished. The EPA-selected ensemble has EPA/overall/wet R2 0.819322839/0.354182148/-0.104647661; the joint candidate has 0.812562701/0.571162425/-0.001642155. Anchors: mlops/runs/2026-11-30-threshold-push/historical-evaluation-v2/evaluation.json:37 and mlops/runs/2026-11-30-threshold-push/joint-historical-evaluation/evaluation.json:30. Their historical periods were repeatedly inspected, and their causal Python/Pi input contract is not interchangeable with the static ESP model.
- Earlier M3 publication is real and consistent with the then-recorded three gates, but it does not prove eight independent station histories. The original publication reports clean MSE 0.000382889 versus baseline 0.007430771 and synthetic-fault AUROC 1 versus 0.889969. Anchors: mlops/runs/2026-11-30-retraining/m3/evaluation.json:65 and :108. Exhaustive comparison of the current source CSV independently reproduces four distinct station series and the five-station duplicate group, each with 2280 rows. Later guarded runs reject before optimization; they did not replace the retained historical checkpoint. Station provenance and synthetic-fault accuracy must remain separate from execution/artifact binding.
- M2 and both corrected V5 candidates are consistently rejected for baseline regression. Runtime-aligned V5 aggregate RMSE is 39.998814875 versus 39.510042635 baseline, even though +24h improves. Its test interval coverage is 0.654709095, distinct from calibration coverage 0.799919159. Anchors: mlops/runs/2026-11-30-retraining-v5-runtime-aligned/v5/evaluation.json:60, :116 and :173. M2 rejection is recorded at mlops/runs/2026-11-30-retraining/m2/evaluation.json:160. Historical trainer/selection metadata must not be substituted for these reserved-fold tests.
- Target-using output-range capacity bounds are explicitly labeled optimistic and nondeployable. Neither those bounds, near-80% calibration-fold coverage, browser PASS, host parity nor the five-sample loaded-artifact probe is evidence of new field acceptance. These are disclosed scope boundaries, not new integrity findings.

Coverage and verification:

- 85/85 actual source files strictly parsed, with duplicate JSON keys/nonstandard numeric literals rejected by the parser, and 85/85 SHA-256 values matching the supplied initial coverage snapshot.
- A distinct interpretation, source path, full hash, parse status, review type and assertion results are recorded for every file in ledger.json and ledger.md. The ten compact views were read as navigation; original readthrough metadata and relevant source JSON subtrees were inspected directly. All 153 exact-content subtree references were machine checked against the actual originals.
- 6266 bounded structural and semantic assertions passed. This count includes finite-number checks and should not be described as 6266 independent model tests. Checks cover metric bounds, release flags against recorded metrics, selected epochs/candidates, normalizer/interval dimensions, quantile ordering, coverage means, publication flags, recorded dataset/tensor inventory arithmetic and exact dedup references.
- All 15000 lineage entries were machine inspected. Fused indices form exactly 88541..103540, with 15000 unique valid source row indices. Every timestamp, sensor ID and site ID matches the source CSV. Temperature, RH and reference target agree exactly; PM mean/difference agree within the recorded two-decimal serialization bound of 0.005000001. Proxy gases and derived dewpoint are deliberately excluded from claims of measured-source equivalence.
- The lineage independently recovers 13442 fit, 1501 selection and 57 purged rows, with 49 elapsed hours between recorded fit end and selection start, 12 sensors and 7 sites. Source/fused CSV hashes match the provenance record.
- The complete 18240-row station CSV was compared across every timestamp and PM25/PM10/temperature/humidity/CO/NO2 value. Its station counts and four distinct series reproduce the recorded complete-source audit.
- Existing supplied main-agent evidence of 651 documentation hash checks (605 matches and 46 historical drift) and 32 passing NPZ metric recalculations was not rerun. Historical mutable-source references are not reclassified as blanket integrity failures.

Review limits: numeric arrays, lineage rows, hashes and inventory lists received exhaustive structural machine inspection, not individual human reading of every float/hash. Prose metadata was reviewed in compact chunks and targeted originals. Historical source snapshots and recorded execution metrics are evidence about their own run, not fresh training attestation. No project files were written, no checkpoints/joblib were deserialized, no retraining occurred and no pytest suite was rerun. New comprehensive report files are excluded by the frozen initial coverage manifest.

Evidence files in this directory:

- ledger.json / ledger.md: per-file source hash and semantic interpretation.
- audit-results.json: machine-readable totals, lineage and complete-station results, limitations.
- checks.json: all 6266 assertions and their source-field pointers.
- compact-reference-checks.json: all 153 original-content equivalence checks.
- record-interpretations.tsv: authored per-record interpretation inputs.
- validate_records.py: bounded reproducible read-only validation probe; all output stays in this temporary directory.
