"""
HOST BENCHMARK HARNESS WITH RASPBERRY PI 5 ACCEPTANCE LIMITS
Đo kiểm Hiệu năng, Độ trễ và Bộ nhớ cho Bộ Não AI Trung Tâm
Phát triển cho Máy chủ Trung tâm Raspberry Pi 5 (8GB RAM)
Thuộc Đề tài NCKH Quan trắc Chất lượng Không khí Đa điểm TinyML & Edge Server
"""

import json
import os
import platform
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict
import numpy as np
import onnxruntime as ort

repo_root = str(Path(__file__).resolve().parent.parent)
if repo_root not in sys.path:
    sys.path.insert(0, repo_root)

try:
    import psutil
except ImportError:
    psutil = None


def _checked_rss_mb(value) -> float:
    try:
        rss = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("RSS must be finite and positive") from exc
    if not np.isfinite(rss) or rss <= 0.0:
        raise ValueError("RSS must be finite and positive")
    return rss


class _RSSSampler:
    """Sample absolute process RSS; this is not an OS lifetime high-water mark."""

    def __init__(self, interval_seconds: float = 0.005):
        if psutil is None:
            raise RuntimeError("psutil is required to measure process RSS")
        if not np.isfinite(interval_seconds) or interval_seconds <= 0.0:
            raise ValueError("RSS sampling interval must be finite and positive")
        self.interval_seconds = float(interval_seconds)
        self._process = psutil.Process(os.getpid())
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._error = None
        self._count = 0
        self._base = self._last = self._peak = 0.0
        self._thread = None

    def sample(self):
        with self._lock:
            if self._error is not None:
                raise RuntimeError("RSS sampling failed") from self._error
            rss = _checked_rss_mb(self._process.memory_info().rss / (1024.0**2))
            if self._count == 0:
                self._base = rss
            self._last = rss
            self._peak = max(self._peak, rss)
            self._count += 1

    def _sample_loop(self):
        while not self._stop.wait(self.interval_seconds):
            try:
                self.sample()
            except Exception as exc:
                with self._lock:
                    self._error = exc
                return

    def __enter__(self):
        self.sample()
        self._thread = threading.Thread(target=self._sample_loop, name="benchmark-rss", daemon=True)
        self._thread.start()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self._stop.set()
        self._thread.join()
        if exc_type is None:
            self.sample()

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            if not self._count:
                raise RuntimeError("No RSS samples collected")
            return {
                "base_rss_mb": self._base,
                "process_rss_mb": self._last,
                "peak_rss_mb": self._peak,
                "rss_delta_mb": self._last - self._base,
                "rss_sample_count": self._count,
                "rss_sampling_interval_ms": self.interval_seconds * 1000.0,
            }


def _validate_benchmark_config(iterations, warmup, num_threads):
    for name, value, minimum in (("iterations", iterations, 1), ("warmup", warmup, 0), ("num_threads", num_threads, 1)):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < minimum:
            raise ValueError(f"{name} must be an integer >= {minimum}")


def _time_inference(run_once, iterations, warmup, memory) -> Dict[str, float]:
    # Explicit checkpoints supplement the periodic sampler, including model load.
    memory.sample()
    for _ in range(warmup):
        _ = run_once()
        memory.sample()
    latencies_ms = []
    for _ in range(iterations):
        t0 = time.perf_counter()
        _ = run_once()
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        memory.sample()
    return {
        "mean_ms": float(np.mean(latencies_ms)),
        "min_ms": float(np.min(latencies_ms)),
        "max_ms": float(np.max(latencies_ms)),
        "p95_ms": float(np.percentile(latencies_ms, 95)),
    }


def _host_provenance() -> Dict[str, Any]:
    host = dict(platform.uname()._asdict())
    host.update({
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "logical_cpu_count": os.cpu_count(),
        "total_system_memory_bytes": psutil.virtual_memory().total,
        "python_version": platform.python_version(),
        "onnxruntime_version": ort.__version__,
        "numpy_version": np.__version__,
        "psutil_version": psutil.__version__,
    })
    return host


def create_cortex_a76_session_options(num_threads: int = 4) -> ort.SessionOptions:
    """
    Cấu hình phiên làm việc ONNX Runtime tối ưu hóa cho vi xử lý 4 nhân ARM Cortex-A76 (Raspberry Pi 5):
    - intra_op_num_threads = 4 (khai thác trọn vẹn 4 nhân CPU không gây tranh chấp luồng).
    - execution_mode = ORT_SEQUENTIAL (tránh context switching quá mức trên hệ nhúng).
    - graph_optimization_level = ORT_ENABLE_ALL (tối ưu đồ thị trên CPU đang chạy).
    """
    sess_options = ort.SessionOptions()
    sess_options.intra_op_num_threads = num_threads
    sess_options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    sess_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    return sess_options

