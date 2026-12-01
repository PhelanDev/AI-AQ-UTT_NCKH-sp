"""Compact 4-channel single-station neural PM2.5 forecaster (zero gas/wind proxies)."""
from datetime import datetime, timedelta, timezone
from typing import Tuple

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

HANOI_TZ = timezone(timedelta(hours=7))

SINGLE_STATION_CHANNELS: Tuple[str, ...] = ("pm25", "pm10", "temp_c", "rh_percent")
SINGLE_STATION_FEATURES: Tuple[str, ...] = (
    "pm25", "pm10", "temp_c", "rh_percent", "diff_1h",
    "hour_sin", "hour_cos", "month_sin", "month_cos",
)


def build_single_station_features(
    history_4ch: np.ndarray,
    timestamps_epoch: np.ndarray,
) -> np.ndarray:
    """Build (T, 9) float32 features strictly from 4 measured channels and UTC epochs."""
    hist = np.asarray(history_4ch, dtype=np.float32)
    times = np.asarray(timestamps_epoch, dtype=np.float64)
    if hist.ndim != 2 or hist.shape[1] != 4 or hist.shape[0] < 2:
        raise ValueError(f"Expected 4-channel history (T>=2, 4), got {hist.shape}")
    if times.shape != (hist.shape[0],):
        raise ValueError(f"Expected {hist.shape[0]} timestamps, got {times.shape}")
    if not np.all(np.isfinite(hist)) or not np.all(np.isfinite(times)):
        raise ValueError("History channels and timestamps must be finite")

    t_len = hist.shape[0]
    feats = np.empty((t_len, 9), dtype=np.float32)
    feats[:, :4] = hist
    feats[0, 4] = 0.0
    feats[1:, 4] = hist[1:, 0] - hist[:-1, 0]

    for i, epoch in enumerate(times):
        dt = datetime.fromtimestamp(float(epoch), HANOI_TZ)
        h_angle = 2.0 * np.pi * dt.hour / 24.0
        m_angle = 2.0 * np.pi * (dt.month - 1) / 12.0
        feats[i, 5] = np.sin(h_angle)
        feats[i, 6] = np.cos(h_angle)
        feats[i, 7] = np.sin(m_angle)
        feats[i, 8] = np.cos(m_angle)
    return feats


def normalize_single_station_features(
    feats: np.ndarray,
    feat_min: np.ndarray,
    feat_max: np.ndarray,
) -> np.ndarray:
    lo = np.asarray(feat_min, dtype=np.float32)
    hi = np.asarray(feat_max, dtype=np.float32)
    denom = np.maximum(hi - lo, 1e-6)
    return np.clip((np.asarray(feats, dtype=np.float32) - lo) / denom, -3.0, 4.0).astype(np.float32)


class SingleStationForecasterNet(nn.Module):
    """1-layer GRU predicting residual 24h PM2.5 deltas anchored at current PM2.5."""

    def __init__(self, in_features: int = 9, hidden_size: int = 32, out_steps: int = 24):
        super().__init__()
        self.in_features = in_features
        self.hidden_size = hidden_size
        self.out_steps = out_steps
        self.gru = nn.GRU(in_features, hidden_size, num_layers=1, batch_first=True)
        self.head = nn.Linear(hidden_size, out_steps)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out, _ = self.gru(x)
        delta = self.head(out[:, -1, :])
        return F.relu(x[:, -1, 0:1] + delta)
