"""Reproducible candidate training with held-out evaluation and guarded releases.

Nothing writes an active checkpoint until its complete candidate group passes.
The existing CSVs have historical use: a holdout reserved for this run is not
claimed to be newly collected, untouched field data.
"""

from __future__ import annotations

import argparse
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
import torch

from mlops.scripts.artifact_release import (
    RELEASE_FILES, TEST_DATA, artifact, build_native, load_lite_bundle,
    publish_lite_release, require_quality, verify_lite_release, write_report,
)

SPLIT_LIMITATION = (
    "Test reserved before this training run and opened after checkpoint freeze. "
    "These source CSVs and historical test periods were used by earlier project "
    "experiments; this is not a newly collected independent field test."
)


def seed_everything(seed=42):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.set_num_threads(2)


def source_provenance(names):
    return [artifact(ROOT / "mlops/data" / name) for name in names]


def freeze_run_sources(name, destination):
    files = {
        "m1": ["mlops/scripts/train_and_quantize_standard_mlp_lite.py", "mlops/scripts/collocation_lineage.py", "esp/src/tinyml_edge_engine.cpp", "esp/include/tinyml_edge_engine.h"],
        "m3": ["mlops/scripts/train_central_autoencoder.py", "mlops/scripts/station_sources.py", "pi/anomaly_engine.py"],
        "m2": ["mlops/scripts/train_central_forecaster.py", "pi/forecasting_engine.py", "mlops/scripts/calibrate_prediction_intervals.py"],
        "v5": ["mlops/scripts/train_unified_central_ai.py", "pi/unified_model.py", "mlops/scripts/calibrate_prediction_intervals.py"],
    }[name] + ["mlops/scripts/retrain_verified_models.py", "mlops/scripts/artifact_release.py"]
    records = []
    for relative in files:
        target = destination / "source-snapshot" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, target)
        records.append({"original_path": relative, **artifact(target)})
    return records


def write_training_receipt(stem, evaluation_path, report):
    if report.get("published") is not True or not all(report.get("checks", {}).values()):
        raise ValueError("Only a published checked run can receive a training receipt")
    entries = report.get("published_artifacts", [])
    expected = {f"{stem}{suffix}" for suffix in (".pt", ".onnx", "_params.json")}
    if not expected.issubset({Path(entry["path"]).name for entry in entries}):
        raise ValueError("Training receipt requires all checkpoint, ONNX and metadata hashes")
    for entry in entries:
        path = Path(entry["path"])
        path = path if path.is_absolute() else ROOT / path
        if artifact(path)["sha256"] != entry["sha256"]:
            raise ValueError("Cannot attest changed published artifacts")
    receipt = {"schema_version": 1, "model_id": stem, "evaluation_report": artifact(evaluation_path),
               "published_artifacts": entries, "test_independence": SPLIT_LIMITATION}
    write_report(ROOT / "mlops/models" / f"{stem}_retraining_receipt.json", receipt)
    return receipt


def run_m1(destination, epochs=60):
    """Preserve even a rejected candidate so failures are inspectable."""
    for relative in (Path("mlops/scripts/train_and_quantize_standard_mlp_lite.py"),
                     Path("mlops/scripts/collocation_lineage.py"),
                     Path("mlops/data/real_collocation_hourly.csv"),
                     Path("mlops/data/multisensor_training_set.csv"), TEST_DATA):
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, target)
    for relative in RELEASE_FILES:
        (destination / relative).parent.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, "-u", "-c",
               "import torch,runpy;torch.set_num_threads(2);"
               "m=runpy.run_path('mlops/scripts/train_and_quantize_standard_mlp_lite.py');"
               f"m['main'](correction_version=2,max_epochs={int(epochs)})"]
    subprocess.run(command, cwd=destination, check=True, stdout=sys.stdout, stderr=sys.stderr)
    report = verify_lite_release(destination, source_root=ROOT)
    report["test_independence"] = SPLIT_LIMITATION
    report["training_sources"] = source_provenance(["multisensor_training_set.csv", "real_collocation_hourly.csv"])
    report["data_provenance"] = json.loads((destination / RELEASE_FILES[1]).read_text(encoding="utf-8"))["data_provenance"]
    report["lineage_artifact"] = artifact(destination / "mlops/models/epa_training_lineage.json")
    report["candidate_artifacts"] = [artifact(destination / p) for p in RELEASE_FILES]
    try:
        require_quality(report)
    except ValueError as error:
        report.update(published=False, release_decision="rejected", reason=str(error))
    else:
        publish_lite_release(destination, ROOT)
        report.update(published=True, release_decision="published")
    return report


