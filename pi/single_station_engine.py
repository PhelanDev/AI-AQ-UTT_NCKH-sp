"""Single-station 4-channel neural runtime for the physical dual-PMS/SHT40 node.

Uses only the four installed physical channels (PM2.5, PM10, temperature, RH)
plus clock time; no gas proxies, wind assumptions, or 8-station autoencoder.
Temporal alarms indicate a PM shift, not its physical cause.
"""
import hashlib
import json
import math
import time
from pathlib import Path

import numpy as np
import torch

from pi.config import STATION_MAP, PROTOTYPE_STATION_ID
from pi.air_quality_advisory import build_health_advisory
from pi.single_station_model import (
    SINGLE_STATION_CHANNELS,
    SingleStationForecasterNet,
    build_single_station_features,
    normalize_single_station_features,
)
from pi.spatial_temporal_engine import build_adaptive_spatial_heatmap, _vectorized_vn_aqi_pm25


_MODELS_DIR = Path(__file__).resolve().parents[1] / "mlops" / "models"
DEFAULT_SINGLE_WEIGHTS = _MODELS_DIR / "single_station_forecaster.pt"
DEFAULT_SINGLE_ONNX = _MODELS_DIR / "single_station_forecaster.onnx"
DEFAULT_SINGLE_PARAMS = _MODELS_DIR / "single_station_forecaster_params.json"
DEFAULT_SINGLE_CALIB = _MODELS_DIR / "single_station_forecaster_interval_calibration.json"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _normalizer_digest(feat_min: np.ndarray, feat_max: np.ndarray) -> str:
    payload = json.dumps(
        {"feat_min": feat_min.astype(np.float32).tolist(),
         "feat_max": feat_max.astype(np.float32).tolist()},
        sort_keys=True, separators=(",", ":"), allow_nan=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class SingleStationEngine:
    deployment_mode = 'single_station'
    required_channels = SINGLE_STATION_CHANNELS

    def __init__(self, weights_path=None, params_path=None, calibration_path=None,
                 use_onnx: bool = False):
        self.weights_path = Path(weights_path) if weights_path is not None else DEFAULT_SINGLE_WEIGHTS
        self.params_path = Path(params_path) if params_path is not None else DEFAULT_SINGLE_PARAMS
        self.calibration_path = Path(calibration_path) if calibration_path is not None else DEFAULT_SINGLE_CALIB
        self.use_onnx = bool(use_onnx)

        if not self.weights_path.exists():
            raise FileNotFoundError(f"Missing single-station neural checkpoint: {self.weights_path}")
        if not self.params_path.exists():
            raise FileNotFoundError(f"Missing single-station params: {self.params_path}")

        meta = json.loads(self.params_path.read_text(encoding="utf-8"))
        self.feat_min = np.asarray(meta["feat_min"], dtype=np.float32)
        self.feat_max = np.asarray(meta["feat_max"], dtype=np.float32)
        if (self.feat_min.shape != (9,) or self.feat_max.shape != (9,)
                or not np.all(np.isfinite(self.feat_min)) or not np.all(np.isfinite(self.feat_max))
                or np.any(self.feat_max <= self.feat_min)):
            raise ValueError("Invalid single-station normalizer bounds")
        self.pm_min = float(self.feat_min[0])
        self.pm_scale = float(max(self.feat_max[0] - self.feat_min[0], 1e-6))

        self.model_sha256 = _sha256_file(self.weights_path)
        self.normalizer_sha256 = _normalizer_digest(self.feat_min, self.feat_max)
        self.model = SingleStationForecasterNet(
            in_features=int(meta.get("in_features", 9)),
            hidden_size=int(meta.get("hidden_size", 32)),
            out_steps=int(meta.get("out_steps", 24)),
        ).eval()
        self.model.load_state_dict(torch.load(self.weights_path, map_location="cpu", weights_only=True))

        self.onnx_session = None
        if self.use_onnx:
            onnx_path = self.weights_path.with_suffix(".onnx") if weights_path is not None else DEFAULT_SINGLE_ONNX
            if not onnx_path.exists():
                raise FileNotFoundError(f"Missing single-station ONNX artifact: {onnx_path}")
            import onnxruntime as ort
            self.onnx_session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])

        self.calibration = self._load_calibration()
        self.models_ready = True

    def _load_calibration(self):
        if not self.calibration_path.exists():
            return None
        try:
            block = json.loads(self.calibration_path.read_text(encoding="utf-8")).get("interval_calibration", {})
            if (block.get("schema_version") != 1
                    or block.get("model_sha256") != self.model_sha256
                    or block.get("normalizer_sha256") != self.normalizer_sha256
                    or block.get("horizon_hours") != list(range(1, 25))
                    or int(block.get("sample_count", 0)) < 1):
                return None
            q10 = np.asarray(block["residual_q10"], dtype=np.float64)
            q50 = np.asarray(block["residual_q50"], dtype=np.float64)
            q90 = np.asarray(block["residual_q90"], dtype=np.float64)
            if any(q.shape != (24,) or not np.all(np.isfinite(q)) for q in (q10, q50, q90)):
                return None
            if np.any(q10 > q50) or np.any(q50 > q90):
                return None
            return {"q10": q10, "q50": q50, "q90": q90}
        except Exception:
            return None

    @staticmethod
    def _validate(values):
        data = np.asarray(values, dtype=np.float64)
        if (not np.all(np.isfinite(data)) or np.any(data[..., :2] < 0)
                or np.any(data[..., :2] > 65535)
                or np.any(data[..., 2] < -40) or np.any(data[..., 2] > 125)
                or np.any(data[..., 3] < 0) or np.any(data[..., 3] > 100)):
            raise ValueError('Expected finite physical PM, temperature and RH channels')
        return data

    @staticmethod
    def temporal_anomaly(pm_history, current):
        """Robust trend residual; exclude current hourly bin from the baseline."""
        past = np.asarray(pm_history, dtype=np.float64)[-13:-1]
        x = np.arange(len(past), dtype=np.float64)
        slopes = [(past[j] - past[i]) / (j - i) for i in range(len(past))
                  for j in range(i + 1, len(past))]
        slope = float(np.median(slopes))
        intercept = float(np.median(past - slope * x))
        residuals = past - (intercept + slope * x)
        sigma = max(5., 1.4826 * float(np.median(np.abs(residuals - np.median(residuals)))))
        expected = max(0., intercept + slope * len(past))
        score = abs(float(current) - expected) / sigma
        alarm = score > 6.
        return {'is_anomaly': bool(alarm), 'anomaly_score': float(score),
                'dynamic_threshold': 6., 'expected_pm25': expected,
                'method': 'theil_sen_trend_mad',
                'signature_class_name': 'Temporal PM change' if alarm else 'Normal variation',
                'cause_status': 'UNDETERMINED_SINGLE_STATION',
                'confidence_kind': 'uncalibrated_temporal_rule_score'}

    def _predict_neural(self, history_4ch: np.ndarray, current_4ch: np.ndarray,
                        times: np.ndarray) -> np.ndarray:
        window = np.asarray(history_4ch, dtype=np.float32).copy()
        window[-1, :4] = np.asarray(current_4ch[:4], dtype=np.float32)
        feats = build_single_station_features(window, times)
        x_norm = normalize_single_station_features(feats, self.feat_min, self.feat_max)[None, :, :]
        if self.onnx_session is not None:
            out_norm = self.onnx_session.run(None, {"input_timeseries": x_norm})[0][0]
        else:
            with torch.no_grad():
                out_norm = self.model(torch.from_numpy(x_norm)).numpy()[0]
        return np.clip(out_norm.astype(np.float64) * self.pm_scale + self.pm_min, 0., 65535.)

    def process_telemetry_frame(self, sliding_window_history, current_features,
                                dt_s=3600., history_timestamps=None,
                                sample_timestamp=None, duration_minutes=None):
        history = np.asarray(sliding_window_history, dtype=np.float64)
        current = np.asarray(current_features, dtype=np.float64)
        if current.ndim == 2 and current.shape[0] == 1:
            current = current[0]
        if (current.shape not in ((4,), (6,)) or history.ndim != 3
                or history.shape[:2] != (24, 1) or history.shape[2] not in (4, 6)):
            raise ValueError('Single station requires current (4|6,) and history (24,1,4|6)')
        if not math.isfinite(dt_s) or dt_s != 3600.:
            raise ValueError('Single-station forecast requires hourly history')
        if sample_timestamp is not None and not math.isfinite(sample_timestamp):
            raise ValueError('Invalid sample timestamp')
        if history_timestamps is not None:
            times = np.asarray(history_timestamps, dtype=np.float64)
            if (times.shape != (24,) or not np.all(np.isfinite(times))
                    or not np.allclose(np.diff(times), 3600., rtol=0, atol=1e-6)):
                raise ValueError('History requires 24 consecutive hourly timestamps')
        else:
            end = float(sample_timestamp) if sample_timestamp is not None else float(int(time.time()) // 3600 * 3600)
            times = end - np.arange(23, -1, -1, dtype=np.float64) * 3600.0

        history = self._validate(history[..., :4])
        current = self._validate(current[:4])
        prediction = self._predict_neural(history[:, 0, :4], current[:4], times)
        anomaly = self.temporal_anomaly(history[:, 0, 0], current[0])
        advisory = build_health_advisory(float(current[0]),
            forecast_pm25_24h=prediction.tolist(), anomaly=anomaly)

        if self.calibration is not None:
            pm25_p10 = np.maximum(0.0, prediction + self.calibration["q10"]).tolist()
            pm25_p50 = np.maximum(0.0, prediction + self.calibration["q50"]).tolist()
            pm25_p90 = np.maximum(0.0, prediction + self.calibration["q90"]).tolist()
            interval_status = 'EMPIRICAL_RESIDUAL_CALIBRATION'
            coverage_scope = 'separate_chronological_calibration_fold'
        else:
            pm25_p10, pm25_p50, pm25_p90 = [], prediction.tolist(), []
            interval_status = 'UNAVAILABLE_CALIBRATION'
            coverage_scope = 'unavailable'

        station = STATION_MAP[PROTOTYPE_STATION_ID]
        coordinates = np.array([[station.utm_x, station.utm_y]])
        values = np.array([[current[0], *prediction[[0, 2, 5, 11, 23]]]])
        spatial = build_adaptive_spatial_heatmap(values, coordinates,
            wind_vector=[0., 0.], station_ids=[station.id], grid_size=25, radius_m=500.)
        horizons = {}
        for index, label in enumerate(('current', '+1h', '+3h', '+6h', '+12h', '+24h')):
            horizons[label] = {'pm25_grid': spatial['pm25_grid'][index],
                'aqi_grid': spatial['aqi_grid'][index], 'opacity_grid': spatial['opacity_grid'],
                'lat_axis': spatial['lat_axis'], 'lon_axis': spatial['lon_axis']}
        station_map = {'mode': 'single_station_plume', 'active_stations_count': 1,
            'num_active_stations': 1, 'bounds': spatial['bounds'], 'horizons': horizons,
            'spatial_scope': 'ILLUSTRATION_FROM_ONE_STATION_NOT_MEASURED_FIELD',
            'wind_status': 'UNAVAILABLE',
            'markers': [{'id': station.id, 'lat': station.lat, 'lon': station.lon,
                'current_pm25': float(current[0]),
                'current_aqi': float(_vectorized_vn_aqi_pm25(current[0:1])[0])}]}
        forecast = {'pm25_pred': prediction.tolist(),
            'pm25_p50': pm25_p50,
            'aqi_pred': _vectorized_vn_aqi_pm25(prediction).tolist(),
            'pm25_p10': pm25_p10, 'pm25_p90': pm25_p90,
            'interval_status': interval_status,
            'interval_coverage_scope': coverage_scope,
            'method': 'single_station_gru_4ch',
            'model_architecture': 'SingleStationForecasterNet',
            'channels_used': list(SINGLE_STATION_CHANNELS),
            'quality_scope': 'offline_chronological_holdout_vn_not_live_field_calibrated'}
        return {'num_active_stations': 1, 'web_map': station_map,
                'forecast': forecast, 'forecast_24h': forecast, 'anomaly': anomaly,
                'advisory': advisory}
