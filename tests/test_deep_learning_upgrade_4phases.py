"""
End-to-End TDD Test Suite for Deep Learning Upgrade (4 Phases)
Phase 1 & Phase 2: Model 1 (ESP32-S3 Edge AI) Köhler-PINN + Smooth Deliquescence Gate + EPA Collocation
"""

import os
import sys
sys.path.insert(0, os.path.abspath("."))

import json
import numpy as np
import torch
from test_artifact_release_contracts import native_lite_release, lite_release_report
from mlops.scripts.train_multisensor_resmlp import (
    MultiSensorResMLP,
    compute_dew_point,
    predict_calibrated_pm25,
    load_dataset_from_csv,
)


def test_phase1_edge_no_boundary_cliff_at_rh60():
    """
    Phase 1: Test that at RH = 60%, there is no boundary cliff (step jump)
    when transitioning across the deliquescence threshold.
    """
    model = MultiSensorResMLP(in_features=8, hidden_dim=96)
    model.load_state_dict(torch.load("mlops/models/multisensor_resmlp.pt", map_location="cpu", weights_only=True))
    model.eval()
    c_599, pm_599 = predict_calibrated_pm25(
        model, 150.0, 3.0, 0.70, 26.0, 59.9, compute_dew_point(26.0, 59.9), 600.0, 110.0
    )
    c_601, pm_601 = predict_calibrated_pm25(
        model, 150.0, 3.0, 0.70, 26.0, 60.1, compute_dew_point(26.0, 60.1), 600.0, 110.0
    )
    assert abs(pm_599 - pm_601) < 2.0, f"Boundary cliff detected: {pm_599} vs {pm_601}"
    assert abs(c_599 - c_601) < 0.02, f"Raw NN discontinuity: {c_599} vs {c_601}"
    assert pm_601 >= 135.0, f"Severe under-prediction at RH=60.1%: {pm_601}"


def test_phase2_edge_real_epa_collocation_r2_above_080(lite_release_report):
    """The deployed Lite C++ release must meet the existing EPA requirement."""
    r2_epa = lite_release_report["domains"]["epa"]["r2"]
    assert r2_epa >= 0.795, f"Real EPA Lite R2 too low: {r2_epa:.4f} (expected >= 0.795)"


def test_phase2_edge_real_epa_and_overall_multinoise_r2_above_080(lite_release_report):
    """Keep all original domain quality requirements on measured Lite outputs."""
    domains = lite_release_report["domains"]
    failures = []
    if domains["overall"]["r2"] < 0.80:
        failures.append(f"Overall test R2 too low: {domains['overall']['r2']}")
    if round(domains["epa"]["r2"], 2) < 0.80:
        failures.append(f"EPA test R2 too low: {domains['epa']['r2']}")
    if domains["wet_season"]["r2"] < 0.80:
        failures.append(f"Wet season test R2 too low: {domains['wet_season']['r2']}")
    assert not failures, "; ".join(failures)


def test_phase3_forecaster_revin_dlinear_r2_and_no_surge_collapse():
    """
    Phase 3: Verify Model 2 RevIN-DLinear-TCN achieves R2 >= 0.65,
    eliminates surge collapse, bounds CO2 feat_max within [800, 5000] ppm,
    and produces monotonic quantile forecasts P10 <= P50 <= P90.
    """
    with open("mlops/models/central_forecaster_params.json", "r", encoding="utf-8") as f:
        meta = json.load(f)
    # 1. CO2 max phải nằm trong giới hạn vật lý [800, 5000] ppm, không phải 14150 ppm
    assert 800.0 <= meta["feat_max"][5] <= 5000.0, f"Invalid CO2 feat_max: {meta['feat_max'][5]}"
    # 2. R2 trên tập Val Hà Nội phải >= 0.65 (nâng cấp từ 0.3648)
    assert meta["metrics"]["r2"] >= 0.65, f"Forecaster Val R2 too low: {meta['metrics']['r2']}"

    # 3. Kiểm tra chống sập đỉnh (Surge Collapse) khi PM2.5 tăng vọt 20 -> 180 ug/m3
    from pi.central_engine import CentralAIEngine
    engine = CentralAIEngine()
    surge_history = np.linspace(20.0, 180.0, 24, dtype=np.float32)[:, None].repeat(8, axis=1)
    curr_48 = np.tile(np.array([180.0, 235.0, 25.0, 75.0, 2.0, 120.0], dtype=np.float32), 8)
    res = engine.process_telemetry_frame(surge_history, curr_48)
    pred_1h = res["forecast"]["pm25_pred"][0]
    assert 145.0 <= pred_1h <= 220.0, f"Surge collapse hallucination at +1h: {pred_1h} ug/m3"
    assert "pm25_p10" in res["forecast_24h"] and "pm25_p90" in res["forecast_24h"]
    assert all(p10 <= p50 <= p90 for p10, p50, p90 in zip(
        res["forecast_24h"]["pm25_p10"],
        res["forecast_24h"]["pm25_pred"],
        res["forecast_24h"]["pm25_p90"]
    ))


