"""Runtime model and measured-channel contracts found by the November audit."""
from unittest.mock import patch

import numpy as np
import pytest

from pi.central_engine import CentralAIEngine


def test_missing_default_weights_fail_closed():
    with patch("pi.central_engine._resolve_model_path", return_value=None):
        with pytest.raises(FileNotFoundError, match="checkpoint"):
            CentralAIEngine()


@pytest.fixture(scope="module")
def engine():
    return CentralAIEngine()


@pytest.mark.parametrize("n", [1, 2, 8])
def test_pm_alone_cannot_create_combustion_signature(engine, n):
    current = np.tile([180., 240., 25., 70., 420., 100.], n).astype(np.float32)
    history = np.full((24, n), 180., dtype=np.float32)
    with patch.object(engine.anomaly_detector, "update_and_detect", return_value=(True, .001, .1)):
        result = engine.process_telemetry_frame(history, current)
    assert result["anomaly"]["signature_class_id"] != 1
    assert result["anomaly"]["confidence_kind"] == "uncalibrated_rule_score"


def test_hourly_feature_phases_follow_measurement_times(engine):
    # 2024-01-01 00:00 UTC .. 23:00 UTC, independently of server clock.
    epochs = np.arange(1704067200, 1704067200 + 24 * 3600, 3600, dtype=np.float64)
    history = np.tile([40., 55., 25., 70., 420., 100.], (24, 1, 1)).astype(np.float32)
    seen = []
    hook = engine.unified_model.register_forward_pre_hook(lambda _, args: seen.append(args[0].detach().numpy()))
    try:
        engine.process_telemetry_frame(history, history[-1].ravel(), dt_s=3600,
                                       history_timestamps=epochs, sample_timestamp=epochs[-1])
    finally:
        hook.remove()
    physical = seen[-1] * engine.feat_denom_16 + engine.feat_min_16
    expected = np.sin(2 * np.pi * ((np.arange(24) + 7) % 24) / 24)
    assert np.allclose(physical[0, :, 10], expected, atol=1e-6)


def test_residual_rmse_is_not_arbitrarily_shrunk(engine):
    import json
    from pathlib import Path
    metadata = json.loads(Path("mlops/models/central_forecaster_params.json").read_text())
    assert np.allclose(engine.horizon_std_pm25, metadata["horizon_std_pm25"])


def test_bad_timestamp_cadence_rejected(engine):
    with pytest.raises(ValueError, match="hour"):
        engine.process_telemetry_frame(np.ones((24, 1), dtype=np.float32),
            np.array([40, 55, 25, 70, 420, 100], dtype=np.float32),
            history_timestamps=np.arange(24) * 900.)


@pytest.mark.parametrize("model_name", ["forecaster", "unified"])
def test_runtime_intervals_match_signed_calibration_at_zero_boundary(engine, model_name):
    calibration = engine.interval_calibrations[model_name]
    prediction = np.linspace(0, 200, 24)
    lower, upper, status = engine._prediction_intervals(prediction, model_name)
    np.testing.assert_array_equal(lower,
        np.maximum(0., prediction + calibration["residual_q10"]))
    np.testing.assert_array_equal(upper,
        np.maximum(0., prediction + calibration["residual_q90"]))
    assert status == "EMPIRICAL_RESIDUAL_CALIBRATION"
    metadata = engine._interval_metadata(prediction, model_name)
    np.testing.assert_array_equal(metadata["pm25_p50"],
        np.maximum(0., prediction + calibration["residual_q50"]))
    assert metadata["interval_coverage_scope"] == "empirical_on_calibration_fold_not_independent_test"


@pytest.mark.parametrize("field,value", [
    ("model_sha256", "0" * 64), ("normalizer_sha256", "0" * 64),
    ("postprocessing", "wrong_model_v1"), ("horizon_hours", list(range(24))),
    ("residual_q10", [float("nan")] * 24), ("residual_q90", [-1e6] * 24),
    ("sample_count", 0), ("units", "mg/m3"), ("schema_version", 2),
])
def test_stale_or_invalid_calibration_is_rejected(engine, tmp_path, field, value):
    import copy
    import json
    from pathlib import Path
    candidate = copy.copy(engine)
    checkpoint = tmp_path / "forecaster.pt"
    checkpoint.write_bytes(Path(engine.forecaster_weights).read_bytes())
    original = Path(engine.forecaster_weights).with_name("central_forecaster_interval_calibration.json")
    sidecar = json.loads(original.read_text(encoding="utf-8"))
    sidecar["interval_calibration"][field] = value
    checkpoint.with_name("forecaster_interval_calibration.json").write_text(json.dumps(sidecar))
    candidate.forecaster_weights = str(checkpoint)
    candidate._load_interval_calibrations()
    assert "forecaster" not in candidate.interval_calibrations
    assert candidate.interval_calibration_errors["forecaster"]
    assert "unified" in candidate.interval_calibrations


