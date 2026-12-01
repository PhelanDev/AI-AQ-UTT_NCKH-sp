"""Contracts for new training runs; never fit or replace deployment artifacts."""

import csv
import json
from datetime import datetime, timedelta

import numpy as np
import pytest
import torch

from mlops.scripts import artifact_release as release
from mlops.scripts import train_and_quantize_standard_mlp_lite as lite
from mlops.scripts import train_central_forecaster as forecaster
from mlops.scripts import train_unified_central_ai as unified


def test_direct_correction_has_no_second_humidity_gate():
    features = np.array([[100, 2, .7, 25, 35, 8, 1800, 100]], np.float32)
    coefficients = np.array([.4], np.float32)
    actual = release.gated_predictions(coefficients, features, correction_version=2)
    np.testing.assert_allclose(actual, [40], atol=1e-5)
    assert actual.dtype == np.float32
    assert release.gated_predictions(coefficients, features[0], correction_version=2) == actual[0]
    assert release.gated_predictions(coefficients, features)[0] > 99


@pytest.mark.parametrize("version", [0, 3, None, True])
def test_unknown_correction_versions_fail_closed(version):
    with pytest.raises(ValueError, match="version"):
        release.gated_predictions([.4], np.ones((1, 8), np.float32), correction_version=version)


@pytest.mark.parametrize("invalid", [np.nan, np.inf, -.1, 1.1])
def test_invalid_correction_coefficients_are_rejected(invalid):
    with pytest.raises(ValueError, match="coefficient"):
        release.gated_predictions([invalid], np.ones((1, 8), np.float32), correction_version=2)


def test_direct_correction_training_and_int8_reference_agree():
    torch.manual_seed(123)
    model = lite.StandardMLPLite()
    features = np.array([[100, 2, .7, 25, 60, 16, 800, 100]], np.float32)
    norm = np.full((1, 8), .5, np.float32)
    pred = lite.predict_firmware_path(model, norm, features, correction_version=2)
    gate = lite.gate_weight_torch(torch.tensor([[60.]]), torch.tensor([[800.]]), correction_version=2)
    np.testing.assert_array_equal(gate.numpy(), [[1.]])
    assert 25 <= pred[0] <= 105


def _hanoi(path, count=2000):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["Local Time", "PM25", "PM10", "Temperature", "Relative Humidity", "CO", "NO2"])
        writer.writeheader()
        for i in range(count):
            writer.writerow({"Local Time": (datetime(2023, 1, 1) + timedelta(hours=i)).isoformat(),
                             "PM25": i + 10, "PM10": i + 20, "Temperature": 25,
                             "Relative Humidity": 60, "CO": 20, "NO2": 10})


def test_forecaster_holdout_is_after_selection_and_calibration(tmp_path):
    path = tmp_path / "hanoi.csv"
    _hanoi(path)
    data = forecaster.prepare_time_series_data(str(path), include_calibration=True, holdout_fraction=.1)
    X, Y, Xv, Yv, lo, hi, Xc, Yc, Xt, Yt = data
    to_pm = lambda a: a * (hi[0] - lo[0]) + lo[0]
    assert to_pm(Y[:, :, 0]).max() < to_pm(Xv[:, :, 0]).min()
    assert to_pm(Yv[:, :, 0]).max() < to_pm(Xc[:, :, 0]).min()
    assert to_pm(Yc[:, :, 0]).max() < to_pm(Xt[:, :, 0]).min()
    assert Xt.shape[1:] == (24, 14) and Yt.shape[1:] == (24, 2)
    assert hi[0] < to_pm(Xt[:, :, 0]).min()


def test_unified_holdout_does_not_affect_normalizer_and_no_gap_windows():
    origin = datetime(2024, 1, 1)
    rows = [(origin + timedelta(hours=i), np.full(16, i, np.float32)) for i in range(2000)]
    data = unified.create_leak_free_datasets({"station": rows}, include_calibration=True, holdout_fraction=.1)
    assert len(data) == 14
    lo, hi = data[6:8]
    assert hi[0] < 1800
    test_x, test_y, test_r = data[-3:]
    assert test_x.shape[1:] == (24, 16) and test_r.shape[1:] == (16,)
    changed = [(t, x + (1e6 if i >= 1800 else 0)) for i, (t, x) in enumerate(rows)]
    again = unified.create_leak_free_datasets({"station": changed}, include_calibration=True, holdout_fraction=.1)
    for old, new in zip(data[:11], again[:11]):
        np.testing.assert_array_equal(old, new)
    # A deleted hour must not become a fictitious consecutive-hour window.
    del rows[200]
    gap_data = unified.create_leak_free_datasets({"station": rows}, include_calibration=True, holdout_fraction=.1)
    raw_windows = gap_data[0][:, :, 0] * (gap_data[7][0] - gap_data[6][0]) + gap_data[6][0]
    np.testing.assert_allclose(np.diff(raw_windows, axis=1), 1, atol=2e-4)


