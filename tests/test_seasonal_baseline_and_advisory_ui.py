"""TDD contracts for Hanoi seasonal December baseline seeding and general WHO/VN-AQI advisory UI."""
import json
import math
from pathlib import Path
import time

from pi.web_server import AQServerState


def test_hanoi_seasonal_baseline_has_24_valid_hours_and_who_refs():
    from pi.seasonal_baseline import load_seasonal_baseline

    baseline = load_seasonal_baseline()
    who = baseline["who_guidelines"]
    assert who["pm25_24h_ugm3"] == 15.0
    assert who["qcvn_pm25_24h_ugm3"] == 50.0

    hourly = baseline["hourly"]
    assert len(hourly) == 24
    assert [row["hour"] for row in hourly] == list(range(24))
    for row in hourly:
        for key in ("pm25", "pm10", "temp_c", "rh_percent"):
            val = row[key]
            assert isinstance(val, (int, float))
            assert math.isfinite(val)
        assert row["pm25"] > 0.0
        assert row["pm10"] >= row["pm25"]
        assert 0.0 < row["rh_percent"] <= 100.0


def test_seed_seasonal_history_enables_forecast_without_overwriting_real_readings(tmp_path):
    db_path = tmp_path / "telemetry.sqlite3"
    now = int(time.time())
    state = AQServerState(database_path=str(db_path), seed_seasonal_baseline=False)
    try:
        state.ingest_telemetry({
            "station_id": "STATION_01",
            "timestamp": now - 60,
            "pm25": 82.0,
            "pm10": 86.0,
            "temp_c": 27.4,
            "rh_percent": 53.0,
            "co2_ppm": 1033.0,
            "gas_proxy": 30233.0,
            "sensor_valid": True,
        })
    finally:
        state.store.close()

    seeded = AQServerState(database_path=str(db_path), seed_seasonal_baseline=True)
    try:
        snap = seeded.telemetry_snapshot()
        assert snap["data_status"] == "LIVE"
        assert snap["pm25"] == 82.0
        assert snap["co2_ppm"] == 1033.0
        forecast = json.loads(seeded.cached_forecast_bytes)
        web_map = json.loads(seeded.cached_map_bytes)["web_map"]
        advisory = json.loads(seeded.cached_advisory_bytes)
        assert forecast["status"] == "COMPLETED"
        assert len(forecast["pm25_pred"]) == 24
        assert web_map["status"] == "COMPLETED"
        assert advisory["status"] == "READY"
    finally:
        seeded.store.close()


def test_seed_seasonal_history_never_jumps_ahead_of_recent_esp_across_hour_boundary(tmp_path):
    """If ESP32 sent data at XX:55 and Pi boots at (XX+1):05, baseline must not overtake it."""
    db_path = tmp_path / "boundary.sqlite3"
    from pi.seasonal_baseline import seed_seasonal_history

    esp_ts = 1765277700.0  # XX:55:00 UTC
    now_ts = esp_ts + 600.0  # (XX+1):05:00 UTC (only 10 min later!)
    state = AQServerState(database_path=str(db_path), seed_seasonal_baseline=False)
    try:
        state.ingest_telemetry({
            "station_id": "STATION_01",
            "timestamp": esp_ts,
            "pm25": 42.5,
            "pm10": 51.0,
            "temp_c": 24.0,
            "rh_percent": 65.0,
            "co2_ppm": 987.0,
            "gas_proxy": 31000.0,
            "sensor_valid": True,
        })
        inserted = seed_seasonal_history(state.store, now=now_ts)
        assert inserted >= 20
        rows = state.store.rows("STATION_01", limit=None, include_demo=False)
        assert max(float(r["timestamp_epoch"]) for r in rows) == esp_ts
    finally:
        state.store.close()

    reloaded = AQServerState(database_path=str(db_path), seed_seasonal_baseline=False)
    try:
        snap = reloaded.telemetry_snapshot()
        assert snap["pm25"] == 42.5
        assert snap["co2_ppm"] == 987.0
    finally:
        reloaded.store.close()


def test_seed_seasonal_history_recovers_empty_or_fault_startup(tmp_path):
    db_path = tmp_path / "empty.sqlite3"
    state = AQServerState(database_path=str(db_path), seed_seasonal_baseline=True)
    try:
        snap = state.telemetry_snapshot()
        forecast = json.loads(state.cached_forecast_bytes)
        advisory = json.loads(state.cached_advisory_bytes)
        assert snap["data_status"] == "LIVE"
        assert forecast["status"] == "COMPLETED"
        assert len(forecast["pm25_pred"]) == 24
        assert advisory["status"] == "READY"
    finally:
        state.store.close()


def test_us_aqi_pm25_matches_epa_2024_iqair_breakpoints(tmp_path):
    """US-EPA 2024 (IQAir) PM2.5 -> AQI conversion matches breakpoints and ESP32 LCD."""
    from pi.spatial_temporal_engine import us_aqi_pm25_int

    expected = [
        (0.0, 0),
        (9.0, 50),
        (9.1, 51),
        (20.0, 71),
        (35.4, 100),
        (35.5, 101),
        (53.0, 144),
        (54.0, 147),
        (55.4, 150),
        (55.5, 151),
        (80.0, 168),
        (125.4, 200),
        (125.5, 201),
        (225.4, 300),
        (225.5, 301),
        (325.4, 400),
        (500.4, 500),
        (600.0, 500),
    ]
    for pm25, aqi in expected:
        assert us_aqi_pm25_int(pm25) == aqi, f"PM2.5={pm25}"

    db_path = tmp_path / "usaqi.sqlite3"
    state = AQServerState(database_path=str(db_path), seed_seasonal_baseline=False)
    try:
        state.ingest_telemetry({
            "station_id": "STATION_01",
            "timestamp": int(time.time()),
            "pm25": 54.0,
            "pm10": 67.0,
            "temp_c": 28.4,
            "rh_percent": 53.0,
            "co2_ppm": 1283.0,
            "gas_proxy": 228.0,
            "sensor_valid": True,
        })
        snap = state.telemetry_snapshot()
        assert snap["us_aqi"] == 147
        assert snap["vn_aqi"] == 107
        assert snap["history"][-1]["us_aqi"] == 147
    finally:
        state.store.close()


def test_dashboard_html_matches_general_advisory_and_cleanup_requirements():
    html = (Path(__file__).resolve().parents[1] / "pi" / "web" / "index.html").read_text(
        encoding="utf-8"
    )
    assert "TRỰC TUYẾN • 15 PHÚT/LẦN" not in html
    assert "AI Phơi nhiễm Bụi mịn" not in html
    assert "Chưa lắp cảm biến khí" not in html
    assert "SenseAir S8" in html
    assert "SGP41" in html
    assert 'id="cardHealthAdvisory"' in html
    assert "/api/advisory" in html
    assert "15 µg/m³" in html
