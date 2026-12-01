"""Release checks use a fresh native build, never an ignored/stale DLL."""

import hashlib
import importlib
import inspect
import json
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
CHECKPOINT = ROOT / "mlops/models/standard_mlp_lite.pt"
PARAMS = ROOT / "mlops/models/standard_mlp_lite_params.json"
HEADER = ROOT / "esp/include/model_data.h"


def release_module():
    return importlib.import_module("mlops.scripts.artifact_release")


def representative_lite_samples():
    """Preserve the challengers' seeded 500-point quantization-loss grid."""
    rng = np.random.default_rng(2026)
    pm = rng.uniform(10, 350, 500).astype(np.float32)
    diff = rng.uniform(0, 6, 500).astype(np.float32)
    ratio = rng.uniform(.50, .85, 500).astype(np.float32)
    temp = rng.uniform(10, 38, 500).astype(np.float32)
    rh = rng.uniform(25, 95, 500).astype(np.float32)
    co2 = rng.uniform(400, 2000, 500).astype(np.float32)
    gas = rng.uniform(30, 500, 500).astype(np.float32)
    return np.column_stack((pm + diff * np.float32(.5), pm - diff * np.float32(.5),
                            pm / ratio, temp, rh, co2, gas))


@pytest.fixture(scope="session")
def native_lite_release(tmp_path_factory):
    """Compile exactly the current source/header in a session-owned directory."""
    api = release_module()
    bundle = api.load_lite_bundle(CHECKPOINT, PARAMS, HEADER)
    native = api.build_native(HEADER, tmp_path_factory.mktemp("native_lite"))
    try:
        yield bundle, native
    finally:
        native.close()


@pytest.fixture(scope="session")
def lite_release_report(native_lite_release):
    bundle, native = native_lite_release
    return release_module().evaluate_release(bundle, native)


def test_legacy_export_defaults_to_separate_full_header():
    exporter = importlib.import_module("mlops.scripts.quantize_multisensor_int8")
    destination = inspect.signature(exporter.export_multisensor_int8).parameters[
        "out_header"
    ].default
    assert Path(destination).name == "model_data_multisensor_full.h"


def test_legacy_export_rejects_lite_destination_before_loading(monkeypatch):
    exporter = importlib.import_module("mlops.scripts.quantize_multisensor_int8")

    def unexpected_load(*args, **kwargs):
        pytest.fail("protected destination must be rejected before loading weights")

    monkeypatch.setattr(exporter.torch, "load", unexpected_load)
    with pytest.raises(ValueError, match="Lite|protected"):
        exporter.export_multisensor_int8(out_header=str(HEADER))


def test_legacy_training_entrypoint_delegates_to_lite(monkeypatch):
    legacy = importlib.import_module("mlops.scripts.train_all")
    lite = importlib.import_module("mlops.scripts.train_all_lite")
    calls = []
    monkeypatch.setattr(lite, "main", lambda: calls.append("lite"))
    monkeypatch.setattr(
        legacy.subprocess, "run", lambda *a, **k: pytest.fail("legacy subprocess")
    )
    legacy.main()
    assert calls == ["lite"]


def test_checkpoint_header_binding_rejects_full_checkpoint():
    with pytest.raises(ValueError, match="Lite|checkpoint"):
        release_module().load_lite_bundle(
            ROOT / "mlops/models/multisensor_resmlp.pt", PARAMS, HEADER
        )


def test_checkpoint_header_binding_rejects_changed_weight(tmp_path):
    text = HEADER.read_text(encoding="utf-8")
    changed = text.replace("{   55,", "{   54,", 1)
    assert changed != text
    path = tmp_path / "model_data.h"
    path.write_text(changed, encoding="utf-8")
    with pytest.raises(ValueError, match="checkpoint|weight"):
        release_module().load_lite_bundle(CHECKPOINT, PARAMS, path)


@pytest.mark.parametrize("bad_min", [[0.0] * 7, [float("nan")] * 8])
def test_invalid_scaler_fails_before_native_build(tmp_path, bad_min):
    meta = json.loads(PARAMS.read_text(encoding="utf-8"))
    meta["x_min"] = bad_min
    path = tmp_path / "params.json"
    path.write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(ValueError, match="scaler|finite|shape"):
        release_module().load_lite_bundle(CHECKPOINT, path, HEADER)


def test_unsupported_header_dimensions_are_rejected(tmp_path):
    path = tmp_path / "model_data.h"
    path.write_text(
        HEADER.read_text(encoding="utf-8").replace(
            "TINYML_HIDDEN1_DIM 32", "TINYML_HIDDEN1_DIM 31"
        ), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="architecture|dimension|shape"):
        release_module().load_lite_bundle(CHECKPOINT, PARAMS, path)


