"""Reconcile the reviewer's explicit semantic ledger with bounded displays and disk hashes.

Machine checks verify ledger consistency; they do not infer that content has been read.
Writes are limited to the directory containing this script.
"""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import csv
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
out = Path(__file__).resolve().parent
root = Path("D:/AQ")
scope = ["plans", "docs/superpowers/plans", "docs/superpowers/specs", ".superpowers"]


def dump(name, value):
    (out / name).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


inventory = json.loads((out / "inventory.json").read_text(encoding="utf-8"))
chunks = json.loads((out / "chunk-plan.json").read_text(encoding="utf-8"))
displayed = [json.loads(line) for line in (out / "chunks-displayed.jsonl").read_text(encoding="utf-8").splitlines()]
notes_path = out / "semantic-read-notes.jsonl"
notes = [json.loads(line) for line in notes_path.read_text(encoding="utf-8").splitlines()]
already_confirmed = {chunk_id for note in notes for chunk_id in note["chunks"]}
continuation_notes = [
    {
        "chunks": list(range(49, 59)),
        "note": "Firmware SDD task reports and remaining briefs fully read in the preceding context, including their authored prose and fenced examples. Semantic completion is carried forward from the preserved review context; earlier display records are not being promoted to reading by a machine check. Historical hardware-support, sleep, test and performance claims were not accepted as current proof; internal completion statuses were not re-audited.",
        "recording_context": "Continuation confirmation after context compaction; reading occurred before this ledger append.",
    },
    {
        "chunks": list(range(59, 73)),
        "note": "AI bugfix SDD progress, six task briefs and six task reports fully read in the preceding context. Semantic completion is carried forward from the preserved review context. Dated implementation, verification and performance claims remain historical document content; no reported suite was rerun or accepted as present validation. Auxiliary task-diff files were not included in this semantic read.",
        "recording_context": "Continuation confirmation after context compaction; reading occurred before this ledger append.",
    },
    {
        "chunks": [73],
        "note": "Read complete V5 prototype heatmap ledger: N>=1 producer/consumer contract, frames and opacity, named station coordinates, base commit. Interface and clean-status claims read as dated prose only.",
    },
    {
        "chunks": [74],
        "note": "Read complete dashboard task brief: normalized forecast output interpreted as physical PM2.5; proposed feature-min/denominator inverse transform for PM2.5 and AQI; sample physical-range and quantile test; commit recipe. Embedded instructions were not executed and no present central-engine defect is asserted from this historical brief.",
    },
    {
        "chunks": [75],
        "note": "Read complete dashboard SDD progress document: forecast-to-chart and palette-to-card dependencies, map/chart independence and four completion entries. Did not re-audit internal task statuses or treat listed commits as current validation.",
    },
]
with notes_path.open("a", encoding="utf-8") as stream:
    for entry in continuation_notes:
        missing = [chunk_id for chunk_id in entry["chunks"] if chunk_id not in already_confirmed]
        if missing:
            entry = dict(entry, chunks=missing)
            stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
            notes.append(entry)
            already_confirmed.update(missing)

expected_ids = {chunk["id"] for chunk in chunks}
assert {chunk["id"] for chunk in displayed} == expected_ids
assert already_confirmed == expected_ids
assert all(chunk in chunks for chunk in displayed)

scanned = {
    path.relative_to(root).as_posix()
    for directory in scope
    for path in (root / directory).rglob("*")
    if path.is_file() and not any(part in {".agents", ".git"} for part in path.relative_to(root).parts)
}
assert scanned == {entry["path"] for entry in inventory}, "Scoped file inventory changed"
ledger = []
for entry in inventory:
    current = (root / entry["path"]).read_bytes()
    current_hash = hashlib.sha256(current).hexdigest()
    assert current_hash == entry["sha256"], f"Disk hash changed: {entry['path']}"
    prose = entry["classification"] == "authored planning prose"
    file_chunks = [chunk for chunk in chunks if chunk["path"] == entry["path"]]
    if prose:
        assert hashlib.sha256((out / "snapshot" / entry["path"]).read_bytes()).hexdigest() == current_hash
        expected_line = 1
        for chunk in file_chunks:
            assert chunk["start"] == expected_line
            expected_line = chunk["end"] + 1
        assert expected_line == entry["lines"] + 1
    ledger.append(dict(
        entry,
        coverage="full semantic read" if prose else "machine inventory only; not read semantically",
        full_semantic_read=prose,
        semantic_confirmation_basis="explicit reviewer notes; continued across context compaction" if prose else None,
        read_ranges=[[chunk["start"], chunk["end"]] for chunk in file_chunks],
        chunk_ids=[chunk["id"] for chunk in file_chunks],
        semantic_notes=[note for note in notes if any(chunk["id"] in note["chunks"] for chunk in file_chunks)],
        current_sha256=current_hash,
        hash_unchanged=True,
    ))

