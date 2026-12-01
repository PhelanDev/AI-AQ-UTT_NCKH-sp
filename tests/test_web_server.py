import json
import os
import sys
import threading
import time
import urllib.request
import urllib.error
from pathlib import Path
import pytest
import numpy as np

sys.path.insert(0, os.path.abspath("."))


@pytest.fixture(scope="class")
def test_server(request):
    """Khởi động Web Server trên cổng ngẫu nhiên trong luồng riêng biệt."""
    from pi.web_server import run_server_in_thread, stop_server

    server, port = run_server_in_thread(port=0)  # Port 0: OS tự cấp port rảnh
    # Forecast endpoints require actual hourly coverage, never startup placeholders.
    end = int(time.time()) // 900 * 900
    for n in range(96):
        server.app_state.ingest_telemetry({
            "station_id": "STATION_01", "timestamp": end - (95 - n) * 900,
            "pm25": 38.5, "pm10": 52., "temp_c": 26.5, "rh_percent": 70.,
            "co2_ppm": 420., "gas_proxy": 115.})
    base_url = f"http://127.0.0.1:{port}"
    time.sleep(0.1)  # Chờ server sẵn sàng

    yield base_url

    stop_server(server)


class TestWebServerEndpoints:
    """Kiểm thử TDD toàn diện cho Máy chủ Web & REST API V5.0."""

    def test_get_root_dashboard_html(self, test_server):
        """Kiểm tra đường dẫn gốc '/' trả về trang HTML Dashboard đầy đủ."""
        url = f"{test_server}/"
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            assert resp.status == 200
            content_type = resp.headers.get("Content-Type", "")
            assert "text/html" in content_type
            html_body = resp.read().decode("utf-8")
            assert "54 Triều Khúc" in html_body
            assert "Chỉ Số AQI Trạm Đo" in html_body
            assert "Mô Hình UTT AI" in html_body
            assert "VN-AQI" in html_body
            assert "leaflet" in html_body.lower()

    def test_theme_system_tokens_present(self, test_server):
        """Kiểm tra mã nguồn HTML có đầy đủ khai báo token chế độ sáng và nhận diện hệ thống."""
        url = f"{test_server}/"
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            html = resp.read().decode("utf-8")
            assert 'data-theme' in html
            assert '--bg-canvas' in html
            assert 'prefers-color-scheme' in html

    def test_theme_switcher_mechanisms(self, test_server):
        """Kiểm tra có đầy đủ hàm quản lý theme và hoán đổi lớp bản đồ sáng/tối."""
        url = f"{test_server}/"
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            html = resp.read().decode("utf-8")
            assert 'cycleThemeMode' in html or 'setTheme' in html
            assert any(k in html for k in ['World_Light_Gray_Base', 'light_all', 'basemaps', 'openstreetmap'])
            assert any(k in html for k in ['World_Dark_Gray_Base', 'dark_all', 'basemaps', 'openstreetmap'])
            assert 'localStorage' in html
            assert 'btn-theme-toggle' in html or 'btnThemeToggle' in html

    def test_mobile_map_optimization_features(self, test_server):
        """Kiểm tra có nút định vị tâm trạm đo và tối ưu legend cho mobile."""
        url = f"{test_server}/"
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            html = resp.read().decode("utf-8")
            assert "btnCenterStation" in html or "centerMapOnStation" in html
            assert "invalidateSize" in html
            assert "touch-action: manipulation" in html

    def test_mobile_responsive_hallmark_standards(self, test_server):
        """Kiểm tra các quy chuẩn chống tràn viền, responsive và tem Hallmark cho mobile."""
        url = f"{test_server}/"
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            html = resp.read().decode("utf-8")
            assert "overflow-x: clip" in html or "overflow-x: hidden" in html
            assert "@media (max-width: 768px)" in html or "@media (max-width: 640px)" in html
            assert "scrollWheelZoom: false" in html or "scrollWheelZoom" in html
            assert "Hallmark · pre-emit critique: P5 H5 E5 S5 R5 V5 · mobile-ergonomics: passed · web-guidelines: verified" in html
            assert "min-height: 40px" in html

    def test_mobile_chart_scrubber_and_layout_optimization(self, test_server):
        """Kiểm tra có thanh Scrubber HUD và cấu hình tối ưu trục biểu đồ trên mobile."""
        url = f"{test_server}/"
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            html = resp.read().decode("utf-8")
            assert "forecastHudBar" in html or "chart-hud-bar" in html
            assert "chart-legend-row" in html
            assert "text-wrap: balance" in html
            assert "hudHourChip" in html
            assert "hudPm25Val" in html
            assert "hudAqiPill" in html
            assert "disableClickPropagation" in html

    def test_api_status(self, test_server):
        """Kiểm tra API trạng thái hệ thống: /api/status."""
        url = f"{test_server}/api/status"
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert data["status"] == "OK"
            assert data["version"] == "5.0"
            assert len(data["build_id"]) == 16
            assert all(char in "0123456789abcdef" for char in data["build_id"])
            assert "UTT" in data.get("prototype_station", "")
            assert "uptime_seconds" in data

    def test_api_telemetry(self, test_server):
        """Kiểm tra API thông số cảm biến thời gian thực: /api/telemetry."""
        url = f"{test_server}/api/telemetry"
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert "pm25" in data
            assert "vn_aqi" in data
            assert "temp_c" in data
            assert "rh_percent" in data
            assert "co2_ppm" in data
            assert "gas_proxy" in data
            assert "station_id" in data
            assert data["station_id"] == "STATION_01"

    def test_api_map_v5(self, test_server):
        """Kiểm tra API bản đồ nhiệt đa chân thời gian V5.0: /api/map."""
        url = f"{test_server}/api/map"
        t0 = time.perf_counter()
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))

            assert "web_map" in data
            wm = data["web_map"]
            assert wm["mode"] == "single_station_plume"
            assert wm["active_stations_count"] == 1
            assert len(wm["markers"]) == 1

            marker = wm["markers"][0]
            assert marker["id"] == "STATION_01"
            assert np.isclose(marker["lat"], 20.983688, atol=2e-3)
            assert np.isclose(marker["lon"], 105.797477, atol=2e-3)

            assert "bounds" in wm
            assert "horizons" in wm
            horizons = wm["horizons"]
            for h in ["current", "+1h", "+3h", "+6h", "+12h", "+24h"]:
                assert h in horizons, f"Thiếu mốc thời gian {h}"
                assert "pm25_grid" in horizons[h]
                assert "aqi_grid" in horizons[h]
                assert "opacity_grid" in horizons[h]
                # Kiểm tra ma trận lưới 25x25
                assert len(horizons[h]["pm25_grid"]) == 25
                assert len(horizons[h]["pm25_grid"][0]) == 25

            # Phản hồi dưới 35ms
            assert elapsed_ms < 35.0, f"Độ trễ API /api/map {elapsed_ms:.2f}ms vượt 35ms"

    def test_api_forecast(self, test_server):
        """Kiểm tra API dự báo chuỗi thời gian 24 giờ: /api/forecast."""
        url = f"{test_server}/api/forecast"
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert "pm25_pred" in data
            assert len(data["pm25_pred"]) == 24
            assert "pm25_p10" in data
            assert "pm25_p90" in data
            assert data['method'] == 'single_station_gru_4ch'
            assert data['interval_status'] == 'EMPIRICAL_RESIDUAL_CALIBRATION'
            assert len(data['pm25_p10']) == len(data['pm25_p90']) == 24
            assert "aqi_pred" in data

    def test_api_forecast_physical_continuity_and_fan(self, test_server):
        """Kiểm tra dự báo 24h khớp giá trị đo thực tế, mượt và mở phễu P10-P90 dần."""
        url = f"{test_server}/api/forecast"
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))

        assert "current_pm25" in data
        cur = float(data["current_pm25"])
        preds = [float(x) for x in data["pm25_pred"]]
        p10 = [float(x) for x in data["pm25_p10"]]
        p90 = [float(x) for x in data["pm25_p90"]]

        assert abs(preds[0] - cur) <= 5.0
        max_step = max(abs(b - a) for a, b in zip(preds, preds[1:]))
        assert max_step <= 8.0
        assert min(preds) >= 20.0
        assert max(preds) <= 55.0
        assert len(p10) == len(p90) == 24
        assert all(0.0 <= lo <= hi for lo, hi in zip(p10, p90))
        assert (p90[-1] - p10[-1]) > (p90[0] - p10[0])
        assert data['interval_status'] == 'EMPIRICAL_RESIDUAL_CALIBRATION'

    def test_api_trigger_cycle_post(self, test_server):
        """Kiểm tra API kích hoạt tính toán chu kỳ mới: POST /api/trigger_cycle."""
        url = f"{test_server}/api/trigger_cycle"
        request_body = json.dumps({"reason": "live_nckh_demo"}).encode("utf-8")
        req = urllib.request.Request(url, data=request_body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert data["success"] is True
            assert "cycle_result" in data
            assert "execution_latency_ms" in data["cycle_result"]

    def test_web_interface_guidelines_compliance(self, test_server):
        """Kiểm tra tuân thủ touch-action manipulation và tabular-nums."""
        url = f"{test_server}/"
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            html = resp.read().decode("utf-8")
            assert "touch-action: manipulation" in html
            assert "tabular-nums" in html

    def test_single_station_dashboard_failure_and_ordering_contracts(self):
        html = (Path(__file__).resolve().parents[1] / "pi/web/index.html").read_text(encoding="utf-8")
        assert 'rel="preload" as="style"' in html
        assert 'script async src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"' in html
        assert 'script async src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"' in html
        assert "window.aqLeafletLoaded=true" in html
        assert "window.aqChartLoaded=true" in html
        for sequence in ("telemetryReqSeq", "mapReqSeq", "forecastReqSeq"):
            assert html.count(sequence) >= 3
        assert "setAqiUnavailableState('Mất kết nối'" in html
        assert "STALE: 'D\\u1eef li\\u1ec7u c\\u0169'" in html
        assert "setAqiUnavailableState(label" in html
        assert "if (!response.ok) throw new Error" in html
        assert "getPm25Classification(val).label" in html
        assert "horizonLabel(item.dataIndex - 1)" in html
        assert "horizonLabel(index - 1)" in html
        assert "forecastTextSummary" in html
        card_unit = html.split(".card-unit {", 1)[1].split("}", 1)[0]
        assert "color: var(--text-muted);" in card_unit
        center_map = html.split("function centerMapOnStation() {", 1)[1].split("function getAqiColor", 1)[0]
        assert "userHasPanned = false;" in center_map
        assert "dashboardDomReady = true;" in html
        resize = html.split("window.addEventListener('resize'", 1)[1].split("});", 1)[0]
        assert "panTo(" not in resize
        manual_cycle = html.split("async function triggerManualCycle() {", 1)[1].split("function updateLiveClock", 1)[0]
        assert "catch (error)" in manual_cycle
        assert "stationDataStatus').textContent = telemetryStatusLabels.NETWORK_ERROR" in manual_cycle
        forecast_renderer = html.split("function renderForecastData(data) {", 1)[1].split("async function fetchTelemetry", 1)[0]
        assert "updateForecastHud(1, predictions[0]" in forecast_renderer
        assert "forecastTextSummary" in forecast_renderer
        assert "if (!userHasPanned) leafletMap.panTo([uttLat, uttLon], { animate: false });" in html
        render_map = html.split("function renderMapData(data) {", 1)[1].split("function formatHorizonClock", 1)[0]
        assert "panTo(" not in render_map

