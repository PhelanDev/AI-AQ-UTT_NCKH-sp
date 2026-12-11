"""Exhibition contracts use one real station and the four installed channels."""
import json
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest


def engine():
    from pi.single_station_engine import SingleStationEngine
    return SingleStationEngine()


def history(pm=42.):
    return np.tile([pm, pm * 1.35, 25., 70.], (24, 1, 1)).astype(np.float32)


def test_exhibition_does_not_construct_eight_station_models():
    from pi.web_server import AQServerState
    with patch('pi.web_server.CentralAIEngine', side_effect=AssertionError('research model')):
        state = AQServerState()
    assert state.engine.deployment_mode == 'single_station'
    assert state.engine.required_channels == ('pm25', 'pm10', 'temp_c', 'rh_percent')
    assert state.telemetry_snapshot()['pm25'] is None


def test_active_station_configuration_contains_only_installed_node():
    from pi.config import ACTIVE_STATIONS, DEPLOYMENT_MODE
    assert DEPLOYMENT_MODE == 'single_station'
    assert [station.id for station in ACTIVE_STATIONS] == ['STATION_01']


def test_demo_database_rows_never_become_live_after_production_restart(tmp_path):
    from pi.telemetry_store import validate_packet
    from pi.web_server import AQServerState

    database = tmp_path / 'demo-provenance.sqlite3'
    spoofed = validate_packet({
        'station_id': 'STATION_01', 'timestamp': int(time.time()),
        'pm25': 25., 'pm10': 35., 'temp_c': 24., 'rh_percent': 60.,
        'is_demo': True,
    })
    assert spoofed['is_demo'] is False

    demo = AQServerState(demo_mode=True, database_path=database)
    assert demo.telemetry_snapshot()['demo_mode'] is True
    assert all(row['is_demo'] is True for row in demo.store.rows(include_demo=True))
    demo.store.close()

    production = AQServerState(demo_mode=False, database_path=database)
    try:
        snapshot = production.telemetry_snapshot()
        forecast = json.loads(production.cached_forecast_bytes)
        assert snapshot['data_status'] == 'NO_DATA'
        assert snapshot['pm25'] is None
        assert snapshot['demo_mode'] is False
        assert production.store.rows() == []
        assert forecast['status'] != 'COMPLETED'
        assert forecast['demo_mode'] is False
    finally:
        production.store.close()


def test_single_station_round_trip_works_without_inventing_gases():
    from pi.web_server import AQServerState
    state = AQServerState(stale_after_s=7200)
    end = int(time.time()) // 3600 * 3600
    for hour in range(24):
        state.ingest_telemetry(dict(station_id='STATION_01',
            timestamp=end - (23-hour)*3600, pm25=42., pm10=56.7,
            temp_c=25., rh_percent=70., co2_ppm=None, gas_proxy=None,
            correction_mode='raw_degraded'))
    forecast = json.loads(state.cached_forecast_bytes)
    station_map = json.loads(state.cached_map_bytes)['web_map']
    assert forecast['status'] == 'COMPLETED'
    assert len(forecast['pm25_pred']) == 24
    assert forecast['method'] == 'single_station_gru_4ch'
    assert forecast['interval_status'] == 'EMPIRICAL_RESIDUAL_CALIBRATION'
    assert len(forecast['pm25_p10']) == len(forecast['pm25_p90']) == 24
    assert all(lo <= hi for lo, hi in zip(forecast['pm25_p10'], forecast['pm25_p90']))
    assert len(station_map['markers']) == station_map['active_stations_count'] == 1
    assert station_map['markers'][0]['id'] == 'STATION_01'
    assert state.telemetry_snapshot()['co2_ppm'] is None
    assert state.telemetry_snapshot()['measurement_quality'] == 'DEGRADED'


def test_temporal_detector_normal_variation_then_step_change():
    model = engine()
    clean = history()
    clean[:, 0, 0] += np.random.default_rng(42).normal(0, 2, 24)
    before = model.process_telemetry_frame(clean, np.array([44., 59., 25., 70.]))
    after = model.process_telemetry_frame(clean, np.array([260., 310., 25., 70.]))
    assert before['anomaly']['is_anomaly'] is False
    assert after['anomaly']['is_anomaly'] is True
    assert after['anomaly']['anomaly_score'] > before['anomaly']['anomaly_score'] * 2.5
    assert after['anomaly']['signature_class_name'] == 'Temporal PM change'
    assert after['anomaly']['cause_status'] == 'UNDETERMINED_SINGLE_STATION'


def test_same_clean_frame_has_no_random_or_spatial_seed_effect():
    first = engine().process_telemetry_frame(history(), history()[-1].ravel())
    np.random.seed(9999)
    second = engine().process_telemetry_frame(history(), history()[-1].ravel())
    assert first['forecast'] == second['forecast']
    assert first['anomaly'] == second['anomaly']


def test_scalar_and_one_station_matrix_agree():
    model = engine()
    vector = np.array([42., 56.7, 25., 70.], np.float32)
    a = model.process_telemetry_frame(history(), vector)
    b = model.process_telemetry_frame(history(), vector[None, :])
    assert a['forecast'] == b['forecast']
    assert a['anomaly'] == b['anomaly']


