# Benchmark memory and host provenance

Run `python -m pi.benchmark_pi5` from the repository root. It benchmarks the
existing ONNX artifacts on the current machine and writes
`pi/benchmarks/host_benchmark_results.json`. It does not export models. Missing
artifacts or unavailable RSS measurements cause an error.

The Pi 5 name identifies the intended acceptance profile. Results identify the
actual host in `measured_host`: operating system and version, hostname,
architecture, processor, logical CPU count, installed RAM, Python and runtime
versions, and UTC measurement timestamp. Running this command on Windows or an
x86 machine does not measure Raspberry Pi 5 performance.

Memory values use **MiB** (1,048,576 bytes), including the compatibility fields
whose names end in `_mb`:

- `base_rss_mb`: total process RSS at the start of the measurement window.
- `process_rss_mb` / `rss_mb`: total process RSS at the end of that window.
- `peak_rss_mb`: largest absolute process RSS sample, including model loading,
  warmup, and inference. Sampling runs on a background thread with a nominal
  5 ms interval, supplemented by explicit checkpoints. Scheduler delays and
  allocations between samples can hide shorter peaks; this is a sampled maximum,
  not a continuous peak or an operating-system lifetime high-water mark.
- `rss_delta_mb`: end RSS minus starting RSS, reported separately and possibly
  negative. It is not the acceptance metric.
- `model_tensors_mb` and `ai_engine_footprint_mb`: retained diagnostics for the
  two component models' parameter bytes and the legacy footprint estimate.
  Neither measures total process RSS or controls acceptance.
- `peak_ram_mb`: compatibility alias for `peak_rss_mb` in schema version 2.

The memory gate requires the unrounded largest absolute RSS measurement across
the enclosing benchmark and its component windows to be **strictly below
100 MiB**. Exactly 100 MiB fails. A 255.23 MiB process with a 1.23 MiB RSS delta
fails. The full-process metric includes Python, imported runtimes and all other
memory resident in the benchmarking process; it does not isolate model overhead.

## Historical report

`pi5_benchmark_results.json` is preserved as a **legacy, invalid acceptance
report**, not a current Pi 5 measurement. Its `hardware_target` was a fixed
string without recorded machine/OS provenance. Its `peak_ram_mb=1.23` and
`memory_actual_mb=1.23` are a delta/parameter-footprint estimate, not sampled
peak RSS. The recorded `process_rss_mb=255.23` already violates the stated
100 MiB RSS contract, so its `memory_pass=true` and `verdict=ACCEPT` must not be
used as evidence of acceptance. Schema version 2 reports use the separate host
output filename above and the corrected metric.
