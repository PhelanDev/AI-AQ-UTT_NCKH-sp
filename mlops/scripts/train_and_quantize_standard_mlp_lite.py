#!/usr/bin/env python3
"""
train_and_quantize_standard_mlp_lite.py
Huấn luyện mạng Standard Multi-Layer Perceptron (8D -> 32 -> 16 -> 1) cho bản AQ_Lite
- Kiến trúc phẳng kinh điển, không Residual Connections, không over-engineering.
    - Quy mô: 833 tham số, trọng số INT8 và suy luận tĩnh không cấp phát heap.
- Tự động lượng tử hóa và xuất file C/C++ Header: esp/include/model_data.h
"""

import os
import sys
import csv
import json
import numpy as np
import torch
import torch.nn as nn
from pathlib import Path

# Đảm bảo UTF-8
if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
os.chdir(ROOT_DIR)

torch.manual_seed(42)
np.random.seed(42)


class StandardMLPLite(nn.Module):
    """Mạng Nơ-ron Truyền thẳng 2 lớp ẩn (Vanilla FNN / Standard MLP)."""
    def __init__(self, in_dim: int = 8, h1_dim: int = 32, h2_dim: int = 16):
        super().__init__()
        self.fc1 = nn.Linear(in_dim, h1_dim)
        self.relu1 = nn.ReLU()
        self.fc2 = nn.Linear(h1_dim, h2_dim)
        self.relu2 = nn.ReLU()
        self.fc_out = nn.Linear(h2_dim, 1)
        self.sigmoid = nn.Sigmoid()

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h1 = self.relu1(self.fc1(x))
        h2 = self.relu2(self.fc2(h1))
        raw = self.fc_out(h2)
        # Giới hạn vật lý hệ số C trong [0.25, 1.05]
        c = 0.25 + 0.80 * self.sigmoid(raw)
        return c


def quantize_matrix(weight_tensor):
    w = weight_tensor.detach().cpu().numpy()
    max_val = np.max(np.abs(w))
    scale = float(max_val / 127.0) if max_val > 0 else 1.0
    w_int8 = np.clip(np.round(w / scale), -128, 127).astype(np.int8)
    return w_int8, scale


def firmware_sensor_values(pm_avg: float, diff_pm: float, r_pm: float):
    """Reconstruct the dual-PM filter and PM ratio used by the firmware."""
    pm_used = pm_avg
    if diff_pm > 25.0:
        pm_used = max(0.0, pm_avg - diff_pm * 0.5)

    pm10 = pm_avg / max(r_pm, 0.1)
    r_used = float(np.clip(pm_used / max(pm10, 0.1), 0.1, 1.0))
    return pm_used, r_used