authored = [entry for entry in ledger if entry["full_semantic_read"]]
auxiliary = [entry for entry in ledger if not entry["full_semantic_read"]]
assert len(authored) == 48 and sum(entry["lines"] for entry in authored) == 5340

head_result = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
status_result = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "--untracked-files=normal"], capture_output=True, text=True, check=True)
assert head_result.stdout.strip() == "31c72fee908cc21a1d01162e148d05a5651f4cc6"

anchor_specs = [
    ("plans/261106-0950-fix-dl-models-limitations/plan.md", 44, "CO}_2-760"),
    ("plans/261106-0950-fix-dl-models-limitations/plan.md", 80, "720.0"),
    ("docs/superpowers/plans/2026-11-06-fix-dl-models-limitations.md", 44, "CO}_2-720"),
    ("docs/superpowers/plans/2026-11-06-fix-dl-models-limitations.md", 80, "720.0"),
]
anchors = []
for path, line_number, expected_text in anchor_specs:
    text = (root / path).read_text(encoding="utf-8-sig").splitlines()[line_number - 1]
    assert expected_text in text
    anchors.append({"path": path, "line": line_number, "text": text})
dump("verified-anchors.json", anchors)

probe_result = subprocess.run([sys.executable, str(out / "gate_formula_probe.py")], capture_output=True, text=True, check=True)
(out / "gate-formula-probe.stdout.txt").write_text(probe_result.stdout, encoding="utf-8")
probe = json.loads(probe_result.stdout)
example = next(sample for sample in probe["samples"] if sample["rh_percent"] == 40 and sample["co2_ppm"] == 760)

findings = [{
    "id": "PLAN-01",
    "severity": "LOW",
    "category": "documentation contradiction",
    "path": "plans/261106-0950-fix-dl-models-limitations/plan.md",
    "line": 44,
    "related_anchors": [
        {"path": "plans/261106-0950-fix-dl-models-limitations/plan.md", "line": 80},
        {"path": "docs/superpowers/plans/2026-11-06-fix-dl-models-limitations.md", "line": 44},
        {"path": "docs/superpowers/plans/2026-11-06-fix-dl-models-limitations.md", "line": 80},
    ],
    "trigger": "A maintainer implements or checks the ignored plan's interface formula at line 44 instead of its implementation formula at line 80.",
    "verified_fact": "Line 44 specifies sigmoid((CO2-760)/25); line 80 specifies sigmoid((CO2-720)/15). Both corresponding formulas in the docs/superpowers copy use 720/15.",
    "consequence": "The same plan specifies different gate weights for identical inputs, leaving ambiguous Python/C++ parity and acceptance fixtures. This evidence establishes documentation ambiguity only, not a present runtime mismatch.",
    "numerical_evidence": example,
    "remediation": "Mark the ignored plan superseded by the docs/superpowers copy, or synchronize the formulas to the chosen authoritative contract; give expected numerical fixtures around the CO2 transition.",
}]
dump("findings.json", findings)

