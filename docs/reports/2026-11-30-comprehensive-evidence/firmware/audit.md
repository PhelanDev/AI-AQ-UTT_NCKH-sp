# Firmware audit of current D:/AQ disk

HEAD: 31c72fee908cc21a1d01162e148d05a5651f4cc6. Dirty tracked and untracked firmware files included. Read-only audit: no project source edits, no training, no prior reports used as evidence. All copies, downloaded build dependencies, probes and evidence are in this unique TEMP directory.

Coverage: 39/39 owned authored text files; 5,965 lines, read completely in bounded numbered chunks. Initial and final owned-file hashes match. Generated/binary EXE/DLL files were enumerated but not treated as authored text. No esp/.pio directory existed on the original disk.

Full-read coverage is supported by 53 numbered read chunks in read-coverage.jsonl and source-readthrough.txt, including authored model coefficients, tests and support stubs. coverage.json is the machine inventory/hash ledger; file enumeration, hashing and graph scans are not counted as reads. coverage-ledger-check.json checks the chunk ledger: 39 complete files, 5,965 unique lines, zero gaps. Downloaded SDK/toolchain sources and generated binaries are outside that full-read claim. The standalone ESP-IDF probe uses host shims, rather than a complete ESP-IDF project build; the configured Arduino target was built and linked below.

## FW-01 HIGH: Startup constructors mutate the RTC-retained telemetry queue

Anchor: `esp/include/display_mqtt_hal.h:62`. Related: `esp/src/display_mqtt_hal.cpp:194`.

**Trigger:** Queue any record, enter deep sleep, then restart normal C++ startup before the next setup().

**Consequence:** Default member initializers run for all 128 retained records: PM10 and gas become NaN, sensor_faults becomes zero, correction_mode becomes TINYML and schema_version becomes 1. Timestamp, PM2.5 and queue indices survive, so backfill silently sends partially corrupted records and falsely claims calibrated/healthy quality.

**Verified evidence:**
- probe-rtc-run.log: replaying the emitted startup constructor changes PM10 166 and gas 28500 to null, faults 16 to 0, and raw_degraded to tinyml while count stays 1.
- target-display-object-disassembly.txt / target-display-object-ctors.txt: the actual PlatformIO target object emits the 128-record loop writing offsets 32..43 and registers it in .ctors. target-linked-rtc-constructor.txt / target-linked-init-array.txt: the final firmware.elf contains that constructor at 0x42002dac, referencing s_ringbuf at 0x50000210; __init_array_start at 0x3c053750 contains its address. This confirms the constructor survives the real configured target link.
- probes/pinned-gcc-rtc-assembly.s: GCC 14.2 from the pinned platform emits _GLOBAL__sub_I_tinyml_compute_vn_aqi, registered in .ctors, with stores to offsets 32..43 for every 44-byte record.
- idf5-startup.c:206-207 calls do_global_ctors() before application startup.

**Existing coverage:** Native tests call setup() or the scheduler repeatedly inside one process. They retain ordinary globals but never repeat the C++ startup constructor.

**Remediation:** Make retained records trivially default-initialized PODs with no default member initializers. Initialize nullable fields explicitly when constructing new packets, and initialize the RTC queue only on cold/reset initialization. Add a startup/retention test that repeats global initialization rather than only setup().

## FW-02 HIGH: Raw SGP41 ticks saturate the exported model gas feature

Anchor: `esp/src/main_firmware.cpp:230`. Related: `esp/include/model_data.h:22`, `esp/src/tinyml_edge_engine.cpp:92`, `esp/src/power_scheduler.cpp:103`.

**Trigger:** All channels are attached and SGP41 supplies a raw VOC word greater than 1089, including the existing hardware fixture value 28500.

**Consequence:** Raw ADC ticks are passed directly as gas_proxy, but the exported feature range is 0..1089 and inference clips it at 1. Distinct hardware values 1089, 2000, 28500 and 50000 become indistinguishable. Firmware still labels the output tinyml with zero sensor faults.

