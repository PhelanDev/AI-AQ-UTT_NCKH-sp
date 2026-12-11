"""Exercise the handover CLI against frozen repository artifacts."""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "mlops/scripts/demo_ai_handover.py"


@pytest.fixture(scope="module")
def handover(tmp_path_factory):
    out = tmp_path_factory.mktemp("handover") / "bàn giao.json"
    result = subprocess.run([sys.executable, "mlops/scripts/demo_ai_handover.py",
        "--mode", "full", "--json-out", str(out)], cwd=ROOT, capture_output=True,
        text=True, encoding="utf-8", timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(out.read_text(encoding="utf-8"),
                      parse_constant=lambda x: pytest.fail(f"Nonstandard JSON: {x}")), result.stdout


def test_full_handover_runs_real_artifacts(handover):
    report, stdout = handover
    assert set(report) == {"edge", "forecast", "anomaly", "advisory", "personalized_health", "summary"}
    assert "VN-AQI" in stdout and "host_cpu_ms" in stdout
    edge = report["edge"]
    assert len(edge) == 3
    assert [row["inputs"]["gas"] for row in edge] == [100, 100, 30000]
    for row in edge[:2]:
        assert row["correction_mode"] == "tinyml"
        assert 0.25 <= row["c_factor"] <= 1.05
        data = row["inputs"]
        raw = (data["pm1"] + data["pm2"]) / 2
        gate = 1 / (1 + np.exp(-(data["rh"] - 68.) / 7.))
        gate *= 1 - 1 / (1 + np.exp(-(data["co2"] - 800.) / 240.))
        assert row["pm25_corrected"] == pytest.approx(raw * (1-gate+gate*row["c_factor"]), abs=1e-4)
    degraded = edge[2]
    assert degraded["correction_mode"] == "raw_degraded"
    assert degraded["pm25_corrected"] == degraded["pm25_raw"] == 40.5
    assert degraded["c_factor"] is None and "1089" in degraded["domain_violation"]


def test_forecast_real_hourly_window_onnx_parity_and_intervals(handover):
    forecast = handover[0]["forecast"]
    assert forecast["max_abs_diff_pt_vs_onnx"] < 1e-4
    assert all(ms > 0 for ms in forecast["host_cpu_ms"].values())
    assert np.diff(forecast["history_timestamps"]).tolist() == [3600.] * 23
    assert len(forecast["pm25_pred"]) == 24
    assert set(forecast["horizons"]) == {"+1h", "+3h", "+6h", "+12h", "+24h"}
    from pi.spatial_temporal_engine import vn_aqi_pm25_int
    for label, point in forecast["horizons"].items():
        index = int(label[1:-1]) - 1
        assert point["pm25"] == forecast["pm25_pred"][index]
        assert 0 <= point["p10"] <= point["p90"]
        assert point["vn_aqi"] == vn_aqi_pm25_int(point["pm25"])


def test_temporal_alarm_advisory_and_honest_summary(handover):
    report = handover[0]
    anomaly = report["anomaly"]
    assert anomaly["normal"]["is_anomaly"] is False
    assert anomaly["spike"]["is_anomaly"] is True
    assert anomaly["spike"]["method"] == "theil_sen_trend_mad"
    assert anomaly["spike"]["cause_status"] == "UNDETERMINED_SINGLE_STATION"
    assert report["advisory"]["status"] == "READY"
    assert report["advisory"]["current"]["pm25_ugm3"] == report["forecast"]["current_pm25"]
    assert report["advisory"]["forecast_summary"]["peak_pm25"] == max(report["forecast"]["pm25_pred"])
    rows = report["summary"]
    assert {r["status"] for r in rows} == {"Active", "Research", "Experiment"}
    m1 = next(r for r in rows if r["model"] == "M1_Edge_TinyML_ESP32S3")
    assert m1["quality_passed"] is False
    assert m1["metrics"]["epa"]["r2"] < 0.8


def test_stdout_explains_edge_domain_and_reports_actual_metrics(handover):
    report, stdout = handover
    assert "c_factor=" in stdout and "1089" in stdout
    m1 = next(r for r in report["summary"] if r["model"] == "M1_Edge_TinyML_ESP32S3")
    assert f"R²={m1['metrics']['overall']['r2']:.4f}" in stdout
    assert f"EPA R²={m1['metrics']['epa']['r2']:.4f}" in stdout


@pytest.mark.parametrize("mode", ["edge", "forecast", "anomaly", "health", "summary"])
def test_individual_cli_modes(mode, tmp_path):
    out = tmp_path / f"{mode}.json"
    result = subprocess.run([sys.executable, str(SCRIPT), "--mode", mode,
        "--json-out", str(out)], cwd=tmp_path, capture_output=True, text=True,
        encoding="utf-8", timeout=120)
    assert result.returncode == 0, result.stderr
    key = "personalized_health" if mode == "health" else mode
    assert key in json.loads(out.read_text(encoding="utf-8"))


def test_new_production_modules_stay_small():
    assert len((ROOT / "pi/air_quality_advisory.py").read_text(encoding="utf-8").splitlines()) < 180
    assert len(SCRIPT.read_text(encoding="utf-8").splitlines()) < 200