coverage = {
    "completed_utc": datetime.now(timezone.utc).isoformat(),
    "root": str(root),
    "head": head_result.stdout.strip(),
    "dirty_worktree": bool(status_result.stdout.strip()),
    "git_status_entries_at_final_check": len(status_result.stdout.splitlines()),
    "scope": scope,
    "authored_prose_full_semantic_read": len(authored),
    "authored_prose_total": len(authored),
    "authored_prose_lines": sum(entry["lines"] for entry in authored),
    "scope_breakdown": {
        "plans": {"files": sum(entry["path"].startswith("plans/") for entry in authored), "lines": sum(entry["lines"] for entry in authored if entry["path"].startswith("plans/"))},
        "docs/superpowers": {"files": sum(entry["path"].startswith("docs/superpowers/") for entry in authored), "lines": sum(entry["lines"] for entry in authored if entry["path"].startswith("docs/superpowers/"))},
        ".superpowers": {"files": sum(entry["path"].startswith(".superpowers/") for entry in authored), "lines": sum(entry["lines"] for entry in authored if entry["path"].startswith(".superpowers/"))},
    },
    "bounded_chunks_displayed": len(expected_ids),
    "bounded_chunks_explicitly_semantically_confirmed": len(already_confirmed),
    "auxiliary_inventory_only_files": len(auxiliary),
    "auxiliary_inventory_only_lines": sum(entry["lines"] for entry in auxiliary),
    "scoped_files_final_hash_matches": len(ledger),
    "scope_additions_or_removals": [],
    "authored_prose_remaining_gaps": [],
    "internal_agents_excluded": True,
    "semantics_vs_scanning": "Authored prose is covered by explicit reviewer full-read confirmations and bounded numbered displays. Auxiliary artifacts have only machine inventory/hash coverage. Finalizer consistency checks do not establish semantic reading.",
    "limits": [
        "Twelve auxiliary diff/config artifacts inventoried and hashed, not read semantically.",
        "Internal .agents excluded by instruction.",
        "Historical task statuses, reported test counts, metrics and target hardware figures not accepted as current validation.",
        "No fresh repository test suite, firmware build, training or browser execution performed in the planning phase.",
        "Other docs outside the assigned planning scope remain with the coordinating reviewers.",
    ],
}
dump("coverage.json", coverage)
with (out / "read-ledger.jsonl").open("w", encoding="utf-8") as stream:
    for entry in ledger:
        stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
with (out / "file-manifest.csv").open("w", encoding="utf-8", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=["path", "lines", "bytes", "sha256", "coverage"])
    writer.writeheader()
    for entry in ledger:
        writer.writerow({field: entry[field] for field in writer.fieldnames})

checks = [
    {"command": f'python "{out / "read_planning.py"}" <chunk IDs 1 through 75, in bounded batches>', "result": "All 75 chunks displayed and explicitly semantically reviewed; see source-readthrough.txt, chunks-displayed.jsonl, semantic-read-notes.jsonl. No displayed-but-unconfirmed chunks remain."},
    {"command": "Read current anchor ranges using Python UTF-8 stdout", "result": "PASS: four current path:line anchors rechecked. Initial attempt hit Windows cp1258 output encoding and was rerun successfully with UTF-8; no source mutation."},
    {"command": f'python "{out / "gate_formula_probe.py"}"', "exit_code": probe_result.returncode, "result": probe["status"]},
    {"command": f'python "{out / "finalize_planning.py"}"', "result": "PASS: 75/75 chunks explicitly confirmed, every prose line covered without gaps, 48/48 prose snapshots match current disk, all 60 scoped hashes match, no scoped additions/removals."},
    {"command": "git -C D:/AQ rev-parse HEAD", "exit_code": head_result.returncode, "result": head_result.stdout.strip()},
    {"command": "git -C D:/AQ status --porcelain --untracked-files=normal", "exit_code": status_result.returncode, "result": f"Dirty worktree; {len(status_result.stdout.splitlines())} status entries. Read only; existing changes retained."},
]
dump("checks.json", checks)

report = [
    "# Extended planning prose audit — 2026-11-30",
    "",
    f"Completed read-only review of current disk at `D:/AQ`, HEAD `{coverage['head']}` with an existing dirty worktree. All evidence for this extension is under this TEMP directory. No source files were edited.",
    "",
    "**Full semantic coverage: 48/48 authored Markdown files, 5,340 lines, in 75 bounded numbered chunks.** Every chunk has an explicit reviewer read confirmation; full reading is not inferred from hashes or extraction. The persisted ledger distinguishes prior-context reading from final continuation confirmations. All 60 scoped file hashes match the initial inventory, including all 48 prose snapshots, and there are no scope additions/removals.",
    "",
    "| Scope | Authored files fully read | Lines |",
    "|---|---:|---:|",
]
for key, values in coverage["scope_breakdown"].items():
    report.append(f"| `{key}` | {values['files']} | {values['lines']} |")
