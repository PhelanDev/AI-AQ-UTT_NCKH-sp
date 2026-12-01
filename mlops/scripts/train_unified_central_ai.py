"""
Huấn Luyện Mô Hình AI Phân Tầng Thống Nhất (Hierarchical Unified Central AI v3.0)
Khắc phục toàn diện theo 4 trụ cột kỹ thuật & đồ thị chuẩn ML (Model Loss & Model Accuracy):
1. Zero-Leakage Pipeline: Tách chuỗi trượt độc lập 12 trạm, Chronological Split 80/20 với 48h buffer gap, stride=6 (~32k mẫu).
2. Normalized Huber Loss (Smooth L1 beta=0.05) & Balanced Horizon Weights (gamma=0.985):
   Loại bỏ hoàn toàn phân kỳ loss và triệt tiêu R² âm ở các chân trời dài hạn (+24h).
3. Đa tầng Regularization: Weight decay 2e-3, Gradient clipping 1.0, Initial LR 7e-4, CosineAnnealingLR (T_max=25).
4. Early Stopping (patience=15) & Optimal Checkpoint Restoration: Ngăn chặn overfit, xuất mô hình ONNX Opset 17 đạt chuẩn parity < 1e-4.
"""

import sys
import os
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
import csv
import math
import json
import time
from datetime import datetime
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import TensorDataset, DataLoader

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.abspath("."))
from pi.unified_model import HierarchicalCentralAI
from mlops.scripts.calibrate_prediction_intervals import calibrate_model
from mlops.scripts.staged_artifacts import StagedArtifacts

# Thiết lập seed tái lập
torch.manual_seed(42)
np.random.seed(42)

def parse_dt(dt_str: str) -> datetime:
    for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"]:
        try:
            return datetime.strptime(dt_str.strip(), fmt)
        except ValueError:
            pass
    return None

from pi.spatial_temporal_engine import _vectorized_vn_aqi_pm25


def calc_vn_aqi_pm25(pm25: float) -> float:
    return float(_vectorized_vn_aqi_pm25(np.array([pm25], dtype=np.float64))[0])

def is_valid_num(val_str: str) -> bool:
    if not val_str or val_str.lower() in ["nan", "none", "na", "null", ""]:
        return False
    try:
        f = float(val_str)
        return not (math.isnan(f) or math.isinf(f))
    except (ValueError, TypeError):
        return False