def test_unified_windows_reject_subhour_irregularity_and_start_with_zero_delta():
    origin = datetime(2024, 1, 1)
    rows = [(origin + timedelta(hours=i), np.full(16, i, np.float32)) for i in range(2000)]
    time, value = rows[200]
    rows[200] = (time + timedelta(minutes=30), value)
    data = unified.create_leak_free_datasets({"station": rows}, include_calibration=True, holdout_fraction=.1)
    inputs, lo, hi = data[0], data[6], data[7]
    raw = inputs * np.maximum(hi - lo, 1e-6) + lo
    assert not np.any(np.isclose(raw[:, :, 0], 200, atol=1e-3))
    np.testing.assert_allclose(raw[:, 0, 4], 0, atol=1e-5)


@pytest.mark.parametrize("fraction", [-.1, .5, np.nan])
def test_invalid_holdout_fraction_is_rejected(fraction):
    with pytest.raises(ValueError, match="holdout"):
        unified.create_leak_free_datasets({}, include_calibration=True, holdout_fraction=fraction)


def test_header_and_metadata_correction_versions_must_match(tmp_path):
    params = json.loads(release.RELEASE_FILES[1].read_text(encoding="utf-8"))
    params["correction_version"] = 2
    path = tmp_path / "params.json"
    path.write_text(json.dumps(params), encoding="utf-8")
    with pytest.raises(ValueError, match="version"):
        release.load_lite_bundle(release.RELEASE_FILES[0], path, release.RELEASE_FILES[2])


def test_v2_header_native_producer_consumer_round_trip(tmp_path):
    params = json.loads(release.RELEASE_FILES[1].read_text(encoding="utf-8"))
    params["correction_version"] = 2
    metadata = tmp_path / "params.json"
    metadata.write_text(json.dumps(params), encoding="utf-8")
    header = tmp_path / "candidate.h"
    header.write_text(release.RELEASE_FILES[2].read_text(encoding="utf-8")
                      + "\n#define TINYML_CORRECTION_VERSION 2\n", encoding="utf-8")
    bundle = release.load_lite_bundle(release.RELEASE_FILES[0], metadata, header)
    native = release.build_native(header, tmp_path / "build")
    try:
        samples = np.array([[100, 102, 150, 25, rh, co2, 100]
                            for rh in (np.nextafter(np.float32(60), np.float32(0)), 60, 60.1)
                            for co2 in (400, 800, 2000)], np.float32)
        features = release.firmware_features(samples)
        reference = release.gated_predictions(release.header_coefficients(bundle, features), features,
                                               correction_version=bundle.correction_version)
        np.testing.assert_allclose(native.predict(samples), reference, atol=5e-4, rtol=0)
        assert native.predict(samples[0]) == native.predict(samples[:1])[0]
    finally:
        native.close()


def test_publication_rejects_failed_or_missing_checks_before_writes(tmp_path, monkeypatch):
    from mlops.scripts import retrain_verified_models as retrain
    monkeypatch.setattr(retrain, "ROOT", tmp_path / "deployment")
    for checks in ({}, {"parity": False}, {"parity": True, "quality": False}):
        with pytest.raises(ValueError, match="release checks"):
            retrain.publish_group(tmp_path / "absent-source", ["model.pt"], tmp_path / "backup", checks=checks)
    assert not (tmp_path / "deployment").exists()


def test_group_publication_round_trip_and_rollback(tmp_path, monkeypatch):
    from mlops.scripts import retrain_verified_models as retrain
    root, source = tmp_path / "deployment", tmp_path / "candidate"
    active = root / "mlops/models"
    active.mkdir(parents=True)
    source.mkdir()
    for name in ("weights.pt", "params.json"):
        (active / name).write_bytes(b"old")
        (source / name).write_bytes(b"new")
    monkeypatch.setattr(retrain, "ROOT", root)
    replace = retrain.os.replace
    calls = []
    def fail_second(src, dst):
        calls.append(str(dst))
        if len(calls) == 2:
            raise OSError("simulated publication failure")
        return replace(src, dst)
    monkeypatch.setattr(retrain.os, "replace", fail_second)
    with pytest.raises(OSError, match="simulated"):
        retrain.publish_group(source, ["weights.pt", "params.json"], tmp_path / "backup1", checks={"all": True})
    assert [(active / name).read_bytes() for name in ("weights.pt", "params.json")] == [b"old", b"old"]
    monkeypatch.setattr(retrain.os, "replace", replace)
    receipts = retrain.publish_group(source, ["weights.pt", "params.json"], tmp_path / "backup2", checks={"all": True})
    assert len(receipts) == 2 and (active / "params.json").read_bytes() == b"new"
    assert (tmp_path / "backup2/weights.pt").read_bytes() == b"old"


