"""Validated, durable event-time telemetry for the single physical prototype.

Arrival order is deliberately independent of measurement order.  SQLite commits
are the delivery acknowledgement; retries of the same measurement are idempotent.
"""
import json
import math
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np


CHANNELS = ("pm25", "pm10", "temp_c", "rh_percent", "co2_ppm", "gas_proxy")
# Wire ranges match the firmware serializer and physical sensor representations.
LIMITS = ((0, 65535), (0, 65535), (-40, 125), (0, 100), (1, 65535), (0, 65535))
ALIASES = {"pm25": "pm25_calibrated", "pm10": "pm10_raw"}


def iso_time(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat().replace("+00:00", "Z")


def validate_packet(packet, station_id="STATION_01", now=None):
    if not isinstance(packet, dict):
        raise ValueError("Telemetry must be a JSON object")
    if packet.get("station_id") != station_id:
        raise ValueError(f"Unknown station_id; this gateway serves {station_id}")
    epoch = packet.get("timestamp")
    if isinstance(epoch, str):
        try:
            dt = datetime.fromisoformat(epoch.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                raise ValueError("timestamp must include a timezone")
            epoch = dt.timestamp()
        except (ValueError, OverflowError) as exc:
            raise ValueError("Invalid timestamp") from exc
    now = time.time() if now is None else now
    if (isinstance(epoch, bool) or not isinstance(epoch, (int, float))
            or not 946684800 <= epoch <= now + 300 or not math.isfinite(epoch)):
        raise ValueError("timestamp must be synchronized Unix seconds (not uptime)")
    valid = packet.get("sensor_valid", True)
    if not isinstance(valid, bool):
        raise ValueError("sensor_valid must be boolean")
    backfill = packet.get("is_backfill", False)
    if not isinstance(backfill, bool):
        raise ValueError("is_backfill must be boolean")
    row = {"station_id": station_id, "timestamp_epoch": float(epoch),
           "timestamp": iso_time(epoch), "sensor_valid": valid, "is_demo": False}
    faults = packet.get("sensor_faults", 0)
    if isinstance(faults, bool) or not isinstance(faults, int) or not 0 <= faults <= 0xFFFFFFFF:
        raise ValueError("sensor_faults must be an unsigned integer")
    row["sensor_faults"] = faults
    for field, (lo, hi) in zip(CHANNELS, LIMITS):
        value = packet.get(field, packet.get(ALIASES.get(field)))
        if value is None:
            partial_fault = ((field == "pm10" and faults & 3)
                             or (field in ("temp_c", "rh_percent") and faults & 4))
            if valid and (field == "pm25" or (field in CHANNELS[1:4] and not partial_fault)):
                raise ValueError(f"Missing required channel: {field}")
        elif (isinstance(value, bool) or not isinstance(value, (int, float))
              or not lo <= value <= hi or not math.isfinite(value)):
            raise ValueError(f"{field} must be finite and in [{lo}, {hi}]")
        row[field] = float(value) if value is not None else None
    mode = packet.get("correction_mode")
    for name in ("co2_valid", "gas_valid"):
        if name in packet:
            if not isinstance(packet[name], bool):
                raise ValueError(f"{name} must be boolean")
            row[name] = packet[name]
    if row.get("co2_valid") is False:
        row["co2_ppm"] = None
    if row.get("gas_valid") is False:
        row["gas_proxy"] = None
    if mode is not None:
        if mode not in ("tinyml", "raw_degraded", "unavailable"):
            raise ValueError("Unknown correction_mode")
        if valid and mode == "unavailable":
            raise ValueError("Unavailable correction cannot claim a valid measurement")
        if mode == "tinyml" and (not valid or faults or any(row.get(c) is None for c in CHANNELS)):
            raise ValueError("TinyML correction requires all valid measured channels")
        row["correction_mode"] = mode
    # Fault packets never advertise a clean measurement, even if a legacy sender
    # included numeric zero placeholders. The original fault metadata remains.
    if not valid:
        row.update({name: None for name in CHANNELS[:4]})
    for name in ("flags", "anomaly_code", "burst_samples_collected", "validity_mask"):
        if name in packet:
            value = packet[name]
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 0xFFFFFFFF:
                raise ValueError(f"{name} must be an unsigned integer")
            row[name] = value
    return row


class TelemetryStore:
    def __init__(self, path=None):
        if path and str(path) != ":memory:":
            Path(path).resolve().parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(str(path or ":memory:"), check_same_thread=False)
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("""CREATE TABLE IF NOT EXISTS telemetry (
            station_id TEXT NOT NULL, measured_at REAL NOT NULL,
            received_at REAL NOT NULL, payload TEXT NOT NULL,
            PRIMARY KEY(station_id, measured_at))""")
        self.connection.commit()

    def insert(self, row):
        encoded = json.dumps(row, sort_keys=True, allow_nan=False, separators=(",", ":"))
        key = (row["station_id"], row["timestamp_epoch"])
        existing = self.connection.execute(
            "SELECT payload FROM telemetry WHERE station_id=? AND measured_at=?", key).fetchone()
        if existing:
            original = json.loads(existing[0])
            # An ACK can be lost after commit. Its retry is now backfill; delivery
            # flags can change without changing the measurement's identity.
            identity = lambda value: {k: v for k, v in value.items() if k != "flags"}
            if identity(original) != identity(row):
                raise ValueError("Measurement conflict at existing station/timestamp")
            return False
        with self.connection:
            self.connection.execute("INSERT INTO telemetry VALUES (?, ?, ?, ?)",
                                    (*key, time.time(), encoded))
        return True

    def rows(self, station_id="STATION_01", limit=3000, include_demo=False):
        records = self.connection.execute(
            "SELECT payload, received_at FROM telemetry WHERE station_id=? "
            "ORDER BY measured_at DESC", (station_id,)).fetchall()
        from pi.spatial_temporal_engine import us_aqi_pm25_int, vn_aqi_pm25_int
        result = []
        for payload, receipt in reversed(records):
            row = dict(json.loads(payload), received_at=iso_time(receipt))
            row.setdefault("is_demo", False)  # Backward-compatible existing rows are real by provenance.
            if row["is_demo"] and not include_demo:
                continue
            row["vn_aqi"] = vn_aqi_pm25_int(row["pm25"]) if row["pm25"] is not None else None
            row["us_aqi"] = us_aqi_pm25_int(row["pm25"]) if row["pm25"] is not None else None
            result.append(row)
        return result[-limit:] if limit is not None else result

    def close(self):
        self.connection.close()


def hourly_history(rows, channels=CHANNELS):
    """Return 24 occupied clock-hour bins; never forward-fill a missing hour."""
    channels = tuple(channels)
    if not channels or any(c not in CHANNELS for c in channels) or len(set(channels)) != len(channels):
        raise ValueError('Expected distinct known telemetry channels')
    valid_rows = [r for r in rows if r["sensor_valid"]
                  and all(r.get(c) is not None for c in channels)]
    if not valid_rows:
        return None, None
    end = int(rows[-1]["timestamp_epoch"] // 3600) * 3600
    epochs = np.arange(end - 23 * 3600, end + 1, 3600, dtype=np.float64)
    bins = {int(t): [] for t in epochs}
    for row in valid_rows:
        hour = int(row["timestamp_epoch"] // 3600) * 3600
        if hour in bins:
            bins[hour].append([row[c] for c in channels])
    if any(not entries for entries in bins.values()):
        return None, None
    values = np.array([np.mean(bins[int(t)], axis=0) for t in epochs], dtype=np.float32)
    return values[:, None, :], epochs


def event_duration_minutes(rows, max_gap_s=1800):
    """Age of the current contiguous elevated-PM episode in measurement time."""
    if not rows or not rows[-1]["sensor_valid"] or rows[-1]["pm25"] <= 65:
        return 0.0
    end = start = rows[-1]["timestamp_epoch"]
    for row in reversed(rows[:-1]):
        if (not row["sensor_valid"] or row["pm25"] <= 65
                or start - row["timestamp_epoch"] > max_gap_s):
            break
        start = row["timestamp_epoch"]
    return (end - start) / 60.0
