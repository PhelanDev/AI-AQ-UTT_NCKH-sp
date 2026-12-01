"""Training data and interval contracts; these tests never fit a model."""

import ast
import csv
import inspect
import json
from datetime import datetime, timedelta

import numpy as np
import pytest
import torch

from mlops.scripts import train_central_autoencoder as ae
from mlops.scripts import train_multisensor_resmlp as edge


def _station_rows(count=400):
    start = datetime(2025, 1, 1)
    return [
        {"time": (start + timedelta(hours=t)).isoformat(),
         "station_id": f"STATION_{s:02d}", "pm25": 10 + s + t % 37,
         "pm10": 25 + s + t % 53, "temperature_c": 15 + s + t % 7,
         "relative_humidity": 50 + s + t % 13,
         "co2_ppm": 420 + 10 * s + t % 31, "gas_proxy": 100 + s + t % 17,
         "co": 20 + s, "no2": 5 + s}
        for t in range(count) for s in range(1, 9)
    ]


def _csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return str(path)


def _physical(result):
    train, val, lo, hi = result[:4]
    scale = np.maximum(hi - lo, 1e-6)
    return train * scale + lo, val * scale + lo


@pytest.mark.parametrize("station", [2, 8])
def test_station_perturbation_changes_only_its_six_channel_group(tmp_path, station):
    rows = _station_rows()
    before = _physical(ae.prepare_48d_multistation_dataset(_csv(tmp_path / "before.csv", rows)))
    for row in rows:
        if row["station_id"] == f"STATION_{station:02d}":
            row["pm25"] += 100
            row["co2_ppm"] += 200
    after = _physical(ae.prepare_48d_multistation_dataset(_csv(tmp_path / "after.csv", rows)))
    start = 6 * (station - 1)
    for old, new in zip(before, after):
        np.testing.assert_allclose(new[:, start] - old[:, start], 100, atol=2e-5)
        np.testing.assert_allclose(new[:, start + 4] - old[:, start + 4], 200, atol=1e-4)
        untouched = [i for i in range(48) if i not in (start, start + 4)]
        np.testing.assert_allclose(new[:, untouched], old[:, untouched], atol=2e-5)


def test_measured_channels_and_timestamp_station_order_are_preserved(tmp_path):
    rows = _station_rows()
    result = ae.prepare_48d_multistation_dataset(_csv(tmp_path / "reverse.csv", rows[::-1]))
    train, val = _physical(result)
    keys = ["pm25", "pm10", "temperature_c", "relative_humidity", "co2_ppm", "gas_proxy"]
    expected = np.array([[r[k] for r in rows[:8] for k in keys]], dtype=np.float32)
    np.testing.assert_allclose(train[:1], expected, atol=1e-5)
    assert train.dtype == val.dtype == np.float32


@pytest.mark.parametrize("fault", ["missing_station", "duplicate", "nan", "inf"])
def test_multistation_input_rejects_incomplete_or_invalid_measurements(tmp_path, fault):
    rows = _station_rows()
    if fault == "missing_station":
        rows = [r for r in rows if r["station_id"] != "STATION_08"]
    elif fault == "duplicate":
        rows.append(dict(rows[0]))
    else:
        rows[0]["pm25"] = float(fault)
    with pytest.raises(ValueError):
        ae.prepare_48d_multistation_dataset(_csv(tmp_path / "bad.csv", rows))


def test_gas_proxies_are_explicit_and_can_be_disabled(tmp_path):
    rows = _station_rows()
    for row in rows:
        row.pop("co2_ppm")
        row.pop("gas_proxy")
    path = _csv(tmp_path / "proxy.csv", rows)
    with pytest.raises(ValueError, match="proxy|CO2|co2"):
        ae.prepare_48d_multistation_dataset(path, allow_gas_proxies=False)
    with pytest.warns(UserWarning, match="proxy|Proxy"):
        result = ae.prepare_48d_multistation_dataset(path, return_metadata=True)
    assert result[4]["gas_proxies"]["co2_ppm"]["count"] == len(rows)
    assert result[4]["synthetic_stations"] is False


