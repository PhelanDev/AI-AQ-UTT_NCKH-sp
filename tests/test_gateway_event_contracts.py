"""Event-time contracts for the real gateway (no model or sensor substitutes)."""
import json
import threading
import time

import numpy as np
import pytest

from pi.web_server import AQServerState


class RecordingEngine:
    def __init__(self):
        self.calls = []

    def process_telemetry_frame(self, history, current, **kwargs):
        self.calls.append((history.copy(), current.copy(), kwargs))
        return {"web_map": {"markers": [], "active_stations_count": 1},
                "forecast": {"pm25_pred": [40.] * 24}, "anomaly": {}}


def packet(ts=None, **changes):
    data = dict(station_id="STATION_01", timestamp=ts or int(time.time()),
                pm25=40., pm10=55., temp_c=25., rh_percent=70.,
                co2_ppm=420., gas_proxy=100.)
    data.update(changes)
    return data


def state(**kwargs):
    return AQServerState(engine=RecordingEngine(), **kwargs)


def test_real_startup_has_no_fabricated_reading_or_forecast():
    s = state()
    assert s.current_telemetry["pm25"] is None
    assert s.current_telemetry["timestamp"] is None
    assert s.current_telemetry["data_status"] == "NO_DATA"
    assert not s.engine.calls
    assert json.loads(s.cached_forecast_bytes)["pm25_pred"] == []


@pytest.mark.parametrize("changes", [
    {"pm25": float("nan")}, {"pm25": float("inf")}, {"pm25": -1},
    {"rh_percent": 101}, {"rh_percent": True}, {"temp_c": "25"},
    {"timestamp": 0}, {"station_id": "STATION_02"}, {"is_backfill": "false"},
    {"timestamp": 10 ** 1000}, {"pm25": 10 ** 1000},
])
def test_invalid_input_does_not_mutate_state(changes):
    s = state()
    before = dict(s.current_telemetry)
    with pytest.raises(ValueError):
        s.ingest_telemetry(packet(**changes))
    assert s.current_telemetry == before
    assert not s.engine.calls


def test_empty_packet_rejected():
    with pytest.raises(ValueError):
        state().ingest_telemetry({})


def test_backfill_is_ordered_and_duplicate_is_idempotent():
    s = state()
    now = int(time.time())
    s.ingest_telemetry(packet(now, pm25=80.))
    old = packet(now - 900, pm25=10., is_backfill=True)
    s.ingest_telemetry(old)
    s.ingest_telemetry(old)
    assert s.current_telemetry["pm25"] == 80.
    rows = s.telemetry_snapshot()["history"]
    assert [r["pm25"] for r in rows] == [10., 80.]
    assert [r["timestamp_epoch"] for r in rows] == [now - 900, now]


def test_conflicting_duplicate_is_rejected():
    s = state()
    p = packet()
    s.ingest_telemetry(p)
    with pytest.raises(ValueError, match="conflict"):
        s.ingest_telemetry(dict(p, pm25=90.))
    assert s.current_telemetry["pm25"] == 40.


def test_history_survives_restart(tmp_path):
    db = str(tmp_path / "telemetry.sqlite3")
    s = state(database_path=db)
    s.ingest_telemetry(packet(pm25=81.))
    restored = state(database_path=db)
    assert restored.current_telemetry["pm25"] == 81.
    assert len(restored.telemetry_snapshot()["history"]) == 1


def test_quarter_hour_samples_are_resampled_not_relabelled():
    s = state()
    end = int(time.time()) // 3600 * 3600
    start = end - 23 * 3600
    for n in range(96):
        # Keep all 96 readings in the past while covering 24 actual hourly bins.
        ts = start + n * 900
        if ts > time.time():
            break
        s.ingest_telemetry(packet(ts, pm25=float(n)))
    history, _, kwargs = s.engine.calls[-1]
    assert history.shape == (24, 1, 6)
    assert history[0, 0, 0] == pytest.approx(1.5)
    assert np.diff(kwargs["history_timestamps"]).tolist() == [3600.] * 23
    assert kwargs["dt_s"] == 3600


