"""Contract tests for the pure 4-channel single-station neural forecaster."""
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import onnxruntime as ort
import pytest
import torch

from mlops.scripts.calibrate_prediction_intervals import file_sha256, normalizer_sha256


ROOT = Path(__file__).resolve().parents[1]
MODEL_PT = ROOT / "mlops" / "models" / "single_station_forecaster.pt"
MODEL_ONNX = ROOT / "mlops" / "models" / "single_station_forecaster.onnx"
MODEL_PARAMS = ROOT / "mlops" / "models" / "single_station_forecaster_params.json"
MODEL_CALIB = ROOT / "mlops" / "models" / "single_station_forecaster_interval_calibration.json"


def test_feature_builder_uses_exact_four_channels_and_hanoi_clock():
    from pi.single_station_model import SINGLE_STATION_FEATURES, build_single_station_features

    assert len(SINGLE_STATION_FEATURES) == 9
    assert "co2" not in SINGLE_STATION_FEATURES
    assert "voc" not in SINGLE_STATION_FEATURES

    # 2024-01-01 00:00 UTC .. 23:00 UTC -> Hanoi 07:00 .. next day 06:00
    epochs = np.arange(1704067200, 1704067200 + 24 * 3600, 3600, dtype=np.float64)
    hist = np.column_stack([
        np.linspace(20.0, 66.0, 24),
        np.linspace(30.0, 90.0, 24),
        np.linspace(18.0, 28.0, 24),
        np.linspace(55.0, 85.0, 24),
    ]).astype(np.float32)

    feats = build_single_station_features(hist, epochs)
    assert feats.shape == (24, 9)
    assert feats.dtype == np.float32
    np.testing.assert_allclose(feats[:, :4], hist, atol=1e-6)
    assert feats[0, 4] == pytest.approx(0.0)
    np.testing.assert_allclose(feats[1:, 4], np.diff(hist[:, 0]), atol=1e-5)
    expected_h_sin = np.sin(2.0 * np.pi * ((np.arange(24) + 7) % 24) / 24.0)
    np.testing.assert_allclose(feats[:, 5], expected_h_sin, atol=1e-6)


def test_model_nondefault_hidden_and_batch_parity():
    from pi.single_station_model import SingleStationForecasterNet

    net = SingleStationForecasterNet(in_features=9, hidden_size=16, out_steps=24).eval()
    x1 = torch.rand(1, 24, 9)
    x4 = x1.repeat(4, 1, 1)
    with torch.no_grad():
        y1 = net(x1)
        y4 = net(x4)
    assert y1.shape == (1, 24)
    assert torch.all(y1 >= 0.0)
    torch.testing.assert_close(y4[0], y1[0], atol=1e-6, rtol=0)


def test_trainer_deduplicates_exact_series_and_enforces_48h_chronological_gaps():
    from mlops.scripts.train_single_station_forecaster import (
        deduplicate_station_series,
        split_station_chronological,
    )

    n = 1200
    ts = np.arange(1700000000, 1700000000 + n * 3600, 3600, dtype=np.float64)
    base = np.column_stack([
        30.0 + 10.0 * np.sin(np.arange(n) / 6.0),
        45.0 + 12.0 * np.sin(np.arange(n) / 6.0),
        np.full(n, 25.0),
        np.full(n, 75.0),
    ]).astype(np.float32)
    other = base.copy()
    other[:, 0] += 7.5

    deduped, dropped = deduplicate_station_series({
        "A": (ts, base),
        "A_COPY": (ts, base.copy()),
        "B": (ts, other),
    })
    assert set(deduped) == {"A", "B"}
    assert dropped == {"A_COPY": "A"}

    splits = split_station_chronological(ts, base, gap_hours=48)
    for prev_name, next_name in (("train", "val"), ("val", "calib"), ("calib", "test")):
        prev_end = splits[prev_name][0][-1]
        next_start = splits[next_name][0][0]
        assert next_start - prev_end >= 48 * 3600

    with pytest.raises(ValueError, match="too short"):
        split_station_chronological(ts[:400], base[:400], gap_hours=48)


def test_training_windows_match_runtime_features_for_every_window():
    from mlops.scripts.train_single_station_forecaster import build_contiguous_windows
    from pi.single_station_model import build_single_station_features

    times = np.arange(1700000000, 1700000000 + 64 * 3600, 3600, dtype=np.float64)
    idx = np.arange(len(times), dtype=np.float32)
    values = np.column_stack([20 + idx, 35 + 1.5 * idx, 18 + .1 * idx,
                              55 + .2 * idx]).astype(np.float32)
    windows, _ = build_contiguous_windows(times, values)
    assert len(windows) == len(times) - 47
    for i, window in enumerate(windows):
        runtime = build_single_station_features(values[i:i + 24], times[i:i + 24])
        np.testing.assert_allclose(window, runtime, atol=1e-6)