def test_native_scalar_batch_and_header_reference_parity(native_lite_release):
    api = release_module()
    bundle, native = native_lite_release
    rng = np.random.default_rng(43)
    raw = rng.uniform(bundle.minimum, bundle.maximum, size=(1000, 8)).astype(np.float32)
    actual = native.coefficients(raw)
    expected = api.header_coefficients(bundle, raw)
    np.testing.assert_allclose(actual, expected, rtol=0, atol=2e-5)
    assert actual.dtype == np.float32
    assert native.coefficients(raw[0]) == actual[0]
    np.testing.assert_array_equal(native.coefficients(raw[:1]), actual[:1])


@pytest.mark.parametrize("value", [None, [0.0] * 7, [float("inf")] * 8])
def test_native_rejects_invalid_feature_vectors(native_lite_release, value):
    with pytest.raises(ValueError, match="finite|shape"):
        native_lite_release[1].coefficients(value)


def test_dual_sensor_threshold_float32_round_trip(native_lite_release):
    api = release_module()
    bundle, native = native_lite_release
    threshold = np.float32(25)
    differences = [np.nextafter(threshold, np.float32(-np.inf)), threshold,
                   np.nextafter(threshold, np.float32(np.inf))]
    # Subtraction from zero preserves the exact float32 threshold neighbours.
    samples = np.array([[d, 0, 80, 25, 85, 420, 100] for d in differences], dtype=np.float32)
    features = api.firmware_features(samples)
    np.testing.assert_array_equal(features[:, 0], [differences[0] / 2, 12.5, 0])
    expected = api.gated_predictions(api.header_coefficients(bundle, features), features)
    np.testing.assert_allclose(native.predict(samples), expected, rtol=0, atol=5e-4)


def test_release_report_is_measured_and_hash_bound(lite_release_report):
    report = lite_release_report
    assert report["architecture"] == "StandardMLPLite(8,32,16,1)"
    assert report["quantization"] == "INT8 weights; float32 activations and biases"
    assert report["memory_bytes"]["weights"] == 784
    assert report["memory_bytes"]["model_constants"] == 1056
    assert report["domains"]["overall"]["samples"] == 8674
    assert report["domains"]["epa"]["samples"] == 3000
    assert report["quality"]["passed"] == all(report["quality"]["checks"].values())
    for entry in report["artifacts"].values():
        path = Path(entry["path"])
        if not path.is_absolute():
            path = ROOT / path
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"]
    assert report["parity"]["passed"] is True
    meta = json.loads(PARAMS.read_text(encoding="utf-8"))
    for metric in ("r2", "mae", "rmse"):
        assert abs(report["domains"]["overall"][metric] - meta["metrics_overall_test"][metric]) < 5e-5


def test_quality_gate_rejects_failed_requirements(lite_release_report):
    import copy
    report = copy.deepcopy(lite_release_report)
    report["quality"] = {"passed": False, "checks": {"epa_r2_ge_0.795": False}}
    with pytest.raises(ValueError, match="quality"):
        release_module().require_quality(report)


def test_report_separates_optimistic_gate_capacity_from_model_metrics(lite_release_report):
    bound = lite_release_report["gate_capacity_bound"]
    assert bound["uses_test_targets"] is True
    assert "not model quality" in bound["interpretation"]
    for name, metrics in bound["domains"].items():
        assert metrics["r2"] >= lite_release_report["domains"][name]["r2"] - 1e-5
        assert metrics["mae"] <= lite_release_report["domains"][name]["mae"] + 1e-5
    assert abs(bound["domains"]["epa"]["r2"] - .1261928) < 1e-5


def test_failed_staged_verification_preserves_deployment(tmp_path, monkeypatch):
    api = release_module()
    stage = tmp_path / "stage"
    destination = tmp_path / "deployed"
    for base in (stage, destination):
        for relative, original in [("mlops/models/standard_mlp_lite.pt", CHECKPOINT),
                                   ("mlops/models/standard_mlp_lite_params.json", PARAMS),
                                   ("esp/include/model_data.h", HEADER)]:
            path = base / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(original.read_bytes())
    dataset = stage / "mlops/data/multisensor_test_set.csv"
    dataset.parent.mkdir(parents=True, exist_ok=True)
    dataset.write_bytes((ROOT / "mlops/data/multisensor_test_set.csv").read_bytes())
    before = {p.relative_to(destination): p.read_bytes() for p in destination.rglob("*") if p.is_file()}

    def failed_gate(*args, **kwargs):
        raise RuntimeError("native compile/parity failed")

    monkeypatch.setattr(api, "verify_lite_release", failed_gate)
    with pytest.raises(RuntimeError, match="compile/parity"):
        api.publish_lite_release(stage, destination)
    assert before == {p.relative_to(destination): p.read_bytes() for p in destination.rglob("*") if p.is_file()}


