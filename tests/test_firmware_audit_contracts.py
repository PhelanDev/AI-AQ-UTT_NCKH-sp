"""Firmware-only regression contracts; all build products stay in pytest TEMP."""

import os
import json
import math
from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]
SUPPORT = ROOT / "esp" / "tests" / "support"
SOURCES = [
    ROOT / "esp" / "src" / name
    for name in (
        "sensor_drivers.cpp",
        "tinyml_edge_engine.cpp",
        "display_mqtt_hal.cpp",
        "power_scheduler.cpp",
        "st7789_lcd_driver.cpp",
    )
]

PAYLOAD_KEYS = {
    "station_id", "timestamp", "pm1_raw", "pm2_raw", "pm25_calibrated",
    "pm10_raw", "temp_c", "rh_percent", "co2_ppm", "gas_proxy", "aqi",
    "sensor_valid", "sensor_faults", "correction_mode", "anomaly_code",
    "flags", "is_backfill",
}
PAYLOAD_CASES = {
    "clock_recovery", "hardware_fault", "elapsed_network", "sensor_pms2",
    "sensor_sht40", "sensor_both_pm", "sleep_overrun", "transport_ack",
    "transport_reject", "gas_sensors_present", "gas_sensors_in_domain",
    "s8_only_fallback", "sgp41_crc_fault",
    "s8_leading_noise_resync",
}


def _check_payload_contract(output, case):
    def reject_constant(value):
        raise AssertionError(f"nonstandard JSON constant: {value}")

    payload_count = 0
    for line in output.splitlines():
        if not line.startswith("PAYLOAD "):
            continue
        payload_count += 1
        packet = json.loads(line.removeprefix("PAYLOAD "), parse_constant=reject_constant)
        assert set(packet) == PAYLOAD_KEYS
        assert packet["station_id"] == "STATION_01"
        assert type(packet["timestamp"]) is int and packet["timestamp"] >= 1700000000
        assert type(packet["sensor_valid"]) is bool
        assert type(packet["is_backfill"]) is bool
        assert type(packet["sensor_faults"]) is int
        if case in ("gas_sensors_present", "gas_sensors_in_domain"):
            expected_gas = 110.0 if case == "gas_sensors_in_domain" else 28500.0
            assert packet["co2_ppm"] == 520.0 and packet["gas_proxy"] == expected_gas
            assert packet["sensor_faults"] == 0
            assert packet["correction_mode"] == ("tinyml" if case == "gas_sensors_in_domain" else "raw_degraded")
        elif case in ("s8_only_fallback", "s8_leading_noise_resync", "sgp41_crc_fault"):
            assert packet["co2_ppm"] == 520.0 and packet["gas_proxy"] is None
            assert (packet["sensor_faults"] & 8) == 0
            assert (packet["sensor_faults"] & 16) == 16
            assert packet["correction_mode"] == "raw_degraded"
        else:
            assert packet["co2_ppm"] is None and packet["gas_proxy"] is None
            assert packet["sensor_faults"] & 24 == 24
            assert packet["anomaly_code"] == 4
        for key in ("pm1_raw", "pm2_raw", "pm25_calibrated", "pm10_raw",
                    "temp_c", "rh_percent", "co2_ppm", "gas_proxy", "aqi"):
            value = packet[key]
            assert value is None or (type(value) in (int, float) and math.isfinite(value))
        if packet["sensor_valid"]:
            if case == "gas_sensors_in_domain":
                assert packet["pm25_calibrated"] > 0 and packet["aqi"] >= 0
                assert packet["correction_mode"] == "tinyml"
            else:
                assert packet["pm25_calibrated"] == 120
                assert packet["aqi"] == 179
                assert packet["correction_mode"] == "raw_degraded"
        else:
            assert packet["pm25_calibrated"] is None and packet["aqi"] is None
            assert packet["correction_mode"] == "unavailable"
        fault = {"hardware_fault": 1, "sensor_pms2": 2, "sensor_sht40": 4,
                 "sensor_both_pm": 35}.get(case, 0)
        assert packet["sensor_faults"] & fault == fault
    if case in PAYLOAD_CASES:
        assert payload_count >= 1, f"{case} must print at least one PAYLOAD line"