def test_checkpoint_selection_does_not_read_test_labels():
    tree = ast.parse(inspect.getsource(edge.train_and_evaluate))
    loop = next(node for node in ast.walk(tree) if isinstance(node, ast.For)
                and isinstance(node.target, ast.Name) and node.target.id == "step")
    names = {node.id for node in ast.walk(loop) if isinstance(node, ast.Name)}
    assert not {name for name in names if "test" in name.lower() or "_te" in name.lower()}
    # Even loading the test fold is postponed until after the model is locked.
    test_loads = [node.lineno for node in ast.walk(tree) if isinstance(node, ast.Call)
                  and isinstance(node.func, ast.Name) and node.func.id == "load_dataset_from_csv"
                  and any(isinstance(arg, ast.Name) and arg.id == "test_csv" for arg in node.args)]
    assert test_loads and min(test_loads) > loop.end_lineno


def test_selection_holdout_is_disjoint_and_does_not_mutate_labels():
    arrays = (np.arange(800, dtype=np.float32).reshape(100, 8),
              np.arange(100, dtype=np.float32), np.arange(100, dtype=np.float32) + 5,
              np.arange(100, dtype=np.float32))
    train, validation, epa_mask = edge.split_selection_holdout(arrays, epa_tail_size=40)
    assert len(train[0]) + len(validation[0]) == 100
    assert not set(train[1]).intersection(validation[1])
    assert epa_mask.any() and (~epa_mask).any()
    np.testing.assert_array_equal(arrays[2], np.arange(100) + 5)


def test_signed_horizon_quantiles_round_trip_and_empirical_coverage():
    from mlops.scripts.calibrate_prediction_intervals import build_interval_calibration
    truth = np.arange(101, dtype=np.float64)[:, None] + np.arange(3)
    prediction = np.full((101, 3), 20.0)
    meta = build_interval_calibration(truth, prediction, model_sha256="a" * 64,
                                      model_id="central_forecaster", postprocessing="forecaster_raw_v1")
    restored = json.loads(json.dumps({"interval_calibration": meta}, allow_nan=False))["interval_calibration"]
    np.testing.assert_allclose(restored["residual_q10"], [-10, -9, -8])
    np.testing.assert_allclose(restored["residual_q90"], [70, 71, 72])
    assert restored["horizon_hours"] == [1, 2, 3]
    assert restored["target"] == "pm25"
    np.testing.assert_allclose(restored["calibration_coverage_by_horizon"], 81 / 101)


@pytest.mark.parametrize("bad", [np.nan, np.inf])
def test_calibration_rejects_nonfinite_values(bad):
    from mlops.scripts.calibrate_prediction_intervals import build_interval_calibration
    truth = np.full((10, 3), 10.0)
    truth[0, 0] = bad
    with pytest.raises(ValueError):
        build_interval_calibration(truth, np.ones_like(truth), model_sha256="a" * 64,
                                   model_id="central_forecaster", postprocessing="forecaster_raw_v1")


def test_unified_postprocessing_matches_runtime_scalar_and_batch():
    from mlops.scripts.calibrate_prediction_intervals import postprocess_pm25
    raw = np.array([[10, 120, 20, 80], [30, 40, 50, 60]], dtype=np.float32)
    current = np.array([50, 20], dtype=np.float32)
    expected = np.maximum(0, raw.copy())
    for i in range(2):
        decay = 0.65 * np.exp(-np.arange(1, 5, dtype=np.float32) / 2.5)
        anchored = expected[i] + (float(current[i]) - float(expected[i, 0])) * decay
        seq = np.concatenate([[float(current[i])], anchored])
        for _ in range(2):
            nxt = seq.copy()
            nxt[1:-1] = .25 * seq[:-2] + .5 * seq[1:-1] + .25 * seq[2:]
            nxt[-1] = .25 * seq[-2] + .75 * seq[-1]
            seq = nxt
        expected[i] = np.maximum(0, seq[1:])
    batch = postprocess_pm25(raw, current, "anchored_smooth_v1")
    np.testing.assert_allclose(batch, expected, atol=1e-5)
    for i in range(2):
        single = postprocess_pm25(raw[i:i+1], current[i:i+1], "anchored_smooth_v1")
        np.testing.assert_array_equal(single[0], batch[i])