def _stage_release(stage):
    api = release_module()
    for relative in (*api.RELEASE_FILES, api.TEST_DATA):
        path = stage / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((ROOT / relative).read_bytes())


def test_staged_quality_failure_preserves_deployment(tmp_path, monkeypatch):
    api = release_module()
    stage, destination = tmp_path / "stage", tmp_path / "deployed"
    _stage_release(stage)
    _stage_release(destination)
    before = {p: p.read_bytes() for p in destination.rglob("*") if p.is_file()}
    monkeypatch.setattr(api, "verify_lite_release", lambda *a, **k: {
        "quality": {"passed": False, "checks": {"epa_r2_ge_0.795": False}}})
    with pytest.raises(ValueError, match="quality"):
        api.publish_lite_release(stage, destination)
    assert before == {p: p.read_bytes() for p in destination.rglob("*") if p.is_file()}


def test_publication_rolls_back_partial_replace(tmp_path, monkeypatch):
    api = release_module()
    stage, destination = tmp_path / "stage", tmp_path / "deployed"
    _stage_release(stage)
    _stage_release(destination)
    first = destination / api.RELEASE_FILES[0]
    first.write_bytes(b"previous checkpoint")
    before = {p: p.read_bytes() for p in destination.rglob("*") if p.is_file()}
    monkeypatch.setattr(api, "verify_lite_release", lambda *a, **k: {
        "quality": {"passed": True}, "artifacts": {}})
    original_replace = api.os.replace
    second = destination / api.RELEASE_FILES[1]

    def fail_second(source, target):
        if Path(target) == second:
            raise OSError("injected publication failure")
        return original_replace(source, target)

    monkeypatch.setattr(api.os, "replace", fail_second)
    with pytest.raises(OSError, match="publication"):
        api.publish_lite_release(stage, destination)
    assert before == {p: p.read_bytes() for p in destination.rglob("*") if p.is_file()}


def test_verified_publication_writes_manifest_last(tmp_path, monkeypatch):
    api = release_module()
    stage, destination = tmp_path / "stage", tmp_path / "deployed"
    _stage_release(stage)
    _stage_release(destination)
    events = []

    def verified(frozen, **kwargs):
        events.append("verify")
        return {"quality": {"passed": True}, "artifacts": {
            "checkpoint": api.artifact(Path(frozen) / api.RELEASE_FILES[0])}}

    original_replace = api.os.replace

    def record_replace(source, target):
        if Path(target).is_relative_to(destination):
            events.append(Path(target).name)
        return original_replace(source, target)

    monkeypatch.setattr(api, "verify_lite_release", verified)
    monkeypatch.setattr(api.os, "replace", record_replace)
    api.publish_lite_release(stage, destination)
    assert events == ["verify", "standard_mlp_lite.pt", "standard_mlp_lite_params.json",
                      "model_data.h", "lite_release_report.json"]
    report = json.loads((destination / "mlops/models/lite_release_report.json").read_text())
    bound = report["artifacts"]["checkpoint"]
    assert Path(bound["path"]) == destination / api.RELEASE_FILES[0]
    assert bound["sha256"] == hashlib.sha256(Path(bound["path"]).read_bytes()).hexdigest()


def test_training_runs_only_in_scratch_before_publication(monkeypatch):
    api = release_module()
    calls = []

    def fake_training(command, *, cwd, check):
        stage = Path(cwd)
        assert check is True and stage != ROOT
        assert Path(command[-1]).is_relative_to(stage)
        assert (stage / "mlops/data/multisensor_training_set.csv").is_file()
        assert (stage / api.TEST_DATA).is_file()
        assert (stage / "esp/include").is_dir()
        assert not (stage / api.RELEASE_FILES[0]).exists()
        calls.append("train")

    def fake_publish(stage, destination):
        assert Path(stage) != ROOT and destination == ROOT
        calls.append("verify/publish")
        return {"measured": True}

    monkeypatch.setattr(api.subprocess, "run", fake_training)
    monkeypatch.setattr(api, "publish_lite_release", fake_publish)
    assert api.train_staged_lite(ROOT) == {"measured": True}
    assert calls == ["train", "verify/publish"]


def test_compiler_failure_is_not_ignored(tmp_path, monkeypatch):
    api = release_module()
    import subprocess

    def failed_compile(command, **kwargs):
        assert kwargs["check"] is True
        raise subprocess.CalledProcessError(1, command, stderr="bad architecture")

    monkeypatch.setattr(api.subprocess, "run", failed_compile)
    with pytest.raises(subprocess.CalledProcessError):
        api.build_native(HEADER, tmp_path)


