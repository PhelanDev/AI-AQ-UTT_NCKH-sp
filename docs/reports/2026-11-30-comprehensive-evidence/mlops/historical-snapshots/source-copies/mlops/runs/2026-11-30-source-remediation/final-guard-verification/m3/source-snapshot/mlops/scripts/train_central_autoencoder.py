"""
Huấn Luyện Mô Hình Central Deep Autoencoder (Multi-Station 16D Bottleneck Anomaly Engine)
Học phân phối không gian - thời gian chuẩn của mạng lưới 8 trạm Thanh Xuân (48 kênh)
Nâng cấp PM2.5-GNN Wind-Advection Delay + Masked Station Denoising Autoencoder (MS-DAE)
Đọc tám nhóm CSV theo timestamp; chỉ thêm corruption trên tập train.
"""

import sys
import os
sys.stdout.reconfigure(encoding="utf-8")
import csv
import hashlib
import io
import json
from datetime import datetime
from pathlib import Path
from typing import Tuple, Dict, Any, List

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import TensorDataset, DataLoader

sys.path.insert(0, os.path.abspath("."))
from pi.anomaly_engine import MultiStationDeepAutoencoder, AdaptiveAnomalyDetector


def multistation_data_quality(frames):
    """Check distinct station series without manufacturing spatial variance.

    Shared meteorology and high SVD concentration are not alone proof of copied
    stations. Exact or channel-wise affine copies of an entire six-channel
    station group are direct evidence of redundant inputs. Distinct series are
    necessary, but do not by themselves establish independent sensor provenance.
    """
    data = np.asarray(frames, dtype=np.float64)
    if data.ndim == 2 and data.shape[1] % 6 == 0:
        data = data.reshape(len(data), data.shape[1] // 6, 6)
    if data.ndim != 3 or data.shape[2] != 6 or data.shape[0] < 2 or data.shape[1] < 2:
        raise ValueError("Station frames require finite shape (N>=2,S>=2,6) or (N>=2,6*S)")
    if not np.isfinite(data).all():
        raise ValueError("Station frames must be finite")
    count = data.shape[1]
    names = [f"STATION_{i+1:02d}" for i in range(count)]
    exact_pairs, affine_pairs = [], []
    for left in range(count):
        for right in range(left + 1, count):
            x, y = data[:, left], data[:, right]
            # Compare physical values, not per-station normalized vectors (which
            # erase offsets/scales and can make genuinely different series equal).
            if np.array_equal(x, y):
                exact_pairs.append((left, right))
            xc, yc = x - x.mean(axis=0), y - y.mean(axis=0)
            xenergy = np.sum(xc * xc, axis=0)
            yenergy = np.sum(yc * yc, axis=0)
            slopes = np.divide(np.sum(xc * yc, axis=0), xenergy,
                               out=np.zeros(6), where=xenergy > 1e-20)
            residual = np.sum((yc - xc * slopes)**2, axis=0)
            copied = np.where(yenergy > 1e-20,
                              residual <= yenergy * 1e-10, xenergy <= 1e-20)
            if copied.all():
                affine_pairs.append((left, right))

    def groups(pairs):
        neighbours = {i: set() for i in range(count)}
        for left, right in pairs:
            neighbours[left].add(right)
            neighbours[right].add(left)
        seen, result = set(), []
        for start in range(count):
            if start in seen or not neighbours[start]:
                continue
            pending, group = [start], set()
            while pending:
                item = pending.pop()
                if item in group:
                    continue
                group.add(item)
                pending.extend(neighbours[item] - group)
            seen.update(group)
            result.append([names[i] for i in sorted(group)])
        return result

    duplicate_groups, affine_groups = groups(exact_pairs), groups(affine_pairs)
    flat = data.reshape(len(data), -1)
    normalized = (flat - flat.min(axis=0)) / np.maximum(np.ptp(flat, axis=0), 1e-6)
    singular = np.linalg.svd(normalized - normalized.mean(axis=0), compute_uv=False)
    variance = singular**2
    total = float(variance.sum())
    ratio = float(variance[:6].sum() / total) if total > 0 else 0.
    checks = {
        "distinct_station_series": not duplicate_groups,
        "no_affine_station_copies": not affine_groups,
        "every_station_has_pm_variation": bool(np.all(np.std(data[:, :, 0], axis=0) > 1e-6)),
    }
    return {
        "schema_version": 1, "frame_count": len(data), "station_count": count,
        "distinct_station_series_count": count - sum(len(group)-1 for group in duplicate_groups),
        "duplicate_station_groups": duplicate_groups, "affine_station_groups": affine_groups,
        "spectral_diagnostic": {"top6_variance_ratio": ratio, "used_as_independence_gate": False},
        "checks": checks, "passed": all(checks.values()),
        "scope": "fit frames only; distinct series do not establish independent sensor provenance",
    }


def require_multistation_quality(report, *, required_stations=8):
    expected = {"distinct_station_series", "no_affine_station_copies", "every_station_has_pm_variation"}
    checks = report.get("checks", {})
    if (type(required_stations) is not int or required_stations < 2
            or report.get("station_count") != required_stations
            or set(checks) != expected or not all(value is True for value in checks.values())):
        raise ValueError("Independent station input requirement failed: "
                         f"{report.get('distinct_station_series_count')} distinct series / "
                         f"{required_stations} required; duplicate groups={report.get('duplicate_station_groups')}; "
                         f"affine groups={report.get('affine_station_groups')}")



def prepare_48d_multistation_dataset(
    csv_path: str = "mlops/data/hanoi_thanhxuan_multistation_real.csv",
    alpha_local: float = 0.62,
    adv_coupling: float = 0.25,
    seed: int = 42,
    *,
    allow_gas_proxies: bool = True,
    return_metadata: bool = False,
    holdout_fraction: float = 0.0,
):
    """Align measured station/time rows; never fabricate missing stations.

    Six channels per station are PM2.5, PM10, temperature, RH, CO2 and VOC.
    For the legacy CSV only, CO/NO2 may be explicit gas proxies. These are
    disclosed in a warning and exported metadata, not claimed as gas readings.
    Legacy augmentation arguments are retained for call compatibility only;
    augmentation belongs in the training corruption path, never validation.
    """
    import warnings
    if not np.isfinite(holdout_fraction) or not 0 <= holdout_fraction <= .25:
        raise ValueError("holdout_fraction must be finite and between 0 and .25")
    if holdout_fraction and not return_metadata:
        raise ValueError("holdout requires return_metadata=True")

    if (alpha_local, adv_coupling) != (0.62, 0.25):
        raise ValueError("Synthetic station profiles/advection are no longer dataset inputs")
    station_keys = [f"STATION_{i:02d}" for i in range(1, 9)]
    records = {}
    proxy_counts = {"co2_ppm": 0, "gas_proxy": 0}
    from mlops.scripts.station_sources import read_station_manifest
    source_bytes = Path(csv_path).read_bytes()
    source_manifest = read_station_manifest(csv_path, source_bytes)
    if source_manifest is not None:
        allow_gas_proxies = False

    def number(row, key):
        try:
            value = float(row[key])
        except (KeyError, ValueError, TypeError) as exc:
            raise ValueError(f"Missing or invalid {key} for {row.get('station_id')} at {row.get('time')}") from exc
        if not np.isfinite(value):
            raise ValueError(f"Nonfinite {key} for {row.get('station_id')} at {row.get('time')}")
        return value

    def gas(row, name, measured_alias, proxy_key, scale, offset):
        measured = next((key for key in (name, measured_alias) if row.get(key) not in (None, "")), None)
        if measured:
            return number(row, measured)
        if not allow_gas_proxies:
            raise ValueError(f"Missing measured {name}; explicit gas proxy policy is disabled")
        value = number(row, proxy_key) * scale + offset
        proxy_counts[name] += 1
        return value

    with io.StringIO(source_bytes.decode("utf-8-sig"), newline="") as handle:
        for row in csv.DictReader(handle):
            station = row.get("station_id")
            if station not in station_keys:
                raise ValueError(f"Unknown station_id: {station}")
            try:
                stamp = datetime.fromisoformat(row["time"])
            except (KeyError, ValueError, TypeError) as exc:
                raise ValueError(f"Invalid station timestamp: {row.get('time')}") from exc
            at_time = records.setdefault(stamp, {})
            if station in at_time:
                raise ValueError(f"Duplicate station/timestamp: {station}, {stamp}")
            values = [number(row, key) for key in ("pm25", "pm10", "temperature_c", "relative_humidity")]
            values += [gas(row, "co2_ppm", "co2", "co", 1.2, 420.0),
                       gas(row, "gas_proxy", "voc", "no2", 3.0, 100.0)]
            if min(values[0], values[1], values[4], values[5]) < 0 or not 0 <= values[3] <= 100:
                raise ValueError(f"Out-of-range measurement: {station}, {stamp}")
            if source_manifest is not None:
                limits = ((0, 65535), (0, 65535), (-40, 125), (0, 100), (1, 65535), (0, 65535))
                if any(not low <= value <= high for value, (low, high) in zip(values, limits)):
                    raise ValueError(f"Out-of-range physical sensor measurement: {station}, {stamp}")
            at_time[station] = values
    if not records:
        raise ValueError("No multistation measurements")
    times = sorted(records)
    for stamp in times:
        missing = set(station_keys) - records[stamp].keys()
        if missing:
            raise ValueError(f"Incomplete aligned station frame at {stamp}: {sorted(missing)}")
    arr = np.asarray([[value for station in station_keys for value in records[t][station]]
                      for t in times], dtype=np.float32)
    test_start = int((1 - holdout_fraction) * len(arr))
    all_arr, all_times = arr, times
    arr, times = arr[:test_start], times[:test_start]
    split = int(0.8 * len(arr))
    # The buffer is elapsed time, not a synthetic number of rows.
    from datetime import timedelta
    validation_start = times[split - 1] + timedelta(hours=49) if split else times[0]
    val_indices = [i for i in range(split, len(times)) if times[i] >= validation_start]
    if not split or not val_indices:
        raise ValueError("Insufficient aligned data for train/validation plus 48-hour gap")
    train_raw, val_raw = arr[:split], arr[val_indices]
    min_48, max_48 = train_raw.min(axis=0), train_raw.max(axis=0)
    denom = np.maximum(max_48 - min_48, 1e-6)
    result = ((train_raw - min_48) / denom, (val_raw - min_48) / denom, min_48, max_48)
    metadata = {
        "station_order": station_keys,
        "channel_order": ["pm25", "pm10", "temp_c", "rh_percent", "co2_ppm", "gas_proxy"],
        "synthetic_stations": False,
        "station_measurement_provenance": ("supplier-declared physical sensors; hash-bound manifest, not independent field certification"
                                           if source_manifest else "unverified legacy CSV; station IDs do not prove independent sensors"),
        "source_manifest": source_manifest,
        "source_csv_sha256": hashlib.sha256(source_bytes).hexdigest(),
        "dataset_quality": multistation_data_quality(train_raw),
        "augmentation": "training_corruption_only",
        "gas_proxies": {
            "co2_ppm": {"formula": "1.2 * co + 420.0", "count": proxy_counts["co2_ppm"]},
            "gas_proxy": {"formula": "3.0 * no2 + 100.0", "count": proxy_counts["gas_proxy"]},
        },
        "train_count": len(train_raw), "validation_count": len(val_raw),
        "train_end": times[split - 1].isoformat(),
        "validation_start": times[val_indices[0]].isoformat(),
        "validation_end": times[-1].isoformat(),
    }
    if any(proxy_counts.values()):
        warnings.warn(f"Gas proxy channels used (not measured CO2/VOC): {metadata['gas_proxies']}", UserWarning, stacklevel=2)
    print(f" -> Aligned {len(arr)} frames of 8 station-ID groups; source independence checked separately.")
    if holdout_fraction:
        test_indices = [i for i in range(test_start, len(all_times))
                        if all_times[i] > times[-1] + timedelta(hours=48)]
        if not test_indices:
            raise ValueError("Insufficient held-out multistation test history")
        metadata.update(test_start=all_times[test_indices[0]].isoformat(),
                        test_end=all_times[test_indices[-1]].isoformat(), test_count=len(test_indices))
        return (*result, metadata, (all_arr[test_indices] - min_48) / denom)
    return (*result, metadata) if return_metadata else result



def apply_station_masking_and_noise(
    bx: torch.Tensor,
    sigma_min: float = 0.03,
    sigma_max: float = 0.08,
    p_mean: float = 0.8,
) -> Tuple[torch.Tensor, torch.Tensor]:
    """
    Apply Gaussian noise and stochastic masking of 1 to 2 stations to spatial mean or zero.
    """
    B = bx.size(0)
    bx_st = bx.view(B, 8, 6).clone()
    mask_bool = torch.zeros(B, 8, dtype=torch.bool, device=bx.device)

    for i in range(B):
        k = torch.randint(1, 3, (1,)).item()
        masked_indices = torch.randperm(8)[:k]
        mask_bool[i, masked_indices] = True
        unmasked_indices = [s for s in range(8) if s not in masked_indices]

        unmasked_mean = bx_st[i, unmasked_indices, :].mean(dim=0)
        for s in masked_indices:
            if torch.rand(1).item() < p_mean:
                bx_st[i, s, :] = unmasked_mean
            else:
                bx_st[i, s, :] = 0.0

    sigma = torch.empty(B, 1, 1, device=bx.device).uniform_(sigma_min, sigma_max)
    noise = torch.randn_like(bx_st) * sigma
    bx_corrupted = torch.clamp(bx_st + noise, 0.0, 1.0).view(B, 48)

    return bx_corrupted, mask_bool


def compute_msdae_loss(
    x_rec: torch.Tensor,
    x_clean: torch.Tensor,
    mask_bool: torch.Tensor,
    lambda_mask: float = 1.5,
    lambda_spatial: float = 0.5,
    beta: float = 0.02,
) -> torch.Tensor:
    """
    Composite Loss = HuberBase + lambda_mask * HuberMasked + lambda_spatial * SpatialDiff
    """
    loss_base = F.smooth_l1_loss(x_rec, x_clean, beta=beta)

    mask_48 = mask_bool.unsqueeze(-1).expand(-1, -1, 6).reshape(-1, 48)
    if mask_48.sum() > 0:
        loss_mask = F.smooth_l1_loss(x_rec[mask_48], x_clean[mask_48], beta=beta)
    else:
        loss_mask = torch.tensor(0.0, device=x_rec.device)

    rec_st = x_rec.view(-1, 8, 6)
    clean_st = x_clean.view(-1, 8, 6)
    diff_clean = clean_st.unsqueeze(2) - clean_st.unsqueeze(1)
    diff_rec = rec_st.unsqueeze(2) - rec_st.unsqueeze(1)
    loss_spatial = F.smooth_l1_loss(diff_rec, diff_clean, beta=beta)

    return loss_base + lambda_mask * loss_mask + lambda_spatial * loss_spatial


def train_autoencoder(
    epochs: int = 35,
    batch_size: int = 32,
    lr: float = 3e-3,
    save_pt: str = "mlops/models/central_autoencoder.pt",
    save_onnx: str = "mlops/models/central_autoencoder.onnx",
    save_params: str = "mlops/models/central_autoencoder_params.json",
    prepared_data=None,
):
    X_train, X_val, min_48, max_48, data_provenance = (
        prepare_48d_multistation_dataset(return_metadata=True) if prepared_data is None else prepared_data
    )

    # Recompute from the actual supplied arrays so forged/stale metadata cannot
    # bypass the release prerequisite, even through the legacy trainer entrypoint.
    data_quality = multistation_data_quality(X_train * np.maximum(max_48 - min_48, 1e-6) + min_48)
    require_multistation_quality(data_quality)
    data_provenance = {**data_provenance, "dataset_quality": data_quality}

    train_ds = TensorDataset(torch.tensor(X_train), torch.tensor(X_train))
    val_ds = TensorDataset(torch.tensor(X_val), torch.tensor(X_val))

    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True)
    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False)

    model = MultiStationDeepAutoencoder(in_features=48, latent_dim=16)
    total_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"\n=== MÔ HÌNH MASKED DENOISING AUTOENCODER ({total_params:,} THAM SỐ) ===")

    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs, eta_min=1e-5)

    best_val_loss = float("inf")
    best_state_dict = None
    patience = 10
    patience_counter = 0

    print("=== BẮT ĐẦU HUẤN LUYỆN MS-DAE 16D BOTTLENECK ===")
    for epoch in range(1, epochs + 1):
        model.train()
        train_loss = 0.0
        for bx, _ in train_loader:
            optimizer.zero_grad()
            bx_corrupted, mask_bool = apply_station_masking_and_noise(bx)
            rec, z = model(bx_corrupted)
            loss = compute_msdae_loss(rec, bx, mask_bool)
            loss.backward()
            optimizer.step()
            train_loss += loss.item()

        train_loss /= len(train_loader)
        scheduler.step()

        # Đánh giá trên tập val SẠCH (Clean Validation)
        model.eval()
        val_loss = 0.0
        with torch.no_grad():
            for bx, _ in val_loader:
                rec, z = model(bx)
                val_loss += F.smooth_l1_loss(rec, bx, beta=0.02).item()
        val_loss /= len(val_loader)

        if val_loss < best_val_loss:
            best_val_loss = val_loss
            best_state_dict = {k: v.cpu().clone() for k, v in model.state_dict().items()}
            patience_counter = 0
        else:
            patience_counter += 1

        if epoch % 5 == 0 or epoch == epochs:
            print(f"Epoch [{epoch:2d}/{epochs:2d}] - Train Loss: {train_loss:.6f} | Clean Val Loss: {val_loss:.6f}")

        if patience_counter >= patience:
            print(f" -> Early stopping kích hoạt tại epoch {epoch}")
            break

    if best_state_dict is not None:
        os.makedirs(os.path.dirname(save_pt), exist_ok=True)
        torch.save(best_state_dict, save_pt)
        model.load_state_dict(best_state_dict)

    # Đánh giá sai số tái tạo trên tập train sạch để xác lập baseline
    model.eval()
    with torch.no_grad():
        all_recs, _ = model(torch.tensor(X_train))
        recon_errors = np.abs(X_train - all_recs.numpy())
        sample_recon_mse = np.mean((X_train - all_recs.numpy()) ** 2, axis=1)

    mean_err = np.mean(recon_errors, axis=0)
    std_err = np.std(recon_errors, axis=0) + 1e-6
    baseline_mse_mean = float(np.mean(sample_recon_mse))
    baseline_mse_std = float(np.std(sample_recon_mse))

    print(f"\n=== HOÀN TẤT HỌC PHÂN PHỐI DỮ LIỆU SẠCH ===")
    print(f"Sai số tái tạo trung bình (MAE): {float(np.mean(mean_err)):.6f}")
    print(f"MSE mẫu trung bình: {baseline_mse_mean:.6f} (std: {baseline_mse_std:.6f})")

    # Xuất sang ONNX Opset 17
    print(f" -> Xuất mô hình sang ONNX: {save_onnx}...")
    model.load_state_dict(torch.load(save_pt, map_location="cpu", weights_only=True))
    model.eval()

    dummy_in = torch.randn(1, 48, dtype=torch.float32)
    with torch.no_grad():
        py_rec, py_z = model(dummy_in)
        py_rec_np = py_rec.numpy()

    os.makedirs(os.path.dirname(save_onnx), exist_ok=True)
    torch.onnx.export(
        model,
        dummy_in,
        save_onnx,
        export_params=True,
        opset_version=17,
        dynamo=False,
        do_constant_folding=True,
        input_names=["input_features_48d"],
        output_names=["reconstructed_features", "latent_representation"],
        dynamic_axes={
            "input_features_48d": {0: "batch_size"},
            "reconstructed_features": {0: "batch_size"},
            "latent_representation": {0: "batch_size"},
        },
    )

    import onnxruntime as ort
    sess = ort.InferenceSession(save_onnx, providers=["CPUExecutionProvider"])
    onnx_rec, onnx_z = sess.run(None, {"input_features_48d": dummy_in.numpy()})
    parity_diff = float(np.max(np.abs(py_rec_np - onnx_rec)))
    print(f" -> Autoencoder Parity Diff: {parity_diff:.8e} (Hợp lệ < 1e-4)")
    assert parity_diff < 1e-4, f"ONNX parity violation: {parity_diff} >= 1e-4"

    meta = {
        "architecture": "MultiStationDeepAutoencoder",
        "in_features": 48,
        "latent_dim": 16,
        "total_params": total_params,
        "best_val_loss": best_val_loss,
        "data_provenance": data_provenance,
        "parity_diff": parity_diff,
        "min_48": min_48.tolist(),
        "max_48": max_48.tolist(),
        "mean_error": mean_err.tolist(),
        "std_error": std_err.tolist(),
        "baseline_mse_mean": baseline_mse_mean,
        "baseline_mse_std": baseline_mse_std,
    }
    with open(save_params, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    return model, meta


if __name__ == "__main__":
    train_autoencoder()
