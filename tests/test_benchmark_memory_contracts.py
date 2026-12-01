"""Contracts for total-process RSS, sampled peaks, and benchmark provenance."""

import json
import platform
import threading
from types import SimpleNamespace

import numpy as np
import pytest

from pi import benchmark_pi5 as benchmark


def _stats(rss=32.0):
    return {
        "mean_ms": 1.0, "min_ms": 0.5, "max_ms": 1.5, "p95_ms": 1.0,
        "rss_mb": rss, "process_rss_mb": rss, "peak_rss_mb": rss,
        "base_rss_mb": rss - 1.23, "rss_delta_mb": 1.23,
        "model_tensors_mb": 0.41, "ai_engine_footprint_mb": 1.23,
        "peak_ram_mb": 1.23, "rss_sample_count": 3,
        "rss_sampling_interval_ms": 5.0,
    }


@pytest.fixture
def report_inputs(monkeypatch):
    phases = [_stats(), _stats(), _stats()]

    class StubSampler:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def stats(self):
            return _stats(16.0)

    monkeypatch.setattr(benchmark, "_RSSSampler", StubSampler, raising=False)
    monkeypatch.setattr(
        benchmark, "benchmark_onnx_model",
        lambda path, *args, **kwargs: phases[0 if "forecaster" in path else 1],
    )
    monkeypatch.setattr(benchmark, "run_pi5_benchmark", lambda **kwargs: phases[2])
    return phases


def test_rss_255_delta_1_23_rejects_100_mib_contract(report_inputs, tmp_path):
    report_inputs[:] = [_stats(255.23) for _ in range(3)]
    result = benchmark.run_full_pi5_benchmark(output_report_path=str(tmp_path / "run.json"))
    gate = result["acceptance_criteria"]
    assert gate["memory_actual_mb"] == 255.23
    assert gate["memory_pass"] is False
    assert gate["verdict"] == "REJECT"
    assert result["engine_benchmarks"]["rss_delta_mb"] == 1.23


def test_low_or_legacy_peak_cannot_override_absolute_rss(report_inputs, tmp_path):
    report_inputs[2]["process_rss_mb"] = 255.23
    report_inputs[2]["peak_rss_mb"] = 1.23
    result = benchmark.run_full_pi5_benchmark(output_report_path=str(tmp_path / "run.json"))
    assert result["acceptance_criteria"]["memory_actual_mb"] == 255.23
    assert result["acceptance_criteria"]["memory_pass"] is False


def test_enclosing_sampler_peak_also_counts(report_inputs, monkeypatch, tmp_path):
    sampler_type = benchmark._RSSSampler
    monkeypatch.setattr(sampler_type, "stats", lambda self: _stats(180.0))
    result = benchmark.run_full_pi5_benchmark(output_report_path=str(tmp_path / "run.json"))
    assert result["summary"]["peak_rss_mb"] == 180.0
    assert result["acceptance_criteria"]["memory_pass"] is False


@pytest.mark.parametrize("rss", [
    np.nextafter(np.float64(100), -np.inf), np.float64(100),
    np.nextafter(np.float64(100), np.inf),
    np.nextafter(np.float32(100), np.float32(-np.inf)),
    np.nextafter(np.float32(100), np.float32(np.inf)),
])
def test_strict_rss_limit_uses_unrounded_values(rss, report_inputs, tmp_path):
    report_inputs[:] = [_stats(float(rss)) for _ in range(3)]
    result = benchmark.run_full_pi5_benchmark(output_report_path=str(tmp_path / "run.json"))
    assert result["acceptance_criteria"]["memory_actual_mb"] == float(rss)
    assert result["acceptance_criteria"]["memory_pass"] is (float(rss) < 100.0)


@pytest.mark.parametrize("phase", [0, 1, 2])
def test_any_phase_peak_counts_even_when_final_rss_is_low(phase, report_inputs, tmp_path):
    report_inputs[phase]["peak_rss_mb"] = 140.0
    result = benchmark.run_full_pi5_benchmark(output_report_path=str(tmp_path / "run.json"))
    assert result["acceptance_criteria"]["memory_actual_mb"] == 140.0
    assert result["acceptance_criteria"]["memory_pass"] is False


@pytest.mark.parametrize("rss", [None, float("nan"), float("inf"), -1.0, 0.0])
def test_invalid_rss_cannot_produce_an_acceptance_report(rss, report_inputs, tmp_path):
    report_inputs[2]["process_rss_mb"] = rss
    output = tmp_path / "invalid.json"
    with pytest.raises((ValueError, RuntimeError), match="RSS"):
        benchmark.run_full_pi5_benchmark(output_report_path=str(output))
    assert not output.exists()


