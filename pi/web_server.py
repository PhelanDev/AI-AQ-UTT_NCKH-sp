"""
AQ-Server V5.0: Embedded Lightweight Web & REST API Server.
Tối ưu hóa tài nguyên cho Raspberry Pi 5 và trạm quan trắc đơn 54 Triều Khúc (UTT).

HTTP uses the Python standard library. AI inference still requires NumPy and
PyTorch/ONNX Runtime; resource use must be measured on the deployment host.
"""

import os
import sys
import time
import json
import re
import threading
import hmac
import logging
from typing import Tuple, Dict, Any, Optional
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, unquote
import numpy as np

# Thêm đường dẫn gốc để import pi modules
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from pi.central_engine import CentralAIEngine
from pi.single_station_engine import SingleStationEngine
from pi.config import BUILD_ID
from pi.telemetry_store import (CHANNELS, TelemetryStore, validate_packet, hourly_history,
                                event_duration_minutes, iso_time)
from pi.spatial_temporal_engine import us_aqi_pm25_int, vn_aqi_pm25_int
from pi.air_quality_advisory import build_health_advisory
from pi.personalized_health import HealthProfileStore, PersonalizedHealthEngine
from pi.seasonal_baseline import seed_seasonal_history
from pi.telemetry_txt_log import (
    append_telemetry_txt,
    ensure_txt_dir,
    list_txt_files,
    read_txt_file,
    render_txt_index_html,
    resolve_txt_dir,
)

_TILE_PATH_RE = re.compile(r"^/tiles/(\d{1,2})/(\d{1,7})/(\d{1,7})\.png$")
_VENDOR_MIME = {
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".png": "image/png",
}


class NumpyEncoder(json.JSONEncoder):
    """Bộ mã hóa JSON hỗ trợ chuyển đổi ndarray, float32, int64 sang kiểu chuẩn."""
    def default(self, obj):
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, (np.floating, np.float32, np.float64)):
            return float(obj)
        if isinstance(obj, (np.integer, np.int32, np.int64)):
            return int(obj)
        if isinstance(obj, np.bool_):
            return bool(obj)
        return super().default(obj)


def strict_json(value):
    return json.dumps(value, cls=NumpyEncoder, allow_nan=False).encode("utf-8")


