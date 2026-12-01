# Independent critic pass 1

**Verdict: APPROVE the substantive audit draft through A38.** No material correction or priority finding reversal identified. Three wording refinements are nonblocking. This approves the bounded report assessment, not deployment.

Reviewed report SHA256: `353428885cb8b159724be0ac7cc0ae17e238b3eab133fe98bd7765a8d8c4af1d`. Snapshot: `critic-pass-1-reviewed-draft.md` (175 lines). HEAD: `31c72fee908cc21a1d01162e148d05a5651f4cc6`. Draft additions were handled as continuation of pass 1; no second critic pass was performed.

## Recommended evidence wording

### C01 / A02 - evidence precision (nonblocking)

28500 is the audit HAL fixture value, not a newly measured SGP41 reading on a physical board. The draft globally states the hardware limitation, so this is a local wording refinement rather than a finding reversal.

Evidence: `esp/tests/support/audit_hal.h:28`; `esp/src/main_firmware.cpp:230`; `esp/include/model_data.h:22`; `esp/src/tinyml_edge_engine.cpp:89-95`; `docs/reports/2026-11-30-comprehensive-evidence/firmware/probes/gas_and_malformed.cpp:5-11`; `docs/reports/2026-11-30-comprehensive-evidence/firmware/probe-gas-run.log:1-15`.

Suggested replacement (English): The acquisition-branch probe used the fake HAL with sraw_voc=28500; this is not a sensor measurement on a physical board. With all required channels available and sraw_voc above1089, inputs1089/2000/28500/50000 clip to the same feature and yield the same output in the probe.

None. The source-backed feature-domain mismatch remains; actual field error magnitude is not measured.

### C02 / A06 - configured versus observed blocking (nonblocking)

The finder is configured for eight module names, but the recorded rejected imports are nine attempts at pi.simulator. pi/__init__.py imports that module before the other production modules, so repeated package-initialization failure makes the optional production imports unavailable. The evidence does not show eight independent module-block experiments.

Evidence: `docs/reports/2026-11-30-comprehensive-evidence/tests/focused_probes.py:11-24`; `docs/reports/2026-11-30-comprehensive-evidence/tests/probe-e2e.json:5-20`; `pi/__init__.py:29-72`; `tests/e2e/__init__.py:19-80`.

Suggested replacement (English): The probe configured a blocklist for eight production modules. The recorded failures are nine blocked pi.simulator imports, which abort pi package initialization and the dependent optional production imports. Under that condition155 cases passed without skips.

None. The detached-E2E coverage gap and 155/no-skip result stand.

### C03 / A04 - conditional title precision (nonblocking)

The body correctly discloses an extracted AST branch and intercepted writes. A conditional heading would avoid reading the title as an observed historical overwrite of a deployed bundle during this audit.

Evidence: `mlops/scripts/train_unified_central_ai.py:540-555`; `mlops/scripts/train_unified_central_ai.py:569-590`; `docs/reports/2026-11-30-comprehensive-evidence/mlops/probes.json`.

Suggested replacement (English): The direct unified-training entrypoint writes its checkpoint before the quality gate and can leave an inconsistent bundle when a candidate is rejected.

None. The write-before-gate path is current; staging protection for the separate guarded retrainer remains acknowledged.

## Consequential conclusions

- A01: retained-field mutation is supported by current initializers, saved constructor replay, and final linked Xtensa constructor/init-array evidence; physical reboot remains untested.
- A03/A04: demo persistence and write-before-gate ordering are real conditional paths. Constructor/API reachability and intercepted AST writes are disclosed.
- A05: measured domain metrics and four failed gates agree. The target-using capacity bound is explicitly an oracle for the unchanged version-1 gate domain, not deployable model quality. All 19 artifact identities match current files.
- A06/A07: detached E2E checks and the NaN false-pass mechanism stand. They are test-detection findings, not evidence of injected failures occurring in production.
- A11-A14: train/runtime delta mismatch, pooled chronology, pseudo-chronological row slicing and missing export parity gate stand. The report retains the small aggregate A11 effect, no proof of duplicate target leakage, blocked full trainer and injected A14 evidence.
- A32-A35: current official listing/recommended regeneration, direct DOCX pin-table extraction, producer code, deployed header and hardcoded output paths support the findings. Historical versions are not generically condemned.
- A36: hardcoded browser success and EPA success wording not entailed by assertions support a historical recorder weakness. The report correctly avoids inferring fabrication or past failure; prior85-record review confirms actual EPA successes and unpublished candidates.
- A37: the old document identifies E:/AQ_Lite. It cannot be assumed to describe the present D:/AQ header. Current payload arithmetic is784+196+12+64=1056 bytes; this is not a physical linked-Flash measurement. The LOW version-scope wording is sound.
- A38: line71 explicitly says9.80us on x86_64 with an Xtensa estimate, while line224 calls9.80us actual-chip latency. This same-document contradiction is sufficient; the distinct0.3us/0.28ms reports alone would not establish a defect without matching scope. No runtime finding is implied.

