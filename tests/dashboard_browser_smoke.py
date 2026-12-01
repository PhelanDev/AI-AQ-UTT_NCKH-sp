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
            assert page.locator("#valCo2").inner_text() == "--"
            assert "Dữ liệu suy giảm" in page.locator("#stationDataStatus").inner_text()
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
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            server.api_key = "browser-check-private-token"
            page.evaluate("triggerManualCycle()")
            assert "yêu cầu token API" in page.locator("#stationDataStatus").inner_text()
            assert errors == [], errors
            print(json.dumps({"browser": browser.version, "status": "PASS", "page_errors": errors,
                              "external_dependencies": "blocked", "mobile_width": 390,
                              "configured_stations": 1, "forecast_method": forecast['method'],
                              "gas_channels": "absent, never fabricated"}))
            browser.close()
    finally:
        stop_server(server)


if __name__ == "__main__":
    main()
