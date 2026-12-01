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
import threading
import hmac
import logging
from typing import Tuple, Dict, Any, Optional
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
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
from pi.spatial_temporal_engine import vn_aqi_pm25_int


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
                 station_id="STATION_01", stale_after_s=1800):
        self.lock = threading.RLock()
        self.start_time = time.time()
        self.engine = engine if engine is not None else SingleStationEngine()
        self.required_channels = tuple(getattr(self.engine, 'required_channels', CHANNELS))
        self.demo_mode = demo_mode
        self.station_id = station_id
        self.stale_after_s = stale_after_s
        self.store = TelemetryStore(database_path)
        self.history_24x1 = np.empty((0, 1), dtype=np.float32)
        self.current_6d = np.empty(0, dtype=np.float32)
        self.current_telemetry = {
            "station_id": station_id,
            "station_name": "Trạm Thử Nghiệm UTT - 54 Triều Khúc, Hà Nội",
            "latitude": 20.983688, "longitude": 105.797477,
            **{key: None for key in CHANNELS}, "vn_aqi": None,
            "timestamp": None, "timestamp_epoch": None, "received_at": None,
            "inferred_at": None, "data_status": "NO_DATA", "sensor_valid": False,
            "demo_mode": bool(demo_mode),
        }
        self.last_cycle_result = {}
        self.cached_map_bytes = b"{}"
        self.cached_forecast_bytes = b"{}"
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
            return out

    def ingest_telemetry(self, packet):
        # Validate ALL fields before acquiring/mutating state or invoking the model.
        row = validate_packet(packet, station_id=self.station_id)
        with self.lock:
            inserted = self.store.insert(row)
            if inserted:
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
            self.last_cycle_result = {
                "execution_latency_ms": round((time.perf_counter() - t0) * 1000, 2),
                "status": status, "active_stations_count": web_map["active_stations_count"],
                "trigger_reason": reason, "timestamp": current["timestamp"],
            }
            self.cached_map_bytes = strict_json({"web_map": web_map})
            self.cached_forecast_bytes = strict_json(forecast)
            return dict(self.last_cycle_result)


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

    def do_OPTIONS(self):
        """Hỗ trợ CORS preflight."""
        self.send_response(204)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    def do_GET(self):
        """Xử lý các truy vấn GET (Dashboard HTML, Status, Telemetry, Map, Forecast)."""
        path = self.path.split("?")[0].rstrip("/")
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
            payload = {
                "status": "OK",
                "version": "5.0",
                "build_id": BUILD_ID,
                "prototype_station": "UTT_TrieuKhuc (54 Triều Khúc, Hà Nội)",
                "uptime_seconds": uptime,
                "active_stations": int(state.telemetry_snapshot()["data_status"] == "LIVE"),
                "data_status": state.telemetry_snapshot()["data_status"],
                "deployment_mode": getattr(state.engine, 'deployment_mode', 'research'),
                "configured_stations": 1,
                "models_ready": bool(getattr(state.engine, 'models_ready', False)),
                "duty_cycle": "15-min duty cycle with 30-sample burst",
                "timestamp": state.current_telemetry["timestamp"]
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

        if path in ("/api/trigger_cycle", "/api/telemetry"):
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
                resp = {
                    "success": True,
                    "status": "TELEMETRY_INGESTED",
                    # Firmware bounds the entire ACK at 2048 bytes. History and
                    # model diagnostics belong in GET, never in delivery ACKs.
                    "telemetry": {key: value for key, value in state.current_telemetry.items()
                                  if key in (*CHANNELS, "station_id", "timestamp", "sensor_valid")},
                    "cycle_result": cycle_result,
                }
                self._send_json_response(200, json.dumps(resp).encode("utf-8"))
            except ValueError as e:
                err = json.dumps({"success": False, "error": str(e)}).encode("utf-8")
                self._send_json_response(400, err)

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


def create_server(host: str = "127.0.0.1", port: int = 8080, engine: Optional[CentralAIEngine] = None, database_path=None, api_key=None) -> AQThreadingHTTPServer:
    """Khởi tạo thể hiện AQThreadingHTTPServer gắn liền với App State."""
    api_key = api_key or os.environ.get("AQ_API_KEY")
    if host not in ("127.0.0.1", "localhost", "::1") and not api_key:
        raise ValueError("AQ_API_KEY is required when binding a network interface")
    app_state = AQServerState(engine=engine, database_path=database_path)
    try:
        server = AQThreadingHTTPServer((host, port), AQWebServerHandler)
    except OSError:
        app_state.store.close()
        raise
    server.app_state = app_state
    server.api_key = api_key
    return server


def run_server_in_thread(port: int = 8080, host: str = "127.0.0.1", engine: Optional[CentralAIEngine] = None) -> Tuple[ThreadingHTTPServer, int]:
    """Khởi động Web Server trong luồng nền (background thread), hỗ trợ port=0 cho testing."""
    server = create_server(host=host, port=port, engine=engine)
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
    print(f" Lắng nghe tại: http://{os.environ.get('AQ_BIND_HOST', '127.0.0.1')}:{port}")
    print(f"============================================================")

    server = create_server(host=os.environ.get("AQ_BIND_HOST", "127.0.0.1"), port=port,
        database_path=os.environ.get("AQ_TELEMETRY_DB", str(ROOT_DIR / "pi" / "data" / "telemetry.sqlite3")))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nĐang dừng Web Server...")
        stop_server(server)
        print("Đã dừng an toàn.")


if __name__ == "__main__":
    main()
