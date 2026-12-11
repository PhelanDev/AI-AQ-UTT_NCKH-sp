"""TDD tests for personalized health risk modeling, SQLite persistence, and REST APIs."""

import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, os.path.abspath("."))


def _http_json(url: str, *, method: str = "GET", payload=None, headers=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req_headers = {"Content-Type": "application/json", **(headers or {})}
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    with urllib.request.urlopen(req, timeout=5.0) as resp:
        raw = resp.read()
        return resp.status, json.loads(raw.decode("utf-8")), len(raw)


def _fresh_telemetry_frame(pm25: float = 38.5, co2_ppm: float = 420.0) -> dict:
    return {
        "station_id": "STATION_01",
        "pm25": pm25,
        "pm10": max(pm25 * 1.35, 12.0),
        "temp_c": 26.5,
        "rh_percent": 70.0,
        "co2_ppm": co2_ppm,
        "gas_proxy": 115.0,
        "vn_aqi": int(round(pm25 * 2.0)),
        "data_status": "LIVE",
        "sensor_valid": True,
    }


def test_profile_validation_rejects_invalid_values():
    from pi.personalized_health_model import validate_health_profile

    clean = validate_health_profile({
        "profile_id": "p1",
        "display_name": "An",
        "age_years": 28,
        "has_pm25_allergy": True,
        "outdoor_hours": 2.5,
        "activity_level": "walk",
    })
    assert clean["profile_id"] == "p1"
    assert clean["has_pm25_allergy"] is True

    with pytest.raises(ValueError):
        validate_health_profile({"age_years": float("nan")})
    with pytest.raises(ValueError):
        validate_health_profile({"age_years": True})
    with pytest.raises(ValueError):
        validate_health_profile({"outdoor_hours": 0.0})
    with pytest.raises(ValueError):
        validate_health_profile({"activity_level": "sprint_invalid"})


def test_monotonicity_and_hard_safety_floors():
    from pi.personalized_health import PersonalizedHealthEngine
    from pi.personalized_health_model import validate_health_profile

    engine = PersonalizedHealthEngine()
    frame_mid = _fresh_telemetry_frame(pm25=48.0)
    healthy = validate_health_profile({
        "profile_id": "h",
        "display_name": "Healthy",
        "age_years": 26,
        "outdoor_hours": 1.5,
        "activity_level": "rest",
    })
    allergic = validate_health_profile({
        "profile_id": "a",
        "display_name": "Allergy",
        "age_years": 26,
        "has_pm25_allergy": True,
        "outdoor_hours": 1.5,
        "activity_level": "rest",
    })
    asthma_run = validate_health_profile({
        "profile_id": "r",
        "display_name": "Asthma Runner",
        "age_years": 26,
        "has_pm25_allergy": True,
        "has_asthma_copd": True,
        "outdoor_hours": 3.0,
        "activity_level": "run",
    })

    res_h = engine.assess(frame_mid, healthy)
    res_a = engine.assess(frame_mid, allergic)
    res_r = engine.assess(frame_mid, asthma_run)
    assert res_a["risk_score"] > res_h["risk_score"]
    assert res_r["risk_score"] > res_a["risk_score"]
    assert res_a["personal_pm25_threshold"] < res_h["personal_pm25_threshold"]

    critical = engine.assess(_fresh_telemetry_frame(pm25=165.0), healthy)
    assert critical["risk_tier"] == "CRITICAL"

    sensitive_high = engine.assess(_fresh_telemetry_frame(pm25=82.0), allergic)
    assert sensitive_high["risk_tier"] in ("HIGH", "CRITICAL")


def test_online_calibration_and_sqlite_persistence(tmp_path):
    from pi.personalized_health import HealthProfileStore
    from pi.personalized_health_model import (
        estimate_personal_pm25_threshold,
        update_personal_sensitivity,
    )

    assert update_personal_sensitivity(0.0, "mild", pm25_at_report=30.0) > 0.15
    assert update_personal_sensitivity(0.3, "none", pm25_at_report=30.0) < 0.3
    assert update_personal_sensitivity(1.9, "severe", pm25_at_report=25.0) == 2.0

    db_file = tmp_path / "health.db"
    conn1 = sqlite3.connect(str(db_file))
    store1 = HealthProfileStore(conn1)
    presets = store1.list_profiles()
    assert any(p["profile_id"] == "default_allergy" for p in presets)

    before = store1.get_profile("default_allergy")
    thresh_before = estimate_personal_pm25_threshold(before)
    feedback_res = store1.record_feedback("default_allergy", "severe", pm25_at_report=32.0, notes="Ngạt mũi")
    assert feedback_res["offset_after"] > feedback_res["offset_before"]
    conn1.close()

    conn2 = sqlite3.connect(str(db_file))
    store2 = HealthProfileStore(conn2)
    after = store2.get_profile("default_allergy")
    assert after["personal_sensitivity_offset"] == pytest.approx(feedback_res["offset_after"])
    assert estimate_personal_pm25_threshold(after) < thresh_before
    conn2.close()


def test_model_onnx_parity_and_fail_closed():
    from pi.personalized_health import PersonalizedHealthEngine

    engine = PersonalizedHealthEngine()
    assert engine.assess({"data_status": "NO_DATA", "sensor_valid": False})["risk_tier"] == "UNAVAILABLE"
    assert engine.assess({"data_status": "STALE", "sensor_valid": True, "pm25": 40.0})["risk_tier"] == "UNAVAILABLE"

    pt_path = Path("mlops/models/personalized_health_risk.pt")
    onnx_path = Path("mlops/models/personalized_health_risk.onnx")
    if pt_path.exists() and onnx_path.exists():
        import onnxruntime as ort
        import torch
        from pi.personalized_health_model import (
            PersonalizedHealthRiskNet,
            build_health_feature_vector,
            normalize_health_features,
            validate_health_profile,
        )

        params = json.loads(Path("mlops/models/personalized_health_risk_params.json").read_text(encoding="utf-8"))
        net = PersonalizedHealthRiskNet()
        net.load_state_dict(torch.load(pt_path, map_location="cpu", weights_only=True))
        net.eval()

        vec = build_health_feature_vector(
            _fresh_telemetry_frame(pm25=55.0),
            validate_health_profile({"has_pm25_allergy": True, "outdoor_hours": 2.0, "activity_level": "walk"}),
        )
        x = normalize_health_features(vec, params["mean"], params["scale"])[None, :]
        with torch.no_grad():
            pt_logits = net(torch.from_numpy(x)).numpy()
        ort_sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        onnx_logits = ort_sess.run(None, {"input": x})[0]
        assert np.max(np.abs(pt_logits - onnx_logits)) < 1e-4


def test_health_rest_api_and_telemetry_ack_budget(tmp_path, monkeypatch):
    from pi.web_server import run_server_in_thread, stop_server

    monkeypatch.setenv("AQ_API_KEY", "unit-secret")
    db_path = tmp_path / "srv.db"
    server, port = run_server_in_thread(port=0, database_path=str(db_path))
    base = f"http://127.0.0.1:{port}"
    try:
        # Fail-closed before any telemetry
        st, unavail, _ = _http_json(f"{base}/api/health/assess?profile_id=default_allergy")
        assert st == 200
        assert unavail["risk_tier"] == "UNAVAILABLE"

        # Unauthorized POST rejected when AQ_API_KEY is set
        req_unauth = urllib.request.Request(
            f"{base}/api/health/feedback",
            data=json.dumps({"profile_id": "default_allergy", "symptom_level": "mild"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req_unauth, timeout=3.0)
        assert exc.value.code == 401

        auth_headers = {"Authorization": "Bearer unit-secret"}
        now = int(time.time()) // 900 * 900
        for n in range(4):
            st, ack, ack_len = _http_json(
                f"{base}/api/telemetry",
                method="POST",
                payload={
                    "station_id": "STATION_01",
                    "timestamp": now - (3 - n) * 900,
                    "pm25": 46.0,
                    "pm10": 62.0,
                    "temp_c": 26.0,
                    "rh_percent": 72.0,
                    "co2_ppm": 550.0,
                    "gas_proxy": 120.0,
                },
                headers=auth_headers,
            )
            assert st in (200, 202)
            assert ack_len < 2048
            assert "risk_tier" not in ack

        st, profs, _ = _http_json(f"{base}/api/health/profiles")
        assert st == 200
        assert len(profs["profiles"]) >= 5

        _, res_a, _ = _http_json(f"{base}/api/health/assess?profile_id=default_allergy")
        _, res_h, _ = _http_json(f"{base}/api/health/assess?profile_id=healthy_adult")
        assert res_a["clinical_scope"] == "EPIDEMIOLOGICAL_GUIDELINE_PRIOR_NOT_CLINICAL_DIAGNOSIS"
        assert res_a["risk_score"] > res_h["risk_score"]

        _, fb, _ = _http_json(
            f"{base}/api/health/feedback",
            method="POST",
            payload={"profile_id": "default_allergy", "symptom_level": "severe", "symptom_notes": "Hắt hơi"},
            headers=auth_headers,
        )
        assert fb["profile"]["personal_sensitivity_offset"] > 0.0
    finally:
        stop_server(server)
