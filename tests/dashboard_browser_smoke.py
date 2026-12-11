"""Optional real Chromium check: python tests/dashboard_browser_smoke.py.

Requires Playwright and a locally installed Chrome browser; does not download a
browser or start a visible window. Tests telemetry even with external CDNs down.
"""
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import sync_playwright
from pi.web_server import run_server_in_thread, stop_server


def main():
    os.environ.pop("AQ_API_KEY", None)
    server, port = run_server_in_thread(port=0)
    browser_path = Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "Google/Chrome/Application/chrome.exe"
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=str(browser_path), headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.route("**/*", lambda route: route.continue_()
                       if route.request.url.startswith(f"http://127.0.0.1:{port}") else route.abort())
            page.goto(f"http://127.0.0.1:{port}", wait_until="networkidle")
            assert page.locator("#valPm25").inner_text() == "--"
            assert "Chưa có dữ liệu" in page.locator("#stationDataStatus").inner_text()
            assert page.locator(".advisory-respiratory-card").count() == 1
            assert page.locator("#advRespiratoryTitle").inner_text() == "NGƯỜI CÓ BỆNH LÝ HÔ HẤP"
            assert page.locator("#advRespiratoryStatus").inner_text() == "Chưa đủ dữ liệu"
            assert "Kiểm tra thông tin" in page.locator("#advRespiratoryText").inner_text()
            assert page.locator("#advRespiratoryForecast").is_hidden()
            status = page.request.get(f"http://127.0.0.1:{port}/api/status").json()
            assert status['deployment_mode'] == 'single_station'
            assert status['configured_stations'] == 1
            packet = dict(station_id="STATION_01", timestamp=int(time.time()),
                          pm25=80., pm10=110., temp_c=26., rh_percent=70.,
                          co2_ppm=None, gas_proxy=None)
            ack = page.request.post(f"http://127.0.0.1:{port}/api/telemetry", data=packet)
            assert ack.ok and ack.json()["success"]
            page.evaluate("fetchTelemetry()")
            assert page.locator("#valPm25").inner_text() == "80.0"
            assert page.locator("#valVnAqi").inner_text() == "168"
            assert page.locator("#valCo2").inner_text() == "--"
            assert "Thiếu kênh phụ" in page.locator("#stationDataStatus").inner_text()
            sample_clock = page.locator("#telemetryTime").inner_text()
            page.wait_for_timeout(1100)
            assert page.locator("#telemetryTime").inner_text() == sample_clock
            assert page.locator("#sparklinePm25 path").count() == 0  # one observed point
            server.app_state.ingest_telemetry(dict(packet, timestamp=packet["timestamp"] - 900,
                                                   pm25=20., is_backfill=True))
            page.evaluate("fetchTelemetry()")
            assert page.locator("#valPm25").inner_text() == "80.0"
            assert page.locator("#sparklinePm25 path").count() == 2
            for hour in range(23, 0, -1):
                ack = page.request.post(f"http://127.0.0.1:{port}/api/telemetry",
                    data=dict(packet, timestamp=packet['timestamp']-hour*3600,
                              pm25=40., is_backfill=True))
                assert ack.ok
            forecast = page.request.get(f"http://127.0.0.1:{port}/api/forecast").json()
            assert forecast['status'] == 'COMPLETED'
            assert forecast['method'] == 'single_station_gru_4ch'
            assert len(forecast['pm25_pred']) == 24
            assert len(forecast['pm25_p10']) == len(forecast['pm25_p90']) == 24
            page.evaluate('fetchForecastData()')
            assert 'GRU 4 kênh' in page.locator('#forecastMethodStatus').inner_text()
            assert page.locator('#forecastChart').get_attribute('aria-describedby') == 'forecastMethodStatus'
            page.evaluate('fetchAdvisory()')
            page.wait_for_timeout(200)
            assert page.locator('#cardHealthAdvisory').is_visible()
            assert page.locator('#cardHealthAdvisory').get_attribute('data-ready') == 'true'
            assert page.locator('#cardHealthAdvisory').get_attribute('data-level') in (
                'none', 'info', 'advisory', 'warning', 'high', 'critical'
            )
            assert len(page.locator('#advGeneralText').inner_text().strip()) > 10
            assert len(page.locator('#advSensitiveText').inner_text().strip()) > 10
            assert '168' in page.locator('#advisoryTierBadge').inner_text()
            assert 'US-AQI' in page.locator('#advisorySummaryText').inner_text()
            assert 'không phải trung bình 24h' in page.locator('#advWhoRatio').inner_text()
            assert 'PM10: 45 µg/m³' in page.locator('#cardHealthAdvisory').inner_text()
            assert page.locator('#healthPresetChips').count() == 0
            body_text = page.locator('body').inner_text()
            assert 'AI Phơi nhiễm Bụi mịn' not in body_text
            assert 'TRỰC TUYẾN • 15 PHÚT/LẦN' not in body_text
            for leftover in (
                'outdoor advice',
                'micrograms per cubic meter',
                'Waiting for map data',
                'Update data',
            ):
                assert leftover not in body_text, f"Unexpected English text in UI: {leftover}"
            page.wait_for_function("() => document.querySelectorAll('#mapContainer img.leaflet-tile-loaded').length > 0", timeout=5000)

            # Exercise the actual renderer at EPA PM2.5 category boundaries.
            advisory_fixture = {}
            advisory_mode = "json"

            def serve_advisory(route):
                if advisory_mode == "offline":
                    route.abort()
                elif advisory_mode == "http_error":
                    route.fulfill(status=503, body="{}", content_type="application/json")
                elif advisory_mode == "invalid_json":
                    route.fulfill(status=200, body="{", content_type="application/json")
                else:
                    route.fulfill(json=advisory_fixture)

            page.route("**/api/advisory", serve_advisory)
            respiratory_advice = set()
            for pm25, tier in (
                (0., "Tốt"), (9., "Tốt"), (9.1, "Trung bình"), (35.4, "Trung bình"),
                (35.5, "Kém"), (55.4, "Kém"), (55.5, "Xấu"), (125.4, "Xấu"),
                (125.5, "Rất xấu"), (225.4, "Rất xấu"), (225.5, "Nguy hại"),
            ):
                advisory_fixture = {"status": "READY", "current": {"pm25_ugm3": pm25}}
                page.evaluate("fetchAdvisory()")
                assert page.locator("#advRespiratoryStatus").inner_text().startswith(f"{tier} · AQI ")
                respiratory_advice.add(page.locator("#advRespiratoryText").inner_text())
                assert "Đạt chuẩn WHO" not in page.locator("#cardHealthAdvisory").inner_text()
            assert len(respiratory_advice) == 6

            advisory_fixture = {"status": "READY", "current": {"pm25_ugm3": 8.},
                                "forecast_summary": {"peak_pm25": 80., "peak_horizon_hour": 6}}
            page.evaluate("fetchAdvisory()")
            assert page.locator("#advRespiratoryStatus").inner_text() == "Tốt · AQI 44"
            forecast_hint = page.locator("#advRespiratoryForecast")
            assert forecast_hint.is_visible()
            assert "sau 6 giờ" in forecast_hint.inner_text() and "Xấu" in forecast_hint.inner_text()
            for invalid_forecast in (
                None, {"peak_pm25": -1., "peak_horizon_hour": 6},
                {"peak_pm25": 80., "peak_horizon_hour": 0},
                {"peak_pm25": 80., "peak_horizon_hour": 25},
                {"peak_pm25": 80., "peak_horizon_hour": "6"},
                {"peak_pm25": 8., "peak_horizon_hour": 6},
            ):
                advisory_fixture["forecast_summary"] = invalid_forecast
                page.evaluate("fetchAdvisory()")
                assert forecast_hint.is_hidden() and forecast_hint.inner_text() == ""

            for invalid_payload in (
                None, {}, {"status": "UNAVAILABLE", "data_status": "STALE"},
                {"status": "READY", "current": {"aqi": 50}},
                *({"status": "READY", "current": {"pm25_ugm3": value}}
                  for value in (None, True, "10", -1.)),
            ):
                advisory_fixture = invalid_payload
                page.evaluate("fetchAdvisory()")
                assert page.locator("#cardHealthAdvisory").get_attribute("data-ready") == "false"
                assert page.locator("#advRespiratoryStatus").inner_text() == "Chưa đủ dữ liệu"
                assert forecast_hint.is_hidden()
            for failure in ("http_error", "invalid_json", "offline"):
                advisory_mode = "json"
                advisory_fixture = {"status": "READY", "current": {"pm25_ugm3": 250.}}
                page.evaluate("fetchAdvisory()")
                advisory_mode = failure
                page.evaluate("fetchAdvisory()")
                assert page.locator("#advRespiratoryStatus").inner_text() == "Chưa đủ dữ liệu"
                assert page.locator("#cardHealthAdvisory").get_attribute("data-level") == "none"
                assert "Không cập nhật được" in page.locator("#advisorySummaryText").inner_text()

            advisory_mode = "json"
            advisory_fixture = {"status": "READY", "current": {"pm25_ugm3": 250.}}
            page.evaluate("fetchAdvisory()")
            for theme in ("light", "dark"):
                page.evaluate("theme => applyThemeMode(theme, false)", theme)
                contrast = page.locator(".advisory-respiratory-card").evaluate("""card => {
                    const luminance = color => color.match(/[\\d.]+/g).slice(0, 3)
                        .map(v => {v = Number(v) / 255; return v <= .04045
                            ? v / 12.92 : ((v + .055) / 1.055) ** 2.4;})
                        .reduce((sum, v, i) => sum + v * [.2126, .7152, .0722][i], 0);
                    const background = luminance(getComputedStyle(card).backgroundColor);
                    return [...card.querySelectorAll('h3, p, .advisory-respiratory-status')]
                        .filter(el => !el.hidden).map(el => {
                            const text = luminance(getComputedStyle(el).color);
                            return (Math.max(text, background) + .05)
                                / (Math.min(text, background) + .05);
                        });
                }""")
                assert min(contrast) >= 4.5, f"Respiratory text contrast below 4.5:1 ({theme})"
                for mobile_w in (320, 375, 390, 414, 768, 1024, 1440):
                    page.set_viewport_size({"width": mobile_w, "height": 844})
                    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), (
                        f"Horizontal overflow at {mobile_w}px ({theme})"
                    )
                    assert page.locator(".advisory-respiratory-card").evaluate(
                        "el => el.scrollWidth <= el.clientWidth"
                    ), f"Respiratory card overflow at {mobile_w}px ({theme})"
            server.api_key = "browser-check-private-token"
            page.evaluate("triggerManualCycle()")
            assert "Cần API key" in page.locator("#stationDataStatus").inner_text()
            assert errors == [], errors
            print(json.dumps({"browser": browser.version, "status": "PASS", "page_errors": errors,
                              "external_dependencies": "blocked", "mobile_width": 390,
                              "configured_stations": 1, "forecast_method": forecast['method'],
                              "respiratory_advisory": "six tiers, boundaries, forecast and unavailable states",
                              "responsive": "320-1440px, light and dark",
                              "gas_channels": "absent, never fabricated"}))
            browser.close()
    finally:
        stop_server(server)


if __name__ == "__main__":
    main()