**Verified evidence:**
- probe-gas-run.log: physical acquisition path returns gas=28500, normalized feature=1.000000. Predictions for all four saturated values are exactly 84.054253; gas=100 yields 52.791233 under the same other inputs.
- contracts-configured-gas_sensors_present.log: integrated setup emits gas_proxy=28500.00, correction_mode=tinyml and sensor_faults=0.

**Existing coverage:** The gas-present contract explicitly accepts raw 28500 and only checks that TinyML runs; inference quality sweeps use proxy values around 0..1200 and never verify the hardware/model feature contract.

**Remediation:** Specify gas feature units and implement the same preprocessing used in model training, or export a model and normalizer trained for raw SGP41 signals. Until that contract exists, report a degraded correction mode instead of treating clipped raw ticks as an in-distribution model input.

## FW-03 MEDIUM: The advertised standalone ESP-IDF branch cannot compile

Anchor: `esp/src/main_firmware.cpp:325`. Related: `esp/src/main_firmware.cpp:289`, `esp/src/main_firmware.cpp:311`, `esp/src/main_firmware.cpp:354`, `esp/src/main_firmware.cpp:379`, `esp/README.md:120`.

**Trigger:** Compile with ESP_PLATFORM defined and ARDUINO undefined, as the supplied app_main() and README advertise.

**Consequence:** setup() references fan_started_ms, cycle_started_ms, hardware_drain_pms and hardware_read_sensor_sample, all excluded by Arduino-only declarations. A bare ESP-IDF application cannot build. The configured Arduino PlatformIO environment is a separate branch.

**Verified evidence:**
- probe-idf-build.log: compilation fails on undeclared fan_started_ms at 325/340, hardware_drain_pms at 326/339, hardware_read_sensor_sample at 354, and cycle_started_ms at 379.
- The shim grants extra Arduino helpers for this probe; even with those helpers available the inconsistent source guards fail. FreeRTOS-only helper errors are not needed to establish the defect.

**Existing coverage:** The hardware-path contracts define ESP_PLATFORM, ARDUINO_ARCH_ESP32 and ARDUINO together; native suites define none. Neither compiles ESP_PLATFORM alone.

**Remediation:** Implement the missing ESP-IDF sensor/timing HAL and coherent guards, or remove the unsupported entry point/compatibility claim and fail explicitly for that configuration.

## FW-04 LOW: Stack watermark tests cannot measure callee stack consumption

Anchor: `esp/tests/test_challenger_m1_2_firmware.cpp:54`. Related: `esp/tests/test_adversarial_physical_bounds_m4_2.cpp:43`, `esp/tests/test_stack_depth_empirical.cpp:19`.

**Trigger:** Run the tests claiming to enforce a 1024-byte stack budget, including a callee using more than that budget.

**Consequence:** The canary is a live local array in the caller frame. Normal callee stack growth does not overwrite it, so even a large callee frame reports zero and passes. test_stack_depth_empirical also never calls its sample_callee_sp helper or computes a stack delta.

**Verified evidence:**
- test_challenger_m1_2_firmware-run.log and test_adversarial_physical_bounds_m4_2-run.log report 0-byte watermark.
- probe-stack-run.log: an explicit volatile 8192-byte callee frame reports watermark=0.
- probes/stack_canary.su: GCC records deliberately_large_stack() as 8208 bytes and the measuring caller as 4144 bytes.

**Existing coverage:** The assertion consumes the ineffective zero watermark and there is no positive control with deliberately excessive stack use.

**Remediation:** Use target task high-water marks or compiler stack-usage data plus the real call graph. Add a positive control that deliberately exceeds the budget. Do not use these tests as evidence for the README whole-firmware <1KB claim.

## FW-05 LOW: The documented cycle-test command fails to link

Anchor: `esp/README.md:137`. Related: `esp/tests/test_firmware_15min_cycle.cpp:837`, `esp/src/power_scheduler.cpp:132`.

