"""SQLite profile persistence and PersonalizedHealthEngine runtime inference."""

from __future__ import annotations

import json
import math
import sqlite3
import time
from pathlib import Path
from typing import Any, Sequence

from pi.personalized_health_model import (
    CLINICAL_SCOPE,
    DEFAULT_PRESETS,
    RISK_TIERS,
    PersonalizedHealthRiskNet,
    build_health_feature_vector,
    compute_epidemiological_risk_score,
    estimate_personal_pm25_threshold,
    normalize_health_features,
    update_personal_sensitivity,
    validate_health_profile,
)

DEFAULT_MODELS_DIR = Path(__file__).resolve().parents[1] / "mlops" / "models"
DISCLAIMER_VI = "Cảnh báo dự phòng theo chuẩn dịch tễ (WHO/VN-AQI) và phản hồi cá nhân, không thay thế chẩn đoán bác sĩ."
TIER_LABELS_VI = {
    "LOW": "An toàn / Thấp", "MODERATE": "Cảnh giác", "HIGH": "Nguy cơ Cao",
    "CRITICAL": "Nguy kịch / Rất cao", "UNAVAILABLE": "Chưa đủ dữ liệu đo",
}


class HealthProfileStore:
    """Persist personal medical profiles and symptom feedback inside SQLite."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.connection.execute("""
            CREATE TABLE IF NOT EXISTS health_profiles (
                profile_id TEXT PRIMARY KEY, display_name TEXT NOT NULL, age_years REAL NOT NULL,
                has_pm25_allergy INTEGER NOT NULL, has_asthma_copd INTEGER NOT NULL,
                has_cardiovascular INTEGER NOT NULL, is_pregnant INTEGER NOT NULL,
                outdoor_hours REAL NOT NULL, activity_level TEXT NOT NULL,
                personal_sensitivity_offset REAL NOT NULL, updated_at INTEGER NOT NULL
            )
        """)
        self.connection.execute("""
            CREATE TABLE IF NOT EXISTS symptom_feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT, profile_id TEXT NOT NULL, recorded_at INTEGER NOT NULL,
                pm25_at_report REAL, vn_aqi_at_report REAL, symptom_level TEXT NOT NULL,
                symptom_notes TEXT, offset_before REAL NOT NULL, offset_after REAL NOT NULL
            )
        """)
        now = int(time.time())
        for p in DEFAULT_PRESETS:
            self.connection.execute(
                """INSERT OR IGNORE INTO health_profiles (
                    profile_id, display_name, age_years, has_pm25_allergy, has_asthma_copd,
                    has_cardiovascular, is_pregnant, outdoor_hours, activity_level,
                    personal_sensitivity_offset, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (p["profile_id"], p["display_name"], p["age_years"], int(p["has_pm25_allergy"]),
                 int(p["has_asthma_copd"]), int(p["has_cardiovascular"]), int(p["is_pregnant"]),
                 p["outdoor_hours"], p["activity_level"], p["personal_sensitivity_offset"], now),
            )
        self.connection.commit()

    def _row_to_dict(self, row: tuple[Any, ...]) -> dict[str, Any]:
        return {
            "profile_id": row[0], "display_name": row[1], "age_years": float(row[2]),
            "has_pm25_allergy": bool(row[3]), "has_asthma_copd": bool(row[4]),
            "has_cardiovascular": bool(row[5]), "is_pregnant": bool(row[6]),
            "outdoor_hours": float(row[7]), "activity_level": row[8],
            "personal_sensitivity_offset": float(row[9]), "updated_at": int(row[10]),
        }

    def list_profiles(self) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            "SELECT profile_id, display_name, age_years, has_pm25_allergy, has_asthma_copd, "
            "has_cardiovascular, is_pregnant, outdoor_hours, activity_level, "
            "personal_sensitivity_offset, updated_at FROM health_profiles ORDER BY updated_at ASC, profile_id ASC"
        ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def get_profile(self, profile_id: str = "default_allergy") -> dict[str, Any]:
        row = self.connection.execute(
            "SELECT profile_id, display_name, age_years, has_pm25_allergy, has_asthma_copd, "
            "has_cardiovascular, is_pregnant, outdoor_hours, activity_level, "
            "personal_sensitivity_offset, updated_at FROM health_profiles WHERE profile_id = ?",
            (profile_id,),
        ).fetchone()
        if row is not None:
            return self._row_to_dict(row)
        return dict(DEFAULT_PRESETS[0], updated_at=int(time.time())) if profile_id == "default_allergy" else validate_health_profile({"profile_id": profile_id})

    def upsert_profile(self, payload: dict[str, Any]) -> dict[str, Any]:
        clean = validate_health_profile(payload)
        now = int(time.time())
        self.connection.execute(
            """INSERT INTO health_profiles (
                profile_id, display_name, age_years, has_pm25_allergy, has_asthma_copd,
                has_cardiovascular, is_pregnant, outdoor_hours, activity_level,
                personal_sensitivity_offset, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(profile_id) DO UPDATE SET
                display_name=excluded.display_name, age_years=excluded.age_years,
                has_pm25_allergy=excluded.has_pm25_allergy, has_asthma_copd=excluded.has_asthma_copd,
                has_cardiovascular=excluded.has_cardiovascular, is_pregnant=excluded.is_pregnant,
                outdoor_hours=excluded.outdoor_hours, activity_level=excluded.activity_level,
                personal_sensitivity_offset=excluded.personal_sensitivity_offset, updated_at=excluded.updated_at""",
            (clean["profile_id"], clean["display_name"], clean["age_years"], int(clean["has_pm25_allergy"]),
             int(clean["has_asthma_copd"]), int(clean["has_cardiovascular"]), int(clean["is_pregnant"]),
             clean["outdoor_hours"], clean["activity_level"], clean["personal_sensitivity_offset"], now),
        )
        self.connection.commit()
        return self.get_profile(clean["profile_id"])

    def record_feedback(self, profile_id: str, symptom_level: str, *, pm25_at_report: float | None = None,
                        vn_aqi_at_report: float | None = None, notes: str = "") -> dict[str, Any]:
        prof = self.get_profile(profile_id)
        offset_before = float(prof["personal_sensitivity_offset"])
        offset_after = update_personal_sensitivity(offset_before, symptom_level, pm25_at_report=pm25_at_report)
        prof["personal_sensitivity_offset"] = offset_after
        saved = self.upsert_profile(prof)
        self.connection.execute(
            """INSERT INTO symptom_feedback (profile_id, recorded_at, pm25_at_report, vn_aqi_at_report,
               symptom_level, symptom_notes, offset_before, offset_after) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (saved["profile_id"], int(time.time()), pm25_at_report, vn_aqi_at_report,
             str(symptom_level).strip().lower(), str(notes)[:240], offset_before, offset_after),
        )
        self.connection.commit()
        return {"profile": saved, "symptom_level": str(symptom_level).strip().lower(),
                "offset_before": offset_before, "offset_after": offset_after}


def _softmax(logits: list[float]) -> dict[str, float]:
    peak = max(logits)
    exps = [math.exp(v - peak) for v in logits]
    denom = sum(exps) or 1.0
    return {tier: round(val / denom, 4) for tier, val in zip(RISK_TIERS, exps)}


def _build_recommendations(tier: str, profile: dict[str, Any], threshold: float, pm25: float) -> list[str]:
    recs: list[str] = []
    if tier == "CRITICAL":
        recs.append("Ở trong nhà, đóng kín cửa và bật máy lọc không khí công suất cao nếu có.")
    elif tier == "HIGH":
        recs.append(f"PM2.5 ({pm25:.1f} µg/m³) vượt ngưỡng cá nhân ({threshold:.1f} µg/m³): đeo khẩu trang N95/KF94 khi ra ngoài.")
    elif tier == "MODERATE":
        recs.append("Giảm thời gian hoạt động ngoài trời và theo dõi dấu hiệu kích ứng đường thở.")
    else:
        recs.append("Chất lượng không khí phù hợp với hồ sơ hiện tại; duy trì thông gió hợp lý.")
    if profile["has_pm25_allergy"]:
        recs.append("Rửa mũi nước muối sinh lý sau khi di chuyển ngoài trời để giảm kích ứng niêm mạc.")
    if profile["has_asthma_copd"]:
        recs.append("Mang theo thuốc cắt cơn/xịt giãn phế quản bên người và tránh chạy bộ ngoài trời.")
    if profile["has_cardiovascular"] or profile["is_pregnant"]:
        recs.append("Ưu tiên không gian nghỉ ngơi thoáng sạch, tránh khu vực kẹt xe giờ cao điểm.")
    if profile["activity_level"] == "run" and tier in ("MODERATE", "HIGH", "CRITICAL"):
        recs.append("Chuyển bài tập cường độ cao sang trong nhà để giảm thông khí phổi hít bụi mịn.")
    return recs[:4]


class PersonalizedHealthEngine:
    """Hybrid ML (ONNX/PyTorch) + epidemiological safety-floor health risk scorer."""

    def __init__(self, models_dir: Path | str | None = None) -> None:
        base = Path(models_dir) if models_dir else DEFAULT_MODELS_DIR
        self.params: dict[str, Any] | None = None
        self.ort_session = None
        self.torch_net = None
        self.backend = "epidemiological_prior"
        params_path, onnx_path, pt_path = base / "personalized_health_risk_params.json", base / "personalized_health_risk.onnx", base / "personalized_health_risk.pt"
        if params_path.exists():
            self.params = json.loads(params_path.read_text(encoding="utf-8"))
            if onnx_path.exists():
                import onnxruntime as ort
                self.ort_session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
                self.backend = "onnx"
            elif pt_path.exists():
                import torch
                net = PersonalizedHealthRiskNet()
                net.load_state_dict(torch.load(pt_path, map_location="cpu", weights_only=True))
                net.eval()
                self.torch_net = net
                self.backend = "pytorch"

    def _infer_probs(self, frame: dict[str, Any], profile: dict[str, Any]) -> dict[str, float]:
        if self.params is None or (self.ort_session is None and self.torch_net is None):
            return {}
        vec = build_health_feature_vector(frame, profile)
        x = normalize_health_features(vec, self.params["mean"], self.params["scale"])[None, :]
        if self.ort_session is not None:
            logits = self.ort_session.run(None, {"input": x})[0][0].tolist()
        else:
            import torch
            with torch.no_grad():
                logits = self.torch_net(torch.from_numpy(x)).numpy()[0].tolist()
        return _softmax(logits)

    def assess(self, telemetry_frame: dict[str, Any], profile: dict[str, Any] | None = None,
               *, forecast_pm25_24h: Sequence[float] | None = None) -> dict[str, Any]:
        prof = validate_health_profile(profile)
        threshold = estimate_personal_pm25_threshold(prof)
        status = str(telemetry_frame.get("data_status", "NO_DATA")).upper()
        pm25 = telemetry_frame.get("pm25")
        if status in ("NO_DATA", "STALE") or not telemetry_frame.get("sensor_valid") or pm25 is None or not math.isfinite(float(pm25)):
            return {
                "profile": prof, "risk_tier": "UNAVAILABLE", "risk_label_vi": TIER_LABELS_VI["UNAVAILABLE"],
                "tier_index": -1, "risk_score": None, "personal_pm25_threshold": threshold,
                "tier_probabilities": {}, "recommendations": ["Chưa có dữ liệu cảm biến hợp lệ/mới để đánh giá sức khỏe cá nhân."],
                "forecast_window": None, "model_backend": self.backend,
                "clinical_scope": CLINICAL_SCOPE, "disclaimer_vi": DISCLAIMER_VI,
            }
        prior_score, prior_tier_idx = compute_epidemiological_risk_score(telemetry_frame, prof)
        probs = self._infer_probs(telemetry_frame, prof)
        if probs:
            ml_idx = max(range(4), key=lambda idx: probs[RISK_TIERS[idx]])
            ml_score = round(0.15 * probs["LOW"] + 0.45 * probs["MODERATE"] + 0.78 * probs["HIGH"] + 0.96 * probs["CRITICAL"], 4)
            final_idx = max(prior_tier_idx, ml_idx) if prior_tier_idx >= 2 else max(prior_tier_idx, round(0.55 * ml_idx + 0.45 * prior_tier_idx))
            final_score = round(max(prior_score, 0.55 * ml_score + 0.45 * prior_score), 4)
        else:
            final_idx, final_score = prior_tier_idx, prior_score
        tier = RISK_TIERS[min(3, max(0, int(final_idx)))]
        window = None
        if forecast_pm25_24h:
            vals = [float(v) for v in forecast_pm25_24h if v is not None and math.isfinite(float(v))]
            if vals:
                safe_h = [i + 1 for i, v in enumerate(vals) if v <= threshold]
                avoid_h = [i + 1 for i, v in enumerate(vals) if v > threshold]
                peak_val = max(vals)
                window = {"safe_hours": safe_h[:6], "avoid_hours": avoid_h[:6],
                          "peak_pm25": round(peak_val, 1), "peak_hour_offset": vals.index(peak_val) + 1}
        return {
            "profile": prof, "risk_tier": tier, "risk_label_vi": TIER_LABELS_VI[tier],
            "tier_index": RISK_TIERS.index(tier), "risk_score": final_score,
            "personal_pm25_threshold": threshold, "tier_probabilities": probs,
            "recommendations": _build_recommendations(tier, prof, threshold, float(pm25)),
            "forecast_window": window, "model_backend": self.backend,
            "clinical_scope": CLINICAL_SCOPE, "disclaimer_vi": DISCLAIMER_VI,
        }


def demo_personalized_health(pm25: float = 58.0, forecast_pm25_24h: Sequence[float] | None = None) -> dict[str, Any]:
    """Run standardized multi-profile + online feedback calibration demo from frozen model."""
    engine = PersonalizedHealthEngine()
    frame = {"pm25": float(pm25), "pm10": float(pm25) * 1.32, "temp_c": 26.5, "rh_percent": 72.0,
             "co2_ppm": 650.0, "gas_proxy": 135.0, "data_status": "LIVE", "sensor_valid": True}
    comparisons = [engine.assess(frame, dict(p), forecast_pm25_24h=forecast_pm25_24h)
                   for p in (DEFAULT_PRESETS[1], DEFAULT_PRESETS[0], DEFAULT_PRESETS[2])]
    allergy = dict(DEFAULT_PRESETS[0])
    allergy["personal_sensitivity_offset"] = update_personal_sensitivity(
        allergy["personal_sensitivity_offset"], "severe", pm25_at_report=32.0
    )
    calibrated = engine.assess(frame, allergy, forecast_pm25_24h=forecast_pm25_24h)
    return {"pm25_test": float(pm25), "comparisons": comparisons,
            "after_severe_feedback_32ug": calibrated}