def test_report_round_trip_records_real_host_and_preserves_legacy_default(
    report_inputs, monkeypatch, tmp_path,
):
    monkeypatch.chdir(tmp_path)
    legacy = tmp_path / "pi/benchmarks/pi5_benchmark_results.json"
    legacy.parent.mkdir(parents=True)
    legacy.write_bytes(b'{"historical": true}\n')
    result = benchmark.run_full_pi5_benchmark()
    assert legacy.read_bytes() == b'{"historical": true}\n'
    host = result["measured_host"]
    assert host["system"] == platform.system()
    assert host["machine"] == platform.machine()
    assert host["python_version"] == platform.python_version()
    assert host["onnxruntime_version"] == benchmark.ort.__version__
    assert host["timestamp_utc"].endswith("+00:00")
    assert result["hardware_target"] == f'{host["system"]} {host["release"]} ({host["machine"]})'
    assert result["memory_measurement"]["unit"] == "MiB"
    assert result["acceptance_criteria"]["memory_metric"] == "peak_rss_mb"
    assert json.loads((legacy.parent / "host_benchmark_results.json").read_text()) == result


def test_periodic_sampler_observes_transient_peak_and_retains_separate_delta(monkeypatch):
    observed_peak = threading.Event()

    class Process:
        def memory_info(self):
            in_sampler = threading.current_thread() is not threading.main_thread()
            rss = 140 if in_sampler else 32
            if in_sampler:
                observed_peak.set()
            return SimpleNamespace(rss=rss * 1024**2)

    monkeypatch.setattr(benchmark, "psutil", SimpleNamespace(Process=lambda pid: Process()))
    with benchmark._RSSSampler(interval_seconds=0.001) as sampler:
        assert observed_peak.wait(2), "periodic RSS sampling did not run"
    stats = sampler.stats()
    assert stats["peak_rss_mb"] == 140.0
    assert stats["process_rss_mb"] == stats["base_rss_mb"] == 32.0
    assert stats["rss_delta_mb"] == 0.0
    assert stats["rss_sample_count"] >= 3
    assert not sampler._thread.is_alive()


def test_unavailable_psutil_fails_instead_of_reporting_zero(monkeypatch):
    monkeypatch.setattr(benchmark, "psutil", None)
    with pytest.raises(RuntimeError, match="psutil"):
        with benchmark._RSSSampler():
            pass


def test_sampling_failure_is_propagated_and_thread_stops(monkeypatch):
    failed = threading.Event()

    class Process:
        def memory_info(self):
            if threading.current_thread() is not threading.main_thread():
                failed.set()
                raise OSError("RSS access denied")
            return SimpleNamespace(rss=32 * 1024**2)

    monkeypatch.setattr(benchmark, "psutil", SimpleNamespace(Process=lambda pid: Process()))
    sampler = benchmark._RSSSampler(interval_seconds=0.001)
    with pytest.raises(RuntimeError, match="RSS"):
        with sampler:
            assert failed.wait(2)
    assert not sampler._thread.is_alive()


def test_sampler_stops_when_workload_raises():
    sampler = benchmark._RSSSampler()
    with pytest.raises(ValueError, match="workload failed"):
        with sampler:
            raise ValueError("workload failed")
    assert not sampler._thread.is_alive()


@pytest.mark.parametrize("batch", [1, 3])
def test_model_load_peak_and_custom_batch_are_measured(batch, monkeypatch, tmp_path):
    state = {"rss": 32 * 1024**2}
    calls = []

    class Session:
        def __init__(self, path, sess_options, providers):
            assert sess_options.intra_op_num_threads == 2
            state["rss"] = 140 * 1024**2

        def run(self, _, feed):
            calls.append(feed["input_timeseries"].shape)
            state["rss"] = 32 * 1024**2
            return [feed["input_timeseries"]]

    monkeypatch.setattr(benchmark.psutil, "Process", lambda pid: SimpleNamespace(
        memory_info=lambda: SimpleNamespace(rss=state["rss"]),
    ))
    monkeypatch.setattr(benchmark.ort, "InferenceSession", Session)
    model = tmp_path / "model.onnx"
    model.touch()
    stats = benchmark.benchmark_onnx_model(
        str(model), np.zeros((batch, 24, 14), dtype=np.float32), "input_timeseries",
        n_iterations=3, warmup_iterations=2, num_threads=2,
    )
    assert calls == [(batch, 24, 14)] * 5
    assert stats["peak_rss_mb"] == 140.0
    assert stats["rss_delta_mb"] == 0.0
    assert stats["rss_mb"] == 32.0


@pytest.mark.parametrize("kwargs", [
    {"n_iterations": 0}, {"n_iterations": -1}, {"n_iterations": 1.5},
    {"n_iterations": True}, {"warmup_iterations": -1}, {"num_threads": 0},
])
def test_invalid_counts_fail_before_session_creation(kwargs, monkeypatch, tmp_path):
    model = tmp_path / "model.onnx"
    model.touch()

    def unexpected_session(*args, **kwargs):
        pytest.fail("invalid iteration/thread counts must fail before model loading")

    monkeypatch.setattr(benchmark.ort, "InferenceSession", unexpected_session)
    with pytest.raises(ValueError):
        benchmark.benchmark_onnx_model(str(model), np.zeros((1, 48)), "input", **kwargs)


def test_missing_model_does_not_trigger_artifact_export(monkeypatch, tmp_path):
    missing = str(tmp_path / "missing.onnx")
    monkeypatch.setattr(benchmark, "_resolve_model_path", lambda path: missing)
    with pytest.raises(FileNotFoundError, match="Model file not found"):
        benchmark.run_pi5_benchmark(iterations=1)
    assert not (tmp_path / "missing.onnx").exists()
