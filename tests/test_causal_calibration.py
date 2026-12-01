"""Contracts for causal calibration features and unchanged quality thresholds."""
import csv

import numpy as np
import pytest

from mlops.scripts.causal_calibration import (
    CausalFeatures, acceptance_checks, read_causal_source, residual_features,
    transform_stream,
)


def test_first_reading_and_single_row_batch_are_identical_float32():
    value = np.array([20., 2., 25., 70.], np.float32)
    scalar = CausalFeatures().update(value, 0.)
    batch = transform_stream(value[None, :], np.array([0.]))
    assert scalar.dtype == batch.dtype == np.float32
    assert scalar.shape == (19,)
    np.testing.assert_array_equal(scalar, batch[0])
    np.testing.assert_array_equal(scalar[:4], value)
    np.testing.assert_array_equal(scalar[4:16], np.tile(value, 3))
    np.testing.assert_array_equal(scalar[-3:], 0.)


def test_stream_batch_and_online_state_round_trip():
    values = np.array([[20, 1, 25, 70], [30, 2, 24, 75], [40, 3, 23, 80]], np.float32)
    hours = np.array([0., 1., 3.])
    state = CausalFeatures()
    actual = np.stack([state.update(v, t) for v, t in zip(values, hours)])
    np.testing.assert_array_equal(actual, transform_stream(values, hours))
    expected = 20+(1-np.exp(-.5))*10
    assert actual[1, 4] == np.float32(expected)


def test_future_inputs_do_not_change_past_features():
    values = np.array([[20, 1, 25, 70], [30, 2, 24, 75], [40, 3, 23, 80]], np.float32)
    first = transform_stream(values, [0., 1., 2.])
    values[-1] = [900, 100, 120, 100]
    np.testing.assert_array_equal(first[:-1], transform_stream(values, [0., 1., 2.])[:-1])


def test_exact_gap_keeps_history_nextafter_resets():
    state = CausalFeatures()
    state.update([10, 1, 25, 70], 0.)
    at = state.update([30, 2, 26, 80], np.float64(24))
    assert at[12] < 30
    state.reset()
    state.update([10, 1, 25, 70], 0.)
    above = state.update([30, 2, 26, 80], np.nextafter(np.float64(24), np.inf))
    assert above[12] == 30
    assert above[-1] == 0


def test_duplicate_timestamp_does_not_apply_ewma_twice():
    state = CausalFeatures()
    state.update([10, 1, 25, 70], 0.)
    value = [30, 2, 26, 80]
    once = state.update(value, 1.)
    np.testing.assert_array_equal(once, state.update(value, 1.))
    with pytest.raises(ValueError, match='timestamp'):
        state.update([31, 2, 26, 80], 1.)
    np.testing.assert_array_equal(once, state.update(value, 1.))


def test_explicit_temperature_precision_tolerance_never_updates_history_twice():
    state = CausalFeatures(duplicate_temperature_tolerance=.001)
    state.update([10, 1, 0, 70], 0.)
    actual = state.update([10, 1, .001, 70], 0.)
    assert actual[2] == np.float32(.001)
    assert actual[6] == 0  # The original timestamp's EWMA remains unchanged.
    with pytest.raises(ValueError, match='timestamp'):
        state.update([10, 1, np.nextafter(.001, np.inf), 70], 0.)
    with pytest.raises(ValueError, match='timestamp'):
        state.update([10.001, 1, 0, 70], 0.)


def test_source_duplicate_temperature_tolerance_is_explicit(tmp_path):
    path = tmp_path/'source.csv'
    write_source(path)
    with path.open('a', encoding='utf8') as handle:
        handle.write('2024-01-01,a,5,10,12,70,25.0005\n')
    with pytest.raises(ValueError, match='timestamp'):
        read_causal_source(path)
    actual = read_causal_source(path, duplicate_temperature_tolerance=.001)
    assert actual['tolerated_temperature_duplicates'] == 1
    assert actual['features'][2, 2] == np.float32(25.0005)
    assert actual['features'][2, 6] == 25


@pytest.mark.parametrize('tolerance', [-1., .011, np.nan, np.inf, True, None])
def test_invalid_duplicate_temperature_tolerance_is_rejected(tolerance):
    with pytest.raises(ValueError, match='tolerance'):
        CausalFeatures(duplicate_temperature_tolerance=tolerance)


@pytest.mark.parametrize('windows', [(1.,), (1., 3., 8., 12.)])
def test_non_default_window_count_controls_output_shape(windows):
    state = CausalFeatures(windows=windows)
    result = state.update([20, 1, 25, 70], 0.)
    assert state.feature_count == 4+5*len(windows) == len(result)
    np.testing.assert_array_equal(result, transform_stream([[20, 1, 25, 70]], [0.], windows=windows)[0])


@pytest.mark.parametrize('value', [None, [1, 2], [1, 2, 3, 4, 5], [[1, 2, 3, 4]],
    [np.nan, 1, 25, 70], [10, np.inf, 25, 70], [-1, 1, 25, 70],
    [10, -1, 25, 70], [10, 1, -41, 70], [10, 1, 25, 101]])