def benchmark_onnx_model(
    model_path: str,
    dummy_input: np.ndarray,
    input_name: str,
    n_iterations: int = 100,
    warmup_iterations: int = 5,
    num_threads: int = 4,
) -> Dict[str, Any]:
    """
    Đo độ trễ suy luận và RSS tiến trình (MiB) trên host thực tế.
    Lấy mẫu RSS từ trước khi nạp mô hình, qua warmup và suy luận.
    """
    _validate_benchmark_config(n_iterations, warmup_iterations, num_threads)
    if not os.path.exists(model_path):
        raise FileNotFoundError(f"Model file not found: {model_path}")

    with _RSSSampler() as memory:
        sess_options = create_cortex_a76_session_options(num_threads=num_threads)
        session = ort.InferenceSession(model_path, sess_options=sess_options, providers=["CPUExecutionProvider"])
        stats = _time_inference(
            lambda: session.run(None, {input_name: dummy_input}),
            n_iterations, warmup_iterations, memory,
        )
    stats.update(memory.stats())
    stats["rss_mb"] = stats["process_rss_mb"]  # Compatibility: end RSS, not peak.
    return stats

def _resolve_model_path(path: str) -> str:
    if os.path.exists(path):
        return path
    alt = path.replace("ai/models", "mlops/models")
    if os.path.exists(alt):
        return alt
    return path

def run_pi5_benchmark(
    iterations: int = 100,
    warmup: int = 5,
    num_threads: int = 4,
) -> Dict[str, Any]:
    """
    Đo CentralAIEngine trên host hiện tại, không xuất hay thay artifact mô hình.
    peak_rss_mb là RSS tiến trình lớn nhất đã lấy mẫu, không phải RSS delta.
    peak_ram_mb là alias tương thích của peak_rss_mb; mọi giá trị bộ nhớ dùng MiB.
    """
    _validate_benchmark_config(iterations, warmup, num_threads)
    fc_onnx = _resolve_model_path("mlops/models/central_forecaster.onnx")
    ae_onnx = _resolve_model_path("mlops/models/central_autoencoder.onnx")
    for model_path in (fc_onnx, ae_onnx):
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"Model file not found: {model_path}")

    with _RSSSampler() as memory:
        from pi.central_engine import CentralAIEngine

        engine = CentralAIEngine(use_onnx=True)
        sess_opts = create_cortex_a76_session_options(num_threads=num_threads)
        engine.onnx_forecaster_session = ort.InferenceSession(fc_onnx, sess_options=sess_opts, providers=["CPUExecutionProvider"])
        engine.onnx_autoencoder_session = ort.InferenceSession(ae_onnx, sess_options=sess_opts, providers=["CPUExecutionProvider"])

        model_tensors_mb = float(sum(
            p.numel() * p.element_size()
            for model in (engine.forecaster, engine.autoencoder) for p in model.parameters()
        ) / (1024.0**2))
        t_idx = np.arange(24, dtype=np.float32)
        base_curve = 55.0 + 3.0 * np.sin(2.0 * np.pi * t_idx / 24.0)
        history_24x8 = np.tile(base_curve[:, None], (1, 8)).astype(np.float32)
        current_48d = np.tile(
            np.array([55.0, 75.0, 26.0, 75.0, 680.0, 130.0], dtype=np.float32), 8
        )
        stats = _time_inference(
            lambda: engine.process_telemetry_frame(history_24x8, current_48d),
            iterations, warmup, memory,
        )
    stats.update(memory.stats())
    stats.update({
        "iterations": iterations,
        "model_tensors_mb": model_tensors_mb,
        # Retained as an estimate for old readers; never used for acceptance.
        "ai_engine_footprint_mb": max(stats["rss_delta_mb"], model_tensors_mb),
        "peak_ram_mb": stats["peak_rss_mb"],
    })
    return stats

