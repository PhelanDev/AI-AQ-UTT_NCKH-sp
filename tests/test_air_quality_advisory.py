"""VN-AQI boundaries and additive gateway contracts, using the real GRU."""
import json
import math
import time
import urllib.request

import numpy as np
import pytest

from pi.air_quality_advisory import build_health_advisory, classify_pm25, classify_vn_aqi
from pi.single_station_engine import SingleStationEngine
from pi.spatial_temporal_engine import vn_aqi_pm25_int
from pi.web_server import AQServerState, run_server_in_thread, stop_server


@pytest.mark.parametrize("value,index", [(0, 0), (25, 0), (50, 0), (50.1, 0),
    (80, 1), (100, 1), (101, 2), (150, 2), (151, 3), (200, 3),
    (201, 4), (300, 4), (301, 5), (500, 5), (600, 5)])
def test_six_tiers_and_half_up(value, index):
    result = classify_vn_aqi(value)
    assert result["aqi"] == min(500, math.floor(value + 0.5))
    assert result["tier_index"] == index
    expected = [("GOOD", "Tốt", "Good", "#10B981", "none"),
        ("MODERATE", "Trung bình", "Moderate", "#F59E0B", "info"),
        ("POOR", "Kém", "Poor", "#F97316", "advisory"),
        ("BAD", "Xấu", "Bad", "#EF4444", "warning"),
        ("VERY_BAD", "Rất xấu", "Very Bad", "#A855F7", "high"),
        ("HAZARDOUS", "Nguy hại", "Hazardous", "#7F1D1D", "critical")][index]
    assert tuple(result[k] for k in ("tier_code", "label_vi", "label_en",
                                    "color_hex", "alert_level")) == expected
    assert result["standard"] == "QD_1459_QD_TCMT"
    assert result["general_advice_vi"] and result["sensitive_advice_vi"]


@pytest.mark.parametrize("value", [50.5, 100.5, 150.5, 200.5, 300.5])
def test_exact_half_and_adjacent_float64(value):
    assert classify_vn_aqi(value)["aqi"] == int(value + 0.5)
    assert classify_vn_aqi(np.nextafter(value, np.inf))["aqi"] == int(value + 0.5)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf"), -1, True, False])
@pytest.mark.parametrize("classifier", [classify_vn_aqi, classify_pm25])
def test_invalid_primary_values_rejected(classifier, bad):
    with pytest.raises(ValueError):
        classifier(bad)


@pytest.mark.parametrize("pm", [0, 25, 25.25, 50, 80, 150, 250, 350, 600])
def test_pm25_uses_shared_conversion(pm):
    assert classify_pm25(pm) == dict(classify_vn_aqi(vn_aqi_pm25_int(pm)), pm25_ugm3=float(pm))


def test_unavailable_is_exact_fail_closed_contract():
    assert build_health_advisory(None) == {"status": "UNAVAILABLE", "alert_level": "none",
        "current": None, "forecast_summary": None, "alerts": [], "recommendations_vi": [],
        "summary_vi": "Chưa có dữ liệu đo hợp lệ để phân loại và khuyến nghị sức khỏe.",
        "standard": "QD_1459_QD_TCMT"}


def test_explicit_aqi_takes_precedence_and_optional_gases_are_not_fabricated():
    result = build_health_advisory(10, vn_aqi=160, co2_ppm=None, voc_index=None)
    assert result["current"] == dict(classify_vn_aqi(160), pm25_ugm3=10.)
    assert result["alerts"] == [] and result["alert_level"] == "warning"
    assert build_health_advisory(None, vn_aqi=25)["current"] == classify_vn_aqi(25)


@pytest.mark.parametrize("aqi,peak,worsens", [(20, 160., True), (110, 79., True),
    (140, 79., False), (40, 50., False), (160, 50., False)])
def test_forecast_worsening_formula_and_first_peak_hour(aqi, peak, worsens):
    result = build_health_advisory(None, vn_aqi=aqi, forecast_pm25_24h=[10.] * 5 + [peak] * 19)
    summary = result["forecast_summary"]
    assert summary == {"peak_pm25": peak, "peak_aqi": classify_pm25(peak)["aqi"],
        "peak_horizon_hour": 6, "peak_tier_code": classify_pm25(peak)["tier_code"],
        "peak_label_vi": classify_pm25(peak)["label_vi"], "worsening_alert": worsens}
    assert any(a["code"] == "FORECAST_WORSENING" for a in result["alerts"]) is worsens
    if worsens:
        assert result["alert_level"] == classify_pm25(peak)["alert_level"]


@pytest.mark.parametrize("forecast", [[], [1.] * 23, [1.] * 25,
    [float("nan")] * 24, [float("inf")] * 24, [-1.] * 24, [True] * 24, [None] * 24])
def test_invalid_forecast_is_unavailable(forecast):
    assert build_health_advisory(10, forecast_pm25_24h=forecast)["forecast_summary"] is None


