"""Physical calibration features for optional, non-deployed experiments.

Only current and earlier raw readings are inputs. Stream identities route state
but never enter a feature vector; reference labels are never read by replay.
"""
from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path

import numpy as np


def _physical(values, *, batch=False):
    try:
        data = np.asarray(values, dtype=np.float64)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError('Require finite physical PM, difference, temperature and RH') from exc
    if (data.ndim not in ((1, 2) if batch else (1,)) or data.shape[-1] != 4
            or not np.isfinite(data).all() or np.any(data[..., :2] < 0)
            or np.any(data[..., 2] < -40) or np.any(data[..., 2] > 125)
            or np.any(data[..., 3] < 0) or np.any(data[..., 3] > 100)
            or np.any(data[..., :2] > np.finfo(np.float32).max)):
        raise ValueError('Require physical shape (4,) or (N,4), PM >= 0, -40 <= T <= 125, 0 <= RH <= 100')
    return data


def residual_features(values):
    # Match the training array's float32 arithmetic, including tree borders.
    data = _physical(values, batch=True).astype(np.float32)
    pm, diff, temp, rh = np.moveaxis(data, -1, 0)
    with np.errstate(over='ignore'):
        result = np.concatenate([data, np.stack([np.log1p(pm), diff/(pm+1),
            pm*rh/100, pm*rh/np.maximum(100-rh, 1), pm*temp/30], axis=-1)], axis=-1).astype(np.float32)
    if not np.isfinite(result).all():
        raise ValueError('Physical residual features overflow float32')
    return result


class CausalFeatures:
    """One sensor stream; elapsed hours affect EWMA decay, never tree features.

    Exact duplicate raw readings at a timestamp are idempotent. Conflicting
    duplicates and reversed time fail before state changes. Importers can
    explicitly allow limited temperature rounding differences only. A gap strictly
    larger than max_gap_hours resets history instead of filling missing hours.
    """
    def __init__(self, *, windows=(2., 6., 24.), max_gap_hours=24.,
                 duplicate_temperature_tolerance=0.):
        try:
            window_values = np.asarray(windows, dtype=np.float64)
            invalid_boolean = any(isinstance(w, (bool, np.bool_)) for w in windows)
        except (TypeError, ValueError) as exc:
            raise ValueError('Require distinct positive finite EWMA windows') from exc
        if (window_values.ndim != 1 or not len(window_values) or invalid_boolean
                or not np.isfinite(window_values).all() or np.any(window_values <= 0)
                or len(np.unique(window_values)) != len(window_values)):
            raise ValueError('Require distinct positive finite EWMA windows')
        if (isinstance(max_gap_hours, (bool, np.bool_)) or not np.isscalar(max_gap_hours)
                or not isinstance(max_gap_hours, (int, float, np.integer, np.floating))
                or not np.isfinite(max_gap_hours) or max_gap_hours <= 0):
            raise ValueError('Require a positive finite maximum gap')
        self.windows = window_values.copy()
        self.max_gap_hours = float(max_gap_hours)
        if (isinstance(duplicate_temperature_tolerance, (bool, np.bool_))
                or not isinstance(duplicate_temperature_tolerance, (int, float, np.integer, np.floating))
                or not np.isfinite(duplicate_temperature_tolerance)
                or not 0 <= duplicate_temperature_tolerance <= .01):
            raise ValueError('Duplicate temperature tolerance must be finite in [0, 0.01] Celsius')
        self.duplicate_temperature_tolerance = float(duplicate_temperature_tolerance)
        self.feature_count = 4+5*len(window_values)
        self.reset()

    def reset(self):
        self._hour = self._raw = self._smoothed = None
        self.tolerated_temperature_duplicates = 0

    def update(self, values, hour):
        current = _physical(values)
        if (isinstance(hour, (bool, np.bool_)) or not np.isscalar(hour)
                or not isinstance(hour, (int, float, np.integer, np.floating))
                or not np.isfinite(hour)):
            raise ValueError('Require a finite scalar timestamp in elapsed hours')
        hour = float(hour)
        elapsed = None if self._hour is None else hour-self._hour
        if elapsed is not None and (elapsed < 0 or not np.isfinite(elapsed)):
            raise ValueError('Sensor timestamp must not decrease')
        temperature_duplicate = elapsed == 0 and not np.array_equal(current, self._raw)
        if temperature_duplicate and not (
                np.array_equal(current[[0, 1, 3]], self._raw[[0, 1, 3]])
                and abs(current[2]-self._raw[2]) <= self.duplicate_temperature_tolerance):
            raise ValueError('Conflicting readings at the same timestamp')
        if elapsed is None or elapsed > self.max_gap_hours:
            smoothed = np.tile(current, (len(self.windows), 1))
        else:
            alpha = -np.expm1(-elapsed/self.windows)
            smoothed = self._smoothed+alpha[:, None]*(current-self._smoothed)
        with np.errstate(over='ignore'):
            features = np.r_[current, smoothed.ravel(), current[0]-smoothed[:, 0]].astype(np.float32)
        if not np.isfinite(features).all():
            raise ValueError('Causal features overflow float32')
        # Keep the first raw reading as the duplicate anchor; small consecutive
        # changes cannot accumulate into an unlimited same-timestamp drift.
        if elapsed != 0:
            self._raw = current.copy()
        self._hour, self._smoothed = hour, smoothed
        self.tolerated_temperature_duplicates += int(temperature_duplicate)
        return features