def load_dataset(csv_path: str, max_rows: int | None = None, *, domain_tail=0, return_domains=False,
                 return_row_indices=False):
    print(f" -> Đang nạp dữ liệu từ {csv_path}...")
    X, y_c, y_pm, domains, row_indices = [], [], [], [], []
    with open(csv_path, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
        for i, r in enumerate(rows):
            if max_rows is not None and i >= max_rows:
                break
            pm_avg = float(r["pm_avg"])
            diff_pm = float(r["diff_pm"])
            r_pm = float(r["r_pm"])
            ref = float(r["ref_pm25"])
            if pm_avg <= 0.5:
                continue
            pm_used, r_used = firmware_sensor_values(pm_avg, diff_pm, r_pm)
            if pm_used <= 0.5:
                continue
            c_target = np.clip(ref / pm_used, 0.25, 1.05)
            temp, rh = np.float32(r["temp"]), np.float32(r["rh"])
            alpha = (np.float32(17.27) * temp / (np.float32(237.7) + temp)
                     + np.log(np.clip(rh, np.float32(1), np.float32(100)) / np.float32(100)))
            dew = np.float32(237.7) * alpha / (np.float32(17.27) - alpha)
            X.append([
                pm_used, diff_pm, r_used,
                temp, rh, dew,
                float(r["co2"]), float(r["gas_proxy"])
            ])
            y_c.append([c_target])
            y_pm.append([ref])
            domains.append(domain_tail > 0 and i >= len(rows) - domain_tail)
            row_indices.append(i)
    result = (np.array(X, dtype=np.float32), np.array(y_c, dtype=np.float32), np.array(y_pm, dtype=np.float32))
    if not all(np.isfinite(value).all() for value in result):
        raise ValueError("Training features and targets must be finite")
    if return_domains:
        result = (*result, np.array(domains, dtype=bool))
    if return_row_indices:
        result = (*result, np.array(row_indices, dtype=np.int64))
    return result


def gate_weight_torch(rh: torch.Tensor, co2: torch.Tensor, *, correction_version=1) -> torch.Tensor:
    if type(correction_version) is not int or correction_version not in (1, 2):
        raise ValueError("Unsupported correction version")
    if correction_version == 2:
        return torch.ones_like(rh)
    sig_rh = torch.sigmoid((rh - 68.0) / 7.0)
    sig_co2 = torch.sigmoid((co2 - 800.0) / 240.0)
    return sig_rh * (1.0 - sig_co2)


def quantized_parameters(model: StandardMLPLite):
    state = model.state_dict()
    w1, scale1 = quantize_matrix(state["fc1.weight"])
    w2, scale2 = quantize_matrix(state["fc2.weight"])
    w_out, scale_out = quantize_matrix(state["fc_out.weight"])
    return {
        "w1": w1,
        "scale1": scale1,
        "b1": state["fc1.bias"].detach().cpu().numpy(),
        "w2": w2,
        "scale2": scale2,
        "b2": state["fc2.bias"].detach().cpu().numpy(),
        "w_out": w_out,
        "scale_out": scale_out,
        "b_out": state["fc_out.bias"].detach().cpu().numpy(),
    }


def predict_firmware_path(model: StandardMLPLite, X_norm, X_raw, *, correction_version=1):
    params = quantized_parameters(model)
    w1 = params["w1"].astype(np.float32)
    w2 = params["w2"].astype(np.float32)
    w_out = params["w_out"].astype(np.float32)

    h0 = np.maximum((X_norm @ w1.T) * params["scale1"] + params["b1"], 0.0)
    h1 = np.maximum((h0 @ w2.T) * params["scale2"] + params["b2"], 0.0)
    raw_out = (h1 @ w_out.T) * params["scale_out"] + params["b_out"]
    c_factor = 0.25 + 0.80 / (1.0 + np.exp(-np.clip(raw_out[:, 0], -80.0, 80.0)))
    if correction_version == 2:
        return X_raw[:, 0] * c_factor
    if correction_version != 1:
        raise ValueError("Unsupported correction version")

    rh = X_raw[:, 4]
    co2 = X_raw[:, 6]
    gate = (1.0 / (1.0 + np.exp(-np.clip((rh - 68.0) / 7.0, -80.0, 80.0))))
    gate *= 1.0 - 1.0 / (1.0 + np.exp(-np.clip((co2 - 800.0) / 240.0, -80.0, 80.0)))
    c_effective = 1.0 - gate + gate * c_factor
    return X_raw[:, 0] * c_effective


def regression_metrics(y_true, y_pred):
    errors = y_pred - y_true
    ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
    return {
        "r2": float(1.0 - np.sum(errors ** 2) / max(ss_tot, 1e-12)),
        "mae": float(np.mean(np.abs(errors))),
        "rmse": float(np.sqrt(np.mean(errors ** 2))),
    }


def domain_loss_weights(targets, domains):
    """Equalize domain contributions to relative squared PM error.

    Fit-only target variance approximates a domain R2 objective. Normalizing
    sample counts prevents the much larger simulation domain from drowning
    out low-concentration EPA samples. Never pass selection/test targets here.
    """
    values = np.asarray(targets, dtype=np.float64)
    groups = np.asarray(domains)
    if values.ndim == 2 and values.shape[1] == 1:
        values = values[:, 0]
    if (values.ndim != 1 or not len(values) or not np.isfinite(values).all()
            or np.any(values < 0)):
        raise ValueError("Training targets must be finite nonnegative shape (N,) or (N,1)")
    if groups.dtype != np.bool_ or groups.shape != values.shape or not groups.any() or groups.all():
        raise ValueError("Training domains must be a boolean vector covering both domains")
    pm_weights = np.empty(len(values), dtype=np.float32)
    coefficient_weights = np.empty(len(values), dtype=np.float32)
    for group in (False, True):
        mask = groups == group
        balance = .5 * len(values) / int(mask.sum())
        variance = max(float(np.var(values[mask])), 1.)
        pm_weights[mask] = balance / variance
        coefficient_weights[mask] = balance
    return pm_weights, coefficient_weights


def validation_checkpoint_score(simulation_metrics, epa_metrics, wet_metrics=None):
    """Protect the weakest domain instead of hiding it in a weighted average."""
    values = [float(metrics["r2"]) for metrics in (simulation_metrics, epa_metrics)]
    if wet_metrics is not None:
        values.append(float(wet_metrics["r2"]))
    if not np.isfinite(values).all():
        raise ValueError("Validation R2 values must be finite")
    return float(min(values))


def c_float(value):
    """Format a Python/NumPy float as a valid C++ float literal."""
    text = f"{float(value):.9g}"
    if "e" not in text.lower() and "." not in text:
        text += ".0"
    return text + "f"


def train_epoch(
    model,
    X_tensor,
    pm_tensor,
    rh_tensor,
    co2_tensor,
    y_tensor,
    c_target_tensor,
    optimizer,
    rng,
    sample_indices,
    batch_size=256,
    correction_version=1,
    loss_weights=None,
):
    """Train one epoch through the same gated path that the firmware executes."""
    model.train()
    permutation = rng.permutation(sample_indices)
    for start in range(0, len(permutation), batch_size):
        idx = permutation[start : start + batch_size]
        c_pred = model(X_tensor[idx]).squeeze(-1)
        gate = gate_weight_torch(rh_tensor[idx], co2_tensor[idx], correction_version=correction_version).squeeze(-1)
        pm_pred = pm_tensor[idx, 0] * (1.0 - gate + gate * c_pred)

        if loss_weights is not None:
            pm_weights, coefficient_weights = loss_weights
            pm_loss = torch.mean(pm_weights[idx] * (pm_pred - y_tensor[idx, 0]).square())
            c_loss = torch.mean(coefficient_weights[idx] * (c_pred - c_target_tensor[idx, 0]).square())
            loss = pm_loss + .10 * c_loss
        else:
            # Preserve the legacy helper API for explicitly requested old runs.
            c_error = nn.functional.smooth_l1_loss(c_pred, c_target_tensor[idx, 0], reduction="none")
            pm_error = nn.functional.smooth_l1_loss(pm_pred, y_tensor[idx, 0], reduction="none")
            loss = torch.mean((.10 + gate) * c_error) + .30 * torch.mean(pm_error / 10.)

        optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
        optimizer.step()


def fit_epochs(model, X_norm, X_raw, y_ref, c_target, epochs, seed, *, correction_version=1):
    X_tensor = torch.from_numpy(X_norm)
    pm_tensor = torch.from_numpy(X_raw[:, 0:1])
    rh_tensor = torch.from_numpy(X_raw[:, 4:5])
    co2_tensor = torch.from_numpy(X_raw[:, 6:7])
    y_tensor = torch.from_numpy(y_ref)
    c_target_tensor = torch.from_numpy(c_target)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.002, weight_decay=1e-5)
    rng = np.random.default_rng(seed)
    sample_indices = np.arange(len(X_tensor), dtype=np.int64)
    for _ in range(epochs):
        train_epoch(
            model,
            X_tensor,
            pm_tensor,
            rh_tensor,
            co2_tensor,
            y_tensor,
            c_target_tensor,
            optimizer,
            rng,
            sample_indices,
            correction_version=correction_version,
        )


