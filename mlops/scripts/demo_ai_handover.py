"""Demo bàn giao từ artifact đóng băng; không huấn luyện hay ghi model/dữ liệu."""
import argparse
import csv
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from pi.air_quality_advisory import build_health_advisory
from pi.personalized_health import demo_personalized_health
from pi.single_station_engine import SingleStationEngine
from pi.spatial_temporal_engine import vn_aqi_pm25_int


class StandardMLPLite(torch.nn.Module):
    def __init__(self, in_dim=8, h1_dim=32, h2_dim=16, out_dim=1):
        super().__init__()
        self.fc1 = torch.nn.Linear(in_dim, h1_dim)
        self.fc2 = torch.nn.Linear(h1_dim, h2_dim)
        self.fc_out = torch.nn.Linear(h2_dim, out_dim)

    def forward(self, x):
        return .25 + .80 * torch.sigmoid(self.fc_out(torch.relu(self.fc2(torch.relu(self.fc1(x))))))


def read_json(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def demo_edge():
    params = read_json("mlops/models/standard_mlp_lite_params.json")
    model = StandardMLPLite(8, 32, 16, 1).eval()
    model.load_state_dict(torch.load(ROOT / "mlops/models/standard_mlp_lite.pt",
                                    map_location="cpu", weights_only=True))
    low, high = np.array(params["x_min"], np.float32), np.array(params["x_max"], np.float32)
    rows = []
    for name, values in [("Khô bình thường", (35, 36, 50, 25, 55, 420, 100)),
                         ("Nồm ẩm", (98, 102, 130, 22, 92, 420, 100)),
                         ("SGP41 raw tick vượt biên", (40, 41, 55, 25, 70, 450, 30000))]:
        pm1, pm2, pm10, temp, rh, co2, gas = values
        raw = (pm1 + pm2) * .5
        used = min(pm1, pm2) if abs(pm1 - pm2) > 25 else raw
        alpha = 17.27 * temp / (237.7 + temp) + math.log(max(1, min(100, rh)) / 100)
        dew = 237.7 * alpha / (17.27 - alpha)
        features = np.array([raw, abs(pm1-pm2), np.clip(raw/pm10 if pm10 > .1 else .7, .1, 1),
                             temp, rh, dew, co2, gas], np.float32)
        outside = np.flatnonzero(~np.isfinite(features) | (features < low) | (features > high))
        c_factor, corrected = None, used
        if not outside.size:
            features[0], features[2] = used, np.clip(used/pm10 if pm10 > .1 else .7, .1, 1)
            normalized = np.clip((features-low) / np.where(high-low > 1e-6, high-low, 1.), 0, 1)
            with torch.no_grad():
                c_factor = model(torch.from_numpy(normalized[None, :])).item()
            gate = 1 / (1 + math.exp(-(np.clip(rh, 0, 100)-68) / 7))
            gate *= 1 - 1 / (1 + math.exp(-(max(co2, 0)-800) / 240))
            corrected = used * (1-gate+gate*c_factor)
        rows.append({"name": name, "inputs": dict(zip(("pm1", "pm2", "pm10", "temp", "rh", "co2", "gas"), values)),
            "pm25_raw": used, "pm25_corrected": float(corrected), "c_factor": c_factor,
            "correction_mode": "raw_degraded" if outside.size else "tinyml",
            "domain_violation": "; ".join(f"x[{i}]={features[i]:g} ngoài [{low[i]:g}, {high[i]:g}]" for i in outside),
            "scope": "Checkpoint PyTorch float + cổng V1; không phải phép đo INT8 trên ESP"})
    return rows


def load_hourly_window():
    window, latest = [], None
    with (ROOT / "mlops/data/hanoi_hourly_aqi_weather.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            try:
                epoch = datetime.fromisoformat(row["UTC Time"]).replace(tzinfo=timezone.utc).timestamp()
                channels = [float(row[k]) for k in ("PM25", "PM10", "Temperature", "Relative Humidity")]
                SingleStationEngine._validate(np.array(channels))
            except (ValueError, TypeError, OverflowError):
                window = []
                continue
            if window and epoch - window[-1][0] != 3600:
                window = []
            window = (window + [(epoch, channels)])[-24:]
            if len(window) == 24:
                latest = window
    if latest is None:
        raise ValueError("Không có 24 dòng hợp lệ liên tiếp cách nhau 3600 giây")
    return np.array([r[1] for r in latest])[:, None, :], np.array([r[0] for r in latest])


def demo_forecast(history, timestamps):
    predictions, latency = {}, {}
    for label, use_onnx in (("pytorch", False), ("onnx", True)):
        engine = SingleStationEngine(use_onnx=use_onnx)
        engine._predict_neural(history[:, 0], history[-1, 0], timestamps)  # Warmup outside timing.
        start = time.perf_counter()
        predictions[label] = engine._predict_neural(history[:, 0], history[-1, 0], timestamps)
        latency[label] = (time.perf_counter() - start) * 1000
        if not use_onnx:
            forecast = engine.process_telemetry_frame(history, history[-1, 0], history_timestamps=timestamps)["forecast"]
    horizons = {f"+{h}h": {"pm25": forecast["pm25_pred"][h-1], "p10": forecast["pm25_p10"][h-1],
        "p90": forecast["pm25_p90"][h-1], "vn_aqi": vn_aqi_pm25_int(forecast["pm25_pred"][h-1])}
        for h in (1, 3, 6, 12, 24)}
    return dict(forecast, host_cpu_ms=latency,
        timing_scope="Host CPU, một lượt sau warmup; không phải Raspberry Pi 5",
        max_abs_diff_pt_vs_onnx=float(np.max(np.abs(predictions["pytorch"]-predictions["onnx"]))),
        history_timestamps=timestamps.tolist(), current_pm25=float(history[-1, 0, 0]), horizons=horizons,
        source="mlops/data/hanoi_hourly_aqi_weather.csv; cửa sổ lịch sử, không phải số đo trực tiếp")


def demo_summary():
    params = read_json("mlops/models/single_station_forecaster_params.json")
    models = read_json("mlops/models/training_summary_report.json")["models"]
    rows = [{"model": "SingleStationForecasterNet", "status": "Active", "metrics": params["holdout_test_metrics"],
             "scope": "GRU 4 kênh; holdout theo thời gian, chưa kiểm định hiện trường"}]
    for name, meta in models.items():
        active = name == "M1_Edge_TinyML_ESP32S3"
        rows.append({"model": name, "status": "Active" if active else "Research",
            "quality_passed": meta.get("quality", {}).get("passed"),
            "metrics": meta.get("domains", meta.get("reported_training_metrics", {})),
            "scope": "M1 chưa đạt cổng chất lượng ESP" if active else "Mô hình nghiên cứu đa trạm; không chạy tại trạm đơn"})
    report = ROOT / "docs/reports/2026-11-30-threshold-push.json"
    if report.exists():
        data = json.loads(report.read_text(encoding="utf-8"))
        for key in ("epa_selected_candidate", "joint_selected_candidate"):
            candidate = data[key]
            rows.append({"model": key, "status": "Experiment", "metrics": candidate["domains"],
                "quality_passed": candidate["quality_passed"], "scope": candidate.get("scope", data["status"])})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("full", "edge", "forecast", "anomaly", "health", "summary"), default="full")
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()
    if args.json_out:
        target = args.json_out.resolve()
        protected = [ROOT / p for p in ("mlops/models", "mlops/data", "esp")]
        if any(target.is_relative_to(p) for p in protected) or target == Path(__file__).resolve():
            parser.error("Đường dẫn xuất nằm trong vùng artifact được bảo vệ")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    torch.set_num_threads(1)
    report = {}
    if args.mode in ("full", "edge"):
        report["edge"] = demo_edge()
    if args.mode in ("full", "forecast", "anomaly"):
        history, timestamps = load_hourly_window()
        if args.mode in ("full", "forecast"):
            report["forecast"] = demo_forecast(history, timestamps)
        if args.mode in ("full", "anomaly"):
            report["anomaly"] = {"normal": SingleStationEngine.temporal_anomaly(history[:, 0, 0], history[-1, 0, 0]),
                                 "spike": SingleStationEngine.temporal_anomaly(history[:, 0, 0], 260.)}
        if args.mode == "full":
            report["advisory"] = build_health_advisory(float(history[-1, 0, 0]),
                forecast_pm25_24h=report["forecast"]["pm25_pred"], anomaly=report["anomaly"]["normal"])
    if args.mode in ("full", "health"):
        fc_preds = report.get("forecast", {}).get("pm25_pred")
        report["personalized_health"] = demo_personalized_health(58.0, forecast_pm25_24h=fc_preds)
    if args.mode in ("full", "summary"):
        report["summary"] = demo_summary()
    print("BÀN GIAO AI: Edge M1 → Gateway GRU 4ch/ONNX → Theil-Sen/MAD → VN-AQI QĐ 1459")
    for row in report.get("edge", []):
        print(f"  {row['name']}: {row['correction_mode']}, c_factor={row['c_factor']}, PM2.5 {row['pm25_raw']:.2f} → {row['pm25_corrected']:.2f} µg/m³")
        if row["domain_violation"]:
            print("    " + row["domain_violation"])
    if "forecast" in report:
        print(f"  host_cpu_ms: {report['forecast']['host_cpu_ms']} (CPU máy host, không phải Raspberry Pi 5)")
        print(f"  PT/ONNX max_abs_diff: {report['forecast']['max_abs_diff_pt_vs_onnx']:.8g}")
        for h, point in report["forecast"]["horizons"].items():
            print(f"  {h:>4}: PM2.5={point['pm25']:.2f}, P10={point['p10']:.2f}, P90={point['p90']:.2f}, VN-AQI={point['vn_aqi']}")
    if "anomaly" in report:
        print(f"  Theil-Sen/MAD: bình thường={report['anomaly']['normal']['is_anomaly']}, đột biến 260 µg/m³={report['anomaly']['spike']['is_anomaly']}")
    if "advisory" in report:
        print("  " + report["advisory"]["summary_vi"])
    if "personalized_health" in report:
        for row in report["personalized_health"]["comparisons"]:
            print(f"  Y tế [{row['profile']['profile_id']}]: {row['risk_tier']} (score={row['risk_score']}, ngưỡng={row['personal_pm25_threshold']} µg/m³)")
    for row in report.get("summary", []):
        metrics = row["metrics"]
        r2 = (metrics["neural"]["r2_overall"] if "neural" in metrics
              else metrics.get("overall", metrics.get("metrics", {})).get("r2"))
        score = f"R²={r2:.4f}" if r2 is not None else "R² chưa có"
        epa_r2 = metrics.get("epa", {}).get("r2")
        if epa_r2 is not None:
            score += f", EPA R²={epa_r2:.4f}"
        print(f"  {row['status']:10} | {row['model']} | {score} | {row['scope']}")
    if args.json_out:
        args.json_out.write_text(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