class AQServerState:
    """Single-station gateway with durable event-time history and honest readiness."""
    def __init__(self, engine=None, demo_mode=False, database_path=None,
                 station_id="STATION_01", stale_after_s=1800, txt_dir=None,
                 seed_seasonal_baseline: bool = False):
        self.lock = threading.RLock()
        self.start_time = time.time()
        self.engine = engine if engine is not None else SingleStationEngine()
        self.required_channels = tuple(getattr(self.engine, 'required_channels', CHANNELS))
        self.demo_mode = demo_mode
        self.station_id = station_id
        self.stale_after_s = stale_after_s
        self.store = TelemetryStore(database_path)
        self.txt_dir = ensure_txt_dir(resolve_txt_dir(database_path=database_path, txt_dir=txt_dir))
        self.health_store = HealthProfileStore(self.store.connection)
        self.health_engine = PersonalizedHealthEngine()
        self.history_24x1 = np.empty((0, 1), dtype=np.float32)
        self.current_6d = np.empty(0, dtype=np.float32)
        self.current_telemetry = {
            "station_id": station_id,
            "station_name": "Trạm Thử Nghiệm UTT - 54 Triều Khúc, Hà Nội",
            "latitude": 20.983688, "longitude": 105.797477,
            **{key: None for key in CHANNELS}, "vn_aqi": None, "us_aqi": None,
            "timestamp": None, "timestamp_epoch": None, "received_at": None,
            "inferred_at": None, "data_status": "NO_DATA", "sensor_valid": False,
            "demo_mode": bool(demo_mode),
        }
        self.last_cycle_result = {}
        self.cached_map_bytes = b"{}"
        self.cached_forecast_bytes = b"{}"
        self.cached_advisory_bytes = b"{}"
        # Demo is opt-in and visible in every response. Production never seeds readings.
        if demo_mode and not self.store.rows(station_id, include_demo=True):
            end = int(time.time()) // 3600 * 3600
            for n in range(96):
                ts = end - 24 * 3600 + n * 900
                row = validate_packet({"station_id": station_id, "timestamp": ts,
                    "pm25": 38.5, "pm10": 52., "temp_c": 26.5,
                    "rh_percent": 70., "co2_ppm": 420., "gas_proxy": 115.})
                row["is_demo"] = True
                self.store.insert(row)
        if seed_seasonal_baseline and not demo_mode:
            seed_seasonal_history(self.store, station_id=self.station_id)
        self._refresh_measurement()
        self.execute_cycle(reason="startup_init")

    def _refresh_measurement(self):
        rows = self.store.rows(self.station_id, include_demo=self.demo_mode)
        if rows:
            latest = rows[-1]
            if latest["timestamp_epoch"] != self.current_telemetry["timestamp_epoch"]:
                self.current_telemetry.update(inferred_at=None, anomaly={})
            self.current_telemetry.update(latest)
            pm = latest["pm25"]
            self.current_telemetry["vn_aqi"] = (
                vn_aqi_pm25_int(pm) if pm is not None else None)
            self.current_telemetry["us_aqi"] = (
                us_aqi_pm25_int(pm) if pm is not None else None)
            if all(latest.get(c) is not None for c in self.required_channels):
                self.current_6d = np.array([latest[c] for c in self.required_channels], dtype=np.float32)
            else:
                self.current_6d = np.empty(0, dtype=np.float32)
        return rows

    def telemetry_snapshot(self):
        with self.lock:
            out = dict(self.current_telemetry)
            epoch = out.get("timestamp_epoch")
            out["age_seconds"] = max(0., time.time() - epoch) if epoch is not None else None
            out["data_status"] = ("NO_DATA" if epoch is None else
                "SENSOR_FAULT" if not out["sensor_valid"] else
                "STALE" if out["age_seconds"] > self.stale_after_s else "LIVE")
            out["measurement_quality"] = ("UNAVAILABLE" if not out["sensor_valid"] else
                "DEGRADED" if out.get("sensor_faults", 0)
                    or out.get("correction_mode") == "raw_degraded"
                    or any(out.get(c) is None for c in CHANNELS) else "VALID")
            out["history"] = self.store.rows(self.station_id, limit=96, include_demo=self.demo_mode)
            forecast = json.loads(self.cached_forecast_bytes)
            predictions = forecast.get("pm25_pred", [])
            out["advisory"] = (build_health_advisory(out["pm25"], vn_aqi=out["vn_aqi"],
                forecast_pm25_24h=(predictions if forecast.get("status") == "COMPLETED"
                                  and len(predictions) == 24 else None),
                anomaly=out.get("anomaly"), co2_ppm=out.get("co2_ppm"))
                if out["data_status"] == "LIVE" and out["pm25"] is not None
                else build_health_advisory(None))
            out["advisory"].update(data_status=out["data_status"],
                timestamp=out["timestamp"], demo_mode=self.demo_mode)
            return out

    def ingest_telemetry(self, packet):
        # Validate ALL fields before acquiring/mutating state or invoking the model.
        row = validate_packet(packet, station_id=self.station_id)
        with self.lock:
            inserted = self.store.insert(row)
            if inserted:
                if self.txt_dir is not None:
                    try:
                        pm = row.get("pm25")
                        aqi = vn_aqi_pm25_int(pm) if pm is not None else None
                        append_telemetry_txt(self.txt_dir, row, vn_aqi=aqi)
                    except OSError:
                        logging.getLogger(__name__).exception("Telemetry saved; failed to append txt log")
                self._refresh_measurement()
                result = self.execute_cycle(reason="telemetry_ingested")
            else:
                result = dict(self.last_cycle_result)
            return dict(result, ingestion_status="INSERTED" if inserted else "DUPLICATE")

    def ensure_fresh_cache(self):
        with self.lock:
            if self.telemetry_snapshot()["data_status"] != "LIVE":
                self.execute_cycle(reason="freshness_check")

    def execute_cycle(self, reason="manual_trigger"):
        with self.lock:
            t0 = time.perf_counter()
            rows = self.store.rows(self.station_id, include_demo=self.demo_mode)
            current = self.telemetry_snapshot()
            history, timestamps = hourly_history(rows, self.required_channels)
            status = current["data_status"]
            if status == "LIVE":
                if self.current_6d.size != len(self.required_channels):
                    status = "MISSING_CHANNELS"
                elif history is None:
                    status = "INSUFFICIENT_HISTORY"
                else:
                    status = "COMPLETED"
            web_map = {"mode": "single_station_plume", "active_stations_count": 0,
                       "markers": [], "horizons": {}, "status": status,
                       "demo_mode": self.demo_mode}
            if current["pm25"] is not None:
                web_map["markers"] = [{"id": self.station_id,
                    "lat": current["latitude"], "lon": current["longitude"],
                    "pm25": current["pm25"], "aqi": current["vn_aqi"]}]
                web_map["active_stations_count"] = int(current["data_status"] == "LIVE")
            forecast = {"pm25_pred": [], "pm25_p10": [], "pm25_p90": [],
                        "aqi_pred": [], "status": status, "demo_mode": self.demo_mode,
                        "current_pm25": current["pm25"], "measured_at": current["timestamp"]}
            if status == "COMPLETED":
                self.history_24x1 = history[:, :, 0].copy()
                try:
                    res = self.engine.process_telemetry_frame(history, self.current_6d,
                        dt_s=3600., history_timestamps=timestamps,
                        sample_timestamp=current["timestamp_epoch"],
                        duration_minutes=event_duration_minutes(rows))
                    candidate_map = dict(web_map, **res.get("web_map", {}))
                    candidate_forecast = dict(forecast, **res.get("forecast", {}))
                    prediction = np.asarray(candidate_forecast["pm25_pred"], dtype=np.float64)
                    if prediction.shape != (24,) or not np.all(np.isfinite(prediction)):
                        raise ValueError("Expected 24 finite hourly predictions")
                    inferred_at = iso_time(time.time())
                    candidate_forecast.update(inferred_at=inferred_at,
                        history_reference_timestamp=iso_time(float(timestamps[-1])),
                        horizon_timestamps=[iso_time(float(timestamps[-1]) + 3600 * h)
                                            for h in range(1, 25)])
                    # Validate all derived outputs before publishing any of them.
                    strict_json({"web_map": candidate_map, "forecast": candidate_forecast,
                                 "anomaly": res.get("anomaly", {})})
                    web_map, forecast = candidate_map, candidate_forecast
                    self.current_telemetry.update(anomaly=res.get("anomaly", {}),
                                                  inferred_at=inferred_at)
                except Exception:
                    # A model failure cannot undo a committed measurement or its ACK.
                    logging.getLogger(__name__).exception("Telemetry saved; inference failed")
                    status = "INFERENCE_ERROR"
                    web_map["status"] = forecast["status"] = status
                    self.current_telemetry.update(anomaly={}, inferred_at=None)
            advisory_payload = (build_health_advisory(current["pm25"], vn_aqi=current["vn_aqi"],
                forecast_pm25_24h=(forecast["pm25_pred"]
                                  if len(forecast.get("pm25_pred", [])) == 24 else None),
                anomaly=self.current_telemetry.get("anomaly"), co2_ppm=current.get("co2_ppm"))
                if current["data_status"] == "LIVE" and current["pm25"] is not None
                else build_health_advisory(None))
            advisory_payload.update(data_status=status, timestamp=current["timestamp"],
                                    demo_mode=self.demo_mode)
            self.cached_advisory_bytes = strict_json(advisory_payload)
            self.last_cycle_result = {
                "execution_latency_ms": round((time.perf_counter() - t0) * 1000, 2),
                "status": status, "active_stations_count": web_map["active_stations_count"],
                "trigger_reason": reason, "timestamp": current["timestamp"],
            }
            self.cached_map_bytes = strict_json({"web_map": web_map})
            self.cached_forecast_bytes = strict_json(forecast)
            return dict(self.last_cycle_result)

    def assess_personal_health(self, profile_id="default_allergy", profile_override=None):
        with self.lock:
            snap = self.telemetry_snapshot()
            forecast = json.loads(self.cached_forecast_bytes)
            predictions = (forecast.get("pm25_pred", [])
                           if forecast.get("status") == "COMPLETED"
                           and len(forecast.get("pm25_pred", [])) == 24 else None)
            profile = (dict(self.health_store.get_profile(profile_id), **profile_override)
                       if profile_override else self.health_store.get_profile(profile_id))
            result = self.health_engine.assess(snap, profile, forecast_pm25_24h=predictions)
            result["data_status"] = snap["data_status"]
            result["timestamp"] = snap["timestamp"]
            result["station_id"] = snap["station_id"]
            result["current_pm25"] = snap.get("pm25")
            result["current_vn_aqi"] = snap.get("vn_aqi")
            return result