## Coverage and numeric consistency

The coordinating TEMP coverage ledger has477 original files /797,954,467 bytes with no pending entries. Filtering original .py/.cpp/.h/.html/.snapshot records independently reproduces208 files /56,571 lines. This is machine consistency inspection, not my independent reading of208 sources. Direct/diff/equivalence remain distinct;601 internal .agents histories and12 auxiliary diff/configs are explicitly excluded from full semantic-read claims.

Firmware39/5965, MLOps35/9019 and tests52-source ledger claims have supporting lane evidence. New48-snapshot/48-plan claims have TEMP reports and read/equivalence ledgers. No unsupported full-read claim was found within the investigated scope. Final stable-link integration is outside this verdict.

Saved JUnit:806 tests,4 failures,0 errors,0 skips ->802 passes; saved log:716.71s,3 warnings. M1 and single-station numbers match saved verifier/followup evidence. RTC128*44=5632 bytes and128*15min=32 nominal hours are correct. The current megaset hash matches the109120-row documentation provenance check.

## Per-finding treatment

| ID | Review type | Assessment and interpretation |
| --- | --- | --- |
| A01 | source_and_saved_probe | supported: Default member initializers mutate offsets 32-43 of all retained records. Saved native replay and final linked Xtensa constructor/init-array evidence support the mechanism; no physical reboot is claimed. |
| A02 | source_and_saved_probe | supported_with_precision_note: Raw VOC ticks are passed directly into a feature clipped at 1089. Equal predictions and healthy metadata are fixture/probe observations. See C01. |
| A03 | source_and_saved_probe | supported: Demo rows persist without row-level demo provenance; current response demo_mode follows the new state. Saved restart probe has 96 rows, LIVE and COMPLETED; constructor/API scope is explicit. |
| A04 | source_and_saved_probe | supported_with_precision_note: Checkpoint save precedes quality assertion and export. Extracted/intercepted probe establishes ordering, not an actual audit-time overwrite. See C03. |
| A05 | source_and_hash_bound_saved_metrics | supported: 8674 overall, 3000 EPA, 2558 wet samples and the reported R2/MAE/RMSE match the saved verifier. All 19 artifact identities in the full report match current files. Oracle target clipping yields a valid optimistic capacity bound for the unchanged version-1 coefficient/gate domain, not a deployable predictor. |
| A06 | source_and_saved_probe | supported_with_precision_note: 155 successful/no-skip cases survive product-import unavailability. The hook targets eight names but logged attempts are only pi.simulator; no claim of eight independent blocking experiments is justified. See C02. |
| A07 | source_and_saved_probe | supported: NaN comparisons fail to update running maxima. Probe implementation injects exactly 200 batch-16 outputs, 153600 elements; it is correctly not presented as current deployed ONNX failure. |
| A08 | source_spotcheck_and_saved_probe | supported: Global ONNX/scaler paths are independent of custom checkpoint selection. Saved synthetic custom-bundle mismatch is a conditional compatibility defect, not default-bundle parity failure. |
| A09 | source_spotcheck_and_saved_probe | supported: The helper returns 1 for any constant target and clamps negative R2 at -1. The report limits the defect to this helper and does not contaminate separately computed M1 metrics. |
| A10 | source_spotcheck_and_saved_probe | supported: All-model inventory omits the current single-station default while including three central models plus M1. Separate current single-station parity passes do not close the inventory-scope defect. |
| A11 | source_and_saved_probe | supported: Segment-wide delta then window slicing differs from runtime window-first reset. Counts 2200/2254 and max delta 0.15690231323242188 match followup evidence; tiny aggregate MAE effect is disclosed. |
| A12 | source_and_saved_probe | supported: Per-source splits pooled after division do not implement a common historical cutoff. Saved ranges establish 872 overlapping regional train timestamps per source within ground test time, without proving identical target rows. |
| A13 | source_and_prior_lineage_review | supported: Row-order tail is not chronological for randomly ordered EPA rows. Saved lineage evidence gives 12000/3000, 1296 shared timestamps; the finding correctly acknowledges that the full trainer is blocked separately by A15. |
| A14 | source_and_saved_injection | supported: Parity is calculated/recorded without a tolerance/finite publication gate. Saved injected diff 1 versus tolerance 1e-4 returns successfully with intercepted metadata write; current models are not accused of bad parity. |
| A15 | source_spotcheck_and_saved_probe | supported: The early logging references unassigned local test arrays. Source ordering supports the saved pre-optimizer UnboundLocalError; it is not evidence of a failed new training run. |
| A16 | source_spotcheck_and_saved_probe | supported: Caller unpacks four outputs while the current anchor helper returns five, consistent with the saved entrypoint error. No training repeated. |
| A17 | existing_evidence_review_only | no_material_conflict_found_limited_check: Claim explicitly uses a mock reordered weather response. No live downloader/source-service behavior was independently rerun in this critic pass. |
| A18 | existing_evidence_review_only | no_material_conflict_found_limited_check: Unit mismatch is scoped to a declared-km/h injected response and separate context files, not a demonstrated bypass of measured-station readiness. No network requests repeated. |
| A19 | existing_evidence_review_only | no_material_conflict_found_limited_check: Standalone ESP_PLATFORM failure is explicitly distinguished from successful Arduino PlatformIO build. Compiler/build evidence was not regenerated by the critic. |
| A20 | existing_evidence_review_only | no_material_conflict_found_limited_check: One-station simulator failure is scoped to research tooling, not live gateway. Existing runtime probe reviewed; no simulator run repeated. |
| A21 | source_spotcheck | supported: Current README Holt/no-checkpoint description conflicts with required neural bundle. Legacy Pi benchmark invalidity is correctly acknowledged rather than rediscovered as a current passing acceptance. |
| A22 | source_spotcheck_and_web_evidence | supported: NETWORK_ERROR bypasses LIVE-only aging. Existing browser observations are used; no browser reproduction by this critic. |
| A23 | source_spotcheck_and_web_evidence | supported: Asynchronous response writes lack request generation guard. Report correctly confines executed rollback to telemetry and labels map/forecast as analogous patterns. |
| A24 | source_spotcheck_and_web_evidence | supported: PM151 maps to hazardous in duplicated PM classifier while API/card AQI201 has a different category. Report explicitly says no GRU forecast above150 was forced; measured current chart point makes the discrepancy relevant. |
| A25 | existing_web_evidence_review_only | no_material_conflict_found_limited_check: Saved HTTP503 retention result supports limited panel freshness claim; no browser/API run repeated. |
| A26 | existing_web_evidence_review_only | no_material_conflict_found_limited_check: Saved pending-Leaflet request probe is a startup-block condition, not a claim that all CDN failures permanently break the page. |
| A27 | existing_web_evidence_review_only | no_material_conflict_found_limited_check: Existing accessibility-tree/keyboard/blocked-Chart.js observations support the bounded claim. No formal screen-reader/conformance test is claimed. |
| A28 | existing_web_evidence_review_only | no_material_conflict_found_limited_check: Saved computed-style and screenshot result supports light-theme unit contrast defect. Critic did not newly inspect/render screenshots. |
| A29 | existing_web_evidence_review_only | no_material_conflict_found_limited_check: Report uses LOW for view recentering on poll, a defensible less-severe classification than the lane report MEDIUM. |
| A30 | existing_web_evidence_and_label_spotcheck | no_material_conflict_found_limited_check: The 53m14s example is tied to a saved real API timestamp; hardcoded indexed +Nh labels are current. It is correctly presented as timeline labeling, not wrong UTC conversion. |
| A31 | existing_web_evidence_review_only | no_material_conflict_found_limited_check: Saved old-token-message retention after network failure supports LOW UX severity; no browser rerun. |
| A32 | source_and_docx_table_inspection | supported: Direct XML table extraction confirms 40/39/1,43/44/2,42/41,8/9 versus current 17/18,15/16,shared6,8/9,4/5. Official listing lacks a superseded marker; versioned-history distinction is fair. |
| A33 | source_and_arithmetic | supported: Living-document claims conflict with bounded RTC implementation. 128*44=5632 bytes, 128*15min=32h nominal capacity; overwrite explicitly drops oldest. Capacity is not power-loss durability. |
| A34 | source_and_hash_bound_provenance | supported: Recommended regeneration emits obsolete5-input/19297 and universal paired-BAM112117 claims. Current8-input/833 header and hash-bound109120-row provenance support correction. Wet10000 synthetic, Indonesia10000 formula targets, Hanoi optical simulation are explicit producer code; historical versions are not broadly accused. |
| A35 | source_spotcheck | supported: All five output paths are hardcoded to d:/AQ root. The recommended clean generator is correctly excluded. LOW severity fits reproducibility/tooling scope. |
| A36 | source_spotcheck_and_prior_records_review | supported: Browser PASS/version/page_errors are literals without input parsing. EPA success status is not entailed by published=false/quality_passed=false assertions. Existing85-record review confirms actual EPA successes and unpublished state; report explicitly avoids inferring past failure/fabrication. Historical-tool scope supports inclusion; no current runtime/release bypass is claimed. |
| A37 | targeted_historical_document_and_current_header_check | supported: The historical document points to E:/AQ_Lite and says weights/biases int8 with784-byte Flash. Current D:/AQ declarations instead have784 int8 weight bytes,196 float bias bytes,12 scale bytes and64 normalization bytes:1056 declared payload bytes. Float inference is current. The finding correctly avoids assuming the old E:/ header layout was identical or equating declaration arithmetic with actual linked Flash; LOW version/scope classification is appropriate. |
| A38 | targeted_same_document_source_check | supported: Line71 explicitly labels9.80us as x86_64 and gives0.15-0.35ms as an Xtensa estimate; line224 in that same report calls9.80us actual-chip latency. This same-document evidence-scope contradiction supports MEDIUM. Different-document0.3us and0.28ms figures alone would not prove a contradiction without matching hardware/model; the finding correctly treats them as unbound and makes no claim that historical board measurements never occurred. |

