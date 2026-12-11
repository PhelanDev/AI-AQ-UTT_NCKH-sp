"""Train, calibrate, export (PT+ONNX), and holdout-benchmark the 4-channel neural forecaster."""
import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mlops.scripts.calibrate_prediction_intervals import (
    build_interval_calibration,
    file_sha256,
    normalizer_sha256,
)
from mlops.scripts.staged_artifacts import StagedArtifacts
from pi.single_station_model import (
    HANOI_TZ,
    SINGLE_STATION_CHANNELS,
    SINGLE_STATION_FEATURES,
    SingleStationForecasterNet,
    build_single_station_features,
    normalize_single_station_features,
)


def _parse_local_epoch(text: str):
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.strptime(text.strip(), fmt).replace(tzinfo=HANOI_TZ).timestamp()
        except ValueError:
            pass
    return None


def deduplicate_station_series(stations: dict):
    """Drop stations whose sorted PM2.5 series is byte-identical to an earlier station."""
    seen, kept, dropped = {}, {}, {}
    for name, (times, vals) in stations.items():
        digest = hashlib.sha256(np.asarray(vals[:, 0], dtype=np.float32).tobytes()).hexdigest()
        if digest in seen:
            dropped[name] = seen[digest]
        else:
            seen[digest] = name
            kept[name] = (times, vals)
    return kept, dropped


def split_station_chronological(times, vals, gap_hours: int = 48):
    """Chronological 65/12/10/13 split with >=gap_hours separation between every fold."""
    n = len(times)
    i1 = int(n * 0.65)
    i2 = int(n * 0.77)
    i3 = int(n * 0.87)
    g = gap_hours
    splits = {
        "train": (times[:i1], vals[:i1]),
        "val": (times[i1 + g : i2], vals[i1 + g : i2]),
        "calib": (times[i2 + g : i3], vals[i2 + g : i3]),
        "test": (times[i3 + g :], vals[i3 + g :]),
    }
    for name, (t_fold, _) in splits.items():
        if len(t_fold) < 48:
            raise ValueError(f"Fold {name} too short ({len(t_fold)} rows)")
    return splits