def run_full_pi5_benchmark(
    forecaster_onnx: str = "mlops/models/central_forecaster.onnx",
    autoencoder_onnx: str = "mlops/models/central_autoencoder.onnx",
    output_report_path: str = "pi/benchmarks/host_benchmark_results.json",
) -> Dict[str, Any]:
    """
    Chạy benchmark trên host thực tế, không mô phỏng hay khẳng định phần cứng Pi 5.
    Kiểm định các tiêu chuẩn nghiệm thu định lượng:
    - Độ trễ suy luận mỗi mẫu < 50 ms.
    - RSS tiến trình lớn nhất đã lấy mẫu < 100 MiB, bao gồm runtime và mô hình.
    """
    forecaster_onnx = _resolve_model_path(forecaster_onnx)
    autoencoder_onnx = _resolve_model_path(autoencoder_onnx)
    dummy_forecaster_in = np.random.randn(1, 24, 14).astype(np.float32)
    dummy_ae_in = np.random.randn(1, 48).astype(np.float32)

    with _RSSSampler() as memory:
        forecaster_stats = benchmark_onnx_model(
            forecaster_onnx, dummy_forecaster_in, input_name="input_timeseries", n_iterations=100
        )
        autoencoder_stats = benchmark_onnx_model(
            autoencoder_onnx, dummy_ae_in, input_name="input_features_48d", n_iterations=100
        )
        pi5_engine_bench = run_pi5_benchmark(iterations=20, warmup=5)

    combined_latency_mean = forecaster_stats["mean_ms"] + autoencoder_stats["mean_ms"]
    combined_latency_p95 = forecaster_stats["p95_ms"] + autoencoder_stats["p95_ms"]
    memory_stats = memory.stats()
    # Also include component checkpoints: a short-lived peak may fall between
    # samples of the enclosing sampler. Never substitute a delta/tensor estimate.
    peak_rss_mb = max(
        _checked_rss_mb(stats[key])
        for stats in (memory_stats, forecaster_stats, autoencoder_stats, pi5_engine_bench)
        for key in ("peak_rss_mb", "process_rss_mb", "rss_mb") if key in stats
    )

    forecaster_pass = bool(forecaster_stats["p95_ms"] < 5.0)
    autoencoder_pass = bool(autoencoder_stats["p95_ms"] < 2.0)
    engine_cycle_pass = bool(pi5_engine_bench["p95_ms"] < 15.0)
    pass_latency = bool(combined_latency_p95 < 50.0)
    pass_memory = bool(peak_rss_mb < 100.0)
    verdict = (
        "ACCEPT"
        if (
            forecaster_pass
            and autoencoder_pass
            and engine_cycle_pass
            and pass_latency
            and pass_memory
        )
        else "REJECT"
    )

    host = _host_provenance()
    results = {
        "report_schema_version": 2,
        "hardware_target": f'{host["system"]} {host["release"]} ({host["machine"]})',
        "measured_host": host,
        "benchmark_profile": "Raspberry Pi 5 acceptance limits; execution is on measured_host",
        "thread_config": 4,
        "execution_mode": "ORT_SEQUENTIAL",
        "optimization": "ORT_ENABLE_ALL",
        "execution_providers": ["CPUExecutionProvider"],
        "memory_measurement": {
            "metric": "peak_rss_mb",
            "unit": "MiB",
            "scope": "Total current-process RSS, including runtime, model loading, warmup and inference",
            "method": "Periodic sampling plus checkpoints; allocations between samples may be missed",
            "sampling_interval_ms": memory_stats["rss_sampling_interval_ms"],
            "sample_count": memory_stats["rss_sample_count"],
        },
        "forecaster_benchmarks": forecaster_stats,
        "autoencoder_benchmarks": autoencoder_stats,
        "engine_benchmarks": pi5_engine_bench,
        "summary": {
            "mean_ms": combined_latency_mean,
            "min_ms": forecaster_stats["min_ms"] + autoencoder_stats["min_ms"],
            "max_ms": forecaster_stats["max_ms"] + autoencoder_stats["max_ms"],
            "p95_ms": combined_latency_p95,
            **memory_stats,
            "rss_mb": memory_stats["process_rss_mb"],
            "peak_rss_mb": peak_rss_mb,
            "peak_ram_mb": peak_rss_mb,
        },
        "acceptance_criteria": {
            "forecaster_p95_ms": forecaster_stats["p95_ms"],
            "forecaster_target_ms": 5.0,
            "forecaster_pass": forecaster_pass,
            "autoencoder_p95_ms": autoencoder_stats["p95_ms"],
            "autoencoder_target_ms": 2.0,
            "autoencoder_pass": autoencoder_pass,
            "engine_cycle_mean_ms": pi5_engine_bench["mean_ms"],
            "engine_cycle_p95_ms": pi5_engine_bench["p95_ms"],
            "engine_cycle_target_ms": 15.0,
            "engine_cycle_pass": engine_cycle_pass,
            "latency_target_ms": 50.0,
            "latency_actual_p95_ms": combined_latency_p95,
            "latency_pass": pass_latency,
            "memory_target_mb": 100.0,
            "memory_metric": "peak_rss_mb",
            "memory_unit": "MiB",
            "memory_actual_mb": peak_rss_mb,
            "process_rss_mb": memory_stats["process_rss_mb"],
            "memory_pass": pass_memory,
            "verdict": verdict,
        },
    }

    output_path = Path(output_report_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False, allow_nan=False)

    return results

if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print("=== Benchmark tren host hien tai; su dung artifact ONNX da co ===")
    res = run_full_pi5_benchmark()
    print("Ket qua Do kiem:", json.dumps(res, indent=2, ensure_ascii=False))
