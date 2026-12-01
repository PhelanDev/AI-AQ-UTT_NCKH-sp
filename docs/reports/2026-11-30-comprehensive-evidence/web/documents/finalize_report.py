"""Assemble the documentation handoff from explicitly acknowledged reading.

Writes only into this script's TEMP evidence directory. Does not extract Office
files, modify repository files, or mark additional chunks as read.
"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parent
REPO = Path(r"D:\AQ")
manifest = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
observed = json.loads((OUT / "observed-read-ledger.json").read_text(encoding="utf-8"))
verification = json.loads((OUT / "coverage-verification.json").read_text(encoding="utf-8"))
support = json.loads((OUT / "supporting-source-checks.json").read_text(encoding="utf-8"))
by_id = {d["id"]: d for d in manifest["documents"]}
seen = {c["id"] for c in observed["observed_chunks"]}
assert len(seen) == len(manifest["chunks"]) == 40
assert verification["all_gap_free"] and verification["all_originals_match_prior_inventory"]

# Four original Markdown files use CRLF; the read helper normalizes newlines.
# Resolve those differences rather than treating normalized text hashes as raw
# byte identities or suggesting that those originals changed during review.
for entry in verification["documents_detail"]:
    d = next(x for x in manifest["documents"] if x["path"] == entry["path"])
    raw_text = Path(d["source"]).read_bytes().decode("utf-8-sig")
    entry["newline_preserving_text_sha256"] = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
    entry["newline_preserving_text_matches_inventory"] = (
        entry["newline_preserving_text_sha256"] == d["inventory_text_sha256"]
    )
    entry["crlf_count"] = raw_text.count("\r\n")
    if not entry["normalized_text_matches_inventory"]:
        assert entry["crlf_count"] and entry["newline_preserving_text_matches_inventory"]
        entry["normalized_hash_difference_reason"] = "CRLF converted to LF by Python text reading; original bytes and newline-preserving text match prior inventory."
(OUT / "coverage-verification.json").write_text(
    json.dumps(verification, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)

def ref(path, first, last=None, office=False):
    return {"path": path, "first_line": first, "last_line": last or first,
            "line_basis": "existing extraction, PART word/document.xml" if office else "repository text lines"}

findings = [
    {
        "id": "DOC-D01", "severity": "medium", "kind": "additional_documentation_discrepancy", "main_report_id": "A37",
        "title": "Lite report calls weight-only INT8 a Full INT8 model and understates declared constants",
        "anchors": [ref(by_id[10]["path"], 48, 61), ref(by_id[10]["path"], 138, 140),
                    ref(by_id[8]["path"], 24), ref("esp/include/model_data.h", 12, 33),
                    ref("esp/include/model_data.h", 69, 74), ref("esp/include/model_data.h", 94, 96),
                    ref("esp/src/tinyml_edge_engine.cpp", 83, 115)],
        "verified": "The report explicitly says weights and biases become int8_t and reports 784 bytes Flash for the exported 8-32-16-1 model. The named current header has 784 int8 weight bytes, 196 float bias bytes, 12 float scale bytes and 64 float normalization bytes: 1056 declared constant payload bytes assuming 4-byte float. The inference path normalizes, accumulates and activates in float.",
        "reproducer": "Compare report line 50 with the float FC1_BIAS/FC2_BIAS/FC_OUT_BIAS declarations and float h0/h1 inference. Compute 8*32+32*16+16=784; add (32+16+1+3+2*8)*4=272.",
        "reachability": "Documentation/acceptance and resource planning: reachable when the Lite report is used to describe the named shipped header. Not a proven numerical failure or heap allocation defect. The November 10 report is historical; its old accuracy metrics were not rerun.",
        "fix": "Describe INT8 weight storage with float biases/scales/activations; distinguish 784 weight bytes from 1056 declared constant bytes and total linked image/stack. Identify the benchmark/artifact version. Preserve prior-version results with a historical label.",
        "qualifications": "1056 is declaration arithmetic, not a linker map or on-device flash measurement. Existing 2026-11-30-project-readthrough.md:67 and model-improvements.md:30 already give the correct distinction."
    },
    {
        "id": "DOC-D02", "severity": "medium", "kind": "additional_documentation_discrepancy", "main_report_id": "A38",
        "title": "Benchmark summary relabels a host measurement as actual chip latency",
        "anchors": [ref(by_id[7]["path"], 68, 71), ref(by_id[7]["path"], 224),
                    ref(by_id[15]["path"], 278, 282), ref(by_id[18]["path"], 18),
                    ref(by_id[18]["path"], 60), ref(by_id[10]["path"], 61),
                    ref(by_id[3]["path"], 72, 76)],
        "verified": "The same evaluation report labels 9.80 microseconds as x86_64 at line 71, with 0.15-0.35ms only an MCU estimate, but calls 9.80 microseconds actual chip latency at line 224. The architecture report independently labels 9.80 microseconds a host run. Lite documents also leave conflicting MCU latency values (0.3 microseconds versus 0.28ms) without comparable measurement receipts.",
        "reproducer": "Read ai_training_evaluation_report.md:71 and :224 together. Compare the host/estimated split in nckh-ai-tinyml-architecture-and-training.md:280-282. For unresolved Lite values, compare SO_SANH_BAN_FULL_VA_LITE.md:60 with the Lite training report:61.",
        "reachability": "Documentation/acceptance: a reader can mistake a host timing for measured ESP timing and treat deployment/resource targets as verified. No board timing was run in this extension; it does not establish which historical Lite number is correct or that no historic board experiment ever occurred.",
        "fix": "Keep hardware/OS/build/model identity, mean/p95, sample count and raw receipt beside each timing. Retain 9.80 microseconds as host-only unless a separate device receipt supports the chip claim. Mark estimates and historical measurements explicitly; resolve the Lite units against the original receipt.",
        "qualifications": "The later fix-verification report explicitly rejects host timings as MCU/Pi evidence and states that board/power testing was not performed at that stage. Its historical rejection is not a new benchmark run here."
    },
    {
        "id": "DOC-X32", "severity": "medium", "kind": "overlap_confirmation", "main_report_id": "A32",
        "title": "GPIO wiring document conflicts with the current firmware pin map",
        "anchors": [ref(by_id[13]["path"], 46, 127, True), ref(by_id[13]["path"], 145, 159, True),
                    ref("esp/include/board_pins.h", 15, 35)],
        "verified": "The report allocates I2C to GPIO8/9 and fan/battery to GPIO5/4; current firmware uses I2C4/5 and S8 UART8/9. It also uses PMS1 RX40/TX39 versus firmware RX17/TX18, PMS2 RX43/TX44 versus RX15/TX16, and LCD DC14/RST21/BL47 versus DC13/RST14/BL7.",
        "reproducer": "Compare the Office extracted wiring table at lines 54-127 and 145-159 with board_pins.h:15-35. The kickoff DOCX:181-206 and technical DOCX:50-69 describe the firmware-style mapping, confirming that documents themselves disagree.",
        "reachability": "Conditional physical integration failure: follow this report's wiring while loading the current firmware. The real board, sensor wiring and electrical behavior were not inspected; no hardware damage or actual deployed mismatch is asserted.",
        "fix": "Validate the actual board revision, designate a versioned authoritative schematic/pinout and align each current wiring guide and firmware header. Archive the alternate mapping as a different design rather than silently prescribing rewiring.",
        "qualifications": "Already integrated by main as A32; do not count as a new independent finding. Office anchors are extraction lines, not Word pages or native paragraph numbers."
    },
    {
        "id": "DOC-X33", "severity": "medium", "kind": "overlap_confirmation", "main_report_id": "A33",
        "title": "45-day PSRAM offline guarantee describes a different retention architecture",
        "anchors": [ref(by_id[12]["path"], 209, 211, True), ref(by_id[16]["path"], 186, 195, True),
                    ref("esp/include/display_mqtt_hal.h", 49, 72), ref("esp/include/display_mqtt_hal.h", 143),
                    ref("esp/src/display_mqtt_hal.cpp", 171, 228), ref("esp/src/power_scheduler.cpp", 150, 160)],
        "verified": "Office guides promise 4MiB PSRAM, 131072 32-byte records at 30-second cadence and 45 days without data loss; the technical guide says 50 records per burst. Current queue is 128 44-byte RTC-retained records (5632 bytes), drops the oldest on overflow, and the scheduler sends individual records before the current packet. Nominal 900-second sampling gives 32 hours of record capacity (31h45 oldest-to-newest span), not 45 days. Queue payload alone also exceeds the technical guide's unqualified 820-byte whole-MCU-RAM claim at line 195.",
        "reproducer": "Read the Office retention guarantees, inspect OFFLINE_RINGBUF_CAPACITY and the record static_assert, RTC_DATA_ATTR storage, overflow path, and scheduler drain loop. Compute 128*44 and 128*900/3600. No outage simulation is required to establish the stated architectural mismatch.",
        "reachability": "Reachable during a sustained uplink outage with valid sampled records: an operator relying on the documented 45-day guarantee can lose oldest records after the bounded queue fills. Exact retention time depends on actual acquisition/cadence; no physical outage/power-loss test was run.",
        "fix": "Document RTC storage, actual record size/capacity, cadence, overflow counter, ACK/backfill behavior and reset/power-loss limits. If 45 days is a requirement, implement and validate appropriate persistent storage before promising it. Separate firmware buffering from gateway SQLite history.",
        "qualifications": "Already integrated by main as A33; do not count again. The 45-day arithmetic itself is sound for the proposed 4MiB/32-byte design (45.51 days). The defect is that this is not the current implementation. pi/telemetry_store.py:128-138 is a SELECT limit, not a data-deletion retention policy."
    },
    {
        "id": "DOC-X35", "severity": "medium", "kind": "overlap_confirmation", "main_report_id": "A34",
        "title": "Office deployment steps reference absent exporter and 78k headers/API",
        "anchors": [ref(by_id[16]["path"], 159, 180, True), ref(by_id[11]["path"], 102, 120, True)],
        "verified": "The step-by-step technical guide instructs ai/edge/export_to_c_header.py, model_data_78k.h, tinyml_edge_engine_78k.h/.cpp and tinyml_78k_init/predict. The documented exporter and the three files at the conventional current esp/include and esp/src locations are absent. Existing source uses the Lite implementation instead.",
        "reproducer": "Read technical DOCX extraction lines 161-163 and 166-180. Test-Path the documented ai/edge/export_to_c_header.py and the 78k filenames under esp/include and esp/src; recorded checks are all false.",
        "reachability": "Reachable if a user follows these steps against this checkout: the first named exporter cannot be opened. This is a historical/current documentation mismatch, not evidence that the present build fails.",
        "fix": "Label the 78k walkthrough as a historical design and link the current supported exporter/header/API and verified build workflow. Keep generated paths synchronized when regenerating reports.",
        "qualifications": "Already integrated by main as A34 (generator/API mismatch), not A35 (five output-path generators); do not count again. The local ID DOC-X35 is retained for continuity and does not identify the parent finding number. Generator source was explicitly excluded, so no generator implementation verdict is made. The first missing path is sufficient to reproduce the walkthrough failure; the file probes do not claim an exhaustive search of every possible artifact location."
    }
]

payload = {
    "scope": "Remaining authored human documentation plus reused Office extracted text only",
    "generated_utc": datetime.now(timezone.utc).isoformat(), "head": support["head"],
    "repo_state": "Existing dirty working tree; no repository write performed by this audit extension.",
    "coverage": {"files": 18, "markdown": 10, "docx": 7, "xlsx": 1, "observed_chunks": 40,
                 "text_lines": 3517, "normalized_characters": 341639},
    "findings": findings,
    "counts": {"additional_documentation_discrepancies": 2, "overlap_confirmations": 3,
               "new_verified_runtime_defects": 0},
    "historical_qualification": "Dated, commit-scoped audits and explicitly superseded verification stages are historical evidence, not current runtime claims. No generator-source review, JSON-content audit, new model/firmware/browser run, or Office rendering validation is included. Documentation/API evidence supplements main A34; DOC-D01/D02 are integrated as documentation-only A37/A38."
}
(OUT / "findings.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

report = [
    "# Remaining documentation full-read audit",
    "",
    "Completed November 30, 2026 against `D:\\AQ`, HEAD `" + support["head"] + "`, with the pre-existing dirty working tree. This extension performed no repository write. Evidence is confined to this TEMP `documents/` directory.",
    "",
    "**Coverage: 18/18 selected files; 10 Markdown, 7 DOCX extractions, 1 XLSX extraction; 40/40 explicitly observed chunks; 3,517 text/extracted lines and 341,639 LF-normalized characters.** All selected original-file byte hashes still match the prior inventory. The ledger validates gap-free observed text ranges, rather than counting extraction/hashing as reading.",
    "",
    "**Handoff: DOC-D01/D02 are integrated as documentation-only A37/A38; overlap evidence supplements A32, A33 and A34. DOC-X35 maps to A34 (generator/API mismatch), not A35 (five output-path generators). No new runtime defect is asserted by this extension. Generator-source implementation review was excluded.** Medium severity below means a documentation claim can mislead resource acceptance or a concrete integration procedure; it is not an independent reproduction of a deployed-device failure.",
    "",
    "## Findings and exact anchors",
    "",
    "For Markdown and source, anchors are repository text lines. For DOCX, they are lines of the **existing extracted text, `PART word/document.xml`**, not native Word pages/paragraphs. `full-read-ledger.md` maps each Office original to the reused extraction file.",
    ""
]
for f in findings:
    report += [f"### {f['id']} — {f['severity'].upper()}: {f['title']}", ""]
    if f.get("main_report_id"):
        relationship = "supplements main finding" if f["kind"] == "overlap_confirmation" else "integrated by main as documentation-only finding"
        report += [f"**Deduplication:** {relationship} **{f['main_report_id']}**; do not increment main's finding count.", ""]
    report += ["**Anchors:** " + "; ".join(
        "`" + a["path"] + ":" + str(a["first_line"]) +
        ("-" + str(a["last_line"]) if a["last_line"] != a["first_line"] else "") + "`" +
        (" (Office extracted-text lines)" if a["line_basis"].startswith("existing") else "")
        for a in f["anchors"]), "",
        "**Verified:** " + f["verified"], "",
        "**Reproducer:** " + f["reproducer"], "",
        "**Reachability and limits:** " + f["reachability"], "",
        "**Fix:** " + f["fix"], "",
        "**Qualification:** " + f["qualifications"], ""]

report += [
    "## Historical/current distinction",
    "",
    "- `2026-11-17-project-audit.md:5` explicitly scopes its findings to older commit `9b27fc4...`. It was read as a historical audit, not proof those defects remain.",
    "- `2026-11-30-fix-verification.md:3-7` declares its checkpoint and update chain, explicitly retaining the project audit as pre-fix evidence. Its test counts, retraining state and hardware limits belong to that stage.",
    "- `2026-11-30-model-improvements.md:3-5,30-47` distinguishes an unreleased M1 candidate, historical test reuse, duplicate M3 source labels and a rejected retrain. This is useful qualification, not evidence of a newly released model or eight independent stations.",
    "- `2026-11-30-project-readthrough.md:19-33` distinguishes inventory/parsing from actual reading. Its Holt/default-runtime description is an earlier same-day snapshot and must not override the source state main is auditing now. This extension does not reopen main's GRU-versus-README finding.",
    "- `nckh-ai-tinyml-architecture-and-training.md:3` calls itself a living document but combines successive architectures; its older sections and `:538` all-pass statement require version/snapshot context. `SO_SANH_BAN_FULL_VA_LITE.md:102-107` similarly makes unqualified main/deploy-ready/all-green claims. Recommend a current-status banner and links to versioned receipts. These are archival clarification recommendations, not additional present-runtime findings.",
    "- The XLSX BOM and GPIO DOCX describe different 4G/Wi-Fi/power variants. Different totals alone are not an arithmetic defect. No current BOM price, procurement recommendation or physical component inventory is asserted.",
    "",
    "## Checks actually performed",
    "",
    "1. Fully observed all selected human prose and existing Office extracted text in bounded outputs, with a separate acknowledgment for each chunk. The last two chunks were acknowledged after resumption; none remain unread.",
    "2. Verified every acknowledged chunk against its manifest range and checked complete contiguous character coverage for all 18 documents. Checked original-file SHA-256 identities against the prior inventory: 18/18 still match.",
    "3. Compared targeted current pin/queue/scheduler/inference/header excerpts and saved their exact ranges and source hashes in `supporting-source-checks.json`. This is a scoped comparison, not a complete supporting-source audit.",
    "4. Recomputed model declaration payload: 784 + 196 + 12 + 64 = 1,056 bytes; current queue payload: 128 x 44 = 5,632 bytes; nominal queue capacity: 128 x 900 / 3600 = 32 hours; proposed 131,072 x 30 / 86,400 = 45.51 days. These are static arithmetic probes, not measurements.",
    "5. Checked the documented exporter/78k file paths for existence. All four recorded path probes were false. A supplemental `rg` invocation named a missing `ai` directory and returned an error, so it is not claimed as a successful exhaustive symbol search.",
    "",
    "## Not performed / coverage limits",
    "",
    "- No pytest/C++ suite, model training, firmware flash, device/outage/power-loss experiment, new browser smoke/probe, or benchmark run was executed during this documentation extension. Main's suite results are not represented as tests run here. Prior frontend/browser results remain in the parent `../audit-report.md` and are separate work.",
    "- Office coverage is the complete reused extracted text only. No Office rendering, image contents, diagrams, text not captured by that extraction, hidden content, accessibility/conformance validation, workbook formula recalculation or physical wiring verification was performed.",
    "- Excluded every listed JSON file, `docs/generators/**`, and `docs/superpowers/**`. Used the explicitly authorized prior `coverage.json` only as inventory/extraction lookup; no excluded repository JSON content was audited.",
    "- No public web facts were needed: findings compare local documents with local declarations/control flow. No public-documentation claim or current hardware specification is inferred from model memory.",
    "- Historical model scores, data authenticity, physical measurement receipts, and all external link targets were not independently revalidated. Contradictory provenance wording is verified; absence of any historic field experiment is not.",
    "",
    "## Evidence files",
    "",
    "- `full-read-ledger.md`: per-document observed ranges, chunk IDs and Office source mappings.",
    "- `observed-read-ledger.json`: explicit post-observation acknowledgments; `manifest.json`: selected scope and character ranges.",
    "- `coverage-verification.json`: gap/identity checks and CRLF-normalization explanations. Four normalized text hashes differ from inventory solely because reading translated CRLF to LF; their original bytes and newline-preserving text hashes match.",
    "- `supporting-source-checks.json`: exact source excerpts/hashes, file-existence results and calculations.",
    "- `findings.json`: structured findings and overlap IDs; `finalize_report.py`: reproducible handoff assembly. Neither report assembly nor validation adds semantic-read acknowledgments.",
    ""
]
(OUT / "audit-report.md").write_text("\n".join(report), encoding="utf-8")

notes = {
    1: "BOM variant: 4G/solar; sheet XML text and cells observed; no recalculation or current pricing assertion.",
    2: "Historical November 17 audit explicitly tied to older commit; not treated as current defect list.",
    3: "Post-fix stage, update chain and hardware/benchmark limits explicitly preserved.",
    4: "Unreleased candidate and rejected duplicate-source retrain; stage-specific counts.",
    5: "Pre-fix snapshot explicitly preserved by later verification; not replayed as current bugs.",
    6: "Earlier same-day source snapshot; correct weight/constant distinction, stale runtime description qualified.",
    7: "Successive historical model results; DOC-D02 host/chip provenance contradiction.",
    8: "Lite/full comparison; DOC-D01 resource-size corroboration; no model-quality retest.",
    9: "Initial research direction/proposal; no new current-runtime finding asserted.",
    10: "Historical Lite training report naming current-style header; DOC-D01 and unresolved latency units.",
    11: "Historical 78k architecture/API walkthrough; supplement to A34 (generator/API mismatch).",
    12: "Kickoff design; 45-day PSRAM guarantee supplements A33; separate from current firmware.",
    13: "Alternate GPIO and Wi-Fi/power/BOM design; pin map supplements A32.",
    14: "Proposed two-model design, distinguished from a deployed implementation.",
    15: "Living history of multiple architectures; host timing corroboration and archival qualification.",
    16: "Technical walkthrough with absent paths and alternate retention architecture; A33/A34 supplements.",
    17: "Older Pi5/telecom deployment overview; compose instructions/proposals not treated as proof present service exists.",
    18: "Full/Lite conventions and unqualified units/readiness claims; historical/current qualification.",
}
ledger = [
    "# Complete observed-read ledger — remaining human/Office documentation", "",
    "**18/18 documents; 40/40 chunks; 3,517 text/extracted lines; 341,639 normalized characters; no unread ranges.**", "",
    "This ledger describes outputs actually observed and explicitly acknowledged in the predecessor continuation of this same task. It does not equate file enumeration, parsing, extraction or SHA-256 computation with semantic reading. Finalization validated the existing acknowledgments and did not manufacture new read events.", "",
    "Markdown was read from current repository text. Office text was reused through each prior `coverage.json` entry's explicit `extracted` field, not by guessing that the filename equals text_sha256. All 18 originals still byte-match the prior inventory; all 10 Markdown texts matched their stored extractions when the read manifest was initialized.", "",
    "| # | Original path | Read coverage | Observed chunks | Normalized characters |", "|---|---|---|---|---|"
]
for d in manifest["documents"]:
    ledger.append(f"| {d['id']} | `{d['path']}` | 1-{d['lines']} {'extracted-text' if d['kind']=='existing_office_extraction' else 'text'} lines | {', '.join(map(str,d['chunks']))} | {d['characters']:,} |")
ledger += ["", "## Exact observed ranges and source identities", "",
           "Character intervals below are zero-based, half-open in LF-normalized text. A line can appear in adjacent chunks if a long serialized Office line was split; the character intervals are authoritative and have no gaps/overlap. Office line numbers refer to the extraction, not Word pagination or native paragraphs. XLSX text begins with `PART xl/worksheets/sheet1.xml`; DOCX text begins with `PART word/document.xml`.", ""]
for d in manifest["documents"]:
    v = next(x for x in verification["documents_detail"] if x["path"] == d["path"])
    ledger += [f"### {d['id']}. `{d['path']}`", "", f"{notes[d['id']]}", "",
               f"- Read source: `{d['source']}`.",
               f"- Prior inventory extraction mapping: `{d['coverage_extracted']}`.",
               f"- Original-file SHA-256 verified at finalization: `{v['original_sha256_at_finalization']}` (matches prior inventory).",
               f"- Normalized observed-text SHA-256: `{v['normalized_observed_text_sha256']}`."]
    if v.get("normalized_hash_difference_reason"):
        ledger += ["- Inventory text-hash difference: CRLF-to-LF normalization only; newline-preserving text hash also matches the prior inventory."]
    for cid in d["chunks"]:
        c=next(x for x in observed["observed_chunks"] if x["id"]==cid)
        ledger.append(f"- Observed chunk {cid}: lines {c['first_line']}-{c['last_line']}; characters [{c['start_offset']}, {c['end_offset_exclusive']}); {c['characters']:,} characters; acknowledged `{c['acknowledged_utc']}`.")
    ledger.append("")
ledger += ["## Explicit exclusions", "", "The following 17 entries from the provided remainder list were excluded at the user's direction. They are not counted as read coverage:", ""]
ledger += ["- `"+p+"`" for p in manifest["excluded"]]
ledger += ["", "## Limits", "",
           "Complete Office extracted-text reading is not complete visual Office, images/diagrams, extraction-completeness, hidden-content, accessibility/conformance or formula-calculation validation. Supporting code was inspected only at targeted ranges saved in supporting-source-checks.json. No generator or excluded JSON-content review, new frontend/browser probe, model retrain, pytest/C++ suite, on-device benchmark or hardware/outage experiment was performed in this extension.", ""]
(OUT / "full-read-ledger.md").write_text("\n".join(ledger), encoding="utf-8")

print(json.dumps({"written":["audit-report.md","findings.json","full-read-ledger.md"],
                  "files_fully_read":18,"observed_chunks":40,
                  "additional_documentation_findings":2,"integrated_documentation_ids":["A37","A38"],"overlap_confirmations":["A32","A33","A34"],
                  "new_runtime_findings":0},indent=2))