def prediction_batches(model, inputs, batch_size=256):
    model.eval()
    outputs = []
    with torch.inference_mode():
        for start in range(0, len(inputs), batch_size):
            output = model(torch.from_numpy(inputs[start:start + batch_size]))
            if isinstance(output, tuple):
                output = output[0]
            outputs.append(output.numpy())
    result = np.concatenate(outputs)
    if not np.isfinite(result).all():
        raise ValueError("Nonfinite candidate output")
    return result


def regression_metrics(truth, prediction):
    truth, prediction = np.asarray(truth, np.float64), np.asarray(prediction, np.float64)
    if truth.shape != prediction.shape or not len(truth) or not np.isfinite(prediction).all():
        raise ValueError("Invalid evaluation shapes or outputs")
    errors = prediction - truth
    return {"r2": float(1 - np.sum(errors ** 2) / max(np.sum((truth - truth.mean()) ** 2), 1e-12)),
            "mae": float(np.mean(np.abs(errors))), "rmse": float(np.sqrt(np.mean(errors ** 2)))}


def forecast_metrics(truth, prediction):
    return {"all_24_horizons": regression_metrics(truth, prediction),
            **{f"+{h}h": regression_metrics(truth[:, h - 1], prediction[:, h - 1]) for h in (1, 6, 24)}}


def check_onnx(model, path, inputs):
    import onnxruntime as ort
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    session = ort.InferenceSession(str(path), sess_options=options, providers=["CPUExecutionProvider"])
    max_errors = {}
    for count in (1, 3):
        data = np.asarray(inputs[:count], np.float32)
        with torch.inference_mode():
            expected = model(torch.from_numpy(data))
        expected = expected if isinstance(expected, tuple) else (expected,)
        actual = session.run(None, {session.get_inputs()[0].name: data})
        if len(expected) != len(actual):
            raise ValueError("ONNX output count mismatch")
        for i, (ref, observed) in enumerate(zip(expected, actual)):
            if tuple(ref.shape) != observed.shape or not np.isfinite(observed).all():
                raise ValueError("ONNX shape or finite-output contract violated")
            error = float(np.max(np.abs(ref.numpy() - observed)))
            max_errors[str(i)] = max(max_errors.get(str(i), 0), error)
    if any(error > 1e-4 for error in max_errors.values()):
        raise ValueError(f"ONNX parity failure: {max_errors}")
    return {"passed": True, "batches": [1, 3], "max_absolute_errors": max_errors, "atol": 1e-4}


def publish_group(source, paths, backup, *, checks):
    """Replace a verified artifact group, rolling back ordinary write failures."""
    if not checks or not all(value is True for value in checks.values()):
        raise ValueError("Cannot publish a candidate with failed or absent release checks")
    backup.mkdir(parents=True, exist_ok=False)
    previous, replaced = {}, []
    frozen = {name: (source / name).read_bytes() for name in paths}
    for name in paths:
        target = ROOT / "mlops/models" / name
        previous[name] = target.read_bytes() if target.exists() else None
        if previous[name] is not None:
            (backup / name).write_bytes(previous[name])
    try:
        for name in paths:
            target = ROOT / "mlops/models" / name
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as handle:
                temporary = Path(handle.name)
                handle.write(frozen[name])
            try:
                os.replace(temporary, target)
                replaced.append(name)
            finally:
                temporary.unlink(missing_ok=True)
        for name in paths:
            if (ROOT / "mlops/models" / name).read_bytes() != frozen[name]:
                raise ValueError(f"Published artifact read-back mismatch: {name}")
    except BaseException:
        for name in reversed(replaced):
            target = ROOT / "mlops/models" / name
            if previous[name] is None:
                target.unlink(missing_ok=True)
            else:
                target.write_bytes(previous[name])
        raise
    return [artifact(ROOT / "mlops/models" / name) for name in paths]