def main(*, correction_version=2, max_epochs=60):
    from mlops.scripts.collocation_lineage import (
        recover_epa_training_lineage, chronological_epa_selection, lineage_provenance,
    )
    training_csv_path = "mlops/data/multisensor_training_set.csv"
    test_csv = "mlops/data/multisensor_test_set.csv"
    epa_source_csv = "mlops/data/real_collocation_hourly.csv"

    X_train, y_c_train, y_pm_train, train_epa, source_row_indices = load_dataset(
        training_csv_path, domain_tail=15000, return_domains=True, return_row_indices=True)
    if len(X_train) < 2:
        raise ValueError("Training dataset must contain usable samples")

    # Recover every EPA timestamp/site/device by reproducing sampling and matching
    # all numeric rows. Refuse source drift rather than guessing row timestamps.
    lineage = recover_epa_training_lineage(training_csv_path, epa_source_csv)
    epa_fit_indices, validation_epa_indices, epa_split = chronological_epa_selection(
        lineage, source_row_indices, train_epa)
    data_provenance = lineage_provenance(training_csv_path, epa_source_csv, lineage, epa_split)
    epa_train_count = int(train_epa.sum())
    simulation_train_count = len(X_train) - epa_train_count

    split_rng = np.random.default_rng(42)
    simulation_indices = np.flatnonzero(~train_epa)
    split_rng.shuffle(simulation_indices)
    simulation_validation_count = max(1, int(round(len(simulation_indices) * 0.10)))
    validation_simulation_indices = simulation_indices[:simulation_validation_count]
    validation_indices = np.concatenate(
        [validation_simulation_indices, validation_epa_indices]
    )
    fit_indices = np.concatenate(
        [simulation_indices[simulation_validation_count:], epa_fit_indices]
    )

    validation_min = np.min(X_train[fit_indices], axis=0)
    validation_max = np.max(X_train[fit_indices], axis=0)
    validation_denom = np.maximum(validation_max - validation_min, 1e-6)
    X_fit_norm = np.clip((X_train[fit_indices] - validation_min) / validation_denom, 0.0, 1.0)
    X_validation_norm = np.clip((X_train[validation_indices] - validation_min) / validation_denom, 0.0, 1.0)

    torch.manual_seed(42)
    model = StandardMLPLite(in_dim=8, h1_dim=32, h2_dim=16)
    total_params = sum(p.numel() for p in model.parameters())
    print(f"\n=======================================================")
    print(f" HUẤN LUYỆN STANDARD MLP LITE (TOTAL PARAMS: {total_params:,})")
    print(f"=======================================================")

    patience = 25
    best_validation_score = -float("inf")
    best_validation_simulation_metrics = {}
    best_validation_epa_metrics = {}
    best_validation_wet_metrics = {}
    best_state = None
    best_epoch = 1
    stale_epochs = 0
    X_fit_tensor = torch.from_numpy(X_fit_norm)
    pm_fit_tensor = torch.from_numpy(X_train[fit_indices, 0:1])
    rh_fit_tensor = torch.from_numpy(X_train[fit_indices, 4:5])
    co2_fit_tensor = torch.from_numpy(X_train[fit_indices, 6:7])
    y_fit_tensor = torch.from_numpy(y_pm_train[fit_indices])
    c_fit_tensor = torch.from_numpy(y_c_train[fit_indices])
    loss_weights = tuple(torch.from_numpy(array) for array in
                         domain_loss_weights(y_pm_train[fit_indices], train_epa[fit_indices]))
    wet_validation = X_train[validation_indices, 4] > 75
    if not wet_validation.any():
        raise ValueError("Selection requires samples with RH > 75%")
    # A target-dependent capacity diagnostic is explicitly not model quality.
    # It helps distinguish an output-range limitation from undertraining.
    with torch.no_grad():
        bound_gate = gate_weight_torch(torch.from_numpy(X_train[validation_indices, 4]),
                                      torch.from_numpy(X_train[validation_indices, 6]),
                                      correction_version=correction_version).numpy()
    pm_bound = X_train[validation_indices, 0]
    oracle = np.clip(y_pm_train[validation_indices, 0], pm_bound*(1-.75*bound_gate),
                     pm_bound*(1+.05*bound_gate))
    selection_capacity = {
        "uses_selection_targets": True,
        "scope": "optimistic per-sample output-range bound; not an achievable model prediction",
        "epa": regression_metrics(y_pm_train[validation_epa_indices, 0],
                                   oracle[len(validation_simulation_indices):]),
    }
    validation_optimizer = torch.optim.AdamW(model.parameters(), lr=0.002, weight_decay=1e-5)
    validation_rng = np.random.default_rng(1042)
    fit_local_indices = np.arange(len(fit_indices), dtype=np.int64)
    for epoch in range(1, max_epochs + 1):
        train_epoch(
            model, X_fit_tensor, pm_fit_tensor, rh_fit_tensor, co2_fit_tensor,
            y_fit_tensor, c_fit_tensor, validation_optimizer, validation_rng,
            fit_local_indices,
            batch_size=512,
            correction_version=correction_version,
            loss_weights=loss_weights,
        )
        validation_simulation_predictions = predict_firmware_path(
            model,
            X_validation_norm[:len(validation_simulation_indices)],
            X_train[validation_simulation_indices],
            correction_version=correction_version,
        )
        validation_epa_predictions = predict_firmware_path(
            model,
            X_validation_norm[len(validation_simulation_indices):],
            X_train[validation_epa_indices],
            correction_version=correction_version,
        )
        validation_simulation_metrics = regression_metrics(
            y_pm_train[validation_simulation_indices, 0],
            validation_simulation_predictions,
        )
        validation_epa_metrics = regression_metrics(
            y_pm_train[validation_epa_indices, 0],
            validation_epa_predictions,
        )
        validation_predictions = np.concatenate([validation_simulation_predictions,
                                                 validation_epa_predictions])
        validation_wet_metrics = regression_metrics(
            y_pm_train[validation_indices, 0][wet_validation], validation_predictions[wet_validation])
        validation_score = validation_checkpoint_score(
            validation_simulation_metrics,
            validation_epa_metrics,
            validation_wet_metrics,
        )
        print(
            f" [Epoch {epoch:02d}/{max_epochs}] Validation INT8 | "
            f"Simulation RMSE: {validation_simulation_metrics['rmse']:.2f} "
            f"R2: {validation_simulation_metrics['r2']:.4f} | "
            f"EPA RMSE: {validation_epa_metrics['rmse']:.2f} "
            f"R2: {validation_epa_metrics['r2']:.4f} | "
            f"Wet R2: {validation_wet_metrics['r2']:.4f} | "
            f"Score: {validation_score:.4f}"
        )
        if validation_score > best_validation_score + 1e-4:
            best_validation_score = validation_score
            best_validation_simulation_metrics = validation_simulation_metrics.copy()
            best_validation_epa_metrics = validation_epa_metrics.copy()
            best_validation_wet_metrics = validation_wet_metrics.copy()
            best_state = {name: value.detach().cpu().clone() for name, value in model.state_dict().items()}
            best_epoch = epoch
            stale_epochs = 0
        else:
            stale_epochs += 1
            if stale_epochs >= patience:
                break

    # Export exactly the state/scaler evaluated on selection. A second fit with
    # another scaler/seed is a different, unselected model, even at equal epochs.
    if best_state is None:
        raise ValueError("No finite selected checkpoint")
    print(f" -> Khôi phục checkpoint epoch {best_epoch}; giữ riêng {len(validation_indices):,} mẫu selection.")
    model.load_state_dict(best_state)
    x_min = validation_min
    x_max = validation_max
    denom = np.maximum(x_max - x_min, 1e-6)
    # Open the pre-existing test set only after freezing the training recipe.
    X_test, _, y_pm_test = load_dataset(test_csv)
    if not len(X_test):
        raise ValueError("Test dataset must contain usable samples")
    epa_test_count = min(3000, len(X_test))
    simulation_test_count = len(X_test) - epa_test_count
    X_test_norm = np.clip((X_test - x_min) / denom, 0.0, 1.0)
    test_predictions = predict_firmware_path(model, X_test_norm, X_test,
                                             correction_version=correction_version)
    test_metrics = regression_metrics(y_pm_test[:, 0], test_predictions)
    simulation_test_metrics = regression_metrics(
        y_pm_test[:simulation_test_count, 0], test_predictions[:simulation_test_count]
    )
    epa_test_metrics = regression_metrics(
        y_pm_test[-epa_test_count:, 0], test_predictions[-epa_test_count:]
    )
    print(
        f" [Final firmware-path test, INT8 weights] N={len(X_test):,} | "
        f"RMSE: {test_metrics['rmse']:.2f} ug/m3 | "
        f"MAE: {test_metrics['mae']:.2f} | R2: {test_metrics['r2']:.4f}"
    )
    print(
        f" [Simulation test] N={simulation_test_count:,} | "
        f"RMSE: {simulation_test_metrics['rmse']:.2f} | "
        f"MAE: {simulation_test_metrics['mae']:.2f} | "
        f"R2: {simulation_test_metrics['r2']:.4f}"
    )
    print(
        f" [EPA test] N={epa_test_count:,} | "
        f"RMSE: {epa_test_metrics['rmse']:.2f} | "
        f"MAE: {epa_test_metrics['mae']:.2f} | "
        f"R2: {epa_test_metrics['r2']:.4f}"
    )

    # Lượng tử hóa sang INT8 và xuất C Header
    print("\n -> Tiến hành Lượng tử hóa Full INT8 cho ESP32-S3...")
    model.eval()
    sd = model.state_dict()

    params = quantized_parameters(model)
    w1_int8, scale1, b1 = params["w1"], params["scale1"], params["b1"]
    w2_int8, scale2, b2 = params["w2"], params["scale2"], params["b2"]
    w_out_int8, scale_out, b_out = params["w_out"], params["scale_out"], params["b_out"]

    # Lưu model PyTorch & thông số thực tế
    os.makedirs("mlops/models", exist_ok=True)
    with open("mlops/models/epa_training_lineage.json", "w", encoding="utf-8") as f:
        json.dump({"provenance": data_provenance, "rows": lineage}, f, indent=2)
    torch.save(sd, "mlops/models/standard_mlp_lite.pt")
    weight_flash_bytes = int(w1_int8.size + w2_int8.size + w_out_int8.size)
    bias_flash_bytes = int((b1.size + b2.size + b_out.size) * np.dtype(np.float32).itemsize)
    normalization_flash_bytes = int((x_min.size + x_max.size) * np.dtype(np.float32).itemsize)
    scale_flash_bytes = 3 * np.dtype(np.float32).itemsize
    model_constants_bytes = (
        weight_flash_bytes + bias_flash_bytes + normalization_flash_bytes + scale_flash_bytes
    )
    with open("mlops/models/standard_mlp_lite_params.json", "w", encoding="utf-8") as f:
        json.dump({
            "correction_version": correction_version,
            "test_independence": "existing test set was previously inspected in project audits; not a new untouched field test",
            "total_params": total_params,
            "training_samples": int(len(fit_indices)),
            "source_training_csv_samples": int(len(X_train)),
            "validation_samples": int(len(validation_indices)),
            "simulation_train_samples": int(np.sum(~train_epa[fit_indices])),
            "epa_train_samples": int(np.sum(train_epa[fit_indices])),
            "selection_scope": "EPA source timestamp holdout with elapsed-time gap >48h; simulation random holdout",
            "data_provenance": data_provenance,
            "selection_capacity_diagnostic": selection_capacity,
            "selected_checkpoint_exported_without_refit": True,
            "normalizer_scope": "fit fold only; selection and test excluded",
            "simulation_test_samples": int(simulation_test_count),
            "epa_test_samples": int(epa_test_count),
            "best_validation_epoch": int(best_epoch),
            "best_validation_score": round(float(best_validation_score), 5),
            "validation_score_metric": "minimum INT8 R2 across simulation, EPA and RH > 75% selection groups",
            "test_samples": int(len(X_test)),
            "weight_quantization": "symmetric per-layer INT8; float32 activations and biases",
            "training_objective": "equal-domain fit-variance-normalized PM MSE + 0.1 equal-domain C MSE; correction version " + str(correction_version),
            "flash_footprint_bytes": weight_flash_bytes,
            "weight_flash_bytes": weight_flash_bytes,
            "bias_flash_bytes": bias_flash_bytes,
            "normalization_flash_bytes": normalization_flash_bytes,
            "scale_flash_bytes": scale_flash_bytes,
            "model_constants_bytes": model_constants_bytes,
            "test_r2": round(test_metrics["r2"], 5),
            "test_mae_ugm3": round(test_metrics["mae"], 5),
            "test_rmse_ugm3": round(test_metrics["rmse"], 5),
            "metrics_overall_test": {
                key: round(float(value), 5) for key, value in test_metrics.items()
            },
            "metrics_simulation_test": {
                key: round(float(value), 5)
                for key, value in simulation_test_metrics.items()
            },
            "metrics_epa_test": {
                key: round(float(value), 5)
                for key, value in epa_test_metrics.items()
            },
            "metrics_validation_simulation": {
                key: round(float(value), 5)
                for key, value in best_validation_simulation_metrics.items()
            },
            "metrics_validation_epa": {
                key: round(float(value), 5)
                for key, value in best_validation_epa_metrics.items()
            },
            "metrics_validation_wet": best_validation_wet_metrics,
            "x_min": x_min.tolist(),
            "x_max": x_max.tolist()
        }, f, indent=2)

    # Xuất file esp/include/model_data.h
    header_path = "esp/include/model_data.h"
    with open(header_path, "w", encoding="utf-8") as f:
        f.write("/*\n")
        f.write(" * model_data.h - Standard MLP Lite (8D -> 32 -> 16 -> 1)\n")
        f.write(" * Mạng Nơ-ron Chuẩn Sinh Viên cho Bản Phân Phối AQ_Lite\n")
        f.write(f" * Tổng số tham số: {total_params} | Kích thước INT8: {w1_int8.size + w2_int8.size + w_out_int8.size} Bytes\n")
        f.write(" */\n\n")
        f.write("#ifndef MODEL_DATA_MULTISENSOR_H\n")
        f.write("#define MODEL_DATA_MULTISENSOR_H\n\n")
        f.write("#include <stdint.h>\n\n")
        f.write("#define TINYML_INPUT_DIM 8\n")
        f.write("#define TINYML_HIDDEN1_DIM 32\n")
        f.write("#define TINYML_HIDDEN2_DIM 16\n\n")
        f.write(f"#define TINYML_CORRECTION_VERSION {correction_version}\n\n")

        # X_MIN & X_MAX
        f.write("// Ngưỡng Min/Max chuẩn hóa dữ liệu đầu vào\n")
        f.write("static const float TINYML_FEATURE_MIN[TINYML_INPUT_DIM] = {\n    ")
        f.write(", ".join(c_float(x) for x in x_min) + "\n};\n\n")
        f.write("static const float TINYML_X_MAX[TINYML_INPUT_DIM] = {\n    ")
        f.write(", ".join(c_float(x) for x in x_max) + "\n};\n\n")

        # Layer 1: fc1 (8 -> 32)
        f.write(f"// Tầng 1: fc1 (8 -> 32)\n")
        f.write(f"static const float FC1_SCALE = {c_float(scale1)};\n")
        f.write("static const float FC1_BIAS[TINYML_HIDDEN1_DIM] = {\n")
        for i in range(0, 32, 8):
            f.write("    " + ", ".join(c_float(b) for b in b1[i:i+8]) + ",\n")
        f.write("};\n")
        f.write("static const int8_t FC1_WEIGHT[TINYML_HIDDEN1_DIM][TINYML_INPUT_DIM] = {\n")
        for row in w1_int8:
            f.write("    { " + ", ".join(f"{int(v):4d}" for v in row) + " },\n")
        f.write("};\n\n")

        # Layer 2: fc2 (32 -> 16)
        f.write(f"// Tầng 2: fc2 (32 -> 16)\n")
        f.write(f"static const float FC2_SCALE = {c_float(scale2)};\n")
        f.write("static const float FC2_BIAS[TINYML_HIDDEN2_DIM] = {\n")
        for i in range(0, 16, 8):
            f.write("    " + ", ".join(c_float(b) for b in b2[i:i+8]) + ",\n")
        f.write("};\n")
        f.write("static const int8_t FC2_WEIGHT[TINYML_HIDDEN2_DIM][TINYML_HIDDEN1_DIM] = {\n")
        for row in w2_int8:
            f.write("    { " + ", ".join(f"{int(v):4d}" for v in row) + " },\n")
        f.write("};\n\n")

        # Layer Output: fc_out (16 -> 1)
        f.write(f"// Tầng 3: fc_out (16 -> 1)\n")
        f.write(f"static const float FC_OUT_SCALE = {c_float(scale_out)};\n")
        f.write(f"static const float FC_OUT_BIAS[1] = {{ {c_float(b_out[0])} }};\n")
        f.write("static const int8_t FC_OUT_WEIGHT[1][TINYML_HIDDEN2_DIM] = {\n")
        f.write("    { " + ", ".join(f"{int(v):4d}" for v in w_out_int8[0]) + " }\n")
        f.write("};\n\n")
        f.write("#endif // MODEL_DATA_MULTISENSOR_H\n")

    print(f" -> Đã xuất thành công model C++ nhúng vào {header_path}!")
    print(
        f" -> Weights: {weight_flash_bytes} bytes INT8; "
        f"all model constants: {model_constants_bytes} bytes."
    )


if __name__ == "__main__":
    main()
