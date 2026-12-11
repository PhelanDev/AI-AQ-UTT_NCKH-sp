"""Train, benchmark, and export PersonalizedHealthRiskNet (.pt, .onnx, _params.json)."""

from __future__ import annotations

import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
import torch
import torch.nn as nn
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, recall_score
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from pi.personalized_health_model import (  # noqa: E402
    CLINICAL_SCOPE,
    HEALTH_FEATURES,
    RISK_TIERS,
    PersonalizedHealthRiskNet,
    build_health_feature_vector,
    compute_epidemiological_risk_score,
    validate_health_profile,
)

DATA_CSV = ROOT / "mlops" / "data" / "hanoi_hourly_aqi_weather.csv"
MODELS_DIR = ROOT / "mlops" / "models"


def load_hanoi_hourly_frames(limit: int = 4000) -> list[dict]:
    frames: list[dict] = []
    with DATA_CSV.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            try:
                pm25 = float(row["PM25"])
                pm10 = float(row["PM10"])
                temp_c = float(row["Temperature"])
                rh = float(row["Relative Humidity"])
            except (KeyError, TypeError, ValueError):
                continue
            if not (0.0 <= pm25 <= 1000.0 and 0.0 <= pm10 <= 2000.0 and -10.0 <= temp_c <= 55.0 and 0.0 <= rh <= 100.0):
                continue
            frames.append({
                "pm25": pm25,
                "pm10": pm10,
                "temp_c": temp_c,
                "rh_percent": rh,
                "co2_ppm": float(420.0 + min(1400.0, pm25 * 5.0)),
                "gas_proxy": float(95.0 + min(450.0, pm25 * 1.6)),
            })
    if len(frames) > limit:
        step = max(1, len(frames) // limit)
        frames = frames[::step][:limit]
    return frames


def build_profile_exposure_grid(rng: np.random.Generator) -> list[dict]:
    profiles: list[dict] = []
    combos = [
        (26, False, False, False, False, "rest", 0.0),
        (26, False, False, False, False, "walk", 0.0),
        (25, True, False, False, False, "walk", 0.2),
        (30, True, True, False, False, "run", 0.35),
        (68, False, False, True, False, "rest", 0.2),
        (8, True, False, False, False, "walk", 0.15),
        (29, False, False, False, True, "walk", 0.2),
    ]
    for age, allergy, asthma, cardio, preg, act, offset in combos:
        hours = float(rng.choice([0.5, 1.5, 3.0, 6.0]))
        profiles.append(validate_health_profile({
            "age_years": age,
            "has_pm25_allergy": allergy,
            "has_asthma_copd": asthma,
            "has_cardiovascular": cardio,
            "is_pregnant": preg,
            "outdoor_hours": hours,
            "activity_level": act,
            "personal_sensitivity_offset": float(np.clip(offset + rng.uniform(-0.2, 0.3), -1.5, 2.0)),
        }))
    return profiles


def synthesize_split(frames: list[dict], seed: int) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    xs, ys = [], []
    for frame in frames:
        for profile in build_profile_exposure_grid(rng):
            _, tier = compute_epidemiological_risk_score(frame, profile)
            xs.append(build_health_feature_vector(frame, profile))
            ys.append(tier)
    return np.vstack(xs), np.asarray(ys, dtype=np.int64)


def main() -> None:
    torch.manual_seed(42)
    frames = load_hanoi_hourly_frames()
    n = len(frames)
    n_train = int(n * 0.65)
    n_val = int(n * 0.15)
    gap = 48  # >= 48h chronological buffer
    train_frames = frames[:n_train]
    val_frames = frames[n_train + gap : n_train + gap + n_val]
    test_frames = frames[n_train + gap + n_val + gap :]

    x_train, y_train = synthesize_split(train_frames, seed=101)
    x_val, y_val = synthesize_split(val_frames, seed=202)
    x_test, y_test = synthesize_split(test_frames, seed=303)

    scaler = StandardScaler().fit(x_train)
    x_train_s = scaler.transform(x_train).astype(np.float32)
    x_val_s = scaler.transform(x_val).astype(np.float32)
    x_test_s = scaler.transform(x_test).astype(np.float32)

    logreg = LogisticRegression(max_iter=400).fit(x_train_s, y_train)
    hgb = HistGradientBoostingClassifier(max_iter=120, random_state=42).fit(x_train_s, y_train)

    net = PersonalizedHealthRiskNet()
    opt = torch.optim.AdamW(net.parameters(), lr=3e-3, weight_decay=1e-4)
    loss_fn = nn.CrossEntropyLoss()
    x_tr_t, y_tr_t = torch.from_numpy(x_train_s), torch.from_numpy(y_train)
    x_va_t = torch.from_numpy(x_val_s)

    best_state, best_val_f1 = None, -1.0
    for epoch in range(90):
        net.train()
        opt.zero_grad()
        loss = loss_fn(net(x_tr_t), y_tr_t)
        loss.backward()
        opt.step()
        if (epoch + 1) % 10 == 0:
            net.eval()
            with torch.no_grad():
                val_pred = net(x_va_t).argmax(dim=1).numpy()
            val_f1 = float(f1_score(y_val, val_pred, average="macro", zero_division=0))
            if val_f1 >= best_val_f1:
                best_val_f1 = val_f1
                best_state = {k: v.cpu().clone() for k, v in net.state_dict().items()}

    assert best_state is not None
    net.load_state_dict(best_state)
    net.eval()

    with torch.no_grad():
        mlp_pred = net(torch.from_numpy(x_test_s)).argmax(dim=1).numpy()

    def _metrics(y_pred: np.ndarray) -> dict:
        rec = recall_score(y_test, y_pred, labels=[0, 1, 2, 3], average=None, zero_division=0)
        return {
            "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
            "macro_f1": round(float(f1_score(y_test, y_pred, average="macro", zero_division=0)), 4),
            "high_critical_recall": round(float(np.mean(rec[2:])), 4),
        }

    benchmarks = {
        "logistic_regression": _metrics(logreg.predict(x_test_s)),
        "hist_gradient_boosting": _metrics(hgb.predict(x_test_s)),
        "personalized_health_mlp": _metrics(mlp_pred),
    }

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    pt_path = MODELS_DIR / "personalized_health_risk.pt"
    onnx_path = MODELS_DIR / "personalized_health_risk.onnx"
    params_path = MODELS_DIR / "personalized_health_risk_params.json"
    torch.save(net.state_dict(), pt_path)

    dummy = torch.from_numpy(x_test_s[:1])
    torch.onnx.export(
        net, dummy, str(onnx_path),
        input_names=["input"], output_names=["logits"],
        dynamic_axes={"input": {0: "batch"}, "logits": {0: "batch"}},
        opset_version=17, dynamo=False,
    )
    onnx.checker.check_model(onnx.load(str(onnx_path)))
    with torch.no_grad():
        pt_out = net(torch.from_numpy(x_test_s[:32])).numpy()
    ort_out = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"]).run(
        None, {"input": x_test_s[:32]}
    )[0]
    parity_max_diff = float(np.max(np.abs(pt_out - ort_out)))
    if parity_max_diff >= 1e-4:
        raise RuntimeError(f"ONNX parity exceeded threshold: {parity_max_diff}")

    params_payload = {
        "model_name": "PersonalizedHealthRiskNet",
        "clinical_scope": CLINICAL_SCOPE,
        "features": list(HEALTH_FEATURES),
        "risk_tiers": list(RISK_TIERS),
        "mean": [round(float(v), 6) for v in scaler.mean_],
        "scale": [round(float(v), 6) for v in scaler.scale_],
        "split": {"train_samples": int(len(x_train)), "val_samples": int(len(x_val)),
                  "test_samples": int(len(x_test)), "chronological_gap_rows": gap},
        "benchmarks": benchmarks,
        "onnx_parity_max_diff": round(parity_max_diff, 8),
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
    params_path.write_text(json.dumps(params_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"status": "TRAINED", "benchmarks": benchmarks, "parity": parity_max_diff}, indent=2))


if __name__ == "__main__":
    main()