def _compile_contract(tmp_path_factory, configured=True, api_key=True):
    compiler = shutil.which("g++")
    if compiler is None:
        pytest.skip("native firmware contracts require g++ with C++17 support")
    build = tmp_path_factory.mktemp("firmware_audit_contracts")
    executable = build / ("contracts.exe" if os.name == "nt" else "contracts")
    command = [
        compiler, "-std=c++17", "-O3", "-Wall", "-Wextra",
        "-DARDUINO", "-DARDUINO_ARCH_ESP32", "-DESP_PLATFORM",
        "-I" + str(SUPPORT), "-I" + str(ROOT / "esp" / "include"),
        str(ROOT / "esp" / "tests" / "test_firmware_audit_contracts.cpp"),
        *(str(source) for source in SOURCES),
    ]
    if configured:
        command[6:6] = [
            '-DAQ_STATION_ID="STATION_01"', '-DAQ_WIFI_SSID="test-network"',
            '-DAQ_WIFI_PASSWORD=""', '-DAQ_GATEWAY_URL="http://127.0.0.1/api/telemetry"',
        ]
        if api_key:
            command.insert(6, '-DAQ_API_KEY="firmware-contract-key"')
    transport = ROOT / "esp" / "src" / "telemetry_transport.cpp"
    if transport.exists():
        command.append(str(transport))
    command.extend(["-o", str(executable)])
    result = subprocess.run(command, cwd=build, capture_output=True, text=True, timeout=90)
    (build / "compile.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    assert result.returncode == 0, result.stdout + result.stderr
    return executable, build


@pytest.fixture(scope="module")
def firmware_contract_binary(tmp_path_factory):
    return _compile_contract(tmp_path_factory)


@pytest.mark.parametrize("case", [
    "null_sender", "empty_burst", "fifo", "nonfinite", "short_burst",
    "missing_gas", "fresh_frames", "sleep_owner", "warmup_boundary", "burst_parity",
    "transport_ack", "transport_reject", "clock_unsynced", "hardware_fault", "elapsed_network",
    "burst_invalid_channel", "ack_parser", "http_errors", "http_retry", "clock_recovery", "http_authorization",
    "sleep_bounds", "burst_bounds", "scalar_burst_parity", "sensor_pms2", "sensor_sht40",
    "sensor_both_pm", "wifi_failure", "sleep_overrun",
    "sgp41_driver_protocol", "rtc_retention", "gas_sensors_present", "gas_sensors_in_domain",
    "s8_only_fallback", "sgp41_crc_fault", "s8_leading_noise_resync",
])
def test_firmware_audit_contract(firmware_contract_binary, case):
    executable, build = firmware_contract_binary
    result = subprocess.run([str(executable), case], cwd=build, capture_output=True,
                            text=True, timeout=20)
    (build / (case + ".log")).write_text(result.stdout + result.stderr, encoding="utf-8")
    assert result.returncode == 0, result.stdout + result.stderr
    _check_payload_contract(result.stdout, case)


def test_unconfigured_firmware_fails_closed(tmp_path_factory):
    executable, build = _compile_contract(tmp_path_factory, configured=False)
    result = subprocess.run([str(executable), "config_unset"], cwd=build,
                            capture_output=True, text=True, timeout=20)
    (build / "config_unset.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    assert result.returncode == 0, result.stdout + result.stderr


def test_configured_firmware_without_api_key_omits_authorization(tmp_path_factory):
    executable, build = _compile_contract(tmp_path_factory, api_key=False)
    result = subprocess.run([str(executable), "http_no_authorization"], cwd=build,
                            capture_output=True, text=True, timeout=20)
    (build / "http_no_authorization.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    assert result.returncode == 0, result.stdout + result.stderr


def test_standalone_esp_idf_is_rejected_before_arduino_only_code():
    source = (ROOT / "esp" / "src" / "main_firmware.cpp").read_text(encoding="utf-8")
    assert source.startswith('#if defined(ESP_PLATFORM) && !defined(ARDUINO)\n#error')
    assert "Standalone ESP-IDF builds are unsupported" in source


@pytest.mark.parametrize("case", ["transport_ack", "hardware_fault", "sensor_pms2",
                                  "sensor_sht40", "sensor_both_pm", "clock_recovery"])
def test_real_firmware_serializer_http_sqlite_round_trip(firmware_contract_binary, tmp_path,
                                                        monkeypatch, case):
    """Use bytes emitted by the actual C++ serializer, never a Python reconstruction."""
    import threading
    import urllib.request
    from pi.web_server import create_server, stop_server
    from pi.telemetry_store import TelemetryStore

    class NoInference:
        def process_telemetry_frame(self, *args, **kwargs):
            raise AssertionError("Fault-masked payloads must not enter multisensor inference")

    executable, build = firmware_contract_binary
    result = subprocess.run([str(executable), case], cwd=build, capture_output=True,
                            text=True, timeout=20, check=True)
    payloads = [line.removeprefix("PAYLOAD ").encode() for line in result.stdout.splitlines()
                if line.startswith("PAYLOAD ")]
    assert payloads
    monkeypatch.delenv("AQ_API_KEY", raising=False)
    database = tmp_path / "wire.sqlite3"
    server = create_server(port=0, engine=NoInference(), database_path=database,
                           api_key="firmware-contract-key")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/api/telemetry"
        for payload in payloads:
            for delivery in (payload, json.dumps(dict(json.loads(payload),
                    flags=json.loads(payload)["flags"] | 128, is_backfill=True)).encode()):
                request = urllib.request.Request(url, data=delivery, headers={
                    "Content-Type": "application/json", "Authorization": "Bearer firmware-contract-key"})
                with urllib.request.urlopen(request) as response:
                    ack_bytes = response.read()
                assert len(ack_bytes) <= 2048
                assert json.loads(ack_bytes)["success"] is True
        expected = len({json.loads(p)["timestamp"] for p in payloads})
        rows = server.app_state.store.rows()
        assert len(rows) == expected
        assert all(row["co2_ppm"] is None and row["gas_proxy"] is None for row in rows)
        assert rows[-1]["sensor_faults"] & 24 == 24
        assert (rows[-1]["pm25"] is None) == (case == "sensor_both_pm")
    finally:
        stop_server(server)
        thread.join(timeout=3)
    restored = TelemetryStore(database)
    try:
        assert restored.rows() == rows
    finally:
        restored.close()


def test_real_firmware_gas_present_http_sqlite_round_trip(firmware_contract_binary, tmp_path, monkeypatch):
    """Real 6-channel C++ payload (S8 + SGP41 present) survives HTTP -> SQLite with matching VN-AQI."""
    import threading
    import urllib.request
    from pi.web_server import create_server, stop_server

    executable, build = firmware_contract_binary
    result = subprocess.run([str(executable), "gas_sensors_present"], cwd=build,
                            capture_output=True, text=True, timeout=20, check=True)
    payloads = [line.removeprefix("PAYLOAD ").encode() for line in result.stdout.splitlines()
                if line.startswith("PAYLOAD ")]
    assert len(payloads) == 1
    wire_pkt = json.loads(payloads[0])
    monkeypatch.delenv("AQ_API_KEY", raising=False)
    server = create_server(port=0, database_path=tmp_path / "gas_wire.sqlite3",
                           api_key="firmware-contract-key")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/api/telemetry"
        req = urllib.request.Request(url, data=payloads[0], headers={
            "Content-Type": "application/json", "Authorization": "Bearer firmware-contract-key"})
        with urllib.request.urlopen(req) as resp:
            assert json.loads(resp.read())["success"] is True
        snap = server.app_state.telemetry_snapshot()
        assert snap["co2_ppm"] == 520.0
        assert snap["gas_proxy"] == 28500.0
        assert snap["correction_mode"] == "raw_degraded"
        assert snap["measurement_quality"] == "DEGRADED"
        assert snap["vn_aqi"] == wire_pkt["aqi"]
        assert snap["history"][-1]["vn_aqi"] == snap["vn_aqi"]
    finally:
        stop_server(server)
        thread.join(timeout=3)