def load_vietnam_4ch_stations():
    raw = {}
    hanoi_csv = ROOT / "mlops" / "data" / "hanoi_hourly_aqi_weather.csv"
    if hanoi_csv.exists():
        rows = []
        with hanoi_csv.open("r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                ep = _parse_local_epoch(r.get("Local Time", ""))
                if ep is None:
                    continue
                try:
                    pm25, pm10 = float(r["PM25"]), float(r["PM10"])
                    tc, rh = float(r["Temperature"]), float(r["Relative Humidity"])
                except (KeyError, TypeError, ValueError):
                    continue
                if np.all(np.isfinite([pm25, pm10, tc, rh])):
                    rows.append((ep, pm25, pm10, tc, rh))
        rows.sort(key=lambda x: x[0])
        raw["HANOI_GROUND"] = (
            np.array([x[0] for x in rows], dtype=np.float64),
            np.array([x[1:] for x in rows], dtype=np.float32),
        )

    reg_csv = ROOT / "mlops" / "data" / "hanoi_regional_5yr_continuous.csv"
    if reg_csv.exists():
        grouped = {}
        with reg_csv.open("r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                ep = _parse_local_epoch(r.get("timestamp", ""))
                if ep is None:
                    continue
                try:
                    vals = [float(r["pm25"]), float(r["pm10"]),
                            float(r["temperature_c"]), float(r["relative_humidity"])]
                except (KeyError, TypeError, ValueError):
                    continue
                if np.all(np.isfinite(vals)):
                    grouped.setdefault(r["station_id"], []).append((ep, *vals))
        for sid, rows in grouped.items():
            rows.sort(key=lambda x: x[0])
            raw[sid] = (
                np.array([x[0] for x in rows], dtype=np.float64),
                np.array([x[1:] for x in rows], dtype=np.float32),
            )
    return deduplicate_station_series(raw)


def build_contiguous_windows(times, vals, stride: int = 1):
    """Create (X[N,24,9], Y[N,24]) only across strictly contiguous 3600s segments."""
    xs, ys = [], []
    n = len(times)
    if n < 48:
        return np.empty((0, 24, 9), dtype=np.float32), np.empty((0, 24), dtype=np.float32)
    # Build full feature array once per contiguous segment
    breaks = np.where(np.abs(np.diff(times) - 3600.0) > 1e-3)[0] + 1
    starts = np.concatenate([[0], breaks])
    ends = np.concatenate([breaks, [n]])
    for s, e in zip(starts, ends):
        if e - s < 48:
            continue
        seg_feats = build_single_station_features(vals[s:e], times[s:e])
        seg_pm = vals[s:e, 0]
        for i in range(0, (e - s) - 48 + 1, stride):
            window = seg_feats[i : i + 24].copy()
            window[0, 4] = 0.0  # Runtime treats each 24-hour context as a fresh window.
            xs.append(window)
            ys.append(seg_pm[i + 24 : i + 48])
    if not xs:
        return np.empty((0, 24, 9), dtype=np.float32), np.empty((0, 24), dtype=np.float32)
    return np.asarray(xs, dtype=np.float32), np.asarray(ys, dtype=np.float32)


def _damped_holt_forecast(pm_24: np.ndarray) -> np.ndarray:
    """Match the previous statistical baseline for apples-to-apples holdout comparison."""
    candidates = []
    for alpha in (0.3, 0.6, 0.9):
        for beta in (0.05, 0.2):
            phi, level, trend, errs = 0.9, float(pm_24[0]), 0.0, []
            for idx, val in enumerate(pm_24[1:], start=1):
                pred = level + phi * trend
                if idx >= 12:
                    errs.append((float(val) - pred) ** 2)
                old = level
                level = alpha * float(val) + (1.0 - alpha) * pred
                trend = beta * (level - old) + (1.0 - beta) * phi * trend
            candidates.append((float(np.mean(errs)), trend))
    trend = min(candidates, key=lambda item: item[0])[1]
    damped = np.cumsum(0.9 ** np.arange(1, 25, dtype=np.float64))
    return np.clip(float(pm_24[-1]) + trend * damped, 0.0, 65535.0)


def _horizon_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    def r2(a, b):
        ss_res = float(np.sum((a - b) ** 2))
        ss_tot = float(np.sum((a - np.mean(a)) ** 2))
        return 1.0 - ss_res / max(ss_tot, 1e-12)

    horizons = (1, 3, 6, 12, 24)
    return {
        "mae_overall": float(np.mean(np.abs(y_true - y_pred))),
        "rmse_overall": float(np.sqrt(np.mean((y_true - y_pred) ** 2))),
        "r2_overall": r2(y_true.ravel(), y_pred.ravel()),
        "mae_horizons": {f"+{h}h": float(np.mean(np.abs(y_true[:, h - 1] - y_pred[:, h - 1]))) for h in horizons},
        "r2_horizons": {f"+{h}h": r2(y_true[:, h - 1], y_pred[:, h - 1]) for h in horizons},
    }


def split_pooled_stations_chronological(stations, gap_hours: int = 48):
    """Apply shared time cutoffs so pooled station folds cannot overlap."""
    if not stations or gap_hours < 0:
        raise ValueError("stations and a nonnegative gap_hours are required")
    pooled_times = np.concatenate([np.asarray(times, dtype=np.float64)
                                   for times, _ in stations.values() if len(times)])
    if not pooled_times.size or not np.isfinite(pooled_times).all():
        raise ValueError("pooled station timestamps must be finite and nonempty")
    unique_times = np.unique(pooled_times)
    if len(unique_times) < 4:
        raise ValueError("pooled station history is too short")
    cutoffs = [unique_times[min(int(len(unique_times) * fraction), len(unique_times) - 1)]
               for fraction in (0.65, 0.77, 0.87)]
    gap_seconds = gap_hours * 3600.0
    splits = {}
    for sid, (times, values) in stations.items():
        times = np.asarray(times, dtype=np.float64)
        values = np.asarray(values)
        masks = {
            "train": times <= cutoffs[0],
            "val": (times > cutoffs[0] + gap_seconds) & (times <= cutoffs[1]),
            "calib": (times > cutoffs[1] + gap_seconds) & (times <= cutoffs[2]),
            "test": times > cutoffs[2] + gap_seconds,
        }
        splits[sid] = {name: (times[mask], values[mask]) for name, mask in masks.items()}
    return splits


def _split_range_metadata(times):
    times = np.asarray(times, dtype=np.float64)
    if len(times) == 0:
        return [None, None, 0]
    return [
        datetime.fromtimestamp(float(times[0]), HANOI_TZ).isoformat(),
        datetime.fromtimestamp(float(times[-1]), HANOI_TZ).isoformat(),
        int(len(times)),
    ]


def _concatenate_window_folds(parts, fold_name):
    nonempty = []
    for X_part, Y_part in parts:
        if len(X_part) == 0:
            continue
        if len(X_part) != len(Y_part):
            raise ValueError(f"Fold {fold_name} has mismatched input and target windows")
        nonempty.append((X_part, Y_part))
    if not nonempty:
        raise ValueError(f"Required global fold {fold_name} has 0 windows")
    return (np.concatenate([part[0] for part in nonempty], axis=0),
            np.concatenate([part[1] for part in nonempty], axis=0))


def compute_normalizer_bounds(X_tr):
    X_tr = np.asarray(X_tr, dtype=np.float32)
    if X_tr.ndim != 3 or X_tr.shape[-1] != 9 or X_tr.shape[0] == 0:
        raise ValueError(f"Expected nonempty training features with shape (N, 24, 9), got {X_tr.shape}")
    feat_min = X_tr.min(axis=(0, 1)).astype(np.float32)
    feat_max = X_tr.max(axis=(0, 1)).astype(np.float32)
    feat_min[0] = 0.0
    feat_min[5:9] = -1.0
    feat_max[5:9] = 1.0
    constant = feat_max <= feat_min
    feat_max[constant] = feat_min[constant] + 1.0
    if (not np.all(np.isfinite(feat_min)) or not np.all(np.isfinite(feat_max))
            or not np.all(feat_max > feat_min)):
        raise ValueError("Invalid single-station normalizer bounds")
    return feat_min, feat_max


def _train_and_export_staged(epochs: int, hidden_size: int, seed: int, artifact_paths):
    torch.manual_seed(seed)
    np.random.seed(seed)

    stations, dropped = load_vietnam_4ch_stations()
    folds = {k: ([], []) for k in ("train", "val", "calib", "test")}
    hanoi_test = ([], [])
    split_ranges = {}
    pooled_splits = split_pooled_stations_chronological(stations, gap_hours=48)

    for sid, (times, vals) in stations.items():
        sp = pooled_splits[sid]
        split_ranges[sid] = {
            k: _split_range_metadata(t)
            for k, (t, _) in sp.items()
        }
        for k in folds:
            stride = 1 if k == "train" else 4
            xk, yk = build_contiguous_windows(*sp[k], stride=stride)
            folds[k][0].append(xk)
            folds[k][1].append(yk)
            if k == "test" and sid in ("HANOI_GROUND", "HN_THANHXUAN", "HN_HOANKIEM"):
                hanoi_test[0].append(xk)
                hanoi_test[1].append(yk)

    X_tr, Y_tr = _concatenate_window_folds(zip(folds["train"][0], folds["train"][1]), "train")
    X_va, Y_va = _concatenate_window_folds(zip(folds["val"][0], folds["val"][1]), "val")
    X_ca, Y_ca = _concatenate_window_folds(zip(folds["calib"][0], folds["calib"][1]), "calib")
    X_te, Y_te = _concatenate_window_folds(zip(folds["test"][0], folds["test"][1]), "test")
    X_hn, Y_hn = _concatenate_window_folds(zip(hanoi_test[0], hanoi_test[1]), "hanoi_test")

    # Fit scaler strictly on Train; anchor PM2.5 min at 0.0 so ReLU enforces physical >= 0
    feat_min, feat_max = compute_normalizer_bounds(X_tr)
    pm_scale = float(max(feat_max[0] - feat_min[0], 1e-6))

    X_tr_n = normalize_single_station_features(X_tr, feat_min, feat_max)
    X_va_n = normalize_single_station_features(X_va, feat_min, feat_max)
    X_ca_n = normalize_single_station_features(X_ca, feat_min, feat_max)
    X_te_n = normalize_single_station_features(X_te, feat_min, feat_max)
    X_hn_n = normalize_single_station_features(X_hn, feat_min, feat_max)

    Y_tr_n = (Y_tr - feat_min[0]) / pm_scale
    Y_va_n = (Y_va - feat_min[0]) / pm_scale

    model = SingleStationForecasterNet(in_features=9, hidden_size=hidden_size, out_steps=24)
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-3)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    loss_fn = nn.SmoothL1Loss(beta=0.05, reduction="none")
    h_weights = torch.tensor(0.985 ** np.arange(24), dtype=torch.float32)
    h_weights = h_weights / h_weights.mean()

    loader = DataLoader(TensorDataset(torch.from_numpy(X_tr_n), torch.from_numpy(Y_tr_n)),
                        batch_size=256, shuffle=True)
    best_val, best_state, best_epoch, stale = float("inf"), None, 0, 0
    x_va_t, y_va_t = torch.from_numpy(X_va_n), torch.from_numpy(Y_va_n)

    for ep in range(1, epochs + 1):
        model.train()
        for xb, yb in loader:
            opt.zero_grad()
            loss = (loss_fn(model(xb), yb) * h_weights).mean()
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
        sched.step()

        model.eval()
        with torch.no_grad():
            val_loss = float((loss_fn(model(x_va_t), y_va_t) * h_weights).mean().item())
        if val_loss < best_val - 1e-6:
            best_val, best_epoch, stale = val_loss, ep, 0
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
        else:
            stale += 1
            if stale >= 8:
                break

    model.load_state_dict(best_state)
    model.eval()

    def predict_phys(x_norm: np.ndarray) -> np.ndarray:
        preds = []
        with torch.no_grad():
            for i in range(0, len(x_norm), 512):
                out = model(torch.from_numpy(x_norm[i : i + 512])).numpy()
                preds.append(np.maximum(0.0, out * pm_scale + float(feat_min[0])))
        return np.concatenate(preds, axis=0)

    pt_path = artifact_paths["checkpoint"]
    onnx_path = artifact_paths["onnx"]
    params_path = artifact_paths["metadata"]
    calib_path = artifact_paths["calibration"]

    torch.save(model.state_dict(), pt_path)
    dummy = torch.zeros(1, 24, 9, dtype=torch.float32)
    torch.onnx.export(
        model, dummy, str(onnx_path),
        input_names=["input_timeseries"], output_names=["pm25_forecast_norm"],
        dynamic_axes={"input_timeseries": {0: "batch"}, "pm25_forecast_norm": {0: "batch"}},
        opset_version=17, dynamo=False,
    )
    onnx.checker.check_model(onnx.load(str(onnx_path)))

    # Verify PT vs ONNX parity on real calibration fold sample
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    probe = X_ca_n[:64]
    with torch.no_grad():
        pt_probe = model(torch.from_numpy(probe)).numpy()
    onnx_probe = sess.run(None, {"input_timeseries": probe})[0]
    parity_diff = float(np.max(np.abs(pt_probe - onnx_probe)))
    if (not np.all(np.isfinite(pt_probe)) or not np.all(np.isfinite(onnx_probe))
            or not np.isfinite(parity_diff) or parity_diff > 1e-4):
        raise ValueError(f"Single-station PT/ONNX parity failed: {parity_diff}")

    # Calibrate empirical residual intervals strictly on disjoint Calibration fold
    pred_ca = predict_phys(X_ca_n)
    model_sha = file_sha256(pt_path)
    norm_sha = normalizer_sha256(feat_min, feat_max)
    calib_block = build_interval_calibration(
        Y_ca, pred_ca,
        model_sha256=model_sha,
        model_id="single_station_forecaster_4ch",
        postprocessing="forecaster_raw_v1",
        provenance={
            "normalizer_sha256": norm_sha,
            "calibration_split_disjoint_from_val": True,
            "calibration_samples": int(len(Y_ca)),
            "stations": list(stations.keys()),
        },
    )
    calib_block["normalizer_sha256"] = norm_sha

    # Independent Holdout Test benchmark: Neural vs Persistence vs Damped Holt
    pred_te = predict_phys(X_te_n)
    pers_te = np.repeat(X_te[:, -1:, 0], 24, axis=1)
    holt_te = np.array([_damped_holt_forecast(X_te[i, :, 0]) for i in range(len(X_te))], dtype=np.float64)

    q10 = np.asarray(calib_block["residual_q10"], dtype=np.float64)
    q90 = np.asarray(calib_block["residual_q90"], dtype=np.float64)
    lo_te = np.maximum(0.0, pred_te + q10)
    hi_te = np.maximum(0.0, pred_te + q90)
    test_cov = float(np.mean((Y_te >= lo_te) & (Y_te <= hi_te)))
    calib_block["independent_test_coverage"] = test_cov

    pred_hn = predict_phys(X_hn_n)
    pers_hn = np.repeat(X_hn[:, -1:, 0], 24, axis=1)
    holt_hn = np.array([_damped_holt_forecast(X_hn[i, :, 0]) for i in range(len(X_hn))], dtype=np.float64)

    params = {
        "architecture": "SingleStationForecasterNet",
        "method": "single_station_gru_4ch",
        "channels": list(SINGLE_STATION_CHANNELS),
        "features": list(SINGLE_STATION_FEATURES),
        "in_features": 9,
        "hidden_size": hidden_size,
        "out_steps": 24,
        "total_params": int(sum(p.numel() for p in model.parameters())),
        "best_epoch": best_epoch,
        "best_val_loss": best_val,
        "model_sha256": model_sha,
        "onnx_sha256": file_sha256(onnx_path),
        "normalizer_sha256": norm_sha,
        "onnx_parity_max_abs_diff": parity_diff,
        "feat_min": feat_min.tolist(),
        "feat_max": feat_max.tolist(),
        "stations_used": list(stations.keys()),
        "duplicate_stations_dropped": dropped,
        "split_windows": {
            "train": int(len(X_tr)), "val": int(len(X_va)),
            "calib": int(len(X_ca)), "test": int(len(X_te)),
            "hanoi_test": int(len(X_hn)),
        },
        "split_ranges": split_ranges,
        "holdout_test_metrics": {
            "neural": _horizon_metrics(Y_te, pred_te),
            "persistence": _horizon_metrics(Y_te, pers_te),
            "damped_holt": _horizon_metrics(Y_te, holt_te),
            "independent_interval_coverage_80": test_cov,
        },
        "hanoi_holdout_metrics": {
            "neural": _horizon_metrics(Y_hn, pred_hn),
            "persistence": _horizon_metrics(Y_hn, pers_hn),
            "damped_holt": _horizon_metrics(Y_hn, holt_hn),
        },
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }

    params_path.write_text(json.dumps(params, indent=2, allow_nan=False), encoding="utf-8")
    calib_path.write_text(json.dumps({"interval_calibration": calib_block}, indent=2,
                                     allow_nan=False), encoding="utf-8")
    def validate_parity():
        if not np.isfinite(parity_diff) or parity_diff > 1e-4:
            raise ValueError(f"Single-station PT/ONNX parity failed: {parity_diff}")
    # Parity is checked before publishing any active checkpoint, scaler or sidecar.
    artifact_paths["publish_after"](validate_parity)
    print(json.dumps({
        "params": params["total_params"], "best_epoch": best_epoch,
        "parity_diff": parity_diff, "test_coverage_80": round(test_cov, 4),
        "holdout_mae": {k: round(params["holdout_test_metrics"][k]["mae_overall"], 3)
                        for k in ("neural", "persistence", "damped_holt")},
        "hanoi_mae": {k: round(params["hanoi_holdout_metrics"][k]["mae_overall"], 3)
                      for k in ("neural", "persistence", "damped_holt")},
        "hanoi_r2": params["hanoi_holdout_metrics"]["neural"]["r2_horizons"],
    }, indent=2))
    return params


def train_and_export(epochs: int = 30, hidden_size: int = 32, seed: int = 42):
    models_dir = ROOT / "mlops" / "models"
    targets = {
        "checkpoint": models_dir / "single_station_forecaster.pt",
        "onnx": models_dir / "single_station_forecaster.onnx",
        "metadata": models_dir / "single_station_forecaster_params.json",
        "calibration": models_dir / "single_station_forecaster_interval_calibration.json",
    }
    with StagedArtifacts(targets) as staged:
        paths = dict(staged.paths, publish_after=staged.publish_after)
        return _train_and_export_staged(epochs, hidden_size, seed, paths)


if __name__ == "__main__":
    train_and_export()