def test_gap_disables_forecast_instead_of_padding_fake_history():
    s = state(stale_after_s=7200)  # Isolate hourly gaps from freshness at :30..:59.
    now = int(time.time()) // 3600 * 3600
    for n in range(24):
        if n != 12:
            s.ingest_telemetry(packet(now - (23 - n) * 3600))
    assert not s.engine.calls
    assert json.loads(s.cached_forecast_bytes)["status"] == "INSUFFICIENT_HISTORY"


def test_unknown_gases_are_null_and_disable_multisensor_model():
    s = state()
    s.ingest_telemetry(packet(co2_ppm=None, gas_proxy=None))
    assert s.current_telemetry["co2_ppm"] is None
    assert not s.engine.calls
    assert json.loads(s.cached_forecast_bytes)["status"] == "MISSING_CHANNELS"


def test_manual_recompute_does_not_refresh_measurement_time():
    s = state()
    s.ingest_telemetry(packet(int(time.time()) - 100))
    measured = s.current_telemetry["timestamp"]
    s.execute_cycle()
    assert s.current_telemetry["timestamp"] == measured


def test_stale_uses_measurement_time_not_receipt_time():
    s = state()
    s.ingest_telemetry(packet(int(time.time()) - 3600, is_backfill=True))
    assert s.telemetry_snapshot()["data_status"] == "STALE"


def test_fault_packet_cannot_advertise_clean_air():
    s = state()
    s.ingest_telemetry(packet(pm25=0., pm10=0., sensor_valid=False, anomaly_code=4))
    assert s.current_telemetry["pm25"] is None
    assert s.current_telemetry["vn_aqi"] is None
    assert s.telemetry_snapshot()["data_status"] == "SENSOR_FAULT"
    assert not s.engine.calls


@pytest.fixture
def http_gateway(monkeypatch):
    from pi.web_server import run_server_in_thread, stop_server
    monkeypatch.delenv("AQ_API_KEY", raising=False)
    server, port = run_server_in_thread(port=0, engine=RecordingEngine())
    yield server, f"http://127.0.0.1:{port}"
    stop_server(server)


@pytest.mark.parametrize("body", [b'{}', b'[]', b'{"pm25":NaN}', b'{"pm25":Infinity}', b'null', b'bad'])
def test_http_invalid_json_and_schema_are_atomic(http_gateway, body):
    import urllib.error
    import urllib.request
    server, base = http_gateway
    request = urllib.request.Request(base + "/api/telemetry", data=body,
                                     headers={"Content-Type": "application/json"})
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(request)
    assert exc.value.code == 400
    assert server.app_state.current_telemetry["pm25"] is None
    assert server.app_state.store.rows() == []


def test_http_delivery_ack_and_strict_json(http_gateway):
    import urllib.request
    server, base = http_gateway
    body = json.dumps(packet()).encode()
    req = urllib.request.Request(base + "/api/telemetry", data=body,
                                 headers={"Content-Type": "application/json"})
    for expected in ("INSERTED", "DUPLICATE"):
        with urllib.request.urlopen(req) as response:
            body = response.read()
            assert len(body) <= 2048  # Real firmware ACK parser bound.
            ack = json.loads(body)
        assert ack["success"] is True
        assert ack["cycle_result"]["ingestion_status"] == expected
    for endpoint in ("telemetry", "forecast", "map", "status"):
        with urllib.request.urlopen(base + "/api/" + endpoint) as response:
            json.loads(response.read(), parse_constant=lambda _: pytest.fail("Nonstandard JSON"))
    assert len(server.app_state.store.rows()) == 1


