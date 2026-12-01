"""Cross-layer VN-AQI (Decision 1459/QD-TCMT) consistency contract tests."""
import ctypes
import math
import os
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np
import pytest

from pi.data_pipeline import calc_vn_aqi_pm25
from pi.spatial_temporal_engine import _vectorized_vn_aqi_pm25
from pi.telemetry_store import TelemetryStore, validate_packet
from pi.web_server import AQServerState


ROOT = Path(__file__).resolve().parents[1]

# Official Decision 1459/QD-TCMT PM2.5 -> VN-AQI reference points
EXPECTED_VN_AQI = [
    (0.0, 0.0),
    (12.5, 25.0),
    (25.0, 50.0),
    (37.5, 75.0),
    (50.0, 100.0),
    (65.0, 125.0),
    (80.0, 150.0),
    (115.0, 175.0),
    (120.0, 150.0 + (40.0 / 70.0) * 50.0),
    (150.0, 200.0),
    (200.0, 250.0),
    (250.0, 300.0),
    (300.0, 350.0),
    (350.0, 400.0),
    (375.0, 400.0 + (25.0 / 150.0) * 100.0),
    (425.0, 450.0),
    (500.0, 500.0),
    (600.0, 500.0),
]


@pytest.mark.parametrize("pm25,expected", EXPECTED_VN_AQI)
def test_vectorized_and_pipeline_vn_aqi_match_decision_1459(pm25, expected):
    scalar = calc_vn_aqi_pm25(pm25, standard="VN_QCVN")
    vec = float(_vectorized_vn_aqi_pm25(np.array([pm25], dtype=np.float64))[0])
    assert scalar == pytest.approx(expected, abs=1e-5)
    assert vec == pytest.approx(expected, abs=1e-4)


def test_scalar_batch_and_boundary_nextafter_parity():
    boundaries = [25.0, 50.0, 80.0, 150.0, 250.0, 350.0, 500.0]
    probes = []
    for b in boundaries:
        probes.extend([
            float(np.nextafter(np.float32(b), np.float32(-np.inf))),
            b,
            float(np.nextafter(np.float32(b), np.float32(np.inf))),
        ])
    arr = np.array(probes, dtype=np.float64)
    batch_vec = _vectorized_vn_aqi_pm25(arr)
    batch_pipe = calc_vn_aqi_pm25(arr, standard="VN_QCVN")
    assert np.all(np.diff(batch_vec) >= -1e-6), "VN-AQI must be monotonically non-decreasing"
    np.testing.assert_allclose(batch_vec, batch_pipe, atol=1e-4)
    for val, expected in zip(probes, batch_pipe):
        assert calc_vn_aqi_pm25(val, standard="VN_QCVN") == pytest.approx(float(expected), abs=1e-6)


@pytest.mark.parametrize("pm25,expected_int", [(50.0, 100), (120.0, 179), (300.0, 350), (375.0, 417)])
def test_gateway_current_and_history_vn_aqi_are_identical(pm25, expected_int):
    state = AQServerState(stale_after_s=7200)
    now = int(time.time())
    state.ingest_telemetry(dict(
        station_id="STATION_01", timestamp=now,
        pm25=pm25, pm10=pm25 * 1.3, temp_c=25.0, rh_percent=70.0,
        co2_ppm=None, gas_proxy=None, correction_mode="raw_degraded",
    ))
    snap = state.telemetry_snapshot()
    assert snap["vn_aqi"] == expected_int
    assert snap["history"][-1]["vn_aqi"] == snap["vn_aqi"]


def test_telemetry_store_uses_vn_aqi_not_epa():
    store = TelemetryStore()
    try:
        store.insert(validate_packet(dict(
            station_id="STATION_01", timestamp=int(time.time()),
            pm25=50.0, pm10=65.0, temp_c=25.0, rh_percent=70.0,
            co2_ppm=None, gas_proxy=None, correction_mode="raw_degraded",
        )))
        rows = store.rows("STATION_01")
        assert rows[-1]["vn_aqi"] == 100
    finally:
        store.close()


def test_epa_standard_remains_available_explicitly_and_by_legacy_default():
    assert calc_vn_aqi_pm25(12.0) == pytest.approx(50.0)
    assert calc_vn_aqi_pm25(50.0, standard="EPA") == pytest.approx(136.5, abs=0.1)


def test_training_helpers_match_decision_1459_high_range():
    from mlops.scripts.train_central_forecaster import calc_vn_aqi_pm25 as fc_aqi
    from mlops.scripts.train_unified_central_ai import calc_vn_aqi_pm25 as uni_aqi
    expected_375 = 400.0 + (25.0 / 150.0) * 100.0
    assert fc_aqi(375.0) == pytest.approx(expected_375, abs=1e-4)
    assert uni_aqi(375.0) == pytest.approx(expected_375, abs=1e-4)


def test_native_firmware_vn_aqi_matches_python_across_all_tiers(tmp_path):
    compiler = shutil.which("g++")
    if compiler is None:
        pytest.skip("g++ required for native firmware AQI parity check")
    lib_path = tmp_path / ("aqi_hal.dll" if os.name == "nt" else "aqi_hal.so")
    cmd = [
        compiler, "-std=c++17", "-O2", "-shared",
        "-I" + str(ROOT / "esp" / "include"),
        str(ROOT / "esp" / "src" / "display_mqtt_hal.cpp"),
        "-o", str(lib_path),
    ]
    if os.name != "nt":
        cmd.insert(3, "-fPIC")
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stdout + res.stderr
    lib = ctypes.CDLL(str(lib_path))
    lib.tinyml_compute_vn_aqi.argtypes = [ctypes.c_float]
    lib.tinyml_compute_vn_aqi.restype = ctypes.c_int

    for pm25, expected in EXPECTED_VN_AQI:
        cpp_val = lib.tinyml_compute_vn_aqi(ctypes.c_float(pm25))
        expected_int = int(math.floor(expected + 0.5))
        py_val = int(math.floor(calc_vn_aqi_pm25(pm25, standard="VN_QCVN") + 0.5))
        assert cpp_val == expected_int == py_val, f"PM2.5={pm25}: C++={cpp_val}, py={py_val}, expected={expected_int}"
