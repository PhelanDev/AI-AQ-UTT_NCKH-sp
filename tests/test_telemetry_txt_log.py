"""TDD contracts for daily telemetry .txt logging and HTTP /data endpoints."""
import http.client
import json
import time
import urllib.request
from datetime import datetime, timedelta, timezone

import pytest

from pi.web_server import AQServerState, run_server_in_thread, stop_server


class RecordingEngine:
    def __init__(self):
        self.calls = []

    def process_telemetry_frame(self, history, current, **kwargs):
        self.calls.append((history.copy(), current.copy(), kwargs))
        return {
            "web_map": {"markers": [], "active_stations_count": 1},
            "forecast": {"pm25_pred": [40.0] * 24},
            "anomaly": {},
        }


def make_packet(ts=None, **changes):
    data = {
        "station_id": "STATION_01",
        "timestamp": ts if ts is not None else int(time.time()),
        "pm25": 35.5,
        "pm10": 48.0,
        "temp_c": 27.5,
        "rh_percent": 72.0,
    }
    data.update(changes)
    return data


def test_in_memory_state_does_not_create_txt_dir():
    state = AQServerState(engine=RecordingEngine())
    assert state.txt_dir is None


def test_ingest_appends_daily_hanoi_txt_and_skips_duplicate(tmp_path):
    db_path = tmp_path / "telemetry.sqlite3"
    state = AQServerState(engine=RecordingEngine(), database_path=str(db_path))
    txt_dir = tmp_path / "txt"
    assert txt_dir.is_dir()

    # 2025-06-15 18:00:00 UTC is 2025-06-16 01:00:00 +07:00 in Hanoi.
    ts = int(datetime(2025, 6, 15, 18, 0, 0, tzinfo=timezone.utc).timestamp())
    pkt = make_packet(ts=ts)
    res1 = state.ingest_telemetry(pkt)
    assert res1["ingestion_status"] == "INSERTED"

    daily_file = txt_dir / "2025-06-16.txt"
    assert daily_file.is_file()
    lines = daily_file.read_text(encoding="utf-8").splitlines()
    assert lines[0] == (
        "time_vn\tstation_id\tpm25\tpm10\ttemp_c\trh_percent\tco2_ppm\tgas_proxy\tvn_aqi\tsensor_valid"
    )
    assert len(lines) == 2
    cols = lines[1].split("\t")
    assert cols[0] == "2025-06-16 01:00:00+07:00"
    assert cols[1:8] == ["STATION_01", "35.50", "48.00", "27.50", "72.00", "-", "-"]
    assert cols[9] == "true"

    # Retry of identical measurement must not append a duplicate row.
    res2 = state.ingest_telemetry(pkt)
    assert res2["ingestion_status"] == "DUPLICATE"
    assert len(daily_file.read_text(encoding="utf-8").splitlines()) == 2


def test_http_data_index_view_and_download(tmp_path):
    db_path = tmp_path / "telemetry.sqlite3"
    server, port = run_server_in_thread(
        port=0, engine=RecordingEngine(), database_path=str(db_path)
    )
    base = f"http://127.0.0.1:{port}"
    try:
        with urllib.request.urlopen(f"{base}/data", timeout=3.0) as resp:
            assert resp.status == 200
            assert "text/html" in resp.headers.get("Content-Type", "")
            empty_html = resp.read().decode("utf-8")
            assert "Chưa có file dữ liệu" in empty_html

        now = int(time.time())
        expected_name = datetime.fromtimestamp(
            now, timezone(timedelta(hours=7))
        ).strftime("%Y-%m-%d.txt")
        req = urllib.request.Request(
            f"{base}/api/telemetry",
            data=json.dumps(make_packet(ts=now, pm25=42.25)).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            assert resp.status == 200
            assert json.loads(resp.read())["success"] is True

        with urllib.request.urlopen(f"{base}/data", timeout=3.0) as resp:
            assert resp.status == 200
            index_html = resp.read().decode("utf-8")
            assert expected_name in index_html
            assert f"/data/{expected_name}" in index_html
            assert f"/data/{expected_name}?download=1" in index_html

        with urllib.request.urlopen(f"{base}/data/{expected_name}", timeout=3.0) as resp:
            assert resp.status == 200
            assert "text/plain" in resp.headers.get("Content-Type", "")
            assert resp.headers.get("X-Content-Type-Options") == "nosniff"
            txt_body = resp.read().decode("utf-8")
            assert "time_vn\tstation_id\tpm25" in txt_body
            assert "42.25" in txt_body

        with urllib.request.urlopen(
            f"{base}/data/{expected_name}?download=1", timeout=3.0
        ) as resp:
            assert resp.status == 200
            disp = resp.headers.get("Content-Disposition", "")
            assert f'attachment; filename="{expected_name}"' == disp
    finally:
        stop_server(server)


def test_http_data_blocks_path_traversal_and_non_txt(tmp_path):
    db_path = tmp_path / "telemetry.sqlite3"
    (tmp_path / "secret.txt").write_text("do-not-read", encoding="utf-8")
    server, port = run_server_in_thread(
        port=0, engine=RecordingEngine(), database_path=str(db_path)
    )
    try:
        for target in (
            "/data/../secret.txt",
            "/data/%2e%2e/secret.txt",
            "/data/..%2fsecret.txt",
            "/data/../telemetry.sqlite3",
            "/data/missing.txt",
            "/data/config.py",
        ):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3.0)
            conn.request("GET", target)
            resp = conn.getresponse()
            body = resp.read().decode("utf-8", errors="replace")
            conn.close()
            assert resp.status == 404, f"Expected 404 for {target}, got {resp.status}"
            assert "do-not-read" not in body
    finally:
        stop_server(server)


def test_txt_write_error_does_not_break_sqlite_or_ack(tmp_path, monkeypatch):
    import pi.web_server as ws

    db_path = tmp_path / "telemetry.sqlite3"
    state = AQServerState(engine=RecordingEngine(), database_path=str(db_path))

    def fail_append(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(ws, "append_telemetry_txt", fail_append)
    res = state.ingest_telemetry(make_packet())
    assert res["ingestion_status"] == "INSERTED"
    assert len(state.store.rows()) == 1