def transform_stream(values, hours, *, windows=(2., 6., 24.), max_gap_hours=24.):
    data = _physical(values, batch=True)
    try:
        original_times = np.asarray(hours)
        if original_times.dtype.kind not in 'iuf':
            raise ValueError('Require numeric elapsed hours')
        times = np.asarray(hours, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise ValueError('Require matching physical rows and elapsed hours') from exc
    if data.ndim != 2 or times.shape != (len(data),):
        raise ValueError('Require matching physical rows and elapsed hours')
    state = CausalFeatures(windows=windows, max_gap_hours=max_gap_hours)
    return (np.stack([state.update(row, t) for row, t in zip(data, times)])
            if len(data) else np.empty((0, state.feature_count), dtype=np.float32))


def _stamp(value):
    stamp = datetime.fromisoformat(value)
    return stamp.astimezone(timezone.utc).replace(tzinfo=None) if stamp.tzinfo else stamp


def read_causal_source(path, *, before=None, duplicate_temperature_tolerance=0.):
    """Replay raw channels by time; return row identities for a separate join.

    Legacy raw eligibility (>0.5 PM in both channels and RH>5) is retained.
    Source timestamps without an offset retain their source convention.
    'conc', AQSID, gas proxies and absolute dates are not model inputs.
    """
    rows = []
    before = _stamp(before) if isinstance(before, str) else before
    with Path(path).open(encoding='utf-8-sig', newline='') as handle:
        for index, row in enumerate(csv.DictReader(handle)):
            try:
                stamp = _stamp(row['date2'])
                if before is not None and stamp > before:
                    continue
                a, b, rh, temp = [float(row[k]) for k in
                    ('pm2.5_cf_1_a', 'pm2.5_cf_1_b', 'humidity_a', 'temp_Celsius')]
                key = row['sensor_index']
                if not key or not np.isfinite([a, b, rh, temp]).all():
                    raise ValueError('Missing stream identity or nonfinite raw channels')
                if min(a, b) <= .5 or rh <= 5:
                    continue
                diff, pm = round(abs(a-b), 2), round((a+b)/2, 2)
                if diff > 25:
                    pm = max(0., pm-diff*.5)
                if pm > .5:
                    rows.append((stamp, index, key, [pm, diff, temp, rh]))
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError(f'Malformed physical source row {index}') from exc
    states, features, indices = {}, [], []
    epoch = datetime(1970, 1, 1)
    for stamp, index, key, physical in sorted(rows, key=lambda r: (r[0], r[1])):
        if key not in states:
            states[key] = CausalFeatures(duplicate_temperature_tolerance=duplicate_temperature_tolerance)
        features.append(states[key].update(physical, (stamp-epoch).total_seconds()/3600))
        indices.append(index)
    return {'features': np.stack(features) if features else np.empty((0, 19), np.float32),
            'source_row_indices': np.asarray(indices, dtype=np.int64),
            'tolerated_temperature_duplicates': sum(s.tolerated_temperature_duplicates for s in states.values())}


def acceptance_checks(domains):
    """Exactly the existing four quality gates; native parity is separate."""
    try:
        supplied = [domains[d][m] for d, m in
                    [('overall', 'r2'), ('epa', 'r2'), ('epa', 'mae'), ('wet', 'r2')]]
        if any(isinstance(v, (bool, np.bool_)) or not isinstance(v,
                (int, float, np.integer, np.floating)) for v in supplied):
            raise ValueError('Metrics must be real numbers')
        values = [float(v) for v in supplied]
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError('Require EPA, overall and wet metrics') from exc
    if not np.isfinite(values).all() or values[2] < 0:
        raise ValueError('Require finite metrics and nonnegative MAE')
    overall, epa, mae, wet = values
    return dict(overall_r2_ge_0_80=overall >= .8, epa_r2_ge_0_795=epa >= .795,
                epa_mae_le_3=mae <= 3., wet_r2_ge_0_80=wet >= .8)
