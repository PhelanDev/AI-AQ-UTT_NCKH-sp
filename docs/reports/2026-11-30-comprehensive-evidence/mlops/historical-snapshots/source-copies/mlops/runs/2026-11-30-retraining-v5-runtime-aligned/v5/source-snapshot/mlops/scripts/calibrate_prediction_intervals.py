"""Calibrate signed PM2.5 residuals without training or modifying model weights.

Run ``python -m mlops.scripts.calibrate_prediction_intervals --model all``.
Existing checkpoints used their validation folds for selection. Offline exports
disclose that history; empirical calibration coverage is not independent test
coverage. Future trainers provide a separate chronological calibration fold.
"""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalizer_sha256(feat_min, feat_max):
    """Canonical float32 min/max binding, shared with interval consumers."""
    lo, hi = np.asarray(feat_min, dtype=np.float32), np.asarray(feat_max, dtype=np.float32)
    if lo.ndim != 1 or lo.shape != hi.shape or not np.isfinite(lo).all() or not np.isfinite(hi).all():
        raise ValueError("Normalizer must contain matching finite min/max vectors")
    if np.any(hi < lo):
        raise ValueError("Normalizer maxima must not be below minima")
    canonical = json.dumps({"feat_min": lo.tolist(), "feat_max": hi.tolist()},
                           sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def postprocess_pm25(raw, current, postprocessing):
    raw = np.asarray(raw, dtype=np.float32)
    current = np.asarray(current, dtype=np.float32)
    if raw.ndim != 2 or current.shape != (len(raw),) or raw.shape[1] == 0:
        raise ValueError("Expected predictions [samples, horizons] and current [samples]")
    if not np.isfinite(raw).all() or not np.isfinite(current).all():
        raise ValueError("Predictions and current measurements must be finite")
    output = np.maximum(0.0, raw).copy()
    if postprocessing == "forecaster_raw_v1":
        return output
    if postprocessing != "anchored_smooth_v1":
        raise ValueError(f"Unknown postprocessing: {postprocessing}")
    decay = 0.65 * np.exp(-np.arange(1, raw.shape[1] + 1, dtype=np.float32) / 2.5)
    for i in range(len(output)):
        cur = max(0.0, float(current[i]))
        anchored = output[i] + (cur - float(output[i, 0])) * decay
        seq = np.concatenate([[cur], anchored])
        for _ in range(2):
            nxt = seq.copy()
            nxt[1:-1] = 0.25 * seq[:-2] + 0.5 * seq[1:-1] + 0.25 * seq[2:]
            nxt[-1] = 0.25 * seq[-2] + 0.75 * seq[-1]
            seq = nxt
        output[i] = np.maximum(0.0, seq[1:])
    return output


def build_interval_calibration(truth, prediction, *, model_sha256, model_id,
                               postprocessing, provenance=None):
    truth = np.asarray(truth, dtype=np.float64)
    prediction = np.asarray(prediction, dtype=np.float64)
    if truth.ndim != 2 or truth.shape != prediction.shape or min(truth.shape) < 1:
        raise ValueError("Calibration requires matching nonempty [samples, horizons] arrays")
    if not np.isfinite(truth).all() or not np.isfinite(prediction).all():
        raise ValueError("Calibration measurements and predictions must be finite")
    if len(model_sha256) != 64 or any(c not in "0123456789abcdef" for c in model_sha256):
        raise ValueError("model_sha256 must identify the exact checkpoint")
    if postprocessing not in ("forecaster_raw_v1", "anchored_smooth_v1"):
        raise ValueError("Unknown calibration postprocessing")
    residual = truth - prediction
    q10, q50, q90 = np.quantile(residual, [0.1, 0.5, 0.9], axis=0)
    lo = np.maximum(0.0, prediction + q10)
    hi = np.maximum(0.0, prediction + q90)
    covered = (truth >= lo) & (truth <= hi)
    return {
        "schema_version": 1,
        "target": "pm25",
        "units": "ug/m3",
        "model_id": model_id,
        "model_sha256": model_sha256,
        "postprocessing": postprocessing,
        "residual_definition": "observed_minus_prediction",
        "horizon_hours": list(range(1, truth.shape[1] + 1)),
        "residual_q10": q10.tolist(),
        "residual_q50": q50.tolist(),
        "residual_q90": q90.tolist(),
        "quantile_method": "linear",
        "sample_count": len(truth),
        "calibration_coverage_by_horizon": covered.mean(axis=0).tolist(),
        "calibration_coverage": float(covered.mean()),
        "coverage_scope": "empirical_on_calibration_fold_not_independent_test",
        "provenance": provenance or {},
    }


def calibrate_model(model, X, Y, feat_min, feat_max, *, model_path, model_id,
                    postprocessing, provenance=None, batch_size=256):
    """Infer the locked model with the runtime input clipping and PM postprocess."""
    X, Y = np.asarray(X, dtype=np.float32), np.asarray(Y, dtype=np.float32)
    if X.ndim != 3 or Y.ndim != 3 or len(X) != len(Y) or not len(X):
        raise ValueError("Calibration requires nonempty aligned sequence and target tensors")
    if not np.isfinite(X).all() or not np.isfinite(Y).all():
        raise ValueError("Calibration tensors must be finite")
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    lo, hi = np.asarray(feat_min, dtype=np.float32), np.asarray(feat_max, dtype=np.float32)
    normalizer_digest = normalizer_sha256(lo, hi)
    pm_scale = float(hi[0] - lo[0])
    if postprocessing == "anchored_smooth_v1":
        pm_scale = max(pm_scale, 1e-6)
    predictions = []
    model.eval()
    device = next(model.parameters()).device
    with torch.inference_mode():
        for start in range(0, len(X), batch_size):
            inputs = X[start:start + batch_size]
            current = inputs[:, -1, 0] * pm_scale + float(lo[0])
            if postprocessing == "anchored_smooth_v1":
                runtime_inputs = np.clip(inputs, -3.0, 3.0)
            else:
                runtime_inputs = inputs.copy()
                runtime_inputs[:, :, 1:] = np.clip(runtime_inputs[:, :, 1:], 0.0, 1.0)
                runtime_inputs[:, :, 0] = np.clip(runtime_inputs[:, :, 0], 0.0, 2.5)
            out = model(torch.from_numpy(runtime_inputs).to(device))
            if isinstance(out, tuple):
                out = out[0]
            raw_pm = out.detach().cpu().numpy()[:, :, 0] * pm_scale + float(lo[0])
            predictions.append(postprocess_pm25(raw_pm, current, postprocessing))
    truth = Y[:, :, 0] * pm_scale + float(lo[0])
    result = build_interval_calibration(
        truth, np.concatenate(predictions), model_sha256=file_sha256(model_path),
        model_id=model_id, postprocessing=postprocessing, provenance=provenance,
    )
    result["normalizer_sha256"] = normalizer_digest
    return result


def _rebase_validation(X, Y, old_min, old_max, checkpoint_meta, aqi_index):
    """Use the checkpoint's normalizer, not assumptions about regenerated data."""
    old_scale = np.maximum(old_max - old_min, 1e-6)
    lo = np.asarray(checkpoint_meta["feat_min"], dtype=np.float32)
    hi = np.asarray(checkpoint_meta["feat_max"], dtype=np.float32)
    scale = np.maximum(hi - lo, 1e-6)
    raw_X = X * old_scale + old_min
    raw_Y = Y * old_scale[[0, aqi_index]] + old_min[[0, aqi_index]]
    return ((raw_X - lo) / scale).astype(np.float32), ((raw_Y - lo[[0, aqi_index]]) / scale[[0, aqi_index]]).astype(np.float32), lo, hi


def export_existing_calibration(model_id, output_dir="mlops/models", batch_size=256):
    """Write only a new calibration sidecar; the .pt/.onnx/params stay untouched."""
    root = Path(__file__).resolve().parents[2]
    model_path = root / "mlops/models" / f"{model_id}.pt"
    params_path = root / "mlops/models" / f"{model_id}_params.json"
    meta = json.loads(params_path.read_text(encoding="utf-8"))
    if model_id == "central_forecaster":
        from mlops.scripts.train_central_forecaster import prepare_time_series_data
        from pi.forecasting_engine import DilatedTCNBiGRUForecaster
        data_file = root / "mlops/data/hanoi_hourly_aqi_weather.csv"
        _, _, X, Y, lo, hi = prepare_time_series_data(str(data_file))
        model = DilatedTCNBiGRUForecaster(in_features=14, tcn_channels=32, gru_hidden=32, out_steps=24, out_targets=2)
        sources, aqi_index, postprocessing = [data_file], 12, "forecaster_raw_v1"
    elif model_id == "central_unified_ai":
        from mlops.scripts.train_unified_central_ai import load_all_stations_chronological, create_leak_free_datasets
        from pi.unified_model import HierarchicalCentralAI
        stations = load_all_stations_chronological()
        _, _, _, X, Y, _, lo, hi = create_leak_free_datasets(stations)
        model = HierarchicalCentralAI(in_features=16, tcn_channels=32, gru_hidden=32, out_steps=24, out_targets=2)
        sources = [root / "mlops/data" / name for name in (
            "massive_training_set_recent_200k.csv", "hanoi_hourly_aqi_weather.csv", "hanoi_regional_5yr_continuous.csv")]
        aqi_index, postprocessing = 15, "anchored_smooth_v1"
    else:
        raise ValueError(f"Unknown model: {model_id}")
    X, Y, lo, hi = _rebase_validation(X, Y, lo, hi, meta, aqi_index)
    model.load_state_dict(torch.load(model_path, map_location="cpu", weights_only=True))
    provenance = {
        "split": "legacy_chronological_validation",
        "checkpoint_selection_used_this_validation_fold": True,
        "limitation": "Validation was used for historical checkpoint selection; coverage is not independent test or field coverage.",
        "preprocessing": "trainer_validation_features_with_checkpoint_normalizer",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "params_sha256": file_sha256(params_path),
        "source_files": [{"path": str(path.relative_to(root)).replace("\\", "/"),
                          "sha256": file_sha256(path)} for path in sources if path.exists()],
    }
    calibration = calibrate_model(model, X, Y, lo, hi, model_path=model_path,
                                  model_id=model_id, postprocessing=postprocessing,
                                  provenance=provenance, batch_size=batch_size)
    destination = Path(output_dir) / f"{model_id}_interval_calibration.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps({"interval_calibration": calibration}, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"{destination}: n={calibration['sample_count']}, empirical coverage={calibration['calibration_coverage']:.4f}, SHA256={calibration['model_sha256']}")
    return calibration


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=["all", "central_forecaster", "central_unified_ai"], default="all")
    parser.add_argument("--output-dir", default="mlops/models")
    parser.add_argument("--batch-size", type=int, default=256)
    args = parser.parse_args()
    torch.set_num_threads(min(4, torch.get_num_threads()))
    for name in (["central_forecaster", "central_unified_ai"] if args.model == "all" else [args.model]):
        export_existing_calibration(name, args.output_dir, args.batch_size)