**Trigger:** Run the README host cycle-test command exactly, with the output redirected into TEMP.

**Consequence:** The documented command omits st7789_lcd_driver.cpp, so the documented verification path fails with undefined st7789_* references.

**Verified evidence:**
- README-cycle-command.log: linker errors include st7789_get_aqi_color_rgb565, st7789_render_dashboard, st7789_enter_sleep and lifecycle helpers.
- test_firmware_15min_cycle-build.log / -run.log: adding the actual required source succeeds and all 18 test groups pass.

**Existing coverage:** Repository test runners compile with a complete source list; the README command is not exercised.

**Remediation:** Include src/st7789_lcd_driver.cpp in the documented host link command and direct generated executables into a build/TEMP directory.

## Validation results

All builds and executables ran on the exact hashed TEMP snapshot. Native compiler: g++ 15.2.0, C++17, -O3, -Wall, -Wextra. Hardware-path contracts additionally define ARDUINO, ARDUINO_ARCH_ESP32 and ESP_PLATFORM, using esp/tests/support. Exact commands, working directories and exit codes are in test-results.json and the probe *-results.json files.

- 35/35 hardware-path contract cases passed across configured, unconfigured and Bearer-auth builds. Includes ACK envelope syntax, HTTP errors/retry, FIFO removal only after ACK, WiFi failure, unsynchronized clock/recovery, sensor failures, fresh UART frames, partial bursts, elapsed-time and timer-wrap/overrun checks.
- Added scheduler malformed/boundary probe: 54 cases, 0 failures, 50 serialized sends. Exercises NaN, both infinities, extreme/negative/out-of-range inputs, invalid warmup, both PM channels unavailable, degraded modes and unavailable AQI.
- Native cycle suite passed all 18 groups, including 100 simulated cycles. Simulated cycles do not reproduce C++ reboot initialization.

| Native executable | Exit | Interpretation |
| --- | ---: | --- |
| test_adversarial_firmware | 1 | FAIL: PM(RH=60.1)=130.83 is below asserted >=135 (boundary delta itself is 0.41 <2). |
| test_challenger_m1_2_firmware | 0 | PASS exit, with ineffective stack-watermark evidence described in FW-04. |
| test_challenger_m1_firmware | 1 | FAIL: gate check predicts 99.3264 vs asserted 25.0975; delta 74.228905. |
| test_adversarial_physical_bounds_m4_2 | 1 | FAIL: max RH sweep step 0.2340 >=0.20; no NaN/Inf or heap failure. |
| test_main | 0 | PASS: demonstration/benchmark only; this executable contains no failure assertions. |
| test_firmware_15min_cycle | 0 | PASS: all 18 asserted groups. |
| test_challenger_m1_r2_firmware | 0 | PASS: boundary, physical and inference-budget assertions. |
| test_stack_depth_empirical | 0 | PASS exit, but prints caller pointer only and does not measure stack depth. |

The three existing inference acceptance failures are recorded as validation failures; this audit does not invent a physical ground truth or classify the historical expected values as newly introduced regressions. The broader pytest outcome reported by the coordinating user is not claimed as a run performed by this firmware reviewer.

**Actual configured hardware build: PASS (exit 0).** Exact current `esp/platformio.ini`, `esp32s3_n16r8`, `espressif32@8.0.0`, Arduino 3.3.12, Xtensa GCC 14.2. All seven firmware source files compiled, firmware linked, and ESP32-S3 flash image generation succeeded. RAM: 24,608 / 327,680 bytes (7.5%); flash: 380,116 / 6,553,600 bytes (5.8%).

The first build reached a 600-second timeout after dependency installation and source compilation. A cached continuation required 5.23 seconds and completed without further installation. Both outcomes are retained: hardware-build-initial-result.json / hardware-build.log, then hardware-build-result.json / hardware-build-resume.log. A timeout is not classified as a source failure.