# Singleton server state dùng chung
_GLOBAL_SERVER_STATE: Optional[AQServerState] = None


def get_server_state(engine: Optional[CentralAIEngine] = None) -> AQServerState:
    global _GLOBAL_SERVER_STATE
    if _GLOBAL_SERVER_STATE is None:
        _GLOBAL_SERVER_STATE = AQServerState(engine=engine)
    return _GLOBAL_SERVER_STATE


class AQWebServerHandler(BaseHTTPRequestHandler):
    """HTTP Request Handler phục vụ Dashboard UI và REST API endpoints."""

    def log_message(self, format, *args):
        # Tắt bớt log mặc định để giữ console sạch sẽ và đạt hiệu năng tối đa
        return

    def handle(self):
        """Bọc handle để triệt tiêu lỗi BrokenPipeError khi client ngắt kết nối hoặc refresh trang."""
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_json_response(self, status_code: int, data_bytes: bytes):
        """Gửi phản hồi JSON chuẩn tối ưu."""
        try:
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data_bytes)))
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data_bytes)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_static_bytes(self, content: bytes, content_type: str, cache_control: str = "no-cache"):
        """Send static asset bytes with strict MIME sniffing disabled."""
        try:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", cache_control)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(content)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_OPTIONS(self):
        """Hỗ trợ CORS preflight."""
        self.send_response(204)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    def do_GET(self):
        """Xử lý các truy vấn GET (Dashboard HTML, Status, Telemetry, Map, Forecast)."""
        raw_path = self.path.split("?", 1)[0]
        path = raw_path.rstrip("/")
        if path == "":
            path = "/"

        state = getattr(self.server, "app_state", None)
        if state is None:
            state = get_server_state()

        if path in ("/", "/index.html"):
            # Phục vụ Dashboard HTML
            web_dir = Path(__file__).resolve().parent / "web"
            html_file = web_dir / "index.html"
            
            if html_file.exists():
                with open(html_file, "rb") as f:
                    content = f.read()
            else:
                # Fallback HTML nếu chưa tạo file
                content = (
                    "<!DOCTYPE html><html><head><title>AQ-Server V5.0</title></head>"
                    "<body><h1>Trạm Thử Nghiệm 54 Triều Khúc</h1>"
                    "<p>VN-AQI Dashboard</p><script src='leaflet.js'></script></body></html>"
                ).encode("utf-8")

            try:
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(content)))
                self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                self.end_headers()
                self.wfile.write(content)
            except (BrokenPipeError, ConnectionResetError):
                pass

        elif path == "/api/status":
            uptime = round(time.time() - state.start_time, 1)
            snap = state.telemetry_snapshot()
            payload = {
                "status": "OK",
                "version": "5.0",
                "build_id": BUILD_ID,
                "prototype_station": "UTT_TrieuKhuc (54 Triều Khúc, Hà Nội)",
                "uptime_seconds": uptime,
                "active_stations": int(snap["data_status"] == "LIVE"),
                "data_status": snap["data_status"],
                "deployment_mode": getattr(state.engine, 'deployment_mode', 'research'),
                "configured_stations": 1,
                "models_ready": bool(getattr(state.engine, 'models_ready', False)),
                "duty_cycle": "15-min duty cycle with 30-sample burst",
                "timestamp": snap["timestamp"]
            }
            self._send_json_response(200, json.dumps(payload).encode("utf-8"))

        elif path == "/api/telemetry":
            telemetry_copy = state.telemetry_snapshot()
            self._send_json_response(200, strict_json(telemetry_copy))

        elif path == "/api/map":
            # Phục vụ dữ liệu bản đồ V5.0 siêu tốc từ bộ đệm bytes
            state.ensure_fresh_cache()
            with state.lock:
                map_bytes = state.cached_map_bytes
            self._send_json_response(200, map_bytes)

        elif path == "/api/forecast":
            # Phục vụ chuỗi thời gian dự báo 24 giờ
            state.ensure_fresh_cache()
            with state.lock:
                forecast_bytes = state.cached_forecast_bytes
            self._send_json_response(200, forecast_bytes)

        elif path == "/api/advisory":
            state.ensure_fresh_cache()
            with state.lock:
                advisory_bytes = state.cached_advisory_bytes
            self._send_json_response(200, advisory_bytes)

        elif path == "/api/health/profiles":
            with state.lock:
                profiles = state.health_store.list_profiles()
            self._send_json_response(200, strict_json({"profiles": profiles}))

        elif path == "/api/health/assess":
            qs = parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
            profile_id = qs.get("profile_id", ["default_allergy"])[0]
            try:
                assessment = state.assess_personal_health(profile_id=profile_id)
                self._send_json_response(200, strict_json(assessment))
            except ValueError as exc:
                self._send_json_response(400, strict_json({"error": str(exc)}))

        elif raw_path.startswith("/vendor/"):
            rel = unquote(raw_path[len("/vendor/"):])
            vendor_root = (Path(__file__).resolve().parent / "web" / "vendor").resolve()
            if (not rel or rel.startswith("/") or "\\" in rel
                    or ".." in raw_path or ".." in rel):
                self._send_json_response(404, json.dumps({"error": "Not Found", "path": raw_path}).encode("utf-8"))
                return
            candidate = (vendor_root / rel).resolve()
            mime = _VENDOR_MIME.get(candidate.suffix.lower())
            if not mime or not candidate.is_relative_to(vendor_root) or not candidate.is_file():
                self._send_json_response(404, json.dumps({"error": "Not Found", "path": raw_path}).encode("utf-8"))
                return
            self._send_static_bytes(candidate.read_bytes(), mime)

        elif raw_path.startswith("/tiles/"):
            match = _TILE_PATH_RE.fullmatch(raw_path)
            if not match:
                self._send_json_response(404, json.dumps({"error": "Not Found", "path": raw_path}).encode("utf-8"))
                return
            z, x, y = match.groups()
            tile_path = Path(__file__).resolve().parent / "web" / "tiles" / z / x / f"{y}.png"
            if not tile_path.is_file():
                self._send_json_response(404, json.dumps({"error": "Not Found", "path": raw_path}).encode("utf-8"))
                return
            self._send_static_bytes(tile_path.read_bytes(), "image/png")

        elif path == "/data":
            with state.lock:
                files = list_txt_files(state.txt_dir)
            content = render_txt_index_html(files)
            try:
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(content)))
                self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(content)
            except (BrokenPipeError, ConnectionResetError):
                pass

        elif raw_path.startswith("/data/") and len(raw_path) > len("/data/"):
            filename = unquote(raw_path[len("/data/"):])
            with state.lock:
                found = read_txt_file(state.txt_dir, filename)
            if found is None:
                err = json.dumps({"error": "Not Found", "path": raw_path}).encode("utf-8")
                self._send_json_response(404, err)
                return
            safe_name, content = found
            qs = parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
            download = qs.get("download", [""])[0].lower() in ("1", "true", "yes")
            try:
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(content)))
                self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                self.send_header("X-Content-Type-Options", "nosniff")
                if download:
                    self.send_header("Content-Disposition", f'attachment; filename="{safe_name}"')
                self.end_headers()
                self.wfile.write(content)
            except (BrokenPipeError, ConnectionResetError):
                pass

        else:
            err = json.dumps({"error": "Not Found", "path": path}).encode("utf-8")
            self._send_json_response(404, err)

    def do_POST(self):
        """Xử lý các truy vấn POST (kích hoạt chu kỳ tính toán mới)."""
        path = self.path.split("?")[0].rstrip("/")
        state = getattr(self.server, "app_state", None)
        if state is None:
            state = get_server_state()

        # Device clients have no Origin header; browser writes must be same-origin.
        origin = self.headers.get("Origin")
        expected_origin = f"http://{self.headers.get('Host', '')}"
        if origin and origin != expected_origin:
            self._send_json_response(403, strict_json({"error": "Origin not allowed"}))
            return
        key = getattr(self.server, "api_key", None)
        if key and not hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + key):
            self._send_json_response(401, strict_json({"error": "Authentication required"}))
            return

        if path in ("/api/trigger_cycle", "/api/telemetry", "/api/health/profiles", "/api/health/assess", "/api/health/feedback"):
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 16384:
                    raise ValueError("Expected a JSON body of 1..16384 bytes")
                def reject_constant(value):
                    raise ValueError(f"Invalid JSON constant: {value}")
                data = json.loads(self.rfile.read(length).decode("utf-8"),
                                  parse_constant=reject_constant)
                if not isinstance(data, dict):
                    raise ValueError("Expected a JSON object")
            except (ValueError, UnicodeError) as exc:
                self._send_json_response(400, strict_json({"success": False, "error": str(exc)}))
                return

        if path == "/api/trigger_cycle":
            reason = data.get("reason", "api_post_request")
            cycle_result = state.execute_cycle(reason=reason)

            resp = {
                "success": cycle_result["status"] != "INFERENCE_ERROR",
                "cycle_result": cycle_result
            }
            self._send_json_response(200 if resp["success"] else 503, strict_json(resp))

        elif path == "/api/telemetry":
            try:
                cycle_result = state.ingest_telemetry(data)
                with state.lock:
                    telemetry = {key: value for key, value in state.current_telemetry.items()
                                 if key in (*CHANNELS, "station_id", "timestamp", "sensor_valid")}
                    resp = {
                        "success": True,
                        "status": "TELEMETRY_INGESTED",
                        # Firmware bounds the entire ACK at 2048 bytes. History and
                        # model diagnostics belong in GET, never in delivery ACKs.
                        "telemetry": telemetry,
                        "cycle_result": cycle_result,
                    }
                self._send_json_response(200, json.dumps(resp).encode("utf-8"))
            except ValueError as e:
                err = json.dumps({"success": False, "error": str(e)}).encode("utf-8")
                self._send_json_response(400, err)

        elif path == "/api/health/profiles":
            try:
                with state.lock:
                    saved = state.health_store.upsert_profile(data)
                self._send_json_response(200, strict_json({"success": True, "profile": saved}))
            except ValueError as exc:
                self._send_json_response(400, strict_json({"success": False, "error": str(exc)}))

        elif path == "/api/health/assess":
            try:
                pid = str(data.get("profile_id", "default_allergy")).strip() or "default_allergy"
                override = data.get("profile") if isinstance(data.get("profile"), dict) else data
                assessment = state.assess_personal_health(profile_id=pid, profile_override=override)
                self._send_json_response(200, strict_json(assessment))
            except ValueError as exc:
                self._send_json_response(400, strict_json({"success": False, "error": str(exc)}))

        elif path == "/api/health/feedback":
            try:
                pid = str(data.get("profile_id", "default_allergy")).strip() or "default_allergy"
                level = data.get("symptom_level", "")
                notes = str(data.get("symptom_notes", ""))
                with state.lock:
                    snap = state.telemetry_snapshot()
                    fb = state.health_store.record_feedback(
                        pid, level, pm25_at_report=snap.get("pm25"),
                        vn_aqi_at_report=snap.get("vn_aqi"), notes=notes,
                    )
                    assessment = state.assess_personal_health(profile_id=fb["profile"]["profile_id"])
                self._send_json_response(200, strict_json({"success": True, **fb, "assessment": assessment}))
            except ValueError as exc:
                self._send_json_response(400, strict_json({"success": False, "error": str(exc)}))

        else:
            err = json.dumps({"error": "Endpoint Not Found", "path": path}).encode("utf-8")
            self._send_json_response(404, err)