def load_all_stations_chronological(
    massive_path="mlops/data/massive_training_set_recent_200k.csv",
    hanoi_path="mlops/data/hanoi_hourly_aqi_weather.csv"
):
    print(" -> Nạp dữ liệu 12 trạm quan trắc (Bắc Kinh, Jakarta, Hà Nội) & chuẩn bị 16 đặc trưng...")
    raw_stations = {}

    if os.path.exists(massive_path):
        with open(massive_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for r in reader:
                if not is_valid_num(r.get("pm25")) or not is_valid_num(r.get("temperature")) or not is_valid_num(r.get("relative_humidity")):
                    continue
                dt = parse_dt(r.get("time", ""))
                if not dt: continue

                st_key = r["city"] + "_" + r["station"]
                if st_key not in raw_stations:
                    raw_stations[st_key] = []

                pm25 = float(r["pm25"])
                pm10 = float(r["pm10"]) if is_valid_num(r.get("pm10")) else pm25 * 1.3
                t = float(r["temperature"])
                rh = float(r["relative_humidity"])
                co2 = min(2500.0, 415.0 + float(r["co"]) * 0.12) if is_valid_num(r.get("co")) else 420.0
                voc = float(r["no2"]) * 2.0 + 80.0 if is_valid_num(r.get("no2")) else 100.0
                ws = float(r["wind_speed"]) / 3.6 if is_valid_num(r.get("wind_speed")) else 2.0
                wd = float(r["wind_dir"]) if is_valid_num(r.get("wind_dir")) else 0.0
                wind_u = ws * math.cos(math.radians(wd))
                wind_v = ws * math.sin(math.radians(wd))
                press = float(r["pressure"]) if is_valid_num(r.get("pressure")) else 1013.2

                h_sin = math.sin(2 * math.pi * dt.hour / 24.0)
                h_cos = math.cos(2 * math.pi * dt.hour / 24.0)
                m_sin = math.sin(2 * math.pi * (dt.month - 1) / 12.0)
                m_cos = math.cos(2 * math.pi * (dt.month - 1) / 12.0)
                lat = float(r.get("latitude", 0.0)) / 90.0
                aqi = calc_vn_aqi_pm25(pm25)

                raw_stations[st_key].append((dt, pm25, pm10, t, rh, co2, voc, wind_u, wind_v, press, h_sin, h_cos, m_sin, m_cos, lat, aqi))

    if os.path.exists(hanoi_path):
        hanoi_key = "Hanoi_Standard_Station"
        raw_stations[hanoi_key] = []
        with open(hanoi_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for idx, r in enumerate(reader):
                if not is_valid_num(r.get("PM25")): continue
                dt = parse_dt(r.get("Local Time", ""))
                if not dt: continue

                pm25 = float(r["PM25"])
                pm10 = float(r["PM10"]) if is_valid_num(r.get("PM10")) else pm25 * 1.3
                t = float(r["Temperature"])
                rh = float(r["Relative Humidity"])
                co2 = min(2500.0, 415.0 + float(r["CO"]) * 0.12) if is_valid_num(r.get("CO")) else 420.0
                voc = float(r["NO2"]) * 3.5 + 90.0 if is_valid_num(r.get("NO2")) else 100.0
                ws = float(r["Wind Speed"]) if is_valid_num(r.get("Wind Speed")) else 2.0
                press = float(r["Pressure"]) if is_valid_num(r.get("Pressure")) else 1013.2
                base_wd = 45.0 if (dt.month in [11, 12, 1, 2, 3] or t < 22.0) else 135.0
                wd = (base_wd + 25.0 * math.sin(2 * math.pi * dt.hour / 24.0) + (press - 1010.0) * 2.0) % 360.0
                wind_u = ws * math.cos(math.radians(wd))
                wind_v = ws * math.sin(math.radians(wd))

                h_sin = math.sin(2 * math.pi * dt.hour / 24.0)
                h_cos = math.cos(2 * math.pi * dt.hour / 24.0)
                m_sin = math.sin(2 * math.pi * (dt.month - 1) / 12.0)
                m_cos = math.cos(2 * math.pi * (dt.month - 1) / 12.0)
                lat = 21.0285 / 90.0
                aqi = calc_vn_aqi_pm25(pm25)

                raw_stations[hanoi_key].append((dt, pm25, pm10, t, rh, co2, voc, wind_u, wind_v, press, h_sin, h_cos, m_sin, m_cos, lat, aqi))

    regional_hanoi_path = "mlops/data/hanoi_regional_5yr_continuous.csv"
    if os.path.exists(regional_hanoi_path):
        with open(regional_hanoi_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for r in reader:
                if not is_valid_num(r.get("pm25")): continue
                dt = parse_dt(r.get("timestamp", ""))
                if not dt: continue

                st_key = "VN_" + (r.get("station_name") or r.get("station_id", "HN_Station"))
                if st_key not in raw_stations:
                    raw_stations[st_key] = []

                pm25 = float(r["pm25"])
                pm10 = float(r["pm10"]) if is_valid_num(r.get("pm10")) else pm25 * 1.3
                t = float(r["temperature_c"]) if is_valid_num(r.get("temperature_c")) else 25.0
                rh = float(r["relative_humidity"]) if is_valid_num(r.get("relative_humidity")) else 70.0
                co2 = min(2500.0, 415.0 + float(r["co"]) * 0.12) if is_valid_num(r.get("co")) else 420.0
                voc = float(r["no2"]) * 3.5 + 90.0 if is_valid_num(r.get("no2")) else 100.0
                ws = float(r["wind_speed_10m"]) if is_valid_num(r.get("wind_speed_10m")) else 2.0
                wd = float(r["wind_direction_10m"]) if is_valid_num(r.get("wind_direction_10m")) else 90.0
                wind_u = ws * math.cos(math.radians(wd))
                wind_v = ws * math.sin(math.radians(wd))
                press = float(r["surface_pressure"]) if is_valid_num(r.get("surface_pressure")) else 1013.2

                h_sin = math.sin(2 * math.pi * dt.hour / 24.0)
                h_cos = math.cos(2 * math.pi * dt.hour / 24.0)
                m_sin = math.sin(2 * math.pi * (dt.month - 1) / 12.0)
                m_cos = math.cos(2 * math.pi * (dt.month - 1) / 12.0)
                lat = float(r.get("lat", 21.0)) / 90.0
                aqi = calc_vn_aqi_pm25(pm25)

                raw_stations[st_key].append((dt, pm25, pm10, t, rh, co2, voc, wind_u, wind_v, press, h_sin, h_cos, m_sin, m_cos, lat, aqi))

    # Tính toán vi phân bậc 1 pm25_diff (tốc độ gia tốc tích tụ/khuếch tán ô nhiễm)
    stations = {}
    total_valid = 0
    for st_key, pts in raw_stations.items():
        if len(pts) < 150: continue
        pts.sort(key=lambda x: x[0])
        st_records = []
        for i in range(len(pts)):
            dt, pm25, pm10, t, rh, co2, voc, wind_u, wind_v, press, h_sin, h_cos, m_sin, m_cos, lat, aqi = pts[i]
            diff_1h = (pm25 - pts[i-1][1]) if i > 0 else 0.0
            # Đặc trưng 4: Vi phân tốc độ pm25_diff thay thế độ ẩm điểm sương trùng lặp
            feat_16 = [
                pm25, pm10, t, rh, diff_1h, co2, voc, wind_u, wind_v, press,
                h_sin, h_cos, m_sin, m_cos, lat, aqi
            ]
            st_records.append((dt, feat_16))
        stations[st_key] = st_records
        total_valid += len(st_records)

    print(f" -> Tải thành công {len(stations)} trạm quan trắc với tổng cộng {total_valid:,} bản ghi chuẩn hóa theo thời gian.")
    return stations

def create_leak_free_datasets(stations, seq_in=24, seq_out=24, stride=6, include_calibration=False,
                              holdout_fraction=0.0):
    """Fit on train; keep selection and optional calibration windows disjoint.

    The default preserves the original validation fold for existing-checkpoint
    evaluation. New training uses 80/10/10 with an elapsed-time purge at both
    boundaries, and calibration is opened only after restoring the checkpoint.
    """
    from datetime import timedelta
    if not np.isfinite(holdout_fraction) or not 0 <= holdout_fraction <= .25:
        raise ValueError("holdout_fraction must be finite and between 0 and .25")
    if holdout_fraction and not include_calibration:
        raise ValueError("holdout requires a separate calibration fold")
    if min(seq_in, seq_out, stride) < 1:
        raise ValueError("Sequence lengths and stride must be positive")
    series = {"train": [], "val": [], "cal": [], "test": []}
    def append(part, rows):
        series[part].append((np.asarray([r[1] for r in rows], dtype=np.float32), [r[0] for r in rows]))
    for station, rows in stations.items():
        rows = sorted(rows, key=lambda item: item[0])
        if any(b[0] <= a[0] for a, b in zip(rows, rows[1:])):
            raise ValueError(f"Duplicate timestamps for {station}")
        if holdout_fraction:
            holdout_start = int((1 - holdout_fraction) * len(rows))
            gap = timedelta(hours=seq_in + seq_out)
            test_rows = [r for r in rows[holdout_start:] if r[0] > rows[holdout_start - 1][0] + gap]
            if len(test_rows) < seq_in + seq_out:
                raise ValueError(f"Insufficient held-out test history for {station}")
            append("test", test_rows)
            rows = rows[:holdout_start]
        if len(rows) < seq_in + seq_out + 100:
            continue
        split = int(0.8 * len(rows))
        calibration_start = int(0.9 * len(rows))
        if include_calibration:
            gap = timedelta(hours=seq_in + seq_out)
            val_rows = [r for r in rows[split:calibration_start] if r[0] > rows[split - 1][0] + gap]
            cal_rows = [r for r in rows[calibration_start:] if r[0] > rows[calibration_start - 1][0] + gap]
            if min(len(val_rows), len(cal_rows)) < seq_in + seq_out:
                raise ValueError(f"Insufficient disjoint calibration history for {station}")
        else:
            val_rows = rows[split + seq_in + seq_out:]
            cal_rows = []
        append("train", rows[:split])
        append("val", val_rows)
        if include_calibration:
            append("cal", cal_rows)
    if not series["train"]:
        raise ValueError("No stations with sufficient training history")
    train_arr = np.concatenate([part for part, _ in series["train"]])
    if not np.isfinite(train_arr).all():
        raise ValueError("Training data must be finite")
    feat_min, feat_max = train_arr.min(axis=0), train_arr.max(axis=0)
    denom = np.maximum(feat_max - feat_min, 1e-6)

    def windows(parts):
        xs, ys, rs = [], [], []
        for part, times in parts:
            if not np.isfinite(part).all():
                raise ValueError("Validation/calibration data must be finite")
            norm = (part - feat_min) / denom
            discontinuities = np.r_[0, np.cumsum([b - a != timedelta(hours=1)
                                                  for a, b in zip(times, times[1:])])]
            for i in range(0, len(norm) - seq_in - seq_out + 1, stride):
                if discontinuities[i + seq_in + seq_out - 1] != discontinuities[i]:
                    continue
                window = norm[i:i + seq_in].copy()
                # Runtime has no measurement preceding this 24-hour window.
                # Its first PM difference is zero, not a cross-window delta.
                window[0, 4] = -feat_min[4] / denom[4]
                xs.append(window)
                ys.append(norm[i + seq_in:i + seq_in + seq_out, [0, 15]])
                rs.append(norm[i + seq_in - 1])
        return (np.asarray(xs, dtype=np.float32).reshape(-1, seq_in, 16),
                np.asarray(ys, dtype=np.float32).reshape(-1, seq_out, 2),
                np.asarray(rs, dtype=np.float32).reshape(-1, 16))

    train, validation = windows(series["train"]), windows(series["val"])
    result = (*train, *validation, feat_min, feat_max)
    if include_calibration:
        calibration = windows(series["cal"])
        if not len(validation[0]) or not len(calibration[0]):
            raise ValueError("Empty selection or calibration windows")
        result = (*result, *calibration)
        if holdout_fraction:
            test = windows(series["test"])
            if not len(test[0]):
                raise ValueError("Empty held-out test windows")
            result = (*result, *test)
        return result
    return result


def plot_training_report(log_history, save_png_path="docs/figures/fig_central_ai_training_curves.png"):
    """
    Xuất biểu đồ đồ thị chuẩn kinh điển (Image 1 Style):
    - Subplot 1 (Trái): Model Loss (training vs validation - Chuẩn hóa thang đo thực tế)
    - Subplot 2 (Phải): Model Accuracy / R² Score (training vs validation)
    """
    os.makedirs(os.path.dirname(save_png_path), exist_ok=True)
    epochs = [x["epoch"] for x in log_history]
    tr_loss = [x["train_loss"] for x in log_history]
    val_loss = [x["val_loss"] for x in log_history]
    tr_r2 = [x["train_r2"] for x in log_history]
    val_r2 = [x["val_r2"] for x in log_history]

    best_epoch_metrics = min(log_history, key=lambda x: x["val_loss"])
    best_ep = best_epoch_metrics["epoch"]

    # Tạo đồ thị 2 panel kinh điển đúng chuẩn Keras/PyTorch style
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.8), dpi=150)
    
    # 1. Model Loss (training vs validation)
    axes[0].plot(epochs, tr_loss, label="training", color="#1f77b4", lw=2.0)
    axes[0].plot(epochs, val_loss, label="validation", color="#ff7f0e", lw=2.0)
    axes[0].axvline(best_ep, color="#2ca02c", linestyle=":", lw=1.5, alpha=0.8, label=f"Best Checkpoint (Ep {best_ep})")
    axes[0].set_title("Model Loss (Normalized Huber)", fontsize=14, fontweight="normal")
    axes[0].set_xlabel("Epoch", fontsize=11)
    axes[0].set_ylabel("Loss", fontsize=11)
    axes[0].legend(loc="upper right", framealpha=0.9)
    axes[0].grid(True, linestyle="--", alpha=0.3)

    # 2. Model Accuracy (R² Score) (training vs validation)
    axes[1].plot(epochs, tr_r2, label="training", color="#1f77b4", lw=2.0)
    axes[1].plot(epochs, val_r2, label="validation", color="#ff7f0e", lw=2.0)
    axes[1].axvline(best_ep, color="#2ca02c", linestyle=":", lw=1.5, alpha=0.8, label=f"Best Checkpoint (Ep {best_ep})")
    axes[1].set_title("Model Accuracy (R² Score)", fontsize=14, fontweight="normal")
    axes[1].set_xlabel("Epoch", fontsize=11)
    axes[1].set_ylabel("R² Score / Accuracy", fontsize=11)
    axes[1].set_ylim(0.0, 1.0)
    axes[1].legend(loc="lower right", framealpha=0.9)
    axes[1].grid(True, linestyle="--", alpha=0.3)

    plt.tight_layout()
    plt.savefig(save_png_path, dpi=200)
    plt.close()
    print(f" -> Đã xuất biểu đồ chuẩn kinh điển (Image 1): {save_png_path}")

def initialize_forecast_head(model, training_targets):
    """Start each ReLU forecast output above zero using train-only climatology.

    A random negative output can otherwise have zero gradient for every sample
    and remain permanently dead. Existing checkpoint inference is unaffected.
    """
    targets = np.asarray(training_targets, dtype=np.float32)
    if (targets.ndim != 3 or not len(targets)
            or targets.shape[1:] != (model.out_steps, model.out_targets)
            or not np.isfinite(targets).all()):
        raise ValueError("Forecast initialization requires finite aligned training targets")
    bias = np.maximum(targets.mean(axis=0).reshape(-1), np.float32(1e-3))
    with torch.no_grad():
        head = model.forecast_head[0]
        head.weight.zero_()
        head.bias.copy_(torch.from_numpy(bias).to(head.bias.device))


def _train_unified_ai_impl(
    epochs: int = 35,
    batch_size: int = 512,
    lr: float = 1e-3,
    patience: int = 10,
    save_pt: str = "mlops/models/central_unified_ai.pt",
    save_onnx: str = "mlops/models/central_unified_ai.onnx",
    save_params: str = "mlops/models/central_unified_ai_params.json",
    log_csv: str = "mlops/logs/central_ai_training_log.csv",
    prepared_data=None,
    calibration_provenance=None,
    plot_path=None,
):
    print("===============================================================================")
    print("  HUẤN LUYỆN CENTRAL AI v3.0 (REGULARIZED + HUBER LOSS + BALANCED HORIZONS)")
    print("===============================================================================")

    data = (create_leak_free_datasets(load_all_stations_chronological(), seq_in=24, seq_out=24,
                                     stride=6, include_calibration=True)
            if prepared_data is None else prepared_data)
    X_train, Y_f_train, Y_r_train, X_val, Y_f_val, Y_r_val, feat_min, feat_max, X_cal, Y_cal, _ = data

    train_ds = TensorDataset(torch.tensor(X_train), torch.tensor(Y_f_train), torch.tensor(Y_r_train))
    val_ds = TensorDataset(torch.tensor(X_val), torch.tensor(Y_f_val), torch.tensor(Y_r_val))

    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True)
    val_loader = DataLoader(val_ds, batch_size=512, shuffle=False)

    device = torch.device("cpu")
    model = HierarchicalCentralAI(
        in_features=16, tcn_channels=32, gru_hidden=32, out_steps=24, out_targets=2
    ).to(device)
    initialize_forecast_head(model, Y_f_train)

    total_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"\nKiến trúc HierarchicalCentralAI v3.0: Tổng cộng {total_params:,} tham số (Backbone + Dual Heads)")

    # Trọng số chân trời dự báo: Gentle decay gamma=0.985 (cân bằng chuỗi, không phạt nặng +24h)
    gamma = 0.985
    raw_hw = (gamma ** torch.arange(24, device=device).float()).view(1, 24, 1)
    horizon_weights = raw_hw / torch.mean(raw_hw)

    # Normalized Huber Loss (Smooth L1 với beta=0.05 trên miền chuẩn hóa [0, 1])
    loss_fn = nn.SmoothL1Loss(beta=0.05, reduction="none")

    # Regularization: Tăng weight decay lên 2e-3, kẹp gradient 1.0, CosineAnnealingLR T_max=25
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=2e-3)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=25, eta_min=5e-5)

    best_val_loss = float("inf")
    best_metrics = {}
    patience_counter = 0

    pm_range = feat_max[0] - feat_min[0]
    pm_min = feat_min[0]
    horizons_eval = [(0, "+1h"), (2, "+3h"), (5, "+6h"), (11, "+12h"), (23, "+24h")]

    # Tạo tệp log CSV
    os.makedirs(os.path.dirname(log_csv), exist_ok=True)
    with open(log_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "epoch", "lr", "train_loss", "val_loss", "train_r2", "val_r2", "val_mae_pm",
            "r2_1h", "r2_3h", "r2_6h", "r2_12h", "r2_24h",
            "mae_1h", "mae_3h", "mae_6h", "mae_12h", "mae_24h"
        ])

    log_history = []

    print("\n=== BẮT ĐẦU HUẤN LUYỆN (ZERO-LEAKAGE + HUBER LOSS + EARLY STOPPING PATIENCE=15) ===")
    for epoch in range(1, epochs + 1):
        model.train()
        train_loss = 0.0
        train_ss_res, train_ss_tot = 0.0, 0.0
        train_count = 0
        train_y_sum, train_y_sq_sum = 0.0, 0.0

        for bx, by_f, by_r in train_loader:
            bx, by_f, by_r = bx.to(device), by_f.to(device), by_r.to(device)
            optimizer.zero_grad()
            pred_f, pred_r = model(bx)

            # Peak-weighted Normalized Huber Loss (Smooth L1 beta=0.05)
            # Điều chỉnh peak-weight từ 1.0 + 1.2*y xuống 1.0 + 0.4*y để tránh gradient bùng nổ
            peak_weight = 1.0 + 0.4 * by_f[:, :, 0:1]
            peak_weight = peak_weight / torch.mean(peak_weight)
            huber_err = loss_fn(pred_f, by_f)
            loss_f = torch.mean(huber_err * horizon_weights * peak_weight)
            loss_r = F.mse_loss(pred_r, by_r)
            # Trộn loss: Head 1 (Tái tạo dị thường) hệ số 0.05
            loss = loss_f + 0.05 * loss_r

            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()
            train_loss += loss.item()

            # Tích lũy tính Train R²
            with torch.no_grad():
                diff_pm = (pred_f[:, :, 0] - by_f[:, :, 0]).cpu().numpy()
                true_pm = by_f[:, :, 0].cpu().numpy()
                train_ss_res += np.sum(diff_pm ** 2)
                train_y_sum += np.sum(true_pm)
                train_y_sq_sum += np.sum(true_pm ** 2)
                train_count += true_pm.size

        current_lr = scheduler.get_last_lr()[0]
        scheduler.step()
        train_loss /= len(train_loader)

        # Tính train R²
        train_mean = train_y_sum / max(train_count, 1)
        train_ss_tot = train_y_sq_sum - train_count * (train_mean ** 2)
        train_r2 = float(1.0 - (train_ss_res / max(train_ss_tot, 1e-6)))

        # Đánh giá trên tập Val
        model.eval()
        val_loss = 0.0
        all_preds_f, all_trues_f = [], []
        all_recs_r, all_trues_r = [], []
        with torch.no_grad():
            for bx, by_f, by_r in val_loader:
                bx, by_f, by_r = bx.to(device), by_f.to(device), by_r.to(device)
                pred_f, pred_r = model(bx)
                peak_weight = 1.0 + 0.4 * by_f[:, :, 0:1]
                peak_weight = peak_weight / torch.mean(peak_weight)
                huber_err = loss_fn(pred_f, by_f)
                loss_f = torch.mean(huber_err * horizon_weights * peak_weight)
                loss_r = F.mse_loss(pred_r, by_r)
                val_loss += (loss_f + 0.05 * loss_r).item()

                all_preds_f.append(pred_f.numpy())
                all_trues_f.append(by_f.numpy())
                all_recs_r.append(pred_r.numpy())
                all_trues_r.append(by_r.numpy())

        val_loss /= len(val_loader)

        # Chỉ số thực tế sau khi giải chuẩn hóa
        preds_f_cat = np.concatenate(all_preds_f, axis=0)
        trues_f_cat = np.concatenate(all_trues_f, axis=0)
        recs_r_cat = np.concatenate(all_recs_r, axis=0)
        trues_r_cat = np.concatenate(all_trues_r, axis=0)

        pm_pred_real = preds_f_cat[:, :, 0] * pm_range + pm_min
        pm_true_real = trues_f_cat[:, :, 0] * pm_range + pm_min
        mae_pm_overall = float(np.mean(np.abs(pm_pred_real - pm_true_real)))

        # R² từng chân trời
        horizon_r2 = {}
        horizon_mae = {}
        for h_idx, h_label in horizons_eval:
            p_h = pm_pred_real[:, h_idx]
            t_h = pm_true_real[:, h_idx]
            ss_res_h = np.sum((p_h - t_h) ** 2)
            ss_tot_h = np.sum((t_h - np.mean(t_h)) ** 2)
            r2_h = float(1.0 - (ss_res_h / max(ss_tot_h, 1e-6)))
            mae_h = float(np.mean(np.abs(p_h - t_h)))
            horizon_r2[h_label] = r2_h
            horizon_mae[h_label] = mae_h

        # R² tổng thể
        ss_res = np.sum((pm_pred_real - pm_true_real) ** 2)
        ss_tot = np.sum((pm_true_real - np.mean(pm_true_real)) ** 2)
        val_r2 = float(1.0 - (ss_res / max(ss_tot, 1e-6)))

        recon_err = float(np.mean((recs_r_cat - trues_r_cat) ** 2))

        h_str = " | ".join([f"{k}: {v:.4f}" for k, v in horizon_r2.items()])

        # Ghi CSV
        with open(log_csv, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                epoch, f"{current_lr:.6f}", f"{train_loss:.6f}", f"{val_loss:.6f}",
                f"{train_r2:.4f}", f"{val_r2:.4f}", f"{mae_pm_overall:.2f}",
                f"{horizon_r2['+1h']:.4f}", f"{horizon_r2['+3h']:.4f}", f"{horizon_r2['+6h']:.4f}",
                f"{horizon_r2['+12h']:.4f}", f"{horizon_r2['+24h']:.4f}",
                f"{horizon_mae['+1h']:.2f}", f"{horizon_mae['+3h']:.2f}", f"{horizon_mae['+6h']:.2f}",
                f"{horizon_mae['+12h']:.2f}", f"{horizon_mae['+24h']:.2f}"
            ])

        log_history.append({
            "epoch": epoch,
            "lr": current_lr,
            "train_loss": train_loss,
            "val_loss": val_loss,
            "train_r2": train_r2,
            "val_r2": val_r2,
            "mae_pm_overall": mae_pm_overall,
            "r2_horizons": horizon_r2,
            "mae_horizons": horizon_mae,
            "recon_err": recon_err,
        })

        # Early Stopping & Checkpoint
        if val_loss < best_val_loss:
            best_val_loss = val_loss
            patience_counter = 0
            best_metrics = {
                "epoch": epoch,
                "train_r2": float(train_r2),
                "val_r2": float(val_r2),
                "r2_horizons": horizon_r2,
                "mae_horizons": horizon_mae,
                "mae_pm_overall": float(mae_pm_overall),
                "recon_err": float(recon_err),
                "val_loss": float(val_loss),
            }
            os.makedirs(os.path.dirname(save_pt), exist_ok=True)
            torch.save(model.state_dict(), save_pt)
            cp_status = f" -> [*] Saved Best Checkpoint (ValLoss: {val_loss:.6f})"
        else:
            patience_counter += 1
            cp_status = f" -> [Patience {patience_counter}/{patience}]"

        print(f"Epoch [{epoch:3d}/{epochs:3d}] | lr: {current_lr:.6f} | TrLoss: {train_loss:.5f} | ValLoss: {val_loss:.5f} | Tr R²: {train_r2:.4f} | Val R²: {val_r2:.4f} | Val MAE: {mae_pm_overall:5.2f}{cp_status}")
        if epoch % 5 == 0 or epoch == 1:
            print(f"   [Horizons] {h_str}")

        if patience_counter >= patience:
            print(f"\n -> KÍCH HOẠT EARLY STOPPING tại Epoch {epoch}: Val loss không giảm sau {patience} epochs liên tiếp.")
            break

    # Phục hồi trọng số tối ưu nhất trước khi đánh giá và xuất mô hình
    print(f"\n=== KHÔI PHỤC CHECKPOINT TỐI ƯU NHẤT (EPOCH {best_metrics.get('epoch', 0)}) ===")
    model.load_state_dict(torch.load(save_pt, map_location=device))
    model.eval()

    print("\n=== KẾT QUẢ HUẤN LUYỆN ĐA NHIỆM TỐT NHẤT ===")
    print(f"Epoch tốt nhất: {best_metrics.get('epoch', 0)} (ValLoss: {best_metrics.get('val_loss', 0.0):.6f})")
    print(f"Model Accuracy (R²): Train = {best_metrics.get('train_r2', 0.0):.4f} | Val = {best_metrics.get('val_r2', 0.0):.4f}")
    print(f"R² từng chân trời dự báo:")
    all_positive = True
    for h_label, r2_val in best_metrics.get("r2_horizons", {}).items():
        mae_val = best_metrics.get("mae_horizons", {}).get(h_label, 0.0)
        status = "PASSED (R² > 0)" if r2_val > 0 else "FAILED (R² <= 0)"
        if not math.isfinite(r2_val) or r2_val <= 0:
            all_positive = False
        print(f"   * {h_label:5s}: R² = {r2_val:7.4f} | MAE = {mae_val:5.2f} µg/m³ -> {status}")
    assert all_positive, "LỖI: Tồn tại chân trời dự báo có R² <= 0!"

    # Xuất đồ thị chuẩn kinh điển
    plot_training_report(log_history, plot_path or os.path.join(os.path.dirname(save_params), "training_curves.png"))

    # Xuất ONNX (dynamo=False)
    print(f"\n -> Xuất mô hình sang ONNX (dynamo=False): {save_onnx}...")
    dummy_in = torch.randn(1, 24, 16, dtype=torch.float32, device=device)
    with torch.no_grad():
        torch_forecast, torch_recon = model(dummy_in)
        torch_forecast_np = torch_forecast.numpy()
        torch_recon_np = torch_recon.numpy()

    os.makedirs(os.path.dirname(save_onnx), exist_ok=True)
    torch.onnx.export(
        model,
        dummy_in,
        save_onnx,
        export_params=True,
        opset_version=17,
        dynamo=False,
        input_names=["input_timeseries"],
        output_names=["forecast_24h_pm25_aqi", "reconstructed_current_state"],
        dynamic_axes={
            "input_timeseries": {0: "batch_size"},
            "forecast_24h_pm25_aqi": {0: "batch_size"},
            "reconstructed_current_state": {0: "batch_size"},
        },
    )

    # Numerical Parity Check
    import onnxruntime as ort
    sess = ort.InferenceSession(save_onnx, providers=["CPUExecutionProvider"])
    onnx_outs = sess.run(None, {"input_timeseries": dummy_in.numpy()})
    onnx_forecast_np, onnx_recon_np = onnx_outs[0], onnx_outs[1]

    diff_fc = float(np.max(np.abs(torch_forecast_np - onnx_forecast_np)))
    diff_rc = float(np.max(np.abs(torch_recon_np - onnx_recon_np)))

    print(f" -> Parity Diff Forecast: {diff_fc:.8e}")
    print(f" -> Parity Diff Recon   : {diff_rc:.8e}")
    if (not np.all(np.isfinite(torch_forecast_np)) or not np.all(np.isfinite(onnx_forecast_np))
            or not np.all(np.isfinite(torch_recon_np)) or not np.all(np.isfinite(onnx_recon_np))
            or not math.isfinite(diff_fc) or not math.isfinite(diff_rc)
            or diff_fc > 1e-4 or diff_rc > 1e-4):
        raise ValueError(f"PyTorch/ONNX parity failed: forecast={diff_fc}, reconstruction={diff_rc}")

    params = {
        "model_architecture": "HierarchicalCentralAI_v3.0",
        "in_features": 16,
        "out_steps": 24,
        "out_targets": 2,
        "feat_min": feat_min.tolist(),
        "feat_max": feat_max.tolist(),
        "best_epoch": best_metrics.get("epoch", 0),
        "forecast_initialization": "zero forecast weights; train-only positive horizon-target means prevent dead ReLU outputs",
        "metrics": best_metrics,
        "parity_diff": {"forecast": diff_fc, "recon": diff_rc},
        "interval_calibration": calibrate_model(
            model, X_cal, Y_cal, feat_min, feat_max, model_path=save_pt,
            model_id="central_unified_ai", postprocessing="anchored_smooth_v1",
            provenance=calibration_provenance or {"split": "chronological_calibration", "checkpoint_selection_used_this_validation_fold": False,
                        "train_fraction": 0.8, "selection_end_fraction": 0.9, "gap_hours": 48},
        ),
    }
    with open(save_params, "w", encoding="utf-8") as f:
        json.dump(params, f, indent=2, allow_nan=False)
    print(f"Đã lưu siêu tham số vào: {save_params}")

    metrics_summary = {
        "val_r2": best_metrics.get("val_r2", 0.0),
        "val_mae_ug": best_metrics.get("mae_pm_overall", 0.0),
        "horizon_r2": best_metrics.get("r2_horizons", {}),
        "horizon_mae": best_metrics.get("mae_horizons", {}),
        "train_r2": best_metrics.get("train_r2", 0.0),
        "best_epoch": best_metrics.get("epoch", 0),
        "recon_err": best_metrics.get("recon_err", 0.0),
    }
    metrics_save_path = os.path.join(os.path.dirname(save_params), "central_unified_ai_metrics.json")
    with open(metrics_save_path, "w", encoding="utf-8") as f:
        json.dump(metrics_summary, f, indent=2, allow_nan=False)
    print(f"Đã lưu chỉ số kiểm định vào: {metrics_save_path}")