@pytest.mark.parametrize("kwargs,code,severity", [({"co2_ppm": 999}, None, "none"),
    ({"co2_ppm": 1000}, "CO2_ELEVATED", "advisory"),
    ({"co2_ppm": 2000}, "CO2_HIGH", "warning"), ({"co2_ppm": 2200}, "CO2_HIGH", "warning"),
    ({"voc_index": 149}, None, "none"), ({"voc_index": 150}, "VOC_ELEVATED", "advisory"),
    ({"voc_index": 250}, "VOC_HIGH", "warning"),
    ({"anomaly": {"is_anomaly": True}}, "TEMPORAL_ANOMALY", "advisory")])
def test_auxiliary_alerts_and_recommendations(kwargs, code, severity):
    result = build_health_advisory(10, **kwargs)
    assert [a["code"] for a in result["alerts"]] == ([code] if code else [])
    assert result["alert_level"] == severity
    assert len(result["recommendations_vi"]) == len(set(result["recommendations_vi"]))
    assert len(result["recommendations_vi"]) >= (3 if code else 2)
    assert result["summary_vi"]
    if code == "TEMPORAL_ANOMALY":
        assert "1 trạm" in result["alerts"][0]["message_vi"]
        assert "chưa kết luận nguyên nhân vật lý" in result["alerts"][0]["message_vi"]


@pytest.mark.parametrize("kwargs", [{"co2_ppm": -1}, {"co2_ppm": True},
    {"co2_ppm": float("inf")}, {"co2_ppm": float("nan")}, {"voc_index": 0},
    {"voc_index": 501}, {"voc_index": True}, {"voc_index": float("nan")}])
def test_invalid_optional_gases_do_not_generate_alerts(kwargs):
    assert build_health_advisory(10, **kwargs)["alerts"] == []


@pytest.fixture(scope="module")
def engine():
    return SingleStationEngine()


def test_engine_advisory_is_complete_deterministic_and_scalar_batch_equal(engine):
    hist = np.tile([42., 56.7, 25., 70.], (24, 1, 1))
    times = np.arange(24) * 3600. + 1704067200
    a = engine.process_telemetry_frame(hist, hist[-1, 0], history_timestamps=times)
    b = engine.process_telemetry_frame(hist, hist[-1], history_timestamps=times)
    assert a["advisory"] == b["advisory"] == build_health_advisory(42.,
        forecast_pm25_24h=a["forecast"]["pm25_pred"], anomaly=a["anomaly"])
    assert a["forecast"] == a["forecast_24h"] and a["num_active_stations"] == 1


@pytest.mark.parametrize("scenario", ["NO_DATA", "STALE", "SENSOR_FAULT", "LIVE", "INFERENCE_ERROR"])
def test_state_http_advisory_and_bounded_delivery_ack(engine, monkeypatch, scenario):
    monkeypatch.delenv("AQ_API_KEY", raising=False)
    server, port = run_server_in_thread(port=0, engine=engine)
    state, base = server.app_state, f"http://127.0.0.1:{port}/api/"
    try:
        if scenario != "NO_DATA":
            end = int(time.time())
            if scenario == "INFERENCE_ERROR":
                def fail(*args, **kwargs):
                    raise RuntimeError("deliberate failure")
                monkeypatch.setattr(engine, "process_telemetry_frame", fail)
            for h in range(24):
                packet = dict(station_id="STATION_01", timestamp=end - (23-h)*3600,
                    pm25=42., pm10=56.7, temp_c=25., rh_percent=70., co2_ppm=None)
                if scenario == "SENSOR_FAULT":
                    packet.update(sensor_valid=False, pm25=0., pm10=0.)
                request = urllib.request.Request(base + "telemetry", data=json.dumps(packet).encode(),
                    headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(request, timeout=10) as response:
                    raw = response.read()
                assert len(raw) < 2048 and b'advisory' not in raw
                assert json.loads(raw)["success"] is True
            if scenario == "STALE":
                state.stale_after_s = -1  # Advance freshness without sleeping or changing events.
        before = dict(state.current_telemetry)
        snapshot = state.telemetry_snapshot()
        assert state.current_telemetry == before
        with urllib.request.urlopen(base + "advisory", timeout=10) as response:
            assert response.status == 200
            result = json.loads(response.read())
        expected = "READY" if scenario in ("LIVE", "INFERENCE_ERROR") else "UNAVAILABLE"
        assert result["status"] == snapshot["advisory"]["status"] == expected
        assert result["timestamp"] == snapshot["timestamp"] and result["demo_mode"] is False
        assert result["data_status"] == ("COMPLETED" if scenario == "LIVE" else scenario)
        assert result["current"] == snapshot["advisory"]["current"]
        if scenario == "LIVE":
            assert result["forecast_summary"] == snapshot["advisory"]["forecast_summary"]
            assert result["forecast_summary"] is not None
        else:
            assert result["forecast_summary"] is None
        assert not any(a["code"].startswith("CO2") for a in result["alerts"])
    finally:
        stop_server(server)