def test_new_unified_run_initializes_every_horizon_with_live_gradient():
    from pi.unified_model import HierarchicalCentralAI
    model = HierarchicalCentralAI(gru_hidden=7, out_steps=5)
    torch.nn.init.constant_(model.forecast_head[0].bias, -10)
    torch.nn.init.zeros_(model.forecast_head[0].weight)
    x = torch.ones(2, 24, 16)
    before = model(x)[0]
    before.sum().backward()
    assert torch.count_nonzero(model.forecast_head[0].bias.grad) == 0
    model.zero_grad(set_to_none=True)
    unified.initialize_forecast_head(model, np.full((20, 5, 2), .3, np.float32))
    forecast = model(x)[0]
    assert torch.all(forecast > 0)
    forecast.sum().backward()
    assert torch.all(model.forecast_head[0].bias.grad > 0)


@pytest.mark.parametrize("bad", [np.zeros((2, 4)), np.full((2, 24, 2), np.nan)])
def test_forecast_initialization_rejects_invalid_targets(bad):
    from pi.unified_model import HierarchicalCentralAI
    with pytest.raises(ValueError, match="target"):
        unified.initialize_forecast_head(HierarchicalCentralAI(), bad)


def test_rejected_cli_run_returns_failure_for_automation(tmp_path, monkeypatch):
    from mlops.scripts import retrain_verified_models as retrain
    monkeypatch.setattr(retrain, "run_m1", lambda *args: {"published": False, "release_decision": "rejected"})
    monkeypatch.setattr(retrain.sys, "argv", ["retrain", "--models", "m1", "--output", str(tmp_path / "run")])
    assert retrain.main() == 1


def test_retraining_receipt_is_bound_to_current_artifacts_and_evaluation(tmp_path):
    folder = tmp_path / "mlops/models"
    folder.mkdir(parents=True)
    stem = "central_autoencoder"
    files = {}
    for key, suffix in (("checkpoint", ".pt"), ("onnx", ".onnx"), ("metadata", "_params.json")):
        path = folder / (stem + suffix)
        path.write_bytes(key.encode())
        files[key] = release.artifact(path)
    evaluation = tmp_path / "evaluation.json"
    evaluation.write_text('{"published": true}', encoding="utf-8")
    receipt = {"schema_version": 1, "model_id": stem,
               "published_artifacts": list(files.values()), "evaluation_report": release.artifact(evaluation)}
    (folder / (stem + "_retraining_receipt.json")).write_text(json.dumps(receipt), encoding="utf-8")
    assert release.read_retraining_receipt(tmp_path, stem, files) == receipt
    evaluation.write_text('{"published": false}', encoding="utf-8")
    with pytest.raises(ValueError, match="evidence"):
        release.read_retraining_receipt(tmp_path, stem, files)


def test_multistation_test_cannot_change_fit_or_selection(tmp_path):
    from mlops.scripts.train_central_autoencoder import prepare_48d_multistation_dataset
    origin = datetime(2024, 1, 1)
    rows = [{"station_id": f"STATION_{s:02d}", "time": (origin + timedelta(hours=i)).isoformat(),
             "pm25": 10 + s + i % 30, "pm10": 20 + s + i % 40,
             "temperature_c": 25, "relative_humidity": 60, "co2_ppm": 420 + s, "gas_proxy": 100 + s}
            for i in range(1000) for s in range(1, 9)]
    path = tmp_path / "stations.csv"
    def save():
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    save()
    before = prepare_48d_multistation_dataset(str(path), return_metadata=True, holdout_fraction=.1)
    for row in rows[900 * 8:]:
        row["pm25"] += 1000
    save()
    after = prepare_48d_multistation_dataset(str(path), return_metadata=True, holdout_fraction=.1)
    for old, new in zip(before[:4], after[:4]):
        np.testing.assert_array_equal(old, new)
    meta = after[4]
    assert datetime.fromisoformat(meta["validation_start"]) > datetime.fromisoformat(meta["train_end"]) + timedelta(hours=48)
    assert datetime.fromisoformat(meta["test_start"]) > datetime.fromisoformat(meta["validation_end"]) + timedelta(hours=48)