def run_m3(destination, epochs=60, *, csv_path=None):
    from mlops.scripts.train_central_autoencoder import (
        prepare_48d_multistation_dataset, train_autoencoder, require_multistation_quality,
        multistation_data_quality,
    )
    from pi.anomaly_engine import MultiStationDeepAutoencoder

    source = Path(csv_path) if csv_path is not None else ROOT / "mlops/data/hanoi_thanhxuan_multistation_real.csv"
    kwargs = {"csv_path": str(source)} if csv_path is not None else {}
    data = prepare_48d_multistation_dataset(**kwargs, return_metadata=True, holdout_fraction=.1)
    source_files = [artifact(source)]
    manifest_path = source.with_suffix('.manifest.json')
    if manifest_path.exists():
        source_files.append(artifact(manifest_path))
    train, selection, lo, hi, provenance, test = data
    quality = multistation_data_quality(train * np.maximum(hi - lo, 1e-6) + lo)
    provenance = {**provenance, "dataset_quality": quality}
    try:
        require_multistation_quality(quality)
    except ValueError as error:
        return {"published": False, "release_decision": "rejected", "reason": str(error),
                "data_provenance": provenance, "checks": {"distinct_station_data": False},
                "fold_counts": {"train": len(train), "selection": len(selection), "test": len(test)},
                "test_independence": SPLIT_LIMITATION,
                "sources": source_files,
                "optimizer_started": False}
    stem = "central_autoencoder"
    model, meta = train_autoencoder(
        epochs=epochs, batch_size=64, prepared_data=data[:5],
        save_pt=str(destination / f"{stem}.pt"), save_onnx=str(destination / f"{stem}.onnx"),
        save_params=str(destination / f"{stem}_params.json"),
    )
    scale = np.maximum(hi - lo, 1e-6)
    raw_test = test * scale + lo
    # Fault injection is a robustness probe, not labeled real-world anomalies.
    faulty_raw = raw_test.copy()
    station = np.arange(len(test)) % 8
    faulty_raw[np.arange(len(test)), station * 6] += 100
    faulty = (faulty_raw - lo) / scale

    def measure(candidate, candidate_meta):
        low = np.asarray(candidate_meta["min_48"], np.float32)
        high = np.asarray(candidate_meta["max_48"], np.float32)
        denom = np.maximum(high - low, 1e-6)
        result = {}
        scores = []
        for label, raw in (("clean", raw_test), ("synthetic_pm_fault", faulty_raw)):
            inputs = np.clip((raw - low) / denom, -10, 10).astype(np.float32)
            reconstruction = prediction_batches(candidate, inputs)
            recovered = reconstruction * denom + low
            normalized_error = (raw - recovered) / scale
            result[label] = {"normalized_mse": float(np.mean(normalized_error ** 2)),
                             "physical_pm25_mae": float(np.mean(np.abs(raw[:, ::6] - recovered[:, ::6])))}
            scores.append(np.mean(normalized_error ** 2, axis=1))
        # Rank-based AUROC, computed directly with half credit for equal scores.
        result["synthetic_fault_auroc"] = float(np.mean(
            (scores[1][:, None] > scores[0][None, :]) + .5 * (scores[1][:, None] == scores[0][None, :])))
        return result

    baseline_meta = json.loads((ROOT / "mlops/models" / f"{stem}_params.json").read_text(encoding="utf-8"))
    baseline = MultiStationDeepAutoencoder()
    baseline.load_state_dict(torch.load(ROOT / "mlops/models" / f"{stem}.pt", map_location="cpu", weights_only=True))
    baseline.eval()
    baseline_metrics, candidate_metrics = measure(baseline, baseline_meta), measure(model, meta)
    parity = check_onnx(model, destination / f"{stem}.onnx", np.clip(test, -10, 10))
    checks = {"checkpoint_onnx_parity": parity["passed"],
              "clean_test_mse_not_worse": candidate_metrics["clean"]["normalized_mse"] <= baseline_metrics["clean"]["normalized_mse"],
              "synthetic_fault_auroc_not_worse": candidate_metrics["synthetic_fault_auroc"] >= baseline_metrics["synthetic_fault_auroc"]}
    report = {"test_independence": SPLIT_LIMITATION, "data_provenance": provenance,
              "sources": source_files,
              "fold_counts": {"train": len(train), "selection": len(selection), "test": len(test)},
              "baseline_test": baseline_metrics, "candidate_test": candidate_metrics,
              "anomaly_evaluation_scope": "synthetic +100 ug/m3 PM2.5 faults only; no labeled field-anomaly acceptance",
              "onnx_parity": parity, "checks": {k: bool(v) for k, v in checks.items()},
              "candidate_artifacts": [artifact(destination / f"{stem}{suffix}") for suffix in (".pt", ".onnx", "_params.json")]}
    # Record the frozen-run evaluation in the metadata being released.
    meta["retraining_evaluation"] = {key: value for key, value in report.items() if key != "candidate_artifacts"}
    write_report(destination / f"{stem}_params.json", meta)
    report["candidate_artifacts"] = [artifact(destination / f"{stem}{suffix}") for suffix in (".pt", ".onnx", "_params.json")]
    report["published"] = all(checks.values())
    report["release_decision"] = "published" if report["published"] else "rejected"
    if report["published"]:
        report["published_artifacts"] = publish_group(
            destination, [f"{stem}{suffix}" for suffix in (".pt", ".onnx", "_params.json")],
            destination / "previous-deployment", checks=report["checks"])
    return report