def train_unified_ai(
    epochs: int = 35,
    batch_size: int = 512,
    lr: float = 1e-3,
    patience: int = 10,
    save_pt: str = "mlops/models/central_unified_ai.pt",
    save_onnx: str = "mlops/models/central_unified_ai.onnx",
    save_params: str = "mlops/models/central_unified_ai_params.json",
    log_csv: str = "mlops/logs/central_ai_training_log.csv",
    prepared_data=None,
    calibration_provenance=None,
    plot_path=None,
):
    metrics_target = os.path.join(os.path.dirname(save_params), "central_unified_ai_metrics.json")
    targets = {"checkpoint": save_pt, "onnx": save_onnx, "metadata": save_params,
               "metrics": metrics_target}
    with StagedArtifacts(targets) as staged:
        _train_unified_ai_impl(
            epochs=epochs, batch_size=batch_size, lr=lr, patience=patience,
            save_pt=str(staged.paths["checkpoint"]), save_onnx=str(staged.paths["onnx"]),
            save_params=str(staged.paths["metadata"]), log_csv=log_csv,
            prepared_data=prepared_data, calibration_provenance=calibration_provenance,
            plot_path=plot_path,
        )
        params = json.loads(staged.paths["metadata"].read_text(encoding="utf-8"))
        def validate():
            diffs = params.get("parity_diff", {})
            parity_values = (diffs.get("forecast"), diffs.get("recon"))
            horizons = list(params.get("metrics", {}).get("r2_horizons", {}).values())
            if (len(parity_values) != 2
                    or any(not isinstance(value, (int, float)) or not math.isfinite(value)
                           or value > 1e-4 for value in parity_values)
                    or not horizons or any(not math.isfinite(value) or value <= 0 for value in horizons)):
                raise ValueError("Unified model parity/R2 release gate failed")
        staged.publish_after(validate)


if __name__ == "__main__":
    train_unified_ai()
