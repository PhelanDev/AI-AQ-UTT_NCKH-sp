from pathlib import Path
import hashlib
import json

out = Path(__file__).parent
report_path = out / "audit.md"
report = report_path.read_text(encoding="utf-8")
findings_path = out / "findings.json"
findings = json.loads(findings_path.read_text(encoding="utf-8"))

target_proof = (
    "target-display-object-disassembly.txt / target-display-object-ctors.txt: "
    "the actual PlatformIO target object emits the 128-record loop writing offsets "
    "32..43 and registers it in .ctors. "
    "target-linked-rtc-constructor.txt / target-linked-init-array.txt: the final "
    "firmware.elf contains that constructor at 0x42002dac, referencing s_ringbuf "
    "at 0x50000210; __init_array_start at 0x3c053750 contains its address. "
    "This confirms the constructor survives the real configured target link."
)
if target_proof not in findings[0]["proof"]:
    findings[0]["proof"].insert(1, target_proof)
findings_path.write_text(json.dumps(findings, indent=2) + "\n", encoding="utf-8")

source_proof = "- probe-rtc-run.log: replaying the emitted startup constructor changes PM10 166 and gas 28500 to null, faults 16 to 0, and raw_degraded to tinyml while count stays 1."
if target_proof not in report:
    assert source_proof in report
    report = report.replace(source_proof, source_proof + "\n- " + target_proof)

old_coverage = "Coverage: 39/39 owned authored text files; 5,965 lines, read completely in bounded numbered chunks. Initial and final owned-file hashes match. Generated/binary EXE/DLL files were enumerated but not treated as authored text. No esp/.pio directory existed on the original disk."
new_coverage = old_coverage + (
    "\n\nFull-read coverage is supported by 53 numbered read chunks in "
    "read-coverage.jsonl and source-readthrough.txt, including authored model "
    "coefficients, tests and support stubs. coverage.json is the machine "
    "inventory/hash ledger; file enumeration, hashing and graph scans are not "
    "counted as reads. coverage-ledger-check.json checks the chunk ledger: "
    "39 complete files, 5,965 unique lines, zero gaps. Downloaded SDK/toolchain "
    "sources and generated binaries are outside that full-read claim. The "
    "standalone ESP-IDF probe uses host shims, rather than a complete ESP-IDF "
    "project build; the configured Arduino target was built and linked below."
)
if "Full-read coverage is supported by 53" not in report:
    assert old_coverage in report
    report = report.replace(old_coverage, new_coverage)

result = json.loads((out / "hardware-build-result.json").read_text(encoding="utf-8"))
assert result["status"] == "success" and result["returncode"] == 0
artifact_lines = "\n".join(
    f"- {Path(a['path']).name}: {a['bytes']:,} bytes; SHA256 `{a['sha256']}`."
    for a in result["artifacts"]
)
build_section = f"""**Actual configured hardware build: PASS (exit 0).** Exact current `esp/platformio.ini`, `esp32s3_n16r8`, `espressif32@8.0.0`, Arduino 3.3.12, Xtensa GCC 14.2. All seven firmware source files compiled, firmware linked, and ESP32-S3 flash image generation succeeded. RAM: 24,608 / 327,680 bytes (7.5%); flash: 380,116 / 6,553,600 bytes (5.8%).

The first build reached a 600-second timeout after dependency installation and source compilation. A cached continuation required 5.23 seconds and completed without further installation. Both outcomes are retained: hardware-build-initial-result.json / hardware-build.log, then hardware-build-result.json / hardware-build-resume.log. A timeout is not classified as a source failure.

Command (executed against the TEMP snapshot with all PlatformIO core/cache/library and compiler TEMP directories redirected into this evidence folder; exact paths and environment are in hardware-build-resume-command.json):

```text
C:/Users/LEGION/.platformio/penv/Scripts/platformio.exe run --project-dir <evidence>/snapshot/esp --environment esp32s3_n16r8 --jobs 2
```

{artifact_lines}

Actual linked constructor and init-array inspection commands/results are in target-linked-evidence.json. The target build validates compilation/linking and image generation; it was not flashed or run on a board.

Representative native command, run from `<evidence>/snapshot`, with `<evidence>` expanded to this directory (exit 0; all 18 cycle groups passed):

```text
C:/msys64/ucrt64/bin/g++.EXE -std=c++17 -O3 -Wall -Wextra -Iesp/include esp/tests/test_firmware_15min_cycle.cpp esp/src/sensor_drivers.cpp esp/src/display_mqtt_hal.cpp esp/src/power_scheduler.cpp esp/src/tinyml_edge_engine.cpp esp/src/st7789_lcd_driver.cpp esp/src/telemetry_transport.cpp -o <evidence>/test_firmware_15min_cycle.exe
<evidence>/test_firmware_15min_cycle.exe
```

The complete per-command argument arrays, working directories, exit codes and logs for all native/contract/probe runs are preserved in test-results.json and the probe result files. There were 8 successful native executable builds, 5 successful exits and 3 failing inference-acceptance executables, as listed above."""
placeholder = "Pinned hardware build status is recorded separately in hardware-build-result.json and hardware-build.log."
assert placeholder in report
report = report.replace(placeholder, build_section)

old_entry = "- probe-rtc-run.log and probes/pinned-gcc-rtc-assembly.s: retention failure reproduction and pinned-target constructor code."
new_entry = old_entry + "\n- target-display-object-*.txt and target-linked-*.txt / .json: actual PlatformIO object and linked ELF confirmation, including init-array registration.\n- hardware-build-result.json / hardware-build-resume.log: completed configured target build, memory statistics and artifact hashes.\n- coverage-ledger-check.json: full-read ledger consistency check; distinguishes reads from machine scans."
assert old_entry in report
report = report.replace(old_entry, new_entry)
report_path.write_text(report, encoding="utf-8")

assert "Pinned hardware build status is recorded separately" not in report
manifest = json.loads((out / "coverage.json").read_text(encoding="utf-8"))
changed = []
for f in manifest:
    current_hash = hashlib.sha256((Path("D:/AQ") / f["path"]).read_bytes()).hexdigest().upper()
    if current_hash != f["sha256"]:
        changed.append(f["path"])
assert not changed, changed
summary = {
    "head": (out / "git-head-final.txt").read_text(encoding="utf-8").strip(),
    "source_unchanged": True,
    "files_read_fully": len(manifest),
    "lines_read_fully": sum(f["lines"] for f in manifest),
    "findings": {severity: sum(f["severity"] == severity for f in findings) for severity in ["HIGH", "MEDIUM", "LOW"]},
    "target_build": result,
    "report_sha256": hashlib.sha256(report_path.read_bytes()).hexdigest(),
    "report": str(report_path),
}
(out / "final-audit-summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
print(json.dumps(summary, indent=2))