def _forecast_prediction(model, X, source_min, source_max, meta, postprocessing):
    from mlops.scripts.calibrate_prediction_intervals import postprocess_pm25
    lo, hi = (np.asarray(meta[key], np.float32) for key in ("feat_min", "feat_max"))
    raw_X = X * np.maximum(source_max - source_min, 1e-6) + source_min
    inputs = (raw_X - lo) / np.maximum(hi - lo, 1e-6)
    if postprocessing == "anchored_smooth_v1":
        inputs = np.clip(inputs, -3, 3)
    else:
        inputs[:, :, 1:] = np.clip(inputs[:, :, 1:], 0, 1)
        inputs[:, :, 0] = np.clip(inputs[:, :, 0], 0, 2.5)
    output = prediction_batches(model, inputs.astype(np.float32))
    pm = output[:, :, 0] * float(hi[0] - lo[0]) + float(lo[0])
    return postprocess_pm25(pm, raw_X[:, -1, 0], postprocessing)


def run_forecast(name, destination, epochs=25):
    from mlops.scripts.calibrate_prediction_intervals import postprocess_pm25
    if name == "m2":
        from mlops.scripts.train_central_forecaster import prepare_time_series_data, train_forecaster
        from pi.forecasting_engine import DilatedTCNBiGRUForecaster
        stem, postprocessing = "central_forecaster", "forecaster_raw_v1"
        data = prepare_time_series_data(include_calibration=True, holdout_fraction=.1)
        prepared, X_test, Y_test = data[:8], *data[8:]
        lo, hi = data[4:6]
        counts = {key: len(data[index]) for key, index in (("train", 0), ("selection", 2), ("calibration", 6), ("test", 8))}
        sources = ["hanoi_hourly_aqi_weather.csv"]
        constructor, trainer = DilatedTCNBiGRUForecaster, train_forecaster
    elif name == "v5":
        from mlops.scripts.train_unified_central_ai import load_all_stations_chronological, create_leak_free_datasets, train_unified_ai
        from pi.unified_model import HierarchicalCentralAI
        stem, postprocessing = "central_unified_ai", "anchored_smooth_v1"
        data = create_leak_free_datasets(load_all_stations_chronological(), include_calibration=True, holdout_fraction=.1)
        prepared, X_test, Y_test = data[:11], data[11], data[12]
        lo, hi = data[6:8]
        counts = {key: len(data[index]) for key, index in (("train", 0), ("selection", 3), ("calibration", 8), ("test", 11))}
        sources = ["massive_training_set_recent_200k.csv", "hanoi_hourly_aqi_weather.csv", "hanoi_regional_5yr_continuous.csv"]
        constructor, trainer = HierarchicalCentralAI, train_unified_ai
    else:
        raise ValueError(f"Unknown forecast model: {name}")
    provenance = {"split": "chronological_calibration_before_reserved_test", "gap_hours": 48,
                  "holdout_fraction": .1, "fold_counts": counts,
                  "checkpoint_selection_used_this_validation_fold": False,
                  "source_files": source_provenance(sources), "test_independence": SPLIT_LIMITATION,
                  "gas_inputs": "CO/NO2-derived proxies or documented legacy defaults; not measured CO2/VOC",
                  "cross_station_scope": "station-wise chronological splits; not a common global-date holdout"}
    kwargs = {"epochs": epochs, "batch_size": 256, "prepared_data": prepared,
              "save_pt": str(destination / f"{stem}.pt"), "save_onnx": str(destination / f"{stem}.onnx"),
              "save_params": str(destination / f"{stem}_params.json"), "calibration_provenance": provenance}
    if name == "v5":
        kwargs.update(log_csv=str(destination / "training_history.csv"), plot_path=str(destination / "training_curves.png"))
    model, meta = trainer(**kwargs) if name == "m2" else (None, None)
    if name == "v5":
        trainer(**kwargs)
        model = constructor()
        model.load_state_dict(torch.load(destination / f"{stem}.pt", map_location="cpu", weights_only=True))
        model.eval()
        meta = json.loads((destination / f"{stem}_params.json").read_text(encoding="utf-8"))
    truth = Y_test[:, :, 0] * float(hi[0] - lo[0]) + float(lo[0])
    baseline_meta = json.loads((ROOT / "mlops/models" / f"{stem}_params.json").read_text(encoding="utf-8"))
    baseline = constructor()
    baseline.load_state_dict(torch.load(ROOT / "mlops/models" / f"{stem}.pt", map_location="cpu", weights_only=True))
    baseline.eval()
    candidate = _forecast_prediction(model, X_test, lo, hi, meta, postprocessing)
    existing = _forecast_prediction(baseline, X_test, lo, hi, baseline_meta, postprocessing)
    current = X_test[:, -1, 0] * float(hi[0] - lo[0]) + float(lo[0])
    persistence = np.repeat(current[:, None], 24, axis=1)
    candidate_metrics, baseline_metrics = forecast_metrics(truth, candidate), forecast_metrics(truth, existing)
    runtime_inputs = np.clip(X_test, -3, 3) if name == "v5" else X_test.copy()
    if name == "m2":
        runtime_inputs[:, :, 1:] = np.clip(runtime_inputs[:, :, 1:], 0, 1)
        runtime_inputs[:, :, 0] = np.clip(runtime_inputs[:, :, 0], 0, 2.5)
    parity = check_onnx(model, destination / f"{stem}.onnx", runtime_inputs)
    calibration = meta["interval_calibration"]
    lower = np.maximum(0, candidate + np.asarray(calibration["residual_q10"]))
    upper = np.maximum(0, candidate + np.asarray(calibration["residual_q90"]))
    coverage = (truth >= lower) & (truth <= upper)
    checks = {"checkpoint_onnx_parity": True,
              "all_horizon_test_rmse_not_worse": candidate_metrics["all_24_horizons"]["rmse"] <= baseline_metrics["all_24_horizons"]["rmse"],
              "24h_test_rmse_not_worse": candidate_metrics["+24h"]["rmse"] <= baseline_metrics["+24h"]["rmse"],
              "short_horizon_r2_ge_0_65": candidate_metrics["+1h"]["r2"] >= .65,
              "all_horizon_r2_positive": candidate_metrics["all_24_horizons"]["r2"] > 0,
              "beats_persistence_all_horizons": candidate_metrics["all_24_horizons"]["rmse"] <= forecast_metrics(truth, persistence)["all_24_horizons"]["rmse"]}
    report = {"test_independence": SPLIT_LIMITATION, "provenance": provenance, "fold_counts": counts,
              "candidate_test": candidate_metrics, "baseline_test": baseline_metrics,
              "persistence_test": forecast_metrics(truth, persistence), "onnx_parity": parity,
              "interval_test_coverage": float(coverage.mean()), "interval_test_coverage_by_horizon": coverage.mean(axis=0).tolist(),
              "checks": {k: bool(v) for k, v in checks.items()}}
    meta["retraining_evaluation"] = dict(report)
    write_report(destination / f"{stem}_params.json", meta)
    write_report(destination / f"{stem}_interval_calibration.json", {"interval_calibration": calibration})
    paths = [f"{stem}{suffix}" for suffix in (".pt", ".onnx", "_params.json", "_interval_calibration.json")]
    if (destination / f"{stem}_metrics.json").exists():
        paths.append(f"{stem}_metrics.json")
    report["candidate_artifacts"] = [artifact(destination / path) for path in paths]
    report["published"] = all(checks.values())
    report["release_decision"] = "published" if report["published"] else "rejected"
    if report["published"]:
        report["published_artifacts"] = publish_group(destination, paths, destination / "previous-deployment", checks=report["checks"])
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", nargs="+", choices=["m1", "m3", "m2", "v5"], default=["m1", "m2", "v5"],
                        help='Eight-station m3 research is disabled by default; select m3 explicitly to evaluate it')
    parser.add_argument("--output", type=Path, default=ROOT / "mlops/runs" /
                        (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-verified-retraining"))
    parser.add_argument("--m1-epochs", type=int, default=60)
    parser.add_argument("--m3-epochs", type=int, default=60)
    parser.add_argument("--m3-data", type=Path, help="Accepted measured-station CSV (hash-bound manifest is read if present)")
    parser.add_argument("--m2-epochs", type=int, default=25)
    parser.add_argument("--v5-epochs", type=int, default=25)
    args = parser.parse_args()
    os.chdir(ROOT)
    if any(value < 1 for value in (args.m1_epochs, args.m3_epochs, args.m2_epochs, args.v5_epochs)):
        parser.error("Epoch budgets must be positive")
    destination = args.output.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    results = {}
    for name in args.models:
        target = destination / name
        target.mkdir(parents=True, exist_ok=False)
        sources = freeze_run_sources(name, target)
        started = time.perf_counter()
        print(f"Training {name}; log: {target / 'training.log'}", flush=True)
        seed_everything()
        with (target / "training.log").open("w", encoding="utf-8", buffering=1) as log:
            try:
                with redirect_stdout(log), redirect_stderr(log):
                    if name == "m1":
                        result = run_m1(target, args.m1_epochs)
                    elif name == "m3":
                        result = (run_m3(target, args.m3_epochs, csv_path=args.m3_data)
                                  if args.m3_data is not None else run_m3(target, args.m3_epochs))
                    else:
                        result = run_forecast(name, target, getattr(args, name + "_epochs"))
            except Exception as error:
                import traceback
                traceback.print_exc(file=log)
                result = {"published": False, "release_decision": "error", "error": str(error)}
        result.update(model=name, elapsed_seconds=round(time.perf_counter() - started, 3),
                      completed_at_utc=datetime.now(timezone.utc).isoformat(), seed=42,
                      python=sys.version, torch=torch.__version__, threads=torch.get_num_threads(),
                      frozen_training_sources=sources)
        write_report(target / "evaluation.json", result)
        if result.get("published") and name != "m1":
            stem = {"m3": "central_autoencoder", "m2": "central_forecaster", "v5": "central_unified_ai"}[name]
            write_training_receipt(stem, target / "evaluation.json", result)
        results[name] = result
        print(f"{name}: {result['release_decision']} ({result['elapsed_seconds']:.1f}s)", flush=True)
    write_report(destination / ("summary-" + "-".join(args.models) + ".json"), results)
    return 1 if any(result["release_decision"] != "published" for result in results.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