def test_neural_window_last_step_reconstructs_all_current_physical_channels():
    model = engine()
    hist = history()
    current = np.array([61., 88., 31., 42.], dtype=np.float32)
    times = np.arange(1704067200, 1704067200 + 24 * 3600, 3600, dtype=np.float64)
    captured = {}

    def capture_input(_module, inputs):
        normalized = inputs[0].detach().cpu().numpy()[0, -1, :4]
        captured["physical"] = normalized * (
            model.feat_max[:4] - model.feat_min[:4]) + model.feat_min[:4]

    handle = model.model.register_forward_pre_hook(capture_input)
    try:
        model._predict_neural(hist[:, 0, :4], current, times)
    finally:
        handle.remove()

    np.testing.assert_allclose(captured["physical"], current, atol=1e-5)


def test_single_station_atmospheric_simulator_step():
    from pi.config import STATIONS
    from pi.simulator import AtmosphericSimulator

    result = AtmosphericSimulator(stations=STATIONS[:1]).step(0.0)
    assert result['pm25_true'].shape == (1,)
    assert np.isfinite(result['pm25_true']).all()


def test_constant_target_metrics_only_score_exact_predictions_as_perfect():
    from pi.forecasting_engine import calculate_metrics

    assert calculate_metrics(np.full(4, 7.0), np.full(4, 7.0))['r2'] == 1.0
    assert calculate_metrics(np.full(4, 7.0), np.full(4, 8.0))['r2'] == 0.0


@pytest.mark.parametrize('bad', [None, np.ones(3), np.ones(48),
                                [42., np.nan, 25., 70.], [42., 56., 25., 101.]])
def test_invalid_or_multistation_current_rejected(bad):
    with pytest.raises(ValueError):
        engine().process_telemetry_frame(history(), bad)


def test_missing_hour_and_wrong_station_shape_rejected():
    model = engine()
    for invalid in (history()[:-1], np.repeat(history(), 8, axis=1)):
        with pytest.raises(ValueError):
            model.process_telemetry_frame(invalid, history()[-1].ravel())
    times = np.arange(24, dtype=float) * 3600
    times[12] += 1
    with pytest.raises(ValueError):
        model.process_telemetry_frame(history(), history()[-1].ravel(), history_timestamps=times)


def test_detector_exact_threshold_float32_nextafter():
    model = engine()
    # Constant history uses a floor of 5 ug/m3 and threshold 6 sigma.
    equal = model.process_telemetry_frame(history(), [72., 100., 25., 70.])
    above = model.process_telemetry_frame(history(),
        [np.nextafter(np.float32(72), np.float32(np.inf)), 100., 25., 70.])
    assert equal['anomaly']['is_anomaly'] is False
    assert above['anomaly']['is_anomaly'] is True


def test_gas_values_cannot_change_four_channel_algorithm():
    model = engine()
    four = model.process_telemetry_frame(history(), [42., 56.7, 25., 70.])
    six = model.process_telemetry_frame(
        np.concatenate([history(), np.full((24, 1, 2), 999.)], axis=2),
        [42., 56.7, 25., 70., 999., 999.])
    assert four['forecast'] == six['forecast']
    assert four['anomaly'] == six['anomaly']


def test_dashboard_discloses_single_station_and_neural_forecast():
    html = (Path(__file__).resolve().parents[1] / 'pi/web/index.html').read_text(encoding='utf8')
    assert 'id="forecastMethodStatus"' in html
    assert 'aria-describedby="forecastMethodStatus"' in html
    assert "data.method === 'single_station_gru_4ch'" in html
    assert 'GRU 4 kênh' in html
    assert 'chưa đo gió' in html
    assert 'Độ trễ AI TinyML: &lt; 5ms' not in html


def test_single_station_neural_missing_weights_fail_closed(tmp_path):
    from pi.single_station_engine import SingleStationEngine
    with pytest.raises(FileNotFoundError):
        SingleStationEngine(weights_path=tmp_path / 'missing.pt')


def test_single_station_neural_onnx_parity_and_no_surge_collapse():
    from pi.single_station_engine import SingleStationEngine
    pt_engine = SingleStationEngine(use_onnx=False)
    onnx_engine = SingleStationEngine(use_onnx=True)
    surge = np.column_stack([
        np.linspace(20.0, 180.0, 24),
        np.linspace(28.0, 235.0, 24),
        np.full(24, 24.0),
        np.full(24, 75.0),
    ]).astype(np.float32)[:, None, :]
    epochs = np.arange(1704067200, 1704067200 + 24 * 3600, 3600, dtype=np.float64)
    res_pt = pt_engine.process_telemetry_frame(surge, surge[-1, 0], history_timestamps=epochs)
    res_onnx = onnx_engine.process_telemetry_frame(surge, surge[-1, 0], history_timestamps=epochs)
    np.testing.assert_allclose(res_pt['forecast']['pm25_pred'], res_onnx['forecast']['pm25_pred'], atol=1e-4)
    assert 140.0 <= res_pt['forecast']['pm25_pred'][0] <= 220.0


def test_single_station_stale_calibration_disables_intervals(tmp_path):
    from pi.single_station_engine import SingleStationEngine
    bad_calib = tmp_path / 'bad_calib.json'
    bad_calib.write_text(json.dumps({'interval_calibration': {'model_sha256': '0' * 64}}), encoding='utf-8')
    eng = SingleStationEngine(calibration_path=bad_calib)
    res = eng.process_telemetry_frame(history(), history()[-1].ravel())
    assert res['forecast']['interval_status'] == 'UNAVAILABLE_CALIBRATION'
    assert res['forecast']['pm25_p10'] == res['forecast']['pm25_p90'] == []
