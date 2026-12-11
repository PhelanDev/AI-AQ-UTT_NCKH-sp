"""TDD contracts for offline Leaflet, Chart.js, and 54 Trieu Khuc exhibition tiles."""
import http.client
from pathlib import Path
import urllib.request

from pi.web_server import run_server_in_thread, stop_server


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


def test_index_html_uses_local_vendor_and_offline_default_tiles():
    html = (Path(__file__).resolve().parents[1] / "pi" / "web" / "index.html").read_text(
        encoding="utf-8"
    )
    assert "/vendor/leaflet.css" in html
    assert "/vendor/leaflet.js" in html
    assert "/vendor/chart.umd.min.js" in html
    assert "/tiles/{z}/{x}/{y}.png?v=2" in html
    assert "unpkg.com" not in html
    assert "cdn.jsdelivr.net" not in html
    assert "offlineMap.addTo(leafletMap)" in html


def test_http_serves_local_vendor_and_center_tile(tmp_path):
    db_path = tmp_path / "telemetry.sqlite3"
    server, port = run_server_in_thread(
        port=0, engine=RecordingEngine(), database_path=str(db_path)
    )
    base = f"http://127.0.0.1:{port}"
    try:
        with urllib.request.urlopen(f"{base}/vendor/leaflet.css", timeout=3.0) as resp:
            assert resp.status == 200
            assert "text/css" in resp.headers.get("Content-Type", "")
            assert len(resp.read()) > 100

        with urllib.request.urlopen(f"{base}/vendor/leaflet.js", timeout=3.0) as resp:
            assert resp.status == 200
            assert "javascript" in resp.headers.get("Content-Type", "")
            assert len(resp.read()) > 1000

        with urllib.request.urlopen(
            f"{base}/vendor/chart.umd.min.js", timeout=3.0
        ) as resp:
            assert resp.status == 200
            assert "javascript" in resp.headers.get("Content-Type", "")
            assert len(resp.read()) > 1000

        with urllib.request.urlopen(
            f"{base}/vendor/images/layers.png", timeout=3.0
        ) as resp:
            assert resp.status == 200
            assert resp.headers.get("Content-Type") == "image/png"
            assert resp.read().startswith(b"\x89PNG\r\n\x1a\n")

        with urllib.request.urlopen(
            f"{base}/tiles/16/52027/28859.png?v=2", timeout=3.0
        ) as resp:
            assert resp.status == 200
            assert resp.headers.get("Content-Type") == "image/png"
            assert "no-cache" in resp.headers.get("Cache-Control", "")
            tile_bytes = resp.read()
            assert tile_bytes.startswith(b"\x89PNG\r\n\x1a\n")
            assert len(tile_bytes) >= 5000

        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3.0)
        conn.request("GET", "/tiles/16/0/0.png")
        miss = conn.getresponse()
        miss.read()
        conn.close()
        assert miss.status == 404
    finally:
        stop_server(server)


def test_http_vendor_and_tiles_block_traversal(tmp_path):
    db_path = tmp_path / "telemetry.sqlite3"
    server, port = run_server_in_thread(
        port=0, engine=RecordingEngine(), database_path=str(db_path)
    )
    try:
        for target in (
            "/vendor/../index.html",
            "/vendor/%2e%2e/index.html",
            "/vendor/..%2findex.html",
            "/vendor/foo.py",
            "/tiles/../../web_server.py",
            "/tiles/16/../16/52027/28859.png",
            "/tiles/16/52027/28859.txt",
        ):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3.0)
            conn.request("GET", target)
            resp = conn.getresponse()
            resp.read()
            conn.close()
            assert resp.status == 404, f"Expected 404 for {target}, got {resp.status}"
    finally:
        stop_server(server)
