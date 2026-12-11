"""Multi-year seasonal Hanoi December baseline seeder for cold-start 24h forecasts."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import time
from typing import Optional

from pi.telemetry_store import CHANNELS, validate_packet


DEFAULT_BASELINE_PATH = Path(__file__).resolve().parent / "hanoi_seasonal_baseline.json"
HANOI_TZ = timezone(timedelta(hours=7))


def load_seasonal_baseline(path: Optional[Path] = None) -> dict:
    target = Path(path) if path is not None else DEFAULT_BASELINE_PATH
    return json.loads(target.read_text(encoding="utf-8"))


def seed_seasonal_history(
    store,
    station_id: str = "STATION_01",
    now: Optional[float] = None,
    baseline_path: Optional[Path] = None,
) -> int:
    """Fill missing clock-hour bins in the last 24h with Hanoi multi-year December baseline."""
    now_ts = time.time() if now is None else float(now)
    baseline = load_seasonal_baseline(baseline_path)
    hourly_map = {int(item["hour"]): item for item in baseline["hourly"]}

    existing = store.rows(station_id, limit=None, include_demo=False)
    valid_bins = set()
    latest_epoch = None
    latest_valid_epoch = None
    latest_valid = False
    for row in existing:
        epoch = float(row["timestamp_epoch"])
        if latest_epoch is None or epoch > latest_epoch:
            latest_epoch = epoch
            latest_valid = bool(row.get("sensor_valid"))
        if row.get("sensor_valid") and all(row.get(ch) is not None for ch in CHANNELS[:4]):
            valid_bins.add(int(epoch // 3600) * 3600)
            if latest_valid_epoch is None or epoch > latest_valid_epoch:
                latest_valid_epoch = epoch

    has_recent_valid = latest_valid_epoch is not None and (now_ts - latest_valid_epoch) <= 1800
    if has_recent_valid:
        end_hour = int(latest_valid_epoch // 3600) * 3600
        offsets = range(23, 0, -1)
    else:
        end_hour = int(now_ts // 3600) * 3600
        offsets = range(23, -1, -1)

    inserted_count = 0
    for offset in offsets:
        bin_start = end_hour - offset * 3600
        if bin_start in valid_bins:
            continue

        local_hour = datetime.fromtimestamp(bin_start, HANOI_TZ).hour
        sample = hourly_map[local_hour]
        if offset > 0:
            ts = float(bin_start + 1800)
        else:
            ts = float(min(int(now_ts) - 30, bin_start + 3540))
            if ts < bin_start:
                ts = float(int(now_ts) - 5)
            if latest_epoch is not None and not latest_valid and ts <= latest_epoch:
                ts = float(max(ts, min(int(now_ts) - 1, int(latest_epoch) + 1)))

        packet = {
            "station_id": station_id,
            "timestamp": ts,
            "pm25": float(sample["pm25"]),
            "pm10": float(sample["pm10"]),
            "temp_c": float(sample["temp_c"]),
            "rh_percent": float(sample["rh_percent"]),
            "co2_ppm": None,
            "gas_proxy": None,
            "sensor_valid": True,
            "is_backfill": offset > 0,
            "correction_mode": "raw_degraded",
        }
        for attempt in range(5):
            try:
                candidate = dict(packet, timestamp=ts - attempt)
                validated = validate_packet(candidate, station_id=station_id, now=now_ts)
                if store.insert(validated):
                    inserted_count += 1
                break
            except ValueError as exc:
                if "conflict" not in str(exc).lower() or attempt == 4:
                    raise
    return inserted_count


if __name__ == "__main__":
    import os
    from pi.telemetry_store import TelemetryStore

    db_file = os.environ.get(
        "AQ_TELEMETRY_DB",
        str(Path(__file__).resolve().parent / "data" / "telemetry.sqlite3"),
    )
    store = TelemetryStore(db_file)
    try:
        added = seed_seasonal_history(store)
        print(f"Seeded {added} seasonal baseline hourly rows into {db_file}")
    finally:
        store.close()