class AQThreadingHTTPServer(ThreadingHTTPServer):
    """Máy chủ HTTP đa luồng, triệt tiêu traceback console khi client ngắt kết nối đột ngột."""
    def handle_error(self, request, client_address):
        exc_type, _, _ = sys.exc_info()
        if exc_type and issubclass(exc_type, (BrokenPipeError, ConnectionResetError)):
            return
        super().handle_error(request, client_address)


def create_server(host: str = "127.0.0.1", port: int = 8080, engine: Optional[CentralAIEngine] = None, database_path=None, api_key=None, txt_dir=None, seed_seasonal_baseline: bool = False) -> AQThreadingHTTPServer:
    """Khởi tạo thể hiện AQThreadingHTTPServer gắn liền với App State."""
    api_key = api_key or os.environ.get("AQ_API_KEY")
    if host not in ("127.0.0.1", "localhost", "::1") and not api_key:
        raise ValueError("AQ_API_KEY is required when binding a network interface")
    app_state = AQServerState(
        engine=engine,
        database_path=database_path,
        txt_dir=txt_dir,
        seed_seasonal_baseline=seed_seasonal_baseline,
    )
    try:
        server = AQThreadingHTTPServer((host, port), AQWebServerHandler)
    except OSError:
        app_state.store.close()
        raise
    server.app_state = app_state
    server.api_key = api_key
    return server