def test_invalid_physical_inputs_fail_without_poisoning_state(value):
    state = CausalFeatures()
    original = state.update([20, 1, 25, 70], 0.)
    with pytest.raises(ValueError):
        state.update(value, 1.)
    np.testing.assert_array_equal(original, state.update([20, 1, 25, 70], 0.))


@pytest.mark.parametrize('hour', [None, np.nan, np.inf, -1., True, [1.]])
def test_invalid_or_reversed_time_is_rejected(hour):
    state = CausalFeatures()
    state.update([20, 1, 25, 70], 0.)
    with pytest.raises(ValueError):
        state.update([30, 2, 25, 70], hour)


@pytest.mark.parametrize('windows', [(), (0.,), (-1.,), (np.nan,), (np.inf,), (True,), (2., 2.)])
def test_invalid_windows_are_rejected(windows):
    with pytest.raises(ValueError):
        CausalFeatures(windows=windows)


@pytest.mark.parametrize('values,hours', [([[1, 2, 3, 4]], []),
    ([1, 2, 3, 4], [0.]), ([[1, 2, 3, 4]], [[0.]]), (None, None),
    ([[1, 2, 3, 4]], [True])])
def test_batch_shape_contract(values, hours):
    with pytest.raises(ValueError):
        transform_stream(values, hours)


def test_residual_feature_shapes_and_values():
    value = np.array([20., 2., 25., 70.], np.float32)
    single = residual_features(value)
    assert single.shape == (9,) and single.dtype == np.float32
    np.testing.assert_array_equal(single, residual_features(value[None, :])[0])
    assert single[5] == np.float32(2/21)


def test_residual_arithmetic_matches_float32_training_arrays():
    data = np.array([[123.45, 7.65, 22.31, 98.51], [1.01, .53, -10.54, 6.02]], np.float32)
    pm, diff, temp, rh = data.T
    expected = np.column_stack([data, np.log1p(pm), diff/(pm+1), pm*rh/100,
        pm*rh/np.maximum(100-rh, 1), pm*temp/30]).astype(np.float32)
    np.testing.assert_array_equal(residual_features(data), expected)


def test_quality_thresholds_use_unrounded_metrics_and_all_domains():
    metrics = {'overall': {'r2': .8}, 'epa': {'r2': .795, 'mae': 3.}, 'wet': {'r2': .8}}
    assert all(acceptance_checks(metrics).values())
    for domain, key, boundary, direction in [('overall', 'r2', .8, -np.inf),
            ('epa', 'r2', .795, -np.inf), ('epa', 'mae', 3., np.inf), ('wet', 'r2', .8, -np.inf)]:
        changed = {k:dict(v) for k,v in metrics.items()}
        changed[domain][key] = np.nextafter(np.float64(boundary), direction)
        assert not all(acceptance_checks(changed).values())
    metrics['epa']['r2'] = np.nan
    with pytest.raises(ValueError):
        acceptance_checks(metrics)


@pytest.mark.parametrize('invalid', [None, True, '0.9', np.nan, np.inf])
def test_malformed_quality_metrics_are_not_accepted(invalid):
    with pytest.raises(ValueError):
        acceptance_checks({'overall': {'r2': .9}, 'epa': {'r2': invalid, 'mae': 1.},
                           'wet': {'r2': .9}})


def write_source(path, *, future_pm=30, targets=('5', '6', '7')):
    with path.open('w', newline='', encoding='utf8') as handle:
        writer = csv.writer(handle)
        writer.writerow(['date2', 'sensor_index', 'conc', 'pm2.5_cf_1_a', 'pm2.5_cf_1_b',
                         'humidity_a', 'temp_Celsius'])
        writer.writerows([
            ['2024-01-01', 'a', targets[0], 10, 12, 70, 25],
            ['2024-01-01', 'b', targets[1], 100, 102, 70, 25],
            ['2024-01-01 01:00', 'a', targets[2], future_pm, future_pm+2, 75, 26]])


def test_source_replay_never_reads_target_or_mixes_station_state(tmp_path):
    path = tmp_path/'source.csv'
    write_source(path)
    actual = read_causal_source(path)
    write_source(path, targets=('NOT-A-NUMBER', 'NaN', '9999'))
    changed = read_causal_source(path)
    np.testing.assert_array_equal(actual['features'], changed['features'])
    assert actual['source_row_indices'].tolist() == [0, 1, 2]
    assert actual['features'][1, 4] == 101
    assert actual['features'][2, 4] < 31
    write_source(path, future_pm=900)
    np.testing.assert_array_equal(actual['features'][:2], read_causal_source(path)['features'][:2])


def test_malformed_source_and_missing_stream_identity_fail(tmp_path):
    path = tmp_path/'bad.csv'
    path.write_text('date2,sensor_index,pm2.5_cf_1_a,pm2.5_cf_1_b,humidity_a,temp_Celsius\nbad,a,1,2,70,25\n', encoding='utf8')
    with pytest.raises(ValueError):
        read_causal_source(path)