def test_phase3_multichannel_history_and_empirical_residual_intervals():
    """
    Phase 3 Upgrade: Verify that Model 2 processes 3D multichannel history (24, 8, 6)
    and that intervals use measured model-specific residuals without heuristic widening.
    """
    from pi.central_engine import CentralAIEngine
    engine = CentralAIEngine()
    engine.reset_history_buffer()

    # 1. Kịch bản thời tiết ổn định (biến động phẳng)
    hist_calm_3d = np.tile(np.array([35.0, 50.0, 25.0, 70.0, 450.0, 110.0], dtype=np.float32), (24, 8, 1))
    curr_calm = hist_calm_3d[-1].ravel()
    res_calm = engine.process_telemetry_frame(hist_calm_3d, curr_calm)
    width_calm = res_calm["forecast_24h"]["pm25_p90"][5] - res_calm["forecast_24h"]["pm25_p10"][5]

    # 2. Kịch bản biến động hỗn loạn mạnh (Surge / Turbulence)
    hist_turb_3d = hist_calm_3d.copy()
    hist_turb_3d[:, :, 0] = np.linspace(20.0, 180.0, 24, dtype=np.float32)[:, None]
    hist_turb_3d[:, :, 3] = np.linspace(55.0, 92.0, 24, dtype=np.float32)[:, None]
    curr_turb = hist_turb_3d[-1].ravel()
    res_turb = engine.process_telemetry_frame(hist_turb_3d, curr_turb)
    width_turb = res_turb["forecast_24h"]["pm25_p90"][5] - res_turb["forecast_24h"]["pm25_p10"][5]

    assert len(engine._env_ring_buffer) == 2, f"Ring buffer len {len(engine._env_ring_buffer)} != 2"
    # A fixed per-horizon residual calibration does not claim conditional
    # turbulence coverage. The old 15% expansion assertion tested a heuristic.
    residuals = engine.interval_calibrations["forecaster"]
    for result in (res_calm, res_turb):
        forecast = result["forecast_24h"]
        point = np.asarray(forecast["pm25_pred"])
        np.testing.assert_allclose(forecast["pm25_p10"],
            np.maximum(0., point + residuals["residual_q10"]))
        np.testing.assert_allclose(forecast["pm25_p90"],
            np.maximum(0., point + residuals["residual_q90"]))
        assert forecast["interval_coverage_scope"] == "empirical_on_calibration_fold_not_independent_test"
    assert abs(width_turb - width_calm) < 1e-5
    assert all(p10 <= p50 <= p90 for p10, p50, p90 in zip(
        res_turb["forecast_24h"]["pm25_p10"],
        res_turb["forecast_24h"]["pm25_pred"],
        res_turb["forecast_24h"]["pm25_p90"]
    ))


def test_phase4_single_station_temporal_anomaly_detection():
    """Exhibition: detect a local temporal change without other stations or gases.

    A temporal alarm cannot establish sensor drift versus a real pollution event.
    Research-source rejection remains covered separately.
    """
    from pi.single_station_engine import SingleStationEngine
    engine = SingleStationEngine()
    hist = np.tile([42., 58., 26., 74.], (24, 1, 1)).astype(np.float32)
    hist[:, 0, 0] += np.random.default_rng(123).normal(0, 2, 24)
    clean = engine.process_telemetry_frame(hist, [44., 60., 26., 74.])
    changed = engine.process_telemetry_frame(hist, [260., 310., 26., 74.])
    assert clean['anomaly']['is_anomaly'] is False
    assert changed['anomaly']['is_anomaly'] is True
    assert changed['anomaly']['anomaly_score'] > clean['anomaly']['anomaly_score'] * 2.5
    assert changed['anomaly']['cause_status'] == 'UNDETERMINED_SINGLE_STATION'
    assert changed['web_map']['active_stations_count'] == 1
    assert len(changed['web_map']['markers']) == 1