def test_both_trainers_export_calibration_from_restored_model():
    from mlops.scripts import train_central_forecaster as fc
    from mlops.scripts import train_unified_central_ai as unified
    for function in (fc._train_forecaster_impl, unified._train_unified_ai_impl):
        source = inspect.getsource(function)
        assert '"interval_calibration"' in source
        assert "calibrate_model" in source
        assert "include_calibration=True" in source
        assert source.index("model.load_state_dict") < source.index("calibrate_model(")


def test_actual_checkpoint_branch_is_independent_of_test_labels():
    """Execute only selection, not optimization, with adversarial test labels."""
    tree = ast.parse(inspect.getsource(edge.train_and_evaluate))
    branch = next(n for n in ast.walk(tree) if isinstance(n, ast.If)
                  and "step >= 500" in ast.unparse(n.test))
    module = ast.fix_missing_locations(ast.Module(body=[branch], type_ignores=[]))
    code = compile(module, "<checkpoint-selection-contract>", "exec")

    class FixedCoefficient(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.fixed = torch.nn.Parameter(torch.zeros(1), requires_grad=False)

        def forward(self, inputs):
            return torch.ones((len(inputs), 1))

    def decide(test_offset, validation_offset=0):
        pm = np.arange(20, 40, dtype=np.float32)
        ref = pm + validation_offset
        total = float(np.sum((ref - ref.mean()) ** 2))
        env = dict(model=FixedCoefficient(), torch=torch, np=np, step=500,
                   tx_epa_val_eval=torch.zeros(20, 8), tX_val_eval=torch.zeros(20, 8),
                   PM_epa_val=pm, PM_val=pm, Ref_epa_val=ref, Ref_val=ref,
                   ss_tot_epa_eval=total, ss_tot_all_eval=total, ss_tot_wet_eval=total,
                   humid_mask_eval=np.ones(20, dtype=bool),
                   t_feat_dry=torch.zeros(1, 8), t_feat_ac=torch.zeros(1, 8),
                   Ref_test=pm + test_offset, Ref_epa_te=pm + test_offset,
                   best_score=-float("inf"), best_state=None, best_metrics={})
        exec(code, env)
        return env["best_metrics"], env["best_state"] is not None

    assert decide(0) == decide(10000)
    assert decide(0)[1]
    assert not decide(0, validation_offset=20)[1]


def test_forecaster_calibration_uses_runtime_feature_clipping(tmp_path):
    from mlops.scripts.calibrate_prediction_intervals import calibrate_model

    class Capture(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.fixed = torch.nn.Parameter(torch.zeros(1), requires_grad=False)
            self.seen = []

        def forward(self, inputs):
            self.seen.append(inputs.clone())
            return torch.zeros(len(inputs), 3, 2)

    model = Capture()
    checkpoint = tmp_path / "capture.pt"
    torch.save(model.state_dict(), checkpoint)
    inputs = np.full((2, 4, 14), 2.0, dtype=np.float32)
    inputs[0, :, 0] = np.nextafter(np.float32(2.5), np.float32(np.inf))
    inputs[1, :, 0] = -1
    meta = calibrate_model(model, inputs, np.zeros((2, 3, 2), dtype=np.float32),
                           np.zeros(14), np.ones(14), model_path=checkpoint,
                           model_id="central_forecaster", postprocessing="forecaster_raw_v1")
    seen = torch.cat(model.seen).numpy()
    np.testing.assert_array_equal(seen[0, :, 0], np.float32(2.5))
    np.testing.assert_array_equal(seen[1, :, 0], np.float32(0))
    np.testing.assert_array_equal(seen[:, :, 1:], np.float32(1))
    assert len(meta["normalizer_sha256"]) == 64


def test_new_unified_calibration_is_temporally_disjoint_from_selection():
    from mlops.scripts.train_unified_central_ai import create_leak_free_datasets
    start = datetime(2025, 1, 1)
    rows = [(start + timedelta(hours=i), [float(i)] * 16) for i in range(1200)]
    result = create_leak_free_datasets({"sample": rows}, include_calibration=True)
    X_tr, Y_tr, _, X_val, Y_val, _, lo, hi, X_cal, Y_cal, _ = result
    scale = hi[0] - lo[0]
    assert Y_tr[:, :, 0].max() * scale + lo[0] < X_val[:, :, 0].min() * scale + lo[0]
    assert Y_val[:, :, 0].max() * scale + lo[0] < X_cal[:, :, 0].min() * scale + lo[0]
    assert Y_cal.shape[1] == 24


def test_normalizer_binding_is_stable_but_changes_with_scaler():
    from mlops.scripts.calibrate_prediction_intervals import normalizer_sha256
    lo = np.zeros(14, dtype=np.float32)
    hi = np.ones(14, dtype=np.float32)
    digest = normalizer_sha256(lo, hi)
    assert digest == normalizer_sha256(lo.tolist(), hi.tolist())
    changed = hi.copy()
    changed[0] = np.nextafter(changed[0], np.float32(np.inf))
    assert digest != normalizer_sha256(lo, changed)
    with pytest.raises(ValueError):
        normalizer_sha256(hi, lo)


def test_forecaster_calibration_windows_are_disjoint_and_scaler_is_train_only(tmp_path):
    from mlops.scripts.train_central_forecaster import prepare_time_series_data
    start = datetime(2025, 1, 1)
    rows = [{"Local Time": (start + timedelta(hours=i)).isoformat(),
             "PM25": i + 1, "PM10": 1.5 * (i + 1), "Temperature": 25,
             "Relative Humidity": 70, "NO2": 20, "CO": 10,
             "Wind Speed": 2, "Pressure": 1013.2} for i in range(1200)]
    data = prepare_time_series_data(_csv(tmp_path / "hourly.csv", rows),
                                    seq_in=12, seq_out=6, include_calibration=True)
    X_tr, Y_tr, X_val, Y_val, lo, hi, X_cal, Y_cal = data
    assert hi[0] == 900  # 75% train; neither future partition fits normalization.
    assert Y_tr[:, :, 0].max() < X_val[:, :, 0].min()
    assert Y_val[:, :, 0].max() < X_cal[:, :, 0].min()
    assert X_cal.shape[1:] == (12, 14) and Y_cal.shape[1:] == (6, 2)


@pytest.mark.parametrize("model_id,postprocessing", [
    ("central_forecaster", "forecaster_raw_v1"),
    ("central_unified_ai", "anchored_smooth_v1"),
])
def test_deployment_sidecar_binds_exact_checkpoint_and_normalizer(model_id, postprocessing):
    from pathlib import Path
    from mlops.scripts.calibrate_prediction_intervals import file_sha256, normalizer_sha256
    root = Path(__file__).resolve().parents[1] / "mlops/models"
    sidecar = json.loads((root / f"{model_id}_interval_calibration.json").read_text(encoding="utf-8"))["interval_calibration"]
    params = json.loads((root / f"{model_id}_params.json").read_text(encoding="utf-8"))
    assert sidecar["model_sha256"] == file_sha256(root / f"{model_id}.pt")
    assert sidecar["normalizer_sha256"] == normalizer_sha256(params["feat_min"], params["feat_max"])
    assert sidecar["postprocessing"] == postprocessing
    assert sidecar["target"] == "pm25" and sidecar["horizon_hours"] == list(range(1, 25))
    assert len(sidecar["residual_q10"]) == len(sidecar["residual_q90"]) == 24
    assert np.isfinite(sidecar["residual_q10"]).all()
    assert np.isfinite(sidecar["residual_q90"]).all()
    assert np.all(np.array(sidecar["residual_q10"]) <= sidecar["residual_q90"])
    assert sidecar["provenance"]["checkpoint_selection_used_this_validation_fold"] is True