Command (executed against the TEMP snapshot with all PlatformIO core/cache/library and compiler TEMP directories redirected into this evidence folder; exact paths and environment are in hardware-build-resume-command.json):

```text
C:/Users/LEGION/.platformio/penv/Scripts/platformio.exe run --project-dir <evidence>/snapshot/esp --environment esp32s3_n16r8 --jobs 2
```

- firmware.elf: 7,642,548 bytes; SHA256 `52655f8f756d9eb749255ae66a75e832ae67643551c4c12b11a710b746fe95b7`.
- firmware.bin: 391,088 bytes; SHA256 `c69d122ec93ec2963e524ee4809b2e17724fb51519ab60f6a97bec17d9afbef3`.

Actual linked constructor and init-array inspection commands/results are in target-linked-evidence.json. The target build validates compilation/linking and image generation; it was not flashed or run on a board.

Representative native command, run from `<evidence>/snapshot`, with `<evidence>` expanded to this directory (exit 0; all 18 cycle groups passed):

```text
C:/msys64/ucrt64/bin/g++.EXE -std=c++17 -O3 -Wall -Wextra -Iesp/include esp/tests/test_firmware_15min_cycle.cpp esp/src/sensor_drivers.cpp esp/src/display_mqtt_hal.cpp esp/src/power_scheduler.cpp esp/src/tinyml_edge_engine.cpp esp/src/st7789_lcd_driver.cpp esp/src/telemetry_transport.cpp -o <evidence>/test_firmware_15min_cycle.exe
<evidence>/test_firmware_15min_cycle.exe
```

The complete per-command argument arrays, working directories, exit codes and logs for all native/contract/probe runs are preserved in test-results.json and the probe result files. There were 8 successful native executable builds, 5 successful exits and 3 failing inference-acceptance executables, as listed above.

## Graph and physical limits

The refreshed D:/AQ index was checked after the user announced it. It has 395 files, 22,461 nodes, PDG and available source. context calls disambiguated exact esp/ paths; the SGP41 caller/process chain agreed with direct reads. explain reported zero persisted taint findings for telemetry_transport.cpp; that result is not a safety proof. Graph snapshots and external/SDK dispatch remain limitations. See graph-evidence.json.

No physical board, radio, GPIO electrical power, live NTP/gateway or real sensor timing was available. Native HAL tests and compiled target inspection do not establish electrical behavior or analog calibration accuracy. Public TinyML helpers can return NaN or a finite fallback for malformed direct inputs; the current scheduler guards them, as verified by the 54-case probe, so that helper behavior is not reported as a reachable scheduler finding.

## Full authored-text read manifest

