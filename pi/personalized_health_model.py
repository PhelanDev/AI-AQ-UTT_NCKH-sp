"""Personalized epidemiological health risk model, feature builder, and online calibration."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import torch
import torch.nn as nn

HEALTH_FEATURES = (
    "pm25", "pm10", "temp_c", "rh_percent", "co2_ppm", "gas_proxy",
    "age_norm", "has_pm25_allergy", "has_asthma_copd", "has_cardiovascular",
    "is_pregnant", "outdoor_hours_norm", "activity_factor", "personal_sensitivity_offset",
)
RISK_TIERS = ("LOW", "MODERATE", "HIGH", "CRITICAL")
VENTILATION_FACTORS = {"rest": 1.0, "walk": 1.8, "run": 3.2}
SYMPTOM_DELTAS = {"none": -0.06, "mild": 0.12, "severe": 0.28}
CLINICAL_SCOPE = "EPIDEMIOLOGICAL_GUIDELINE_PRIOR_NOT_CLINICAL_DIAGNOSIS"

DEFAULT_PRESETS = (
    {"profile_id": "default_allergy", "display_name": "Nhạy cảm bụi mịn / Viêm mũi dị ứng", "age_years": 25.0,
     "has_pm25_allergy": True, "has_asthma_copd": False, "has_cardiovascular": False, "is_pregnant": False,
     "outdoor_hours": 2.0, "activity_level": "walk", "personal_sensitivity_offset": 0.2},
    {"profile_id": "healthy_adult", "display_name": "Người trưởng thành khỏe mạnh", "age_years": 28.0,
     "has_pm25_allergy": False, "has_asthma_copd": False, "has_cardiovascular": False, "is_pregnant": False,
     "outdoor_hours": 1.5, "activity_level": "walk", "personal_sensitivity_offset": 0.0},
    {"profile_id": "asthma_runner", "display_name": "Hen suyễn / Vận động ngoài trời", "age_years": 30.0,
     "has_pm25_allergy": True, "has_asthma_copd": True, "has_cardiovascular": False, "is_pregnant": False,
     "outdoor_hours": 2.5, "activity_level": "run", "personal_sensitivity_offset": 0.35},
    {"profile_id": "elderly_cardio", "display_name": "Người cao tuổi / Tim mạch", "age_years": 68.0,
     "has_pm25_allergy": False, "has_asthma_copd": False, "has_cardiovascular": True, "is_pregnant": False,
     "outdoor_hours": 1.0, "activity_level": "rest", "personal_sensitivity_offset": 0.2},
    {"profile_id": "child_sensitive", "display_name": "Trẻ nhỏ nhạy cảm hô hấp", "age_years": 8.0,
     "has_pm25_allergy": True, "has_asthma_copd": False, "has_cardiovascular": False, "is_pregnant": False,
     "outdoor_hours": 2.0, "activity_level": "walk", "personal_sensitivity_offset": 0.15},
)


def _finite_float(value: Any, name: str, lo: float, hi: float) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be numeric, not bool")
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric") from exc
    if not math.isfinite(num) or num < lo or num > hi:
        raise ValueError(f"{name} out of bounds [{lo}, {hi}]: {value}")
    return num


def _strict_bool(value: Any, name: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, np.integer)) and value in (0, 1):
        return bool(value)
    raise ValueError(f"{name} must be boolean")


def validate_health_profile(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Validate and normalize a personal medical/exposure profile."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError("profile must be a JSON object")
    profile_id = str(raw.get("profile_id", "custom")).strip() or "custom"
    if len(profile_id) > 64:
        raise ValueError("profile_id exceeds 64 characters")
    display_name = str(raw.get("display_name", "Hồ sơ cá nhân")).strip() or "Hồ sơ cá nhân"
    activity = str(raw.get("activity_level", "walk")).strip().lower()
    if activity not in VENTILATION_FACTORS:
        raise ValueError(f"activity_level must be one of {tuple(VENTILATION_FACTORS)}")
    return {
        "profile_id": profile_id,
        "display_name": display_name[:80],
        "age_years": _finite_float(raw.get("age_years", 26.0), "age_years", 1.0, 110.0),
        "has_pm25_allergy": _strict_bool(raw.get("has_pm25_allergy", False), "has_pm25_allergy"),
        "has_asthma_copd": _strict_bool(raw.get("has_asthma_copd", False), "has_asthma_copd"),
        "has_cardiovascular": _strict_bool(raw.get("has_cardiovascular", False), "has_cardiovascular"),
        "is_pregnant": _strict_bool(raw.get("is_pregnant", False), "is_pregnant"),
        "outdoor_hours": _finite_float(raw.get("outdoor_hours", 2.0), "outdoor_hours", 0.25, 12.0),
        "activity_level": activity,
        "personal_sensitivity_offset": _finite_float(
            raw.get("personal_sensitivity_offset", 0.0), "personal_sensitivity_offset", -1.5, 2.0
        ),
    }


def is_sensitive_profile(profile: dict[str, Any]) -> bool:
    return bool(
        profile["has_pm25_allergy"] or profile["has_asthma_copd"]
        or profile["has_cardiovascular"] or profile["is_pregnant"]
        or profile["age_years"] < 12.0 or profile["age_years"] >= 65.0
    )


def compute_vulnerability_multiplier(profile: dict[str, Any]) -> float:
    age_risk = 0.25 if (profile["age_years"] < 12.0 or profile["age_years"] >= 65.0) else 0.0
    return (
        1.0 + (0.38 if profile["has_pm25_allergy"] else 0.0)
        + (0.55 if profile["has_asthma_copd"] else 0.0)
        + (0.45 if profile["has_cardiovascular"] else 0.0)
        + (0.35 if profile["is_pregnant"] else 0.0) + age_risk
    )


def estimate_personal_pm25_threshold(profile: dict[str, Any]) -> float:
    p = validate_health_profile(profile)
    vent = VENTILATION_FACTORS[p["activity_level"]] ** 0.35
    sens = max(0.55, 1.0 + 0.32 * p["personal_sensitivity_offset"])
    thresh = 55.0 / (compute_vulnerability_multiplier(p) * vent * sens)
    return round(float(min(75.0, max(8.0, thresh))), 1)


def _frame_val(frame: dict[str, Any], key: str, default: float, lo: float, hi: float) -> float:
    raw = frame.get(key)
    return _finite_float(default if raw is None else raw, key, lo, hi)


def compute_effective_inhaled_dose(frame: dict[str, Any], profile: dict[str, Any]) -> float:
    pm25 = _frame_val(frame, "pm25", 0.0, 0.0, 1000.0)
    pm10 = _frame_val(frame, "pm10", pm25 * 1.3, 0.0, 2000.0)
    temp_c = _frame_val(frame, "temp_c", 25.0, -20.0, 60.0)
    rh = _frame_val(frame, "rh_percent", 70.0, 0.0, 100.0)
    co2 = _frame_val(frame, "co2_ppm", 420.0, 300.0, 10000.0)
    gas = _frame_val(frame, "gas_proxy", 110.0, 0.0, 1000.0)
    vent_scale = (VENTILATION_FACTORS[profile["activity_level"]] ** 0.55) * ((profile["outdoor_hours"] / 2.0) ** 0.35)
    particulate = pm25 + 0.18 * max(0.0, pm10 - pm25)
    stress = (
        1.0 + 0.08 * max(0.0, co2 - 800.0) / 1000.0 + 0.06 * max(0.0, gas - 150.0) / 200.0
        + (0.08 if temp_c >= 35.0 or temp_c <= 10.0 else 0.0)
        + (0.06 if rh >= 85.0 or rh <= 30.0 else 0.0)
    )
    sens = compute_vulnerability_multiplier(profile) * max(0.45, 1.0 + 0.32 * profile["personal_sensitivity_offset"])
    return float(particulate * vent_scale * stress * sens)


def compute_epidemiological_risk_score(frame: dict[str, Any], profile: dict[str, Any]) -> tuple[float, int]:
    """Compute monotonic epidemiological risk score in [0, 1] and tier index 0..3."""
    p = validate_health_profile(profile)
    dose = compute_effective_inhaled_dose(frame, p)
    score = 1.0 - math.exp(-dose / 85.0)
    tier = 0 if dose < 32.0 else (1 if dose < 64.0 else (2 if dose < 115.0 else 3))
    pm25 = _frame_val(frame, "pm25", 0.0, 0.0, 1000.0)
    co2 = _frame_val(frame, "co2_ppm", 420.0, 300.0, 10000.0)
    vn_aqi = frame.get("vn_aqi")
    if pm25 >= 150.0 or (vn_aqi is not None and float(vn_aqi) >= 200.0):
        tier, score = 3, max(score, 0.90)
    elif pm25 >= 75.0 and is_sensitive_profile(p):
        tier, score = max(tier, 2), max(score, 0.70)
    elif pm25 >= 55.0 and co2 >= 1500.0:
        tier, score = max(tier, 1), max(score, 0.45)
    return round(float(min(1.0, max(0.0, score))), 4), int(tier)


def build_health_feature_vector(frame: dict[str, Any], profile: dict[str, Any]) -> np.ndarray:
    p = validate_health_profile(profile)
    pm25 = _frame_val(frame, "pm25", 0.0, 0.0, 1000.0)
    pm10 = _frame_val(frame, "pm10", pm25 * 1.3, 0.0, 2000.0)
    temp_c = _frame_val(frame, "temp_c", 25.0, -20.0, 60.0)
    rh = _frame_val(frame, "rh_percent", 70.0, 0.0, 100.0)
    co2 = _frame_val(frame, "co2_ppm", 420.0, 300.0, 10000.0)
    gas = _frame_val(frame, "gas_proxy", 110.0, 0.0, 1000.0)
    return np.asarray([
        pm25, pm10, temp_c, rh, co2, gas,
        min(1.0, max(0.0, p["age_years"] / 100.0)),
        float(p["has_pm25_allergy"]), float(p["has_asthma_copd"]),
        float(p["has_cardiovascular"]), float(p["is_pregnant"]),
        min(1.0, max(0.02, p["outdoor_hours"] / 12.0)),
        VENTILATION_FACTORS[p["activity_level"]], p["personal_sensitivity_offset"],
    ], dtype=np.float32)


def normalize_health_features(vec: np.ndarray, mean: list[float] | np.ndarray, scale: list[float] | np.ndarray) -> np.ndarray:
    arr = np.asarray(vec, dtype=np.float32)
    m = np.asarray(mean, dtype=np.float32)
    s = np.where(np.asarray(scale, dtype=np.float32) < 1e-6, 1.0, np.asarray(scale, dtype=np.float32))
    return ((arr - m) / s).astype(np.float32)


def update_personal_sensitivity(current_offset: float, symptom_level: str, *, pm25_at_report: float | None = None) -> float:
    offset = _finite_float(current_offset, "current_offset", -1.5, 2.0)
    key = str(symptom_level).strip().lower()
    if key not in SYMPTOM_DELTAS:
        raise ValueError(f"symptom_level must be one of {tuple(SYMPTOM_DELTAS)}")
    delta = SYMPTOM_DELTAS[key]
    if key in ("mild", "severe") and pm25_at_report is not None and float(pm25_at_report) <= 35.0:
        delta += 0.08
    return round(float(min(2.0, max(-1.5, offset + delta))), 4)


class PersonalizedHealthRiskNet(nn.Module):
    """Compact 14->32->16->4 MLP for personalized multi-tier health risk scoring."""

    def __init__(self, in_features: int = 14, num_classes: int = 4) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(in_features, 32), nn.ReLU(), nn.Dropout(0.1),
            nn.Linear(32, 16), nn.ReLU(), nn.Linear(16, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)