def run_server_in_thread(port: int = 8080, host: str = "127.0.0.1", engine: Optional[CentralAIEngine] = None, database_path=None, txt_dir=None, seed_seasonal_baseline: bool = False) -> Tuple[ThreadingHTTPServer, int]:
    """Khởi động Web Server trong luồng nền (background thread), hỗ trợ port=0 cho testing."""
    server = create_server(
        host=host,
        port=port,
        engine=engine,
        database_path=database_path,
        txt_dir=txt_dir,
        seed_seasonal_baseline=seed_seasonal_baseline,
    )
    bound_port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, bound_port


def stop_server(server: ThreadingHTTPServer) -> None:
    """Dừng và giải phóng tài nguyên Web Server."""
    server.shutdown()
    server.server_close()
    if hasattr(server, "app_state"):
        server.app_state.store.close()


def main():
    """Điểm vào chạy trực tiếp từ dòng lệnh: python -m pi.web_server [port]"""
    port = 8080
    if len(sys.argv) > 1:
        try:
            port = int(sys.argv[1])
        except ValueError:
            pass

    print(f"============================================================")
    print(f" Khởi động AQ-Server V5.0 (Raspberry Pi 5 Embedded)")
    print(f" Trạm thực nghiệm mẫu: 54 Triều Khúc (UTT), Hà Nội")
    print(f" Chu kỳ quan trắc: 15 phút, lấy mẫu burst 30 lần với bộ lọc 20% Trimmed Mean")
    bind_host = os.environ.get("AQ_BIND_HOST", "127.0.0.1")
    print(f" Lắng nghe tại: http://{bind_host}:{port}")
    print(f" Thư mục dữ liệu .txt: http://{bind_host}:{port}/data")
    print(f"============================================================")

    seed_flag = os.environ.get("AQ_SEED_SEASONAL_BASELINE", "1").strip().lower() not in ("0", "false", "no")
    server = create_server(host=bind_host, port=port,
        database_path=os.environ.get("AQ_TELEMETRY_DB", str(ROOT_DIR / "pi" / "data" / "telemetry.sqlite3")),
        txt_dir=os.environ.get("AQ_TXT_DIR"),
        seed_seasonal_baseline=seed_flag)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nĐang dừng Web Server...")
        stop_server(server)
        print("Đã dừng an toàn.")


if __name__ == "__main__":
    main()