## Exact investigation limits

- Pass1 only; no second critic pass performed. All38 finding texts read;14 requested priority findings checked against current source and saved evidence, plus targeted additional source checks including A36-A38.
- The source-range manifest is a conservative list of directly inspected slices. It is not a claim to have independently read the entire repository, all208 source files, all plots or every lane readthrough.
- A17-A20 and A25-A31 received existing-evidence/scoping review rather than independent runtime reproduction; A30 also has a current label-code spot check. Browser probe implementation and every observation were not re-audited individually.
- No training, optimizer steps, joblib deserialization, model inference, broad pytest, firmware build, physical reboot, live network requests or browser session was run by this critic.
- Existing85-record historical ledger from this same agent is reused for historical/active/candidate interpretation. Its6266 passing structural/semantic machine checks are prior work, not new checks in this critic pass. Main owns651 documentation hash checks and32 NPZ metric recalculations; neither is repeated or attributed to this pass.
- The DOCX check extracts the GPIO table from word/document.xml. It does not certify Word pagination, hidden content or every embedded image.
- Coverage was checked for consistency and supporting ledger existence, not independently proved by rereading all lane material. No unsupported full-read claim was found within the checked scope. Pending stable links alone were excluded as defects by instruction; corresponding TEMP provenance and historical/planning reports were available.
- No product source, existing report or existing project evidence was edited. Only new files in the agent TEMP directory are written. Final integrated coverage manifest/link resolution is outside this snapshot verdict.
- Final additions A37/A38 received only the requested targeted source/number/scope check. No new exploratory audit was undertaken; the existing18-document lane was not independently reread in full.

## Saved files

- `critic-pass-1.json`:38 per-finding entries,14 priority checks,40 targeted source-file manifests,19 artifact hash comparisons, three nonblocking corrections, and exact limits.
- `critic-pass-1.md`: this critic report.
- `critic-pass-1-reviewed-draft.md`: the exact assessed report snapshot.
- Prior `ledger.json` / `ledger.md`: completed85-record historical audit, reused without rerunning.
