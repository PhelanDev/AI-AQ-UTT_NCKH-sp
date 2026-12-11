"""Generate verified progress roadmap and AI learning figures for D:/AQ report.

Reads authentic CSV/JSON metrics and runs a read-only SingleStationForecasterNet
training trace into a scratch JSON file (never modifying mlops/models/).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mlops.scripts.train_single_station_forecaster import (
    _concatenate_window_folds,
    build_contiguous_windows,
    compute_normalizer_bounds,
    load_vietnam_4ch_stations,
    split_pooled_stations_chronological,
)
from pi.single_station_model import (
    SingleStationForecasterNet,
    normalize_single_station_features,
)

FIG_DIR = ROOT / "docs" / "figures"
SCRATCH_TRACE = Path(
    r"C:\Users\LEGION\.gemini\antigravity\brain\13927a9b-2643-49ec-8d3d-d8ff0d2eb7db\scratch\single_station_learning_curve.json"
)

# Validated dataviz-craft light-mode categorical palette (passes CVD & contrast >= 3:1)
BLUE = "#0072B2"
ORANGE = "#D55E00"
GREEN = "#009E73"
INK = "#1E293B"
MUTED = "#475569"
BORDER = "#CBD5E1"
GRID = "#E2E8F0"
SLATE_LINE = "#64748B"
CARD_BG = "#F8FAFC"


def _apply_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["DejaVu Sans", "Segoe UI", "Arial"],
            "axes.edgecolor": BORDER,
            "axes.linewidth": 0.9,
            "axes.labelcolor": INK,
            "axes.titlecolor": INK,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "text.color": INK,
            "figure.facecolor": "#FFFFFF",
            "axes.facecolor": "#FFFFFF",
            "savefig.facecolor": "#FFFFFF",
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )


def _r2(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    ss_res = float(np.sum((y_true - y_pred) ** 2))
    ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
    return 1.0 - ss_res / max(ss_tot, 1e-12)


def collect_single_station_trace(trace_path: Path, reuse_trace: bool) -> dict:
    if reuse_trace and trace_path.exists():
        return json.loads(trace_path.read_text(encoding="utf-8"))

    trace_path.parent.mkdir(parents=True, exist_ok=True)
    seed = 42
    epochs = 30
    hidden_size = 32
    torch.manual_seed(seed)
    np.random.seed(seed)

    stations, dropped = load_vietnam_4ch_stations()
    pooled_splits = split_pooled_stations_chronological(stations, gap_hours=48)
    folds = {k: ([], []) for k in ("train", "val", "calib", "test")}
    hanoi_test = ([], [])

    for sid, _ in stations.items():
        sp = pooled_splits[sid]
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
    X_hn, _ = _concatenate_window_folds(zip(hanoi_test[0], hanoi_test[1]), "hanoi_test")

    feat_min, feat_max = compute_normalizer_bounds(X_tr)
    pm_scale = float(max(feat_max[0] - feat_min[0], 1e-6))

    X_tr_n = normalize_single_station_features(X_tr, feat_min, feat_max)
    X_va_n = normalize_single_station_features(X_va, feat_min, feat_max)
    Y_tr_n = (Y_tr - feat_min[0]) / pm_scale
    Y_va_n = (Y_va - feat_min[0]) / pm_scale

    model = SingleStationForecasterNet(in_features=9, hidden_size=hidden_size, out_steps=24)
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-3)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    loss_fn = nn.SmoothL1Loss(beta=0.05, reduction="none")
    h_weights = torch.tensor(0.985 ** np.arange(24), dtype=torch.float32)
    h_weights = h_weights / h_weights.mean()

    loader = DataLoader(
        TensorDataset(torch.from_numpy(X_tr_n), torch.from_numpy(Y_tr_n)),
        batch_size=256,
        shuffle=True,
    )
    x_va_t = torch.from_numpy(X_va_n)
    y_va_t = torch.from_numpy(Y_va_n)

    best_val = float("inf")
    best_epoch = 0
    stale = 0
    history = []

    for ep in range(1, epochs + 1):
        model.train()
        batch_losses = []
        for xb, yb in loader:
            opt.zero_grad()
            loss = (loss_fn(model(xb), yb) * h_weights).mean()
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            batch_losses.append(float(loss.item()))
        sched.step()

        model.eval()
        with torch.no_grad():
            pred_va_n = model(x_va_t)
            val_loss = float((loss_fn(pred_va_n, y_va_t) * h_weights).mean().item())
            pred_va_pm = np.maximum(0.0, pred_va_n.numpy() * pm_scale + float(feat_min[0]))

        val_mae = float(np.mean(np.abs(Y_va - pred_va_pm)))
        row = {
            "epoch": ep,
            "lr": float(opt.param_groups[0]["lr"]),
            "train_loss": float(np.mean(batch_losses)),
            "val_loss": val_loss,
            "val_mae_pm": val_mae,
            "val_r2_overall": _r2(Y_va.ravel(), pred_va_pm.ravel()),
            "val_r2_1h": _r2(Y_va[:, 0], pred_va_pm[:, 0]),
            "val_r2_6h": _r2(Y_va[:, 5], pred_va_pm[:, 5]),
            "val_r2_12h": _r2(Y_va[:, 11], pred_va_pm[:, 11]),
            "val_r2_24h": _r2(Y_va[:, 23], pred_va_pm[:, 23]),
        }
        history.append(row)
        print(
            f"[GRU trace] ep {ep}/{epochs}: train={row['train_loss']:.5f} val={val_loss:.5f} mae={val_mae:.2f}",
            flush=True,
        )

        if val_loss < best_val - 1e-6:
            best_val = val_loss
            best_epoch = ep
            stale = 0
        else:
            stale += 1
            if stale >= 8:
                break

    payload = {
        "note": "Read-only learning curve replay under pooled chronological split (post 03/12 fix). No model artifacts written.",
        "seed": seed,
        "max_epochs": epochs,
        "patience": 8,
        "stations_used": list(stations.keys()),
        "duplicate_stations_dropped": dropped,
        "pooled_split_windows": {
            "train": int(len(X_tr)),
            "val": int(len(X_va)),
            "calib": int(len(X_ca)),
            "test": int(len(X_te)),
            "hanoi_test": int(len(X_hn)),
        },
        "best_epoch": best_epoch,
        "best_val_loss": best_val,
        "history": history,
    }
    trace_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def plot_fig1_roadmap() -> Path:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 5.4), gridspec_kw={"width_ratios": [1.35, 1.0]})

    # Panel (a): 5 phases from 02/11 to 03/12
    phases = [
        ("GĐ 5 (02/12 - 03/12)", "GRU 4 kênh mặc định, VN-AQI QĐ 1459,\nnối S8/SGP41 và đợt vá Codex 6.1 Ultra", 30.0, 2.2, BLUE),
        ("GĐ 4 (17/11 - 30/11)", "Hai đợt kiểm toán (16 lỗi + 31 phát hiện),\nđánh giá lại M1, M3, V5 trên dữ liệu thật", 15.0, 13.5, ORANGE),
        ("GĐ 3 (13/11 - 23/11)", "Đại tu Dashboard web/mobile, bản đồ UTT\nvà đồng bộ biểu đồ dự báo 24 giờ", 11.0, 10.5, GREEN),
        ("GĐ 2 (08/11 - 11/11)", "Firmware chu kỳ 15p, LCD ST7789,\nAQ_Lite và huấn luyện lại 4 mô hình", 6.0, 3.8, BLUE),
        ("GĐ 1 (02/11 - 06/11)", "Khởi tạo hệ thống lõi, sửa BUG-01..07\nvà mở rộng bộ dữ liệu 5 năm", 0.0, 4.5, GREEN),
    ]

    for idx, (label, desc, start, dur, color) in enumerate(phases):
        ax1.barh(idx, dur, left=start, height=0.46, color=color, alpha=0.90, edgecolor=color)
        if idx == 0:
            ax1.text(start - 0.8, idx, desc, va="center", ha="right", fontsize=8.3, color=INK)
        else:
            ax1.text(start + dur + 0.8, idx, desc, va="center", ha="left", fontsize=8.3, color=INK)

    ax1.set_yticks(range(len(phases)))
    ax1.set_yticklabels([p[0] for p in phases], fontsize=9.2, fontweight="bold", color=INK)
    ax1.set_xlim(-1.0, 50.0)
    ax1.set_xticks([0, 6, 11, 15, 21, 31])
    ax1.set_xticklabels(["02/11", "08/11", "13/11", "17/11", "23/11", "03/12"], fontsize=8.5)
    ax1.set_xlabel("Mốc thời gian phát triển (năm 2026)", fontsize=9.5, fontweight="bold")
    ax1.set_title("(a) Lộ trình 5 giai đoạn từ khởi tạo đến 03/12/2026", fontsize=10.5, fontweight="bold", pad=10, loc="left")
    ax1.grid(axis="x", color=GRID, linestyle="--", linewidth=0.8)
    ax1.set_axisbelow(True)

    # Panel (b): Verified automated checks on 03/12/2026
    checks = [
        ("Pytest toàn repo\n(3 lỗi thuộc M1 ESP)", 819, 822, BLUE),
        ("Hợp đồng mục tiêu\n(đợt vá 03/12)", 163, 163, GREEN),
        ("Chu kỳ 15p C++ native\n(g++ trên Windows)", 18, 18, GREEN),
        ("Toàn vẹn ONNX\n(onnx.checker full_check)", 9, 9, GREEN),
    ]
    y_pos = np.arange(len(checks))[::-1]
    for y, (name, passed, total, col) in zip(y_pos, checks):
        pct = 100.0 * passed / total
        ax2.barh(y, 100.0, height=0.50, color=GRID, edgecolor=BORDER, linewidth=0.8)
        ax2.barh(y, pct, height=0.50, color=col, alpha=0.9)
        ax2.text(
            pct + 1.5 if pct < 92 else pct - 2.0,
            y,
            f"{passed}/{total} ({pct:.1f}%)",
            va="center",
            ha="left" if pct < 92 else "right",
            fontsize=8.8,
            fontweight="bold",
            color=INK if pct < 92 else "#FFFFFF",
        )

    ax2.set_yticks(y_pos)
    ax2.set_yticklabels([c[0] for c in checks], fontsize=9.0, fontweight="bold", color=INK)
    ax2.set_xlim(0, 105)
    ax2.set_xlabel("Tỷ lệ vượt qua (%)", fontsize=9.5, fontweight="bold")
    ax2.set_title("(b) Kết quả kiểm chứng tự động ngày 03/12/2026", fontsize=10.5, fontweight="bold", pad=10, loc="left")
    ax2.grid(axis="x", color=GRID, linestyle="--", linewidth=0.8)
    ax2.set_axisbelow(True)

    fig.suptitle(
        "Lộ trình phát triển dự án AI-AQ-UTT và trạng thái kiểm thử sau đợt vá 03/12/2026",
        fontsize=12.0,
        fontweight="bold",
        y=1.02,
    )
    plt.tight_layout(w_pad=2.5)
    out = FIG_DIR / "fig_progress_roadmap_2026_12.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.18)
    plt.close(fig)
    return out


def plot_fig2_architecture() -> Path:
    fig, ax = plt.subplots(figsize=(11.5, 6.4))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    def box(x, y, w, h, title, body, edge_color, fill_color="#FFFFFF", title_color=None):
        patch = FancyBboxPatch(
            (x, y), w, h,
            boxstyle="round,pad=0.6,rounding_size=1.8",
            linewidth=1.5,
            edgecolor=edge_color,
            facecolor=fill_color,
        )
        ax.add_patch(patch)
        ax.text(
            x + 1.8, y + h - 2.6, title,
            fontsize=10.0, fontweight="bold", color=title_color or edge_color,
            va="top", ha="left",
        )
        ax.text(
            x + 1.8, y + h - 6.2, body,
            fontsize=8.8, color=INK, va="top", ha="left", linespacing=1.45,
        )

    # Banner
    banner = FancyBboxPatch(
        (2, 90.0), 96, 8.5,
        boxstyle="round,pad=0.4,rounding_size=1.5",
        linewidth=0, facecolor="#1B365D",
    )
    ax.add_patch(banner)
    ax.text(
        50, 95.8,
        "KIẾN TRÚC HỆ THỐNG ĐANG TRIỂN KHAI (PHIÊN BẢN TRẠM ĐƠN THỰC TẾ 03/12/2026)",
        color="#FFFFFF", fontsize=10.8, fontweight="bold", ha="center", va="center",
    )
    ax.text(
        50, 92.2,
        "Trạm đo STATION_01 (UTT, 54 Triều Khúc)  |  Luồng ESP32-S3 -> Raspberry Pi Gateway -> Dashboard",
        color="#E2E8F0", fontsize=8.6, ha="center", va="center",
    )

    # Tier 1 container
    t1 = FancyBboxPatch(
        (2, 54.0), 96, 33.0,
        boxstyle="round,pad=0.5,rounding_size=1.8",
        linewidth=1.6, edgecolor=BLUE, facecolor=CARD_BG,
    )
    ax.add_patch(t1)
    ax.text(4, 85.4, "TẦNG 1: THIẾT BỊ BIÊN ESP32-S3 (CHU KỲ 15 PHÚT, TIẾT KIỆM NĂNG LƯỢNG)", fontsize=10.0, fontweight="bold", color=BLUE, va="top")

    box(
        4, 56.0, 29, 24.0,
        "1. Thu mẫu cảm biến",
        "- 2x PMS7003 + SHT40 (burst 30 mẫu,\n  lọc trung bình cắt ngọn 20%).\n- SenseAir S8 (UART0, đồng bộ 0xFE).\n- SGP41 (I2C 0x59, tắt heater 0x3615\n  trước Deep Sleep).",
        BLUE, "#FFFFFF",
    )
    box(
        35.5, 56.0, 29, 24.0,
        "2. Suy luận TinyML M1",
        "- StandardMLPLite INT8 (833 tham số,\n  1.056 B hằng số flash).\n- Kiểm tra miền đầu vào an toàn.\n- Khi thiếu kênh khí hoặc vượt ngưỡng:\n  hạ cấp tự động về raw_degraded.",
        ORANGE, "#FFFFFF",
    )
    box(
        67, 56.0, 29, 24.0,
        "3. Lưu RTC & truyền tin",
        "- Gửi HTTP POST JSON lên Pi.\n- Chờ ACK trước khi xóa gói.\n- Mất mạng: dồn vào hàng đợi RTC\n  (giới hạn tối đa 256 gói).\n- Màn hình ST7789 + Deep Sleep.",
        GREEN, "#FFFFFF",
    )

    # Arrows inside Tier 1
    for x0, x1 in [(33.3, 35.2), (64.8, 66.7)]:
        ax.add_patch(FancyArrowPatch((x0, 68), (x1, 68), arrowstyle="-|>", mutation_scale=13, lw=1.6, color=SLATE_LINE))

    # Arrow Tier 1 -> Tier 2
    ax.add_patch(FancyArrowPatch((20, 53.5), (20, 46.2), arrowstyle="-|>", mutation_scale=16, lw=2.0, color=BLUE))
    ax.text(
        22.0, 49.9,
        "HTTP POST /api/telemetry + ACK  (pm25, pm10, temp_c, rh_percent, status; null khí khi vắng)",
        fontsize=8.2, fontweight="bold", color=BLUE, va="center", ha="left",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#FFFFFF", edgecolor=BORDER, lw=0.9),
    )

    # Tier 2 container
    t2 = FancyBboxPatch(
        (2, 12.5), 96, 33.0,
        boxstyle="round,pad=0.5,rounding_size=1.8",
        linewidth=1.6, edgecolor=GREEN, facecolor=CARD_BG,
    )
    ax.add_patch(t2)
    ax.text(4, 43.9, "TẦNG 2: GATEWAY CỤC BỘ RASPBERRY PI (AQServerState + SQLite + Dashboard)", fontsize=10.0, fontweight="bold", color=GREEN, va="top")

    box(
        4, 14.5, 29, 24.0,
        "4. Lưu trữ & VN-AQI",
        "- SQLite TelemetryStore, giữ lịch sử\n  bền vững kèm provenance thật/demo.\n- Khóa state.lock đồng bộ đọc/ghi.\n- Chuẩn VN-AQI QĐ 1459/QĐ-TCMT\n  thống nhất 7 bậc (half-up).",
        GREEN, "#FFFFFF",
    )
    box(
        35.5, 14.5, 29, 24.0,
        "5. Dự báo Neural 4 kênh",
        "- SingleStationForecasterNet mặc định\n  (GRU dư 1 tầng, 9 đặc trưng, 4.920\n  tham số, ~22 KB ONNX).\n- Thời gian suy luận ~1.42 ms (CPU).\n- Khoảng tin cậy dư P10/P90 + MAD.",
        BLUE, "#FFFFFF",
    )
    box(
        67, 14.5, 29, 24.0,
        "6. Web Dashboard & API",
        "- REST API (status, telemetry, forecast,\n  spatial-map), polling 15 giây.\n- Leaflet tọa độ UTT 20.983688,\n  105.797477 + Chart.js 24 giờ.\n- Cảnh báo dữ liệu cũ và mất kết nối.",
        GREEN, "#FFFFFF",
    )

    for x0, x1 in [(33.3, 35.2), (64.8, 66.7)]:
        ax.add_patch(FancyArrowPatch((x0, 26.5), (x1, 26.5), arrowstyle="-|>", mutation_scale=13, lw=1.6, color=SLATE_LINE))

    # Footer note distinguishing research models
    footer_box = FancyBboxPatch(
        (2, 2.0), 96, 8.0,
        boxstyle="round,pad=0.4,rounding_size=1.2",
        linewidth=1.0, edgecolor=BORDER, facecolor="#FFFBEB",
    )
    ax.add_patch(footer_box)
    ax.text(
        4, 6.0,
        "Lưu ý phân vai mô hình: Các mô hình đa trạm/nghiên cứu (HierarchicalCentralAI V5, DilatedTCNBiGRU M2, Autoencoder M3) vẫn nằm trong\n"
        "repo nhưng KHÔNG chạy mặc định ở gateway 1 trạm. Khi gắn SGP41 (sraw_voc > 1089), ESP về raw_degraded tới khi hiệu chuẩn lại M1.",
        fontsize=8.0, color=INK, va="center", ha="left", linespacing=1.35,
    )

    out = FIG_DIR / "fig_system_architecture_current.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)
    return out


def plot_fig3_single_station_learning(trace: dict) -> Path:
    hist = trace["history"]
    epochs = [r["epoch"] for r in hist]
    tr_loss = [r["train_loss"] for r in hist]
    va_loss = [r["val_loss"] for r in hist]
    r2_1h = [r["val_r2_1h"] for r in hist]
    r2_6h = [r["val_r2_6h"] for r in hist]
    r2_24h = [r["val_r2_24h"] for r in hist]

    best_ep = trace["best_epoch"]
    best_row = next(r for r in hist if r["epoch"] == best_ep)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.9))

    # Panel (a): Loss curves
    ax1.plot(epochs, tr_loss, color=BLUE, linewidth=2.2, marker="o", markersize=4, label="Train SmoothL1 Loss")
    ax1.plot(epochs, va_loss, color=ORANGE, linewidth=2.2, linestyle="--", marker="s", markersize=4, label="Validation SmoothL1 Loss")
    ax1.axvline(best_ep, color=SLATE_LINE, linestyle=":", linewidth=1.3)
    ax1.scatter([best_ep], [best_row["val_loss"]], color=ORANGE, s=85, zorder=6, edgecolor="#FFFFFF", linewidth=1.5)
    ann_x = max(2.0, best_ep - 10.5) if best_ep > len(epochs) * 0.55 else min(len(epochs) - 2.0, best_ep + 1.5)
    ax1.annotate(
        f"Best Epoch {best_ep}\nval_loss = {best_row['val_loss']:.5f}\nval_MAE = {best_row['val_mae_pm']:.2f} µg/m³",
        xy=(best_ep, best_row["val_loss"]),
        xytext=(ann_x, 0.0102),
        fontsize=8.6,
        bbox=dict(boxstyle="round,pad=0.35", facecolor=CARD_BG, edgecolor=BORDER),
        arrowprops=dict(arrowstyle="->", color=SLATE_LINE, lw=1.1),
    )
    ax1.set_title("(a) Hàm mất mát Train và Validation theo Epoch", fontsize=10.5, fontweight="bold", loc="left", pad=10)
    ax1.set_xlabel("Epoch (Tối đa 30 epoch, early stopping patience=8)", fontsize=9.3, fontweight="bold")
    ax1.set_ylabel("SmoothL1 Loss (trọng số suy giảm theo giờ)", fontsize=9.3, fontweight="bold")
    step = 2 if len(epochs) > 15 else 1
    ax1.set_xticks(epochs[::step])
    ax1.grid(True, color=GRID, linestyle="--", linewidth=0.8)
    ax1.legend(frameon=True, facecolor="#FFFFFF", edgecolor=BORDER, fontsize=8.8, loc="upper right")

    # Panel (b): Validation R2 across horizons
    ax2.plot(epochs, r2_1h, color=BLUE, linewidth=2.2, marker="o", markersize=4, label="Mốc +1h")
    ax2.plot(epochs, r2_6h, color=GREEN, linewidth=2.2, marker="^", markersize=4.5, label="Mốc +6h")
    ax2.plot(epochs, r2_24h, color=ORANGE, linewidth=2.2, marker="s", markersize=4, label="Mốc +24h")
    ax2.axvline(best_ep, color=SLATE_LINE, linestyle=":", linewidth=1.3)

    # Direct labels at best_ep
    dx = -1.8 if best_ep > len(epochs) * 0.75 else 0.35
    for val, col, dy in [
        (best_row["val_r2_1h"], BLUE, -0.065),
        (best_row["val_r2_6h"], GREEN, 0.038),
        (best_row["val_r2_24h"], ORANGE, 0.038),
    ]:
        ax2.scatter([best_ep], [val], color=col, s=55, zorder=6)
        ax2.text(best_ep + dx, val + dy, f"{val:.3f}", fontsize=8.5, fontweight="bold", color=col)

    ax2.set_title("(b) Hệ số R² trên tập Validation theo các mốc dự báo", fontsize=10.5, fontweight="bold", loc="left", pad=10)
    ax2.set_xlabel("Epoch", fontsize=9.3, fontweight="bold")
    ax2.set_ylabel("Validation R² (PM2.5 µg/m³)", fontsize=9.3, fontweight="bold")
    ax2.set_xticks(epochs[::step])
    ax2.set_ylim(0.0, 1.02)
    ax2.grid(True, color=GRID, linestyle="--", linewidth=0.8)
    ax2.legend(frameon=True, facecolor="#FFFFFF", edgecolor=BORDER, fontsize=8.8, loc="center left", bbox_to_anchor=(0.02, 0.68))

    w = trace["pooled_split_windows"]
    fig.suptitle(
        f"Quá trình học SingleStationForecasterNet (GRU 4 kênh, 4.920 tham số) | Bộ chia gộp thời gian 03/12: Train {w['train']:,} / Val {w['val']:,} cửa sổ",
        fontsize=11.0,
        fontweight="bold",
        y=1.03,
    )
    plt.tight_layout(w_pad=2.4)
    out = FIG_DIR / "fig_single_station_gru_learning.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.18)
    plt.close(fig)
    return out


def plot_fig4_single_station_benchmark() -> Path:
    params = json.loads((ROOT / "mlops" / "models" / "single_station_forecaster_params.json").read_text(encoding="utf-8"))
    all_m = params["holdout_test_metrics"]
    hn_m = params["hanoi_holdout_metrics"]
    horizons = ["+1h", "+3h", "+6h", "+12h", "+24h"]
    x = np.arange(len(horizons))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.9))

    models = [
        ("neural", "GRU 4 kênh (mặc định Pi)", BLUE, "o", "-"),
        ("persistence", "Persistence (giữ nguyên hiện tại)", GREEN, "s", "--"),
        ("damped_holt", "Damped Holt (thống kê cũ)", ORANGE, "^", "-."),
    ]

    # Panel (a): All-VN Holdout MAE
    for key, label, col, mk, ls in models:
        vals = [all_m[key]["mae_horizons"][h] for h in horizons]
        overall_mae = all_m[key]["mae_overall"]
        ax1.plot(x, vals, color=col, marker=mk, linestyle=ls, linewidth=2.2, markersize=6, label=f"{label} (TB: {overall_mae:.2f})")
        offset = -1.6 if key == "neural" else (0.9 if key == "persistence" else 0.9)
        ax1.text(x[-1] + 0.08, vals[-1] + offset * 0.4, f"{vals[-1]:.1f}", fontsize=8.5, fontweight="bold", color=col, va="center")

    ax1.set_xticks(x)
    ax1.set_xticklabels(horizons, fontsize=9.2, fontweight="bold")
    ax1.set_xlim(-0.2, 4.55)
    ax1.set_ylim(0, 32)
    ax1.set_xlabel("Mốc dự báo tương lai", fontsize=9.3, fontweight="bold")
    ax1.set_ylabel("MAE (µg/m³) - Thấp hơn là tốt hơn", fontsize=9.3, fontweight="bold")
    ax1.set_title("(a) Sai số MAE trên Holdout toàn Việt Nam (n = 2.254 cửa sổ)", fontsize=10.3, fontweight="bold", loc="left", pad=10)
    ax1.grid(True, color=GRID, linestyle="--", linewidth=0.8)
    ax1.legend(frameon=True, facecolor="#FFFFFF", edgecolor=BORDER, fontsize=8.4, loc="upper left")

    # Panel (b): Hanoi Holdout R2
    ax2.axhline(0.0, color=SLATE_LINE, linestyle=":", linewidth=1.5, label="Ngưỡng R² = 0 (mức trung bình)")
    for key, label, col, mk, ls in models:
        vals = [hn_m[key]["r2_horizons"][h] for h in horizons]
        overall_r2 = hn_m[key]["r2_overall"]
        ax2.plot(x, vals, color=col, marker=mk, linestyle=ls, linewidth=2.2, markersize=6, label=f"{label} (TB: {overall_r2:.3f})")
        dy = -0.06 if key == "persistence" else 0.0
        ax2.text(x[-1] + 0.08, vals[-1] + dy, f"{vals[-1]:.3f}", fontsize=8.5, fontweight="bold", color=col, va="center")

    ax2.set_xticks(x)
    ax2.set_xticklabels(horizons, fontsize=9.2, fontweight="bold")
    ax2.set_xlim(-0.2, 4.6)
    ax2.set_ylim(-1.25, 1.05)
    ax2.set_xlabel("Mốc dự báo tương lai", fontsize=9.3, fontweight="bold")
    ax2.set_ylabel("Hệ số xác định R² - Cao hơn là tốt hơn", fontsize=9.3, fontweight="bold")
    ax2.set_title("(b) Hệ số R² trên Holdout riêng Hà Nội (n = 1.590 cửa sổ)", fontsize=10.3, fontweight="bold", loc="left", pad=10)
    ax2.grid(True, color=GRID, linestyle="--", linewidth=0.8)
    ax2.legend(frameon=True, facecolor="#FFFFFF", edgecolor=BORDER, fontsize=8.4, loc="lower left")

    fig.suptitle(
        f"Đối chứng độc lập SingleStationForecasterNet trên dữ liệu thực (Độ phủ khoảng 80% thực nghiệm: {all_m['independent_interval_coverage_80']*100:.2f}%)",
        fontsize=11.0,
        fontweight="bold",
        y=1.03,
    )
    plt.tight_layout(w_pad=2.4)
    out = FIG_DIR / "fig_single_station_holdout_benchmark.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.18)
    plt.close(fig)
    return out


def _read_csv_rows(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8") as f:
        return [{k: float(v) for k, v in row.items()} for row in csv.DictReader(f)]


def plot_fig5_central_v5() -> Path:
    prod_rows = _read_csv_rows(ROOT / "mlops" / "logs" / "central_ai_training_log.csv")
    align_rows = _read_csv_rows(ROOT / "mlops" / "runs" / "2026-11-30-retraining-v5-runtime-aligned" / "v5" / "training_history.csv")

    p_ep = [int(r["epoch"]) for r in prod_rows]
    p_tr = [r["train_loss"] for r in prod_rows]
    p_va = [r["val_loss"] for r in prod_rows]
    p_r2 = [r["val_r2"] for r in prod_rows]

    a_ep = [int(r["epoch"]) for r in align_rows]
    a_tr = [r["train_loss"] for r in align_rows]
    a_va = [r["val_loss"] for r in align_rows]
    a_r2 = [r["val_r2"] for r in align_rows]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.9))

    # Panel (a): Loss
    ax1.plot(p_ep, p_va, color=ORANGE, linewidth=2.2, marker="s", markersize=4, label="Val Loss - V5 lưu hành (20 ep)")
    ax1.plot(p_ep, p_tr, color=ORANGE, linewidth=1.3, linestyle=":", alpha=0.8, label="Train Loss - V5 lưu hành")
    ax1.plot(a_ep, a_va, color=BLUE, linewidth=2.2, marker="o", markersize=4, label="Val Loss - V5 đồng bộ runtime 30/11 (25 ep)")
    ax1.plot(a_ep, a_tr, color=BLUE, linewidth=1.3, linestyle=":", alpha=0.8, label="Train Loss - V5 đồng bộ runtime 30/11")

    ax1.scatter([17], [p_va[16]], color=ORANGE, s=80, zorder=6, edgecolor="#FFFFFF", linewidth=1.3)
    ax1.annotate(
        f"Lưu hành Best Ep 17\nloss={p_va[16]:.4f}, MAE=20.34",
        xy=(17, p_va[16]), xytext=(8.0, 0.0385),
        fontsize=8.3, bbox=dict(boxstyle="round,pad=0.3", facecolor=CARD_BG, edgecolor=BORDER),
        arrowprops=dict(arrowstyle="->", color=ORANGE, lw=1.0),
    )

    ax1.scatter([19], [a_va[18]], color=BLUE, s=80, zorder=6, edgecolor="#FFFFFF", linewidth=1.3)
    ax1.annotate(
        f"Đồng bộ Best Ep 19\nloss={a_va[18]:.4f}, MAE=14.93",
        xy=(19, a_va[18]), xytext=(11.5, 0.0115),
        fontsize=8.3, bbox=dict(boxstyle="round,pad=0.3", facecolor=CARD_BG, edgecolor=BORDER),
        arrowprops=dict(arrowstyle="->", color=BLUE, lw=1.0),
    )

    ax1.set_title("(a) Hàm mất mát Train và Validation của V5", fontsize=10.5, fontweight="bold", loc="left", pad=10)
    ax1.set_xlabel("Epoch", fontsize=9.3, fontweight="bold")
    ax1.set_ylabel("SmoothL1 Loss", fontsize=9.3, fontweight="bold")
    ax1.set_ylim(0.008, 0.059)
    ax1.grid(True, color=GRID, linestyle="--", linewidth=0.8)
    ax1.legend(frameon=True, facecolor="#FFFFFF", edgecolor=BORDER, fontsize=8.0, loc="upper right")

    # Panel (b): Validation R2
    ax2.plot(p_ep, p_r2, color=ORANGE, linewidth=2.2, marker="s", markersize=4, label="Val R² - V5 lưu hành (đỉnh 0.513 tại Ep 17)")
    ax2.plot(a_ep, a_r2, color=BLUE, linewidth=2.2, marker="o", markersize=4, label="Val R² - V5 đồng bộ runtime (đỉnh 0.562 tại Ep 9)")

    ax2.annotate(
        "Ep 16: mở đầu dự báo +3h\n(R² nhảy 0.404 -> 0.511)",
        xy=(16, p_r2[15]), xytext=(7.2, 0.28),
        fontsize=8.3, bbox=dict(boxstyle="round,pad=0.3", facecolor=CARD_BG, edgecolor=BORDER),
        arrowprops=dict(arrowstyle="->", color=ORANGE, lw=1.0),
    )

    ax2.set_title("(b) Diễn biến Validation R² tổng thể của 2 đợt V5", fontsize=10.5, fontweight="bold", loc="left", pad=10)
    ax2.set_xlabel("Epoch", fontsize=9.3, fontweight="bold")
    ax2.set_ylabel("Validation R²", fontsize=9.3, fontweight="bold")
    ax2.set_ylim(0.18, 0.63)
    ax2.grid(True, color=GRID, linestyle="--", linewidth=0.8)
    ax2.legend(frameon=True, facecolor="#FFFFFF", edgecolor=BORDER, fontsize=8.3, loc="lower right")

    fig.suptitle(
        "Quá trình học HierarchicalCentralAI V5 (nhánh nghiên cứu 16 chiều, 6.912 tham số; không chạy mặc định ở gateway 1 trạm)",
        fontsize=10.8,
        fontweight="bold",
        y=1.03,
    )
    plt.tight_layout(w_pad=2.4)
    out = FIG_DIR / "fig_central_ai_v5_learning.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.18)
    plt.close(fig)
    return out


def plot_fig6_m1_edge_gap() -> Path:
    rep = json.loads((ROOT / "mlops" / "models" / "training_summary_report.json").read_text(encoding="utf-8"))
    m1 = rep["models"]["M1_Edge_TinyML_ESP32S3"]
    dom = m1["domains"]
    cap = m1["gate_capacity_bound"]["domains"]

    labels = [
        f"Toàn bộ\n(n={dom['overall']['samples']:,})",
        f"Mô phỏng\n(n={dom['simulation']['samples']:,})",
        f"Nồm ẩm RH>75%\n(n={dom['wet_season']['samples']:,})",
        f"EPA đối chứng\n(n={dom['epa']['samples']:,})",
    ]
    keys = ["overall", "simulation", "wet_season", "epa"]
    x = np.arange(len(keys))
    w = 0.34

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.9))

    # Panel (a): R2 vs Gate V1 capacity bound vs acceptance threshold
    r2_cur = [dom[k]["r2"] for k in keys]
    r2_cap = [cap[k]["r2"] for k in keys]

    b1 = ax1.bar(x - w / 2, r2_cur, width=w, color=BLUE, label="M1 INT8 hiện tại (C++ native)")
    b2 = ax1.bar(x + w / 2, r2_cap, width=w, color=ORANGE, alpha=0.88, label="Cận trên lý thuyết cổng V1 (dữ liệu hiện có)")
    ax1.axhline(0.80, color=SLATE_LINE, linestyle="--", linewidth=1.4, label="Ngưỡng nghiệm thu (Overall/Wet >= 0.80; EPA >= 0.795)")

    for bar in b1:
        val = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width() / 2, val + 0.018, f"{val:.3f}", ha="center", va="bottom", fontsize=8.4, fontweight="bold", color=BLUE)
    for bar in b2:
        val = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width() / 2, val + 0.018, f"{val:.3f}", ha="center", va="bottom", fontsize=8.4, fontweight="bold", color=ORANGE)

    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=8.8, fontweight="bold")
    ax1.set_ylim(0, 0.98)
    ax1.set_ylabel("Hệ số xác định R²", fontsize=9.3, fontweight="bold")
    ax1.set_title("(a) R² của M1 hiện tại so với cận trên cổng V1 và ngưỡng 0.80", fontsize=10.1, fontweight="bold", loc="left", pad=10)
    ax1.grid(axis="y", color=GRID, linestyle="--", linewidth=0.8)
    ax1.set_axisbelow(True)
    ax1.legend(frameon=True, facecolor="#FFFFFF", edgecolor=BORDER, fontsize=8.0, loc="upper right")

    # Panel (b): MAE & RMSE on native header
    maes = [dom[k]["mae"] for k in keys]
    rmses = [dom[k]["rmse"] for k in keys]
    b3 = ax2.bar(x - w / 2, maes, width=w, color=GREEN, label="MAE (µg/m³)")
    b4 = ax2.bar(x + w / 2, rmses, width=w, color=ORANGE, alpha=0.88, label="RMSE (µg/m³)")
    for bar in b3:
        val = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width() / 2, val + 0.35, f"{val:.2f}", ha="center", va="bottom", fontsize=8.4, fontweight="bold", color=GREEN)
    for bar in b4:
        val = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width() / 2, val + 0.35, f"{val:.2f}", ha="center", va="bottom", fontsize=8.4, fontweight="bold", color=ORANGE)

    ax2.annotate(
        "Thử nghiệm 30/11 (không phát hành):\nTổ hợp nhân quả đạt EPA R²=0.819 (MAE=1.78)\nnhưng tụt ở mô phỏng RH>75%,\nnên giữ nguyên M1 và 3 test FAIL.",
        xy=(3 - w / 2, maes[3] + 1.9),
        xytext=(1.78, 22.8),
        fontsize=8.0,
        bbox=dict(boxstyle="round,pad=0.35", facecolor=CARD_BG, edgecolor=BORDER),
        arrowprops=dict(arrowstyle="->", color=SLATE_LINE, lw=1.0),
    )

    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=8.8, fontweight="bold")
    ax2.set_ylim(0, 29.0)
    ax2.set_ylabel("Sai số nồng độ PM2.5 (µg/m³)", fontsize=9.3, fontweight="bold")
    ax2.set_title("(b) Sai số MAE và RMSE đo qua header C++ ESP32-S3 (833 tham số INT8)", fontsize=10.1, fontweight="bold", loc="left", pad=10)
    ax2.grid(axis="y", color=GRID, linestyle="--", linewidth=0.8)
    ax2.set_axisbelow(True)
    ax2.legend(frameon=True, facecolor="#FFFFFF", edgecolor=BORDER, fontsize=8.4, loc="upper left")

    fig.suptitle(
        "Hiện trạng chất lượng M1 Edge TinyML (StandardMLPLite INT8): Parity C++/Python đạt, chất lượng 4 miền chưa đạt cổng 0.80",
        fontsize=10.8,
        fontweight="bold",
        y=1.03,
    )
    plt.tight_layout(w_pad=2.4)
    out = FIG_DIR / "fig_m1_edge_calibration_gap.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.18)
    plt.close(fig)
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reuse-trace", action="store_true", help="Reuse existing scratch GRU learning trace JSON if present")
    args = parser.parse_args()

    _apply_style()
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    trace = collect_single_station_trace(SCRATCH_TRACE, reuse_trace=args.reuse_trace)
    best_row = next(r for r in trace["history"] if r["epoch"] == trace["best_epoch"])
    print(
        f"TRACE: windows={trace['pooled_split_windows']} | epochs_run={len(trace['history'])} | "
        f"best_epoch={trace['best_epoch']} | best_val_loss={trace['best_val_loss']:.6f} | "
        f"val_mae={best_row['val_mae_pm']:.2f} | r2_1h={best_row['val_r2_1h']:.4f} | "
        f"r2_6h={best_row['val_r2_6h']:.4f} | r2_24h={best_row['val_r2_24h']:.4f}"
    )

    outputs = [
        plot_fig1_roadmap(),
        plot_fig2_architecture(),
        plot_fig3_single_station_learning(trace),
        plot_fig4_single_station_benchmark(),
        plot_fig5_central_v5(),
        plot_fig6_m1_edge_gap(),
    ]
    for path in outputs:
        print(f"SAVED: {path}")


if __name__ == "__main__":
    main()