| File | Lines | SHA256 | Coverage |
| --- | ---: | --- | --- |
| `esp/include/board_pins.h` | 87 | `1F840803899FCDEE089966930FE112265CC3B3800B47DE0F4219C04911A5015A` | 87/87 |
| `esp/include/display_mqtt_hal.h` | 218 | `489288D1EDC3FEF101C8DDD3E5D4AD52776A8A15F1468B45EED1FDECB0673992` | 218/218 |
| `esp/include/firmware_config.h` | 34 | `676E290C9DD560877B55F2ADC54EA1EFAC8F9A5C2F32A582561B2206E17FF4B5` | 34/34 |
| `esp/include/model_data.h` | 100 | `EC37DDE17B3F8D415C001DAC24AA95B51496E0F6735A2E57AB9DDF749004555B` | 100/100 |
| `esp/include/power_scheduler.h` | 131 | `69F8FE1276AEFC3C7A180D47891105CD7F4B08297446FDF0D60C1F2FA430F87B` | 131/131 |
| `esp/include/sensor_drivers.h` | 106 | `86F879FE2AC4606335A62BCEBD1F9A7750E2F14ED151EF7C2E77657DD8E2AC35` | 106/106 |
| `esp/include/st7789_lcd_driver.h` | 147 | `5B8F62CEAD054D5413374F92ADA1A7748C990C2D5E5EF97F0B322E9D0090A6BD` | 147/147 |
| `esp/include/telemetry_transport.h` | 10 | `24448A0C69D91185386810F52D9B13C80E7BBB2569DBBDD83E9C74DEC6AAE7A2` | 10/10 |
| `esp/include/tinyml_edge_engine.h` | 68 | `74CB1BE5FB0627921D47E5B19CF43466A97B196783D3D2C9CDCC51D30E7791FD` | 68/68 |
| `esp/platformio.ini` | 47 | `9B5148A7C986E8CF497FD1BB2C694B3AA148110B6BB8E9FA0F8411A8AD36970B` | 47/47 |
| `esp/README.md` | 165 | `099142E49A673F3690B381C12E4F864480C554929B5C7A31739EE0DF622EC322` | 165/165 |
| `esp/src/display_mqtt_hal.cpp` | 291 | `136DFC4E1E7BE14DB118EE4F46DCE20D801D6719F210B61F7625C05C51A3D19F` | 291/291 |
| `esp/src/main_firmware.cpp` | 410 | `23FAAEEEFDAC755BE3824F151A4746A9F7FCED3D85B5FB25EF68D62EE4F34215` | 410/410 |
| `esp/src/power_scheduler.cpp` | 296 | `2FEE2849E76739B3320CB437E59A1AF1A2F93F1203AFF6BD1DE36AD661ACECEE` | 296/296 |
| `esp/src/sensor_drivers.cpp` | 276 | `4732C3524640E5CACBAE5BD85F5D6CF6ABF27BF35B5D4B03AAC511CE60C44861` | 276/276 |
| `esp/src/st7789_lcd_driver.cpp` | 356 | `E5582F9E72AEF21AC72DE203D4E7359316F626F7DCC7FEBE0E45EF4930BF3C80` | 356/356 |
| `esp/src/telemetry_transport.cpp` | 174 | `10CF47237E5435628138A0B31727145E64FBD3D7BE471FB4ABEFF10843DC846D` | 174/174 |
| `esp/src/tinyml_edge_engine.cpp` | 206 | `757489EDB175F92A6BBBFD2B10FC7D0A4B16C4B3F1E54CF484AFD2542D4DB71C` | 206/206 |
| `esp/tests/support/Arduino.h` | 3 | `F52EF378DBB3C9A11D869944AAAC0714783874F124DFAA33A6B85700D615BC90` | 3/3 |
| `esp/tests/support/audit_hal.h` | 121 | `84C68C1190649CE006E6EF6BB80FD8BD8526A31918E311F832E86ACA9FFEC8C2` | 121/121 |
| `esp/tests/support/driver/gpio.h` | 2 | `2B02460BFF2F1AC90812E99E56F68C0481E0048FCDA23C6B85D733499639BD80` | 2/2 |
| `esp/tests/support/driver/rtc_io.h` | 2 | `2B02460BFF2F1AC90812E99E56F68C0481E0048FCDA23C6B85D733499639BD80` | 2/2 |
| `esp/tests/support/esp_attr.h` | 2 | `7DB0C51AE81447F83B983D9B28A141C5A67293EFEB559B12A2529AFDF875A3D3` | 2/2 |
| `esp/tests/support/esp_sleep.h` | 2 | `2B02460BFF2F1AC90812E99E56F68C0481E0048FCDA23C6B85D733499639BD80` | 2/2 |
| `esp/tests/support/esp_system.h` | 2 | `2B02460BFF2F1AC90812E99E56F68C0481E0048FCDA23C6B85D733499639BD80` | 2/2 |
| `esp/tests/support/HardwareSerial.h` | 2 | `2B02460BFF2F1AC90812E99E56F68C0481E0048FCDA23C6B85D733499639BD80` | 2/2 |
| `esp/tests/support/HTTPClient.h` | 17 | `E5989321617500775616972B1E8CD4B606C68B9AC323672EC9B35731AAF6E089` | 17/17 |
| `esp/tests/support/SPI.h` | 2 | `2B02460BFF2F1AC90812E99E56F68C0481E0048FCDA23C6B85D733499639BD80` | 2/2 |
| `esp/tests/support/WiFi.h` | 12 | `5662CE240788FD9EF6D45A26A16F4DB069C62921F03478621C3CEFA5F682AB96` | 12/12 |
| `esp/tests/support/Wire.h` | 2 | `2B02460BFF2F1AC90812E99E56F68C0481E0048FCDA23C6B85D733499639BD80` | 2/2 |
| `esp/tests/test_adversarial_firmware.cpp` | 235 | `02D64F414F67EE946CEF10558413DA40B2D97BECA63000A7158EF641CC726EE9` | 235/235 |
| `esp/tests/test_adversarial_physical_bounds_m4_2.cpp` | 300 | `91C8F6B7496375F068FCE0CF8E82E7660000F627191DD097F5D799E3729BF85D` | 300/300 |
| `esp/tests/test_challenger_m1_2_firmware.cpp` | 292 | `490B2163E858513B682A425AEA3D22FB1DFE6CB164B50FF0C1A0E3CC05A219C0` | 292/292 |
| `esp/tests/test_challenger_m1_firmware.cpp` | 249 | `F05F05C1AD9A8F18651737CD8D77BF0A32FB7A9CF7760332AEEB9774AAC505C3` | 249/249 |
| `esp/tests/test_challenger_m1_r2_firmware.cpp` | 221 | `4697D0787DA2AFCB04084C746A245A8D3E34C911ADA189CE23017B96648BC964` | 221/221 |
| `esp/tests/test_firmware_15min_cycle.cpp` | 1009 | `4B0EBBC9B4C38FD591FDCC8F9D71CFCBB466FE80E343D4637DE79D26494ED317` | 1009/1009 |
| `esp/tests/test_firmware_audit_contracts.cpp` | 271 | `F54174D59CA31B80540F6F3CC51C5242A30B4FBDACBEFA53E7FCAA79D2A77287` | 271/271 |
| `esp/tests/test_main.cpp` | 72 | `0603B1E02528FE9F80917D08CEE82E3DD17A95391565208AAB58DCE52C8A4E53` | 72/72 |
| `esp/tests/test_stack_depth_empirical.cpp` | 25 | `BE4FF83520717DDA91FFD90F26F753291B0D3466069D1C4AAE7845042F3A6550` | 25/25 |