def test_unified_cannot_borrow_forecaster_calibration(engine):
    import copy
    candidate = copy.copy(engine)
    candidate.interval_calibrations = {"forecaster": engine.interval_calibrations["forecaster"]}
    lower, upper, status = candidate._prediction_intervals(np.ones(24), "unified")
    assert lower == upper == []
    assert status == "UNAVAILABLE_CALIBRATION"


def test_single_station_four_channel_1d_and_2d_parity_preserves_channels(engine):
    epochs = np.arange(1704067200, 1704067200 + 24 * 3600, 3600, dtype=np.float64)
    pm = np.linspace(30.0, 60.0, 24, dtype=np.float32)
    pm10 = np.linspace(55.0, 95.0, 24, dtype=np.float32)
    temp = np.linspace(18.0, 31.0, 24, dtype=np.float32)
    rh = np.linspace(45.0, 88.0, 24, dtype=np.float32)
    history = np.stack([pm, pm10, temp, rh], axis=-1)[:, None, :]  # (24, 1, 4)
    current = history[-1, 0, :].copy()  # (4,)

    seen = []
    hook = engine.unified_model.register_forward_pre_hook(
        lambda _, args: seen.append(args[0].detach().numpy().copy())
    )
    try:
        res_1d = engine.process_telemetry_frame(
            history, current, dt_s=3600.0, history_timestamps=epochs, sample_timestamp=epochs[-1]
        )
        res_2d = engine.process_telemetry_frame(
            history, current[None, :], dt_s=3600.0, history_timestamps=epochs, sample_timestamp=epochs[-1]
        )
    finally:
        hook.remove()

    assert res_1d["num_active_stations"] == 1
    assert res_2d["num_active_stations"] == 1
    assert len(res_1d["web_map"]["markers"]) == 1
    assert len(res_1d["forecast"]["pm25_pred"]) == 24
    np.testing.assert_allclose(res_1d["forecast"]["pm25_pred"], res_2d["forecast"]["pm25_pred"], atol=1e-6)

    # Verify real 24h PM10, temp, RH reached the model without being overwritten by defaults
    phys_1d = seen[0][0] * engine.feat_denom_16 + engine.feat_min_16
    np.testing.assert_allclose(phys_1d[:, 0], pm, atol=1e-3)
    np.testing.assert_allclose(phys_1d[:, 1], pm10, atol=1e-3)
    np.testing.assert_allclose(phys_1d[:, 2], temp, atol=1e-3)
    np.testing.assert_allclose(phys_1d[:, 3], rh, atol=1e-3)
    # Missing gases must NOT be fabricated from PM2.5 linear proxy (pm * 18 + 410)
    assert np.allclose(phys_1d[:, 5], 420.0, atol=1e-2)
    assert np.allclose(phys_1d[:, 6], 100.0, atol=1e-2)


def test_four_channel_high_pm_never_triggers_fake_co2_combustion_signature(engine):
    history = np.tile([180.0, 240.0, 25.0, 70.0], (24, 1, 1)).astype(np.float32)
    current = np.array([180.0, 240.0, 25.0, 70.0], dtype=np.float32)
    with patch.object(engine.anomaly_detector, "update_and_detect", return_value=(True, 0.001, 0.1)):
        result = engine.process_telemetry_frame(history, current, dt_s=3600.0)
    assert result["num_active_stations"] == 1
    assert result["anomaly"]["signature_class_id"] != 1


@pytest.mark.parametrize("bad_current", [
    np.ones((2, 4), dtype=np.float32),
    np.ones(3, dtype=np.float32),
    np.array([50.0, np.nan, 25.0, 70.0], dtype=np.float32),
])
def test_mismatched_or_nonfinite_four_channel_input_rejected(engine, bad_current):
    history = np.tile([50.0, 70.0, 25.0, 70.0], (24, 1, 1)).astype(np.float32)
    with pytest.raises(ValueError):
        engine.process_telemetry_frame(history, bad_current, dt_s=3600.0)