def test_report_detects_forged_metadata_metrics(tmp_path, native_lite_release):
    api = release_module()
    meta = json.loads(PARAMS.read_text(encoding="utf-8"))
    meta["metrics_epa_test"]["r2"] = .99
    params = tmp_path / "params.json"
    params.write_text(json.dumps(meta), encoding="utf-8")
    bundle = api.load_lite_bundle(CHECKPOINT, params, HEADER)
    report = api.evaluate_release(bundle, native_lite_release[1])
    assert report["metadata_drift"]["passed"] is False


def test_master_pipeline_gates_m1_before_central_training(monkeypatch):
    api = release_module()
    pipeline = importlib.import_module("mlops.scripts.train_all_lite")
    trainer = importlib.import_module("mlops.scripts.train_and_quantize_standard_mlp_lite")
    monkeypatch.setattr(trainer, "main", lambda: pytest.fail("direct deployment writes"))

    def blocked(*args, **kwargs):
        raise ValueError("staged release blocked probe")

    monkeypatch.setattr(api, "train_staged_lite", blocked)
    with pytest.raises(ValueError, match="staged release blocked probe"):
        pipeline.main()


def test_central_report_distinguishes_sample_parity_from_quality():
    report = release_module().central_artifact_report(ROOT)
    assert set(report) == {"M2_Forecaster_Pi5", "M3_Autoencoder_Pi5", "V5_Hierarchical_Central_AI",
                           "SingleStation_Forecaster_Pi5"}
    for model in report.values():
        assert model["checkpoint_onnx_parity"]["passed"] is True
        assert model["checkpoint_onnx_parity"]["batches"] == [1, 3]
        assert model["evaluation_status"] == "metadata reported; dataset quality not re-evaluated"
        assert model["parameter_count"] > 0
        for entry in model["artifacts"].values():
            path = Path(entry["path"])
            path = path if path.is_absolute() else ROOT / path
            assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"]
    single = report["SingleStation_Forecaster_Pi5"]
    assert single["runtime_class"] == "SingleStationForecasterNet"
    assert single["input_shape"] == [24, 9]
    assert single["interval_calibration_binding"]["passed"] is True


def test_parity_failure_does_not_replace_staged_model_bundle(tmp_path):
    from mlops.scripts.staged_artifacts import StagedArtifacts

    targets = {"checkpoint": tmp_path / "active.pt", "onnx": tmp_path / "active.onnx",
               "metadata": tmp_path / "active.json"}
    originals = {name: ("existing-" + name).encode() for name in targets}
    for name, path in targets.items():
        path.write_bytes(originals[name])

    with StagedArtifacts(targets) as staged:
        for name, path in staged.paths.items():
            path.write_bytes(("candidate-" + name).encode())
        def fail_parity():
            raise ValueError("parity_diff exceeds 1e-4")
        with pytest.raises(ValueError, match="parity_diff"):
            staged.publish_after(fail_parity)

    assert {name: path.read_bytes() for name, path in targets.items()} == originals
    assert not list(tmp_path.glob("*.candidate-*"))


def test_report_cli_works_from_outside_repo(tmp_path):
    import os
    import subprocess
    import sys
    report = tmp_path / "report.json"
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    result = subprocess.run([sys.executable, "-B", str(ROOT / "mlops/scripts/artifact_release.py"),
                             "--all-models", "--report", str(report)], cwd=tmp_path,
                            env=environment, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert json.loads(report.read_text(encoding="utf-8"))["report_kind"] == "artifact verification (not a training run)"


@pytest.mark.parametrize('include_research', [False, True])
def test_master_pipeline_requires_opt_in_for_eight_station_training(tmp_path, monkeypatch, include_research):
    api = release_module()
    pipeline = importlib.import_module("mlops.scripts.train_all_lite")
    calls = []
    monkeypatch.setattr(pipeline, "ROOT_DIR", tmp_path)
    monkeypatch.chdir(tmp_path)

    def step(name, result=None):
        def run(*args, **kwargs):
            calls.append(name)
            return result
        return run

    measured = {"measured_lite": True}
    monkeypatch.setattr(api, "train_staged_lite", step("m1_gated", measured))
    for module, function, label in (
        ("train_central_autoencoder", "train_autoencoder", "m3"),
        ("train_central_forecaster", "train_forecaster", "m2"),
        ("train_unified_central_ai", "train_unified_ai", "v5"),
    ):
        monkeypatch.setattr(importlib.import_module("mlops.scripts." + module), function, step(label))

    def inventory(root, lite_report):
        assert root == tmp_path and lite_report == measured
        calls.append("artifact_inventory")
        return {"models": {"m1": measured}}

    monkeypatch.setattr(api, "system_artifact_report", inventory)
    report = pipeline.main(include_research_multistation=include_research)
    expected = ["m1_gated"] + (["m3"] if include_research else []) + ["m2", "v5", "artifact_inventory"]
    assert calls == expected
    saved = json.loads((tmp_path / "mlops/models/training_summary_report.json").read_text())
    assert saved == report
    assert report["models"]["m1"] == measured