def test_pooled_station_splits_have_global_chronological_test_gap():
    from mlops.scripts.train_single_station_forecaster import split_pooled_stations_chronological

    origin = 1700000000.0
    stations = {}
    for sid, offset in (("A", 0), ("B", 13)):
        times = origin + (offset + np.arange(1800)) * 3600.0
        values = np.column_stack([np.arange(1800, dtype=np.float32)] * 4)
        stations[sid] = (times, values)
    splits = split_pooled_stations_chronological(stations, gap_hours=48)
    train_times = np.concatenate([folds["train"][0] for folds in splits.values()])
    test_times = np.concatenate([folds["test"][0] for folds in splits.values()])
    assert train_times.size and test_times.size
    assert train_times.max() + 48 * 3600 <= test_times.min()


def test_empty_station_folds_keep_metadata_and_skip_empty_windows():
    from mlops.scripts.train_single_station_forecaster import (
        _concatenate_window_folds,
        _split_range_metadata,
        build_contiguous_windows,
        split_pooled_stations_chronological,
    )

    origin = 1700000000.0
    long_times = origin + np.arange(1800, dtype=np.float64) * 3600.0
    long_values = np.column_stack([np.arange(1800, dtype=np.float32)] * 4)
    short_times = origin + np.arange(24, dtype=np.float64) * 3600.0
    short_values = np.column_stack([np.arange(24, dtype=np.float32)] * 4)
    splits = split_pooled_stations_chronological({
        "LONG": (long_times, long_values),
        "HANOI_GROUND": (short_times, short_values),
    }, gap_hours=48)

    assert _split_range_metadata(splits["HANOI_GROUND"]["calib"][0]) == [None, None, 0]
    assert _split_range_metadata(splits["HANOI_GROUND"]["test"][0]) == [None, None, 0]

    empty_x, empty_y = build_contiguous_windows(*splits["HANOI_GROUND"]["calib"])
    valid_x, valid_y = build_contiguous_windows(*splits["LONG"]["train"])
    X, Y = _concatenate_window_folds(
        [(empty_x, empty_y), (valid_x, valid_y)], "train")
    assert X.shape[0] == Y.shape[0] == valid_x.shape[0]

    with pytest.raises(ValueError, match="calib.*0 windows"):
        _concatenate_window_folds([(empty_x, empty_y)], "calib")


def test_normalizer_bounds_expand_constant_channels_to_finite_valid_ranges():
    from mlops.scripts.train_single_station_forecaster import compute_normalizer_bounds

    X_tr = np.ones((3, 24, 9), dtype=np.float32)
    X_tr[:, :, 0] = 42.0
    X_tr[:, :, 1] = 12.5
    feat_min, feat_max = compute_normalizer_bounds(X_tr)

    assert np.all(np.isfinite(feat_min))
    assert np.all(np.isfinite(feat_max))
    assert np.all(feat_max > feat_min)
    assert feat_min[0] == pytest.approx(0.0)
    np.testing.assert_allclose(feat_min[5:9], -1.0)
    np.testing.assert_allclose(feat_max[5:9], 1.0)


def test_trained_single_station_artifacts_parity_and_holdout_beats_baselines():
    from pi.single_station_model import SingleStationForecasterNet

    for path in (MODEL_PT, MODEL_ONNX, MODEL_PARAMS, MODEL_CALIB):
        assert path.exists(), f"Missing trained artifact: {path}"

    params = json.loads(MODEL_PARAMS.read_text(encoding="utf-8"))
    calib = json.loads(MODEL_CALIB.read_text(encoding="utf-8"))["interval_calibration"]

    assert params["in_features"] == 9
    assert params["out_steps"] == 24
    assert params["model_sha256"] == file_sha256(MODEL_PT)
    assert calib["model_sha256"] == params["model_sha256"]
    assert calib["provenance"]["normalizer_sha256"] == normalizer_sha256(
        params["feat_min"], params["feat_max"]
    )
    assert calib["provenance"]["calibration_split_disjoint_from_val"] is True

    # PyTorch vs ONNX numerical parity
    net = SingleStationForecasterNet(
        in_features=params["in_features"],
        hidden_size=params["hidden_size"],
        out_steps=params["out_steps"],
    ).eval()
    net.load_state_dict(torch.load(MODEL_PT, map_location="cpu", weights_only=True))
    probe = np.random.default_rng(7).uniform(0.05, 0.8, size=(5, 24, 9)).astype(np.float32)
    with torch.no_grad():
        pt_out = net(torch.from_numpy(probe)).numpy()
    sess = ort.InferenceSession(str(MODEL_ONNX), providers=["CPUExecutionProvider"])
    onnx_out = sess.run(None, {"input_timeseries": probe})[0]
    assert float(np.max(np.abs(pt_out - onnx_out))) < 1e-5

    # Must beat damped Holt and persistence on independent chronological holdout MAE
    test_metrics = params["holdout_test_metrics"]
    assert test_metrics["neural"]["mae_overall"] < test_metrics["damped_holt"]["mae_overall"]
    assert test_metrics["neural"]["mae_overall"] < test_metrics["persistence"]["mae_overall"]
    assert test_metrics["neural"]["r2_horizons"]["+1h"] > 0.70