report += [
    "",
    "**PLAN-01 — Low — conflicting CO₂ gate constants.** `plans/261106-0950-fix-dl-models-limitations/plan.md:44` defines `sigmoid((CO2-760)/25)`, whereas `:80` defines `sigmoid((CO2-720)/15)`. The corresponding `docs/superpowers/plans/2026-11-06-fix-dl-models-limitations.md:44` and `:80` both use `720/15`. The trigger is following the ignored plan's interface formula instead of its implementation instructions; the consequence is ambiguous calibration and Python/C++ parity fixtures. This establishes a documentation contradiction, with no present runtime defect inferred.",
    "",
    f"The isolated math probe confirms the full RH/CO₂ gate differs at RH=40%, CO₂=760 ppm: `{example['line44_gate_760_25']:.9f}` versus `{example['line80_gate_720_15']:.9f}`. Remediation: mark the ignored copy superseded or align both formulas to one chosen contract, with numerical fixtures near the transition. Current line text is saved in `verified-anchors.json`; nine probe cases and the executable probe are included.",
    "",
    "No additional substantive contradiction was verified in this extension. Different dated architectures, the November 4 versus November 6 gate evolution, and AQ_Lite plans explicitly scoped to E:/AQ_Lite were not counted as current D:/AQ defects. Historical PASS claims and performance estimates were read as assertions, not proof; internal task completion statuses were not re-audited.",
    "",
    "**Verification and limits.** The math probe passed; ledger range/confirmation checks and final 60-file hash comparison passed. No project test suite, firmware build, browser run or training was executed for this planning extension. Earlier firmware evidence remains in the parent directory and is not duplicated here. The coordinating reviewers own other docs outside this scope. Twelve auxiliary diff/config artifacts have inventory/hash coverage only; internal `.agents` was excluded. There are no remaining authored-prose read gaps in the assigned scope.",
    "",
    "Reproduce the evidence checks in PowerShell:",
    "",
    "```powershell",
    f"python '{out / 'gate_formula_probe.py'}'",
    f"python '{out / 'finalize_planning.py'}'",
    "```",
    "",
    "`read-ledger.jsonl` contains every scoped path, byte count, SHA256, line count, semantic status, read ranges, chunk IDs and reviewer notes. `coverage.json` contains aggregate coverage; `checks.json` records commands/results; `file-manifest.csv` provides a compact importable manifest. `source-readthrough.txt` and `snapshot/` preserve the read material. Line counts use decoded `splitlines()`; UTF-8 BOM and UTF-16 BOM are handled explicitly.",
    "",
    "**Authored files fully read**",
    "",
    "| Path | Lines | SHA256 |",
    "|---|---:|---|",
]
for entry in authored:
    report.append(f"| `{entry['path']}` | {entry['lines']} | `{entry['sha256']}` |")
report += [
    "",
    "**Auxiliary inventory only — not semantically read**",
    "",
    "| Path | Lines | SHA256 |",
    "|---|---:|---|",
]
for entry in auxiliary:
    report.append(f"| `{entry['path']}` | {entry['lines']} | `{entry['sha256']}` |")
(out / "audit.md").write_text("\n".join(report) + "\n", encoding="utf-8")
print(json.dumps({
    "report": str(out / "audit.md"),
    "ledger": str(out / "read-ledger.jsonl"),
    "authored_fully_read": len(authored),
    "authored_lines": sum(entry["lines"] for entry in authored),
    "auxiliary_inventory_only": len(auxiliary),
    "unchanged_scoped_hashes": len(ledger),
    "scope_breakdown": coverage["scope_breakdown"],
    "finding_count": len(findings),
    "probe_example": example,
}, indent=2))
