"""Verify the deployed Lite producer/consumer contract without training.

Native builds live in TEMP. A report measures the compiled header, not a Full
research checkpoint or a previously built DLL. Publishing is fail-closed.
"""

from __future__ import annotations

import argparse
import csv
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
RELEASE_FILES = (
    Path("mlops/models/standard_mlp_lite.pt"),
    Path("mlops/models/standard_mlp_lite_params.json"),
    Path("esp/include/model_data.h"),
)
TEST_DATA = Path("mlops/data/multisensor_test_set.csv")
LAYERS = (("fc1", "FC1", (32, 8)), ("fc2", "FC2", (16, 32)),
          ("fc_out", "FC_OUT", (1, 16)))


def _display_path(path):
    path = Path(path).resolve()
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)


def artifact(path):
    path = Path(path).resolve()
    return {"path": _display_path(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def _matrix(value, width):
    data = np.asarray(value, dtype=np.float32)
    scalar = data.ndim == 1
    if data.ndim not in (1, 2) or data.shape[-1] != width:
        raise ValueError(f"expected shape ({width},) or (N,{width})")
    if not np.isfinite(data).all():
        raise ValueError("inputs must be finite")
    return np.atleast_2d(data), scalar


def _header_constant(text, name, shape, integer=False):
    matches = re.findall(r"\b" + name + r"(?:\[[^\]]+\])*\s*=\s*([^;]+);", text)
    if len(matches) != 1:
        raise ValueError(f"header constant missing or ambiguous: {name}")
    tokens = re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", matches[0])
    values = np.array([float(t) for t in tokens], dtype=np.float64)
    if values.size != int(np.prod(shape)) or not np.isfinite(values).all():
        raise ValueError(f"invalid shape or nonfinite header constant: {name}")
    if integer and (np.any(values < -128) or np.any(values > 127)
                    or np.any(values != np.rint(values))):
        raise ValueError(f"invalid INT8 weight: {name}")
    return values.astype(np.int8 if integer else np.float32).reshape(shape)


@dataclass
class LiteBundle:
    checkpoint: Path
    params: Path
    header: Path
    metadata: dict
    state: dict
    constants: dict
    minimum: np.ndarray
    maximum: np.ndarray
    correction_version: int = 1


def load_lite_bundle(checkpoint, params, header):
    checkpoint, params, header = map(Path, (checkpoint, params, header))
    meta = json.loads(params.read_text(encoding="utf-8"))
    bounds = [np.array(meta.get(key), dtype=np.float32) for key in ("x_min", "x_max")]
    if any(a.shape != (8,) or not np.isfinite(a).all() for a in bounds):
        raise ValueError("Lite scaler requires finite shape (8,) min/max")
    if np.any(bounds[1] <= bounds[0]):
        raise ValueError("Lite scaler ranges must be positive")
    state = torch.load(checkpoint, map_location="cpu", weights_only=True)
    expected = {f"{layer}.{kind}" for layer, _, _ in LAYERS for kind in ("weight", "bias")}
    if not isinstance(state, dict) or set(state) != expected:
        raise ValueError("checkpoint is not the supported StandardMLPLite architecture")
    arrays = {}
    for layer, _, shape in LAYERS:
        for kind, dims in (("weight", shape), ("bias", (shape[0],))):
            name = f"{layer}.{kind}"
            tensor = state[name]
            if not isinstance(tensor, torch.Tensor) or tensor.dtype != torch.float32:
                raise ValueError(f"checkpoint {name} must be float32")
            value = tensor.detach().cpu().numpy()
            if value.shape != dims or not np.isfinite(value).all():
                raise ValueError(f"invalid checkpoint shape or nonfinite value: {name}")
            arrays[name] = value
    text = header.read_text(encoding="utf-8")
    text = re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S)
    versions = re.findall(r"#define\s+TINYML_CORRECTION_VERSION\s+(\d+)", text)
    version = int(versions[0]) if len(versions) == 1 else 1
    declared = meta.get("correction_version", 1)
    if len(versions) > 1 or type(declared) is not int or declared not in (1, 2) or version != declared:
        raise ValueError("Lite header/metadata correction version mismatch or unsupported version")
    for name, dimension in (("TINYML_INPUT_DIM", 8), ("TINYML_HIDDEN1_DIM", 32),
                            ("TINYML_HIDDEN2_DIM", 16)):
        if re.findall(r"#define\s+" + name + r"\s+(\d+)", text) != [str(dimension)]:
            raise ValueError(f"unsupported Lite header architecture dimension: {name}")
    constants = {}
    for name, bound in zip(("TINYML_FEATURE_MIN", "TINYML_X_MAX"), bounds):
        constants[name] = _header_constant(text, name, (8,))
        if not np.array_equal(constants[name], bound):
            raise ValueError(f"header scaler differs from metadata: {name}")
    for layer, prefix, shape in LAYERS:
        weight = arrays[f"{layer}.weight"]
        scale = float(np.max(np.abs(weight)) / 127.0) if np.any(weight) else 1.0
        quantized = np.clip(np.round(weight / scale), -128, 127).astype(np.int8)
        for suffix, dims, expected_value, integer in (
            ("WEIGHT", shape, quantized, True),
            ("BIAS", (shape[0],), arrays[f"{layer}.bias"], False),
            ("SCALE", (), np.float32(scale), False),
        ):
            name = f"{prefix}_{suffix}"
            constants[name] = _header_constant(text, name, dims, integer)
            if not np.array_equal(constants[name], expected_value):
                raise ValueError(f"header weight/bias/scale differs from checkpoint: {name}")
    return LiteBundle(checkpoint, params, header, meta, arrays, constants, *bounds, version)


def _sigmoid(value):
    return np.float32(1) / (np.float32(1) + np.exp(-np.clip(value, -80, 80)))


def header_coefficients(bundle, raw, *, quantized=True):
    raw, scalar = _matrix(raw, 8)
    value = np.clip((raw - bundle.minimum) / (bundle.maximum - bundle.minimum), 0, 1)
    for index, (layer, prefix, _) in enumerate(LAYERS):
        if quantized:
            value = ((value @ bundle.constants[f"{prefix}_WEIGHT"].astype(np.float32).T)
                     * bundle.constants[f"{prefix}_SCALE"] + bundle.constants[f"{prefix}_BIAS"])
        else:
            value = value @ bundle.state[f"{layer}.weight"].T + bundle.state[f"{layer}.bias"]
        if index < 2:
            value = np.maximum(value, np.float32(0))
    result = (np.float32(.25) + np.float32(.8) * _sigmoid(value[:, 0])).astype(np.float32)
    return result[0] if scalar else result


def firmware_features(samples):
    """Seven raw sensor values -> the actual firmware's eight float32 features."""
    samples, scalar = _matrix(samples, 7)
    pm1, pm2, pm10, temp, rh, co2, gas = samples.T
    diff = np.abs(pm1 - pm2)
    pm = np.where(diff > np.float32(25), np.minimum(pm1, pm2),
                  (pm1 + pm2) * np.float32(.5))
    ratio = np.full_like(pm, .7)
    np.divide(pm, pm10, out=ratio, where=pm10 > np.float32(.1))
    ratio = np.clip(ratio, .1, 1)
    alpha = (np.float32(17.27) * temp / (np.float32(237.7) + temp)
             + np.log(np.clip(rh, 1, 100) / np.float32(100)))
    dew = np.float32(237.7) * alpha / (np.float32(17.27) - alpha)
    result = np.column_stack((pm, diff, ratio, temp, rh, dew, co2, gas)).astype(np.float32)
    if not np.isfinite(result).all():
        raise ValueError("features must be finite")
    return result[0] if scalar else result


def gated_predictions(coefficients, features, *, correction_version=1):
    features, scalar = _matrix(features, 8)
    if type(correction_version) is not int or correction_version not in (1, 2):
        raise ValueError("Unsupported correction version")
    coefficients = np.asarray(coefficients, dtype=np.float32)
    if (coefficients.ndim > 1 or coefficients.size not in (1, len(features))
            or not np.isfinite(coefficients).all()
            or np.any(coefficients < np.float32(.25)) or np.any(coefficients > np.float32(1.05))):
        raise ValueError("Invalid correction coefficient shape, bounds or finite values")
    if correction_version == 2:
        result = features[:, 0] * coefficients
        return result[0] if scalar else result
    gate = (_sigmoid((np.clip(features[:, 4], 0, 100) - np.float32(68)) / np.float32(7))
            * (np.float32(1) - _sigmoid((np.maximum(features[:, 6], 0) - np.float32(800))
                                      / np.float32(240))))
    result = features[:, 0] * (np.float32(1) - gate + gate * coefficients)
    return result[0] if scalar else result


class NativeLite:
    def __init__(self, library, sources, compiler):
        self.lib = ctypes.CDLL(str(library))
        self.sources, self.compiler = sources, compiler
        self.lib.tinyml_infer_c_factor_multisensor.argtypes = [ctypes.c_float] * 8
        self.lib.tinyml_infer_c_factor_multisensor.restype = ctypes.c_float
        self.lib.tinyml_predict_pm25_multisensor.argtypes = [ctypes.c_float] * 7 + [ctypes.POINTER(ctypes.c_bool)]
        self.lib.tinyml_predict_pm25_multisensor.restype = ctypes.c_float

    def coefficients(self, value):
        data, scalar = _matrix(value, 8)
        result = np.array([self.lib.tinyml_infer_c_factor_multisensor(*row) for row in data], dtype=np.float32)
        return result[0] if scalar else result

    def predict(self, value):
        data, scalar = _matrix(value, 7)
        result = np.array([self.lib.tinyml_predict_pm25_multisensor(*row, None) for row in data], dtype=np.float32)
        return result[0] if scalar else result

    def close(self):
        if self.lib is not None:
            import _ctypes
            handle, self.lib = self.lib._handle, None
            (_ctypes.FreeLibrary if os.name == "nt" else _ctypes.dlclose)(handle)


def build_native(header, directory, source_root=ROOT):
    """Freeze all three build inputs in an isolated directory; never reuse a DLL."""
    directory, source_root = Path(directory), Path(source_root)
    directory.mkdir(parents=True, exist_ok=True)
    sources = {"header": Path(header),
               "engine": source_root / "esp/src/tinyml_edge_engine.cpp",
               "interface": source_root / "esp/include/tinyml_edge_engine.h"}
    frozen = {}
    for name, path in sources.items():
        target = directory / ("model_data.h" if name == "header" else path.name)
        shutil.copyfile(path, target)
        frozen[name] = artifact(target)
        frozen[name]["path"] = _display_path(path)
    compiler = shutil.which(os.environ.get("CXX", "g++"))
    if compiler is None and os.name == "nt" and "CXX" not in os.environ:
        compiler = next((str(p) for p in (Path("C:/msys64/ucrt64/bin/g++.exe"),
                                          Path("C:/msys64/mingw64/bin/g++.exe")) if p.is_file()), None)
    if compiler is None:
        raise RuntimeError("C++ compiler required for Lite release verification (set CXX)")
    library = directory / ("tinyml.dll" if os.name == "nt" else "tinyml.so")
    command = [compiler, "-std=c++11", "-shared", "-O2", "-fPIC", "-I", str(directory),
               str(directory / "tinyml_edge_engine.cpp"), "-o", str(library)]
    environment = os.environ.copy()
    environment["PATH"] = str(Path(compiler).parent) + os.pathsep + environment.get("PATH", "")
    subprocess.run(command, check=True, capture_output=True, text=True, env=environment)
    return NativeLite(library, frozen, compiler)


def _evaluation_data(path):
    with Path(path).open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    values = np.array([[float(row[key]) for key in ("pm_avg", "diff_pm", "r_pm", "temp", "rh",
                       "co2", "gas_proxy", "ref_pm25")] for row in rows], dtype=np.float32)
    if len(values) <= 3000 or not np.isfinite(values).all():
        raise ValueError("evaluation data requires finite simulation + 3000 EPA rows")
    pm, diff, ratio, temp, rh, co2, gas, target = values.T
    sensors = np.column_stack((pm + diff * np.float32(.5), pm - diff * np.float32(.5),
                               pm / np.maximum(ratio, np.float32(.1)), temp, rh, co2, gas))
    features = firmware_features(sensors)
    valid = (pm > .5) & (features[:, 0] > .5)
    epa = np.arange(len(values)) >= len(values) - 3000
    return sensors[valid], features[valid], target[valid], epa[valid], len(rows)


def _metrics(target, prediction):
    if len(target) < 2:
        raise ValueError("domain evaluation requires at least two samples")
    errors = prediction - target
    return {"samples": len(target),
            "r2": float(1 - np.sum(errors ** 2) / max(float(np.sum((target - np.mean(target)) ** 2)), 1e-12)),
            "mae": float(np.mean(np.abs(errors))), "rmse": float(np.sqrt(np.mean(errors ** 2)))}


def evaluate_release(bundle, native, dataset=ROOT / TEST_DATA):
    sensors, features, target, epa, raw_rows = _evaluation_data(dataset)
    prediction = native.predict(sensors)
    coefficients = native.coefficients(features)
    reference_c = header_coefficients(bundle, features)
    reference_pm = gated_predictions(reference_c, features, correction_version=bundle.correction_version)
    float_c = header_coefficients(bundle, features, quantized=False)
    float_pm = gated_predictions(float_c, features, correction_version=bundle.correction_version)
    c_error, pm_error = np.abs(coefficients - reference_c), np.abs(prediction - reference_pm)
    # Arithmetic tolerance is separate from the much larger allowed INT8 loss.
    parity = {"max_coefficient_error": float(c_error.max()), "max_pm_error": float(pm_error.max()),
              "coefficient_atol": 2e-5, "pm_atol": 5e-4,
              "passed": bool(c_error.max() <= 2e-5 and pm_error.max() <= 5e-4)}
    quantization = {"mean_coefficient_error": float(np.mean(np.abs(float_c - coefficients))),
                    "p95_coefficient_error": float(np.percentile(np.abs(float_c - coefficients), 95)),
                    "mean_pm_error": float(np.mean(np.abs(float_pm - prediction))),
                    "p95_pm_error": float(np.percentile(np.abs(float_pm - prediction), 95))}
    quantization["passed"] = bool(quantization["mean_coefficient_error"] <= .05
                                   and quantization["p95_coefficient_error"] <= .15
                                   and quantization["mean_pm_error"] <= 1
                                   and quantization["p95_pm_error"] <= 4)
    masks = {"overall": np.ones(len(target), dtype=bool), "simulation": ~epa, "epa": epa,
             "wet_season": features[:, 4] > 75}
    domains = {name: _metrics(target[mask], prediction[mask]) for name, mask in masks.items()}
    # Oracle diagnostic only: even a perfect learner cannot escape this gate's
    # coefficient range. Test targets are used here, never to select a model.
    gate_min = gated_predictions(np.full(len(target), .25, dtype=np.float32), features,
                                 correction_version=bundle.correction_version)
    gate_max = gated_predictions(np.full(len(target), 1.05, dtype=np.float32), features,
                                 correction_version=bundle.correction_version)
    oracle = np.clip(target, gate_min, gate_max)
    gate_capacity_bound = {
        "uses_test_targets": True,
        "interpretation": "Optimistic gate capacity bound; not model quality or a deployable predictor",
        "coefficient_range": [.25, 1.05],
        "domains": {name: _metrics(target[mask], oracle[mask]) for name, mask in masks.items()},
    }
    checks = {"overall_r2_ge_0.80": domains["overall"]["r2"] >= .8,
              "epa_r2_ge_0.795": domains["epa"]["r2"] >= .795,
              "epa_mae_le_3": domains["epa"]["mae"] <= 3,
              "wet_season_r2_ge_0.80": domains["wet_season"]["r2"] >= .8}
    drift = {}
    for domain in ("overall", "simulation", "epa"):
        recorded = bundle.metadata[f"metrics_{domain}_test"]
        drift[domain] = {metric: abs(domains[domain][metric] - recorded[metric]) for metric in ("r2", "mae", "rmse")}
    artifacts = {"checkpoint": artifact(bundle.checkpoint), "metadata": artifact(bundle.params),
                 "dataset": artifact(dataset), "verifier": artifact(__file__), **native.sources}
    return {"schema_version": 1, "architecture": "StandardMLPLite(8,32,16,1)",
            "correction_version": bundle.correction_version,
            "quantization": "INT8 weights; float32 activations and biases", "parameters": 833,
            "memory_bytes": {"weights": 784, "biases": 196, "normalization": 64, "scales": 12,
                             "model_constants": 1056},
            "artifacts": artifacts, "evaluation": {"raw_rows": raw_rows,
                "domain_rule": "last 3000 CSV rows are EPA; earlier rows simulation (generator convention, not independent provenance verification)",
                "path": "raw dual-PM/PM10 reconstruction -> firmware preprocessing -> native header -> "
                        + ("direct bounded correction" if bundle.correction_version == 2 else "2D gate"),
                "compiler": native.compiler},
            "domains": domains, "gate_capacity_bound": gate_capacity_bound,
            "parity": parity, "float_to_int8": quantization,
            "metadata_drift": {"absolute_errors": drift, "tolerance": 5e-5,
                               "passed": all(error <= 5e-5 for errors in drift.values() for error in errors.values())},
            "quality": {"passed": bool(all(checks.values())), "checks": {name: bool(ok) for name, ok in checks.items()}}}


def require_quality(report):
    if not report["quality"]["passed"]:
        raise ValueError("Lite release quality requirements failed: " + ", ".join(
            name for name, ok in report["quality"]["checks"].items() if not ok))


def verify_lite_release(root=ROOT, dataset=None, source_root=ROOT):
    root = Path(root)
    bundle = load_lite_bundle(*(root / p for p in RELEASE_FILES))
    with tempfile.TemporaryDirectory(prefix="aq-lite-verify-") as directory:
        native = build_native(bundle.header, directory, source_root)
        try:
            report = evaluate_release(bundle, native, dataset or root / TEST_DATA)
        finally:
            native.close()
    for gate in ("parity", "float_to_int8", "metadata_drift"):
        if not report[gate]["passed"]:
            raise ValueError(f"Lite release {gate} verification failed: {report[gate]}")
    return report


def write_report(path, report):
    """Atomic replacement of a single report, with no fabricated default metrics."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=path.name + ".", suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(report, handle, indent=2, ensure_ascii=False, allow_nan=False)
            handle.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def publish_lite_release(stage_root, destination_root=ROOT):
    """Verify a frozen staging copy before replacing any deployment file.

    Each file replacement is atomic and ordinary exceptions roll back the set.
    Multi-file publication is not power-loss atomic; the manifest is written last
    so a consumer/reviewer can detect an incomplete release by checking hashes.
    """
    stage_root, destination_root = Path(stage_root), Path(destination_root)
    with tempfile.TemporaryDirectory(prefix="aq-lite-publish-") as scratch:
        frozen = Path(scratch)
        for relative in (*RELEASE_FILES, TEST_DATA):
            target = frozen / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(stage_root / relative, target)
        report = verify_lite_release(frozen, source_root=destination_root)
        require_quality(report)
        paths = list(RELEASE_FILES) + [Path("mlops/models/lite_release_report.json")]
        for entry in report["artifacts"].values():
            path = Path(entry["path"])
            if path.is_relative_to(frozen):
                entry["path"] = _display_path(destination_root / path.relative_to(frozen))
        write_report(frozen / paths[-1], report)
        backups = {relative: (destination_root / relative).read_bytes()
                   if (destination_root / relative).exists() else None for relative in paths}
        replaced = []
        try:
            for relative in paths:
                target = destination_root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as handle:
                    handle.write((frozen / relative).read_bytes())
                    temporary = Path(handle.name)
                try:
                    os.replace(temporary, target)
                    replaced.append(relative)
                finally:
                    temporary.unlink(missing_ok=True)
        except BaseException:
            for relative in reversed(replaced):
                target = destination_root / relative
                if backups[relative] is None:
                    target.unlink(missing_ok=True)
                else:
                    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as handle:
                        handle.write(backups[relative])
                        temporary = Path(handle.name)
                    os.replace(temporary, target)
            raise
    return report


def train_staged_lite(root=ROOT):
    """Run the unchanged trainer only in a scratch project, then gate publication."""
    root = Path(root)
    with tempfile.TemporaryDirectory(prefix="aq-lite-train-") as directory:
        stage = Path(directory)
        inputs = (Path("mlops/scripts/train_and_quantize_standard_mlp_lite.py"),
                  Path("mlops/scripts/collocation_lineage.py"),
                  Path("mlops/data/real_collocation_hourly.csv"),
                  Path("mlops/data/multisensor_training_set.csv"), TEST_DATA)
        for relative in inputs:
            target = stage / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / relative, target)
        (stage / "mlops/models").mkdir(parents=True, exist_ok=True)
        (stage / "esp/include").mkdir(parents=True, exist_ok=True)
        subprocess.run([sys.executable, "-B", str(stage / inputs[0])], cwd=stage, check=True)
        return publish_lite_release(stage, root)


def central_artifact_report(root=ROOT):
    """Probe .pt/.onnx compatibility, explicitly separate from dataset quality.

    The legacy runtime class names are retained in pi; none of their constructors
    below creates an engine, starts training, or writes a checkpoint.
    """
    import inspect
    import onnxruntime as ort
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from pi.forecasting_engine import DilatedTCNBiGRUForecaster
    from pi.anomaly_engine import MultiStationDeepAutoencoder
    from pi.unified_model import HierarchicalCentralAI
    from pi.single_station_model import SingleStationForecasterNet
    from mlops.scripts.calibrate_prediction_intervals import normalizer_sha256

    root = Path(root)
    specifications = (
        ("M2_Forecaster_Pi5", "central_forecaster", DilatedTCNBiGRUForecaster,
         (24, 14), ("feat_min", "feat_max")),
        ("M3_Autoencoder_Pi5", "central_autoencoder", MultiStationDeepAutoencoder,
         (48,), ("min_48", "max_48")),
        ("V5_Hierarchical_Central_AI", "central_unified_ai", HierarchicalCentralAI,
         (24, 16), ("feat_min", "feat_max")),
        ("SingleStation_Forecaster_Pi5", "single_station_forecaster", SingleStationForecasterNet,
         (24, 9), ("feat_min", "feat_max")),
    )
    result = {}
    rng = np.random.default_rng(20261130)
    for name, stem, constructor, shape, bounds_keys in specifications:
        base = root / "mlops/models" / stem
        checkpoint, onnx, params = (base.with_suffix(".pt"), base.with_suffix(".onnx"),
                                    base.with_name(stem + "_params.json"))
        meta = json.loads(params.read_text(encoding="utf-8"))
        bounds = [np.asarray(meta[key], dtype=np.float32) for key in bounds_keys]
        if any(value.shape != (shape[-1],) or not np.isfinite(value).all() for value in bounds):
            raise ValueError(f"invalid central scaler shape or nonfinite value: {stem}")
        if np.any(bounds[1] < bounds[0]):
            raise ValueError(f"invalid central scaler range: {stem}")
        with torch.random.fork_rng():
            model = constructor()
        state = torch.load(checkpoint, map_location="cpu", weights_only=True)
        if not all(torch.isfinite(value).all() for value in state.values()):
            raise ValueError(f"nonfinite checkpoint: {stem}")
        model.load_state_dict(state, strict=True)
        model.eval()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        session = ort.InferenceSession(str(onnx), sess_options=options, providers=["CPUExecutionProvider"])
        inputs = session.get_inputs()
        if len(inputs) != 1 or inputs[0].type != "tensor(float)":
            raise ValueError(f"unexpected ONNX input contract: {stem}")
        if list(inputs[0].shape[1:]) != list(shape):
            raise ValueError(f"ONNX input shape mismatch: {stem}")
        errors = {}
        for batch in (1, 3):
            data = rng.uniform(0, 1, size=(batch, *shape)).astype(np.float32)
            with torch.no_grad():
                expected = model(torch.from_numpy(data))
            expected = expected if isinstance(expected, tuple) else (expected,)
            outputs = session.run(None, {inputs[0].name: data})
            if len(outputs) != len(expected):
                raise ValueError(f"ONNX output count mismatch: {stem}")
            for output_info, reference, actual in zip(session.get_outputs(), expected, outputs):
                if actual.shape != tuple(reference.shape) or not np.isfinite(actual).all():
                    raise ValueError(f"ONNX output shape/nonfinite mismatch: {stem}")
                delta = float(np.max(np.abs(reference.numpy() - actual)))
                errors[output_info.name] = max(errors.get(output_info.name, 0.0), delta)
        if any(delta > 1e-4 for delta in errors.values()):
            raise ValueError(f"checkpoint/ONNX parity failed: {stem}: {errors}")
        artifact_set = {"checkpoint": artifact(checkpoint), "onnx": artifact(onnx),
                        "metadata": artifact(params), "runtime_source": artifact(inspect.getfile(constructor))}
        binding = None
        if stem == "single_station_forecaster":
            sidecar = base.with_name(stem + "_interval_calibration.json")
            sidecar_payload = json.loads(sidecar.read_text(encoding="utf-8"))
            calibration = sidecar_payload.get("interval_calibration", {})
            active_model_hash = artifact(checkpoint)["sha256"]
            active_normalizer_hash = normalizer_sha256(meta["feat_min"], meta["feat_max"])
            if meta.get("model_sha256") != active_model_hash:
                raise ValueError("single-station metadata does not match active checkpoint")
            if meta.get("normalizer_sha256") != active_normalizer_hash:
                raise ValueError("single-station metadata does not match active normalizer")
            if calibration.get("model_sha256") != active_model_hash:
                raise ValueError("single-station calibration does not match active checkpoint")
            if calibration.get("normalizer_sha256") != active_normalizer_hash:
                raise ValueError("single-station calibration does not match active normalizer")
            artifact_set["interval_calibration"] = artifact(sidecar)
            binding = {"passed": True, "model_sha256": active_model_hash,
                       "normalizer_sha256": active_normalizer_hash}
        result[name] = {
            "runtime_class": constructor.__name__,
            "input_shape": list(shape),
            "parameter_count": sum(parameter.numel() for parameter in model.parameters()),
            "artifacts": artifact_set,
            **({"interval_calibration_binding": binding} if binding is not None else {}),
            "checkpoint_onnx_parity": {"passed": True, "batches": [1, 3], "atol": 1e-4,
                                       "max_absolute_errors": errors},
            "evaluation_status": "metadata reported; dataset quality not re-evaluated",
            "training_status": "existing checkpoint; historical training not attested",
            "reported_training_metrics": {key: meta[key] for key in (
                "metrics", "best_val_loss", "baseline_mse_mean", "baseline_mse_std") if key in meta},
            "metrics_binding": "metadata hash recorded; historical quality metrics not independently reproduced",
        }
        receipt = read_retraining_receipt(root, stem, result[name]["artifacts"])
        if receipt is not None:
            result[name]["training_status"] = "retrained; artifact-bound execution receipt verified"
            result[name]["retraining_receipt"] = receipt
            result[name]["metrics_binding"] = "reserved-fold evaluation and execution report hash-bound; quality not recomputed by this inventory"
        if stem == "central_autoencoder":
            dataset = root / "mlops/data/hanoi_thanhxuan_multistation_real.csv"
            if dataset.exists():
                from mlops.scripts.train_central_autoencoder import prepare_48d_multistation_dataset
                data = prepare_48d_multistation_dataset(
                    str(dataset), return_metadata=True, holdout_fraction=.1)
                quality = data[4]["dataset_quality"]
                result[name]["current_training_data_check"] = {
                    "dataset": artifact(dataset), "quality": quality,
                    "eight_distinct_series_requirement_met": bool(
                        quality["station_count"] == 8 and quality["passed"]),
                    "field_measurement_provenance": "not verified; distinct series alone are insufficient",
                    "historical_receipt_scope": "execution/artifact binding remains valid; not an independent-station acceptance",
                }
            else:
                result[name]["current_training_data_check"] = {
                    "eight_distinct_series_requirement_met": False,
                    "status": "not_checked_source_csv_missing",
                }
    return result


def read_retraining_receipt(root, stem, current_artifacts):
    """A stale run receipt must never be attached to different model weights."""
    root = Path(root).resolve()
    path = root / "mlops/models" / f"{stem}_retraining_receipt.json"
    if not path.exists():
        return None
    receipt = json.loads(path.read_text(encoding="utf-8"))
    if receipt.get("schema_version") != 1 or receipt.get("model_id") != stem:
        raise ValueError("Invalid retraining receipt identity")
    entries = receipt["published_artifacts"]
    recorded = {Path(entry["path"]).name: entry["sha256"] for entry in entries}
    for key in ("checkpoint", "onnx", "metadata"):
        entry = current_artifacts[key]
        if recorded.get(Path(entry["path"]).name) != entry["sha256"]:
            raise ValueError("Retraining receipt does not match active artifacts")
    for entry in [*entries, receipt["evaluation_report"]]:
        recorded_path = Path(entry["path"])
        recorded_path = recorded_path.resolve() if recorded_path.is_absolute() else (root / recorded_path).resolve()
        if not recorded_path.is_relative_to(root) or artifact(recorded_path)["sha256"] != entry["sha256"]:
            raise ValueError("Retraining receipt evidence changed or escapes repository")
    return receipt


def system_artifact_report(root=ROOT, lite_report=None):
    """Generate a fresh inventory, without guessed metrics or a trained flag."""
    from datetime import datetime, timezone
    return {"schema_version": 2, "generated_at": datetime.now(timezone.utc).isoformat(),
            "report_kind": "artifact verification (not a training run)",
            "models": {"M1_Edge_TinyML_ESP32S3": lite_report or verify_lite_release(root),
                       **central_artifact_report(root)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--require-quality", action="store_true")
    parser.add_argument("--all-models", action="store_true", help="include sampled .pt/ONNX parity and reported central metadata")
    args = parser.parse_args()
    report = verify_lite_release(args.root)
    output = system_artifact_report(args.root, report) if args.all_models else report
    if args.report:
        write_report(args.report, output)
    print(json.dumps(output, indent=2, allow_nan=False))
    if args.require_quality:
        require_quality(report)


if __name__ == "__main__":
    main()
