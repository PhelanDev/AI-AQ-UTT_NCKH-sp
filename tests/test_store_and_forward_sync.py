"""
tests/test_store_and_forward_sync.py
Kiểm chứng cơ chế Bộ đệm Ngoại Tuyến Store-and-Forward (Phương án Nâng cấp 3)
Đảm bảo đồng bộ giữa Node ESP32-S3 và Server Pi 5 khi có mất kết nối mạng và gửi bù.
"""

import json
import pytest
import numpy as np

from pi.web_server import AQServerState
from pi.telemetry_store import validate_packet


class TestStoreAndForwardIntegration:
    """Kiểm tra xử lý gói tin Store-and-Forward (gửi bù backfill) trên Pi 5."""

    @pytest.fixture
    def app_state(self):
        return AQServerState()

    def test_backfill_telemetry_packet_parsing(self, app_state):
        """Validate real STATION_01 wire packets and ingest delayed data by event time."""
        import time
        now = int(time.time())
        realtime_payload = {
            "station_id": "STATION_01", "timestamp": now,
            "pm1_raw": 32.10, "pm2_raw": 33.40, "pm25_calibrated": 22.80,
            "pm10_raw": 46.5, "temp_c": 25.50, "rh_percent": 79.00,
            "co2_ppm": 510.0, "gas_proxy": 110.0, "aqi": 46,
            "anomaly_code": 0, "flags": 1, "is_backfill": False,
            "correction_mode": "tinyml",
        }
        backfill_payload = {
            "station_id": "STATION_01", "timestamp": now - 900,
            "pm1_raw": 45.20, "pm2_raw": 46.10, "pm25_calibrated": 38.50,
            "pm10_raw": 64.0, "temp_c": 26.10, "rh_percent": 81.00,
            "co2_ppm": 530.0, "gas_proxy": 120.0, "aqi": 77,
            "anomaly_code": 0, "flags": 2, "is_backfill": True,
            "correction_mode": "tinyml",
        }
        realtime_row = validate_packet(realtime_payload)
        backfill_row = validate_packet(backfill_payload)
        assert realtime_row["station_id"] == backfill_row["station_id"] == "STATION_01"
        assert realtime_row["pm10"] == 46.5 and backfill_row["pm10"] == 64.0
        assert realtime_payload["is_backfill"] is False and realtime_payload["flags"] == 1
        assert backfill_payload["is_backfill"] is True and backfill_payload["flags"] & 2 != 0
        assert app_state.ingest_telemetry(realtime_payload)["ingestion_status"] == "INSERTED"
        assert app_state.ingest_telemetry(backfill_payload)["ingestion_status"] == "INSERTED"
        rows = app_state.store.rows()
        assert [row["pm25"] for row in rows] == [38.5, 22.8]
        assert all(row["is_demo"] is False for row in rows)

    def test_server_cycle_with_backfilled_telemetry(self, app_state):
        """Backfill is durable and ordered without inventing 24 hours of history."""
        import time
        now = int(time.time())
        base = {"station_id": "STATION_01", "pm10": 60., "temp_c": 25.,
                "rh_percent": 70., "co2_ppm": 420., "gas_proxy": 100.}
        app_state.ingest_telemetry(dict(base, timestamp=now, pm25=50.))
        for i in range(5):
            sample = dict(base, timestamp=now - (5 - i) * 900, pm25=35. + i * 2,
                          is_backfill=True)
            result = app_state.ingest_telemetry(sample)
            assert result["ingestion_status"] == "INSERTED"
            assert result["status"] == "INSUFFICIENT_HISTORY"
            assert app_state.current_telemetry["pm25"] == 50.
        history = app_state.telemetry_snapshot()["history"]
        assert len(history) == 6
        assert [row["pm25"] for row in history] == [35., 37., 39., 41., 43., 50.]
        assert np.diff([row["timestamp_epoch"] for row in history]).tolist() == [900.] * 5