def test_http_status_uses_one_consistent_telemetry_snapshot(http_gateway, monkeypatch):
    import urllib.request

    server, base = http_gateway
    state = server.app_state
    original = state.telemetry_snapshot
    calls = []
    expected = original()
    expected.update(data_status="LIVE", timestamp="snapshot-timestamp")
    calls.clear()

    def snapshot_once():
        calls.append(1)
        return dict(expected)

    monkeypatch.setattr(state, "telemetry_snapshot", snapshot_once)
    with urllib.request.urlopen(base + "/api/status") as response:
        result = json.loads(response.read())

    assert len(calls) == 1
    assert result["data_status"] == "LIVE"
    assert result["active_stations"] == 1
    assert result["timestamp"] == "snapshot-timestamp"


def test_concurrent_http_post_and_status_reads_are_lock_stable(http_gateway):
    import urllib.request

    class LockCheckedTelemetry(dict):
        def __init__(self, lock, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._lock = lock

        def _require_lock(self):
            assert self._lock._is_owned(), "current_telemetry read without state.lock"

        def __getitem__(self, key):
            self._require_lock()
            return super().__getitem__(key)

        def items(self):
            self._require_lock()
            return super().items()

    server, base = http_gateway
    state = server.app_state
    state.current_telemetry = LockCheckedTelemetry(state.lock, state.current_telemetry)
    errors = []
    start = threading.Barrier(8)

    def post_one(index):
        try:
            start.wait()
            body = json.dumps(packet(int(time.time()) - index)).encode()
            request = urllib.request.Request(
                base + "/api/telemetry", data=body,
                headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=3.0) as response:
                assert json.loads(response.read())["success"] is True
        except Exception as exc:  # pragma: no cover - assertion is reported below
            errors.append(exc)

    def get_status():
        try:
            start.wait()
            for _ in range(4):
                with urllib.request.urlopen(base + "/api/status", timeout=3.0) as response:
                    result = json.loads(response.read())
                assert result["data_status"] in {"NO_DATA", "LIVE", "STALE", "SENSOR_FAULT"}
        except Exception as exc:  # pragma: no cover - assertion is reported below
            errors.append(exc)

    threads = [threading.Thread(target=post_one, args=(i,)) for i in range(4)]
    threads += [threading.Thread(target=get_status) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert not any(thread.is_alive() for thread in threads)
    assert not errors


def test_http_cross_origin_write_rejected(http_gateway):
    import urllib.error
    import urllib.request
    _, base = http_gateway
    req = urllib.request.Request(base + "/api/telemetry", data=json.dumps(packet()).encode(),
        headers={"Content-Type": "application/json", "Origin": "https://untrusted.invalid"})
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(req)
    assert exc.value.code == 403


def test_network_binding_requires_private_token(monkeypatch):
    from pi.web_server import create_server
    monkeypatch.delenv("AQ_API_KEY", raising=False)
    with pytest.raises(ValueError, match="AQ_API_KEY"):
        create_server(host="0.0.0.0", port=0, engine=RecordingEngine())


def test_private_token_is_required_and_compared_before_ingestion(http_gateway):
    import urllib.error
    import urllib.request
    server, base = http_gateway
    server.api_key = "gateway-contract-token"
    for authorization in (None, "Bearer wrong-token", "gateway-contract-token"):
        headers = {"Content-Type": "application/json"}
        if authorization is not None:
            headers["Authorization"] = authorization
        req = urllib.request.Request(base + "/api/telemetry", data=json.dumps(packet()).encode(),
                                     headers=headers)
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req)
        assert exc.value.code == 401
        assert not server.app_state.store.rows()
    req = urllib.request.Request(base + "/api/telemetry", data=json.dumps(packet()).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer gateway-contract-token"})
    with urllib.request.urlopen(req) as response:
        assert json.loads(response.read())["success"] is True


def test_http_ack_is_delivery_success_even_when_inference_fails(http_gateway):
    import urllib.error
    import urllib.request
    server, base = http_gateway
    s = server.app_state
    now = int(time.time())
    for n in range(23):
        s.ingest_telemetry(packet(now - (23 - n) * 3600))

    def unavailable(*args, **kwargs):
        raise RuntimeError("deliberate inference failure")
    s.engine.process_telemetry_frame = unavailable
    last = json.dumps(packet(now)).encode()
    for expected in ("INSERTED", "DUPLICATE"):
        req = urllib.request.Request(base + "/api/telemetry", data=last,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as response:
            raw = response.read()
        ack = json.loads(raw)
        assert len(raw) <= 2048
        assert ack["success"] is True
        assert ack["cycle_result"]["status"] == "INFERENCE_ERROR"
        assert ack["cycle_result"]["ingestion_status"] == expected
    req = urllib.request.Request(base + "/api/trigger_cycle", data=b'{}',
                                 headers={"Content-Type": "application/json"})
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(req)
    assert exc.value.code == 503
    assert json.loads(exc.value.read())["success"] is False
    assert len(s.store.rows()) == 24


def test_ack_lost_retry_with_backfill_flags_is_idempotent_after_restart(tmp_path):
    db = str(tmp_path / "retry.sqlite3")
    s = state(database_path=db)
    original = packet(flags=0, is_backfill=False)
    s.ingest_telemetry(original)
    s.store.close()
    restored = state(database_path=db)
    result = restored.ingest_telemetry(dict(original, flags=128, is_backfill=True))
    assert result["ingestion_status"] == "DUPLICATE"
    assert len(restored.store.rows()) == 1
    restored.store.close()


def test_partial_sht_fault_keeps_real_pm_and_disables_forecast():
    s = state()
    s.ingest_telemetry(packet(temp_c=None, rh_percent=None, sensor_faults=4,
                              correction_mode="raw_degraded"))
    snapshot = s.telemetry_snapshot()
    assert snapshot["pm25"] == 40
    assert snapshot["temp_c"] is None
    assert snapshot["measurement_quality"] == "DEGRADED"
    assert json.loads(s.cached_forecast_bytes)["status"] == "MISSING_CHANNELS"
    assert not s.engine.calls


@pytest.mark.parametrize("changes", [
    {"temp_c": None}, {"pm10": None},
    {"correction_mode": "tinyml", "co2_valid": False},
    {"correction_mode": "tinyml", "sensor_valid": False},
    {"correction_mode": "tinyml", "sensor_faults": 8},
])
def test_invalid_quality_claims_are_atomic(changes):
    s = state()
    with pytest.raises(ValueError):
        s.ingest_telemetry(packet(**changes))
    assert not s.store.rows()


@pytest.mark.parametrize("failure", ["raise", "nan", "short", "invalid_map"])
def test_inference_failure_keeps_durable_delivery_and_clears_derived_outputs(tmp_path, failure):
    class FailingEngine(RecordingEngine):
        def process_telemetry_frame(self, *args, **kwargs):
            if failure == "raise":
                raise RuntimeError("unavailable model runtime")
            result = super().process_telemetry_frame(*args, **kwargs)
            if failure == "nan":
                result["forecast"]["pm25_pred"][0] = float("nan")
            elif failure == "short":
                result["forecast"]["pm25_pred"] = [1.]
            else:
                result["web_map"]["bad"] = float("inf")
            return result
    db = str(tmp_path / "inference.sqlite3")
    s = AQServerState(engine=FailingEngine(), database_path=db, stale_after_s=7200)
    end = int(time.time()) // 3600 * 3600
    for n in range(24):
        last = packet(end - (23 - n) * 3600)
        result = s.ingest_telemetry(last)
    assert result["status"] == "INFERENCE_ERROR"
    assert result["ingestion_status"] == "INSERTED"
    assert len(s.store.rows()) == 24
    assert s.current_telemetry["inferred_at"] is None
    assert not s.current_telemetry["anomaly"]
    assert json.loads(s.cached_forecast_bytes)["pm25_pred"] == []
    assert json.loads(s.cached_map_bytes)["web_map"]["horizons"] == {}
    assert s.ingest_telemetry(last)["ingestion_status"] == "DUPLICATE"
    s.store.close()
    restored = state(database_path=db, stale_after_s=7200)
    assert len(restored.store.rows()) == 24
    restored.store.close()