## Evidence entry points

- findings.json: structured, verified findings with triggers, consequences and remediation.
- coverage.json: per-file hashes, line totals and complete-read flags.
- read-coverage.jsonl and source-readthrough.txt: numbered chunks actually read.
- snapshot/esp/: exact source bytes used for validation.
- test-results.json and *-results.json: exact compile/run commands and exit codes.
- probe-rtc-run.log and probes/pinned-gcc-rtc-assembly.s: retention failure reproduction and pinned-target constructor code.
- target-display-object-*.txt and target-linked-*.txt / .json: actual PlatformIO object and linked ELF confirmation, including init-array registration.
- hardware-build-result.json / hardware-build-resume.log: completed configured target build, memory statistics and artifact hashes.
- coverage-ledger-check.json: full-read ledger consistency check; distinguishes reads from machine scans.
- probe-gas-run.log: actual acquisition/model-contract mismatch.
- probe-idf-build.log and README-cycle-command.log: reproducible compilation/link failures.
- probe-stack-run.log and probes/stack_canary.su: false stack-watermark positive control.
- probe-malformed-run.log: passing malformed-value scheduler matrix.
- git-head-final.txt, git-status-final.txt, git-esp-diff.txt, git-esp-staged-diff.txt and disk-recheck.json: final provenance.

Verdict: NOT READY for a deployment relying on retained telemetry quality or SGP41-aware correction.
