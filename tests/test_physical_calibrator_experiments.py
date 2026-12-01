"""Four-channel input and time separation contracts for optional new algorithms."""
import csv
from datetime import datetime, timedelta

import numpy as np
import pytest

from mlops.scripts import compare_physical_calibrators as study


def source(path, *, future_target=5.):
    origin = datetime(2024, 1, 1)
    with path.open('w', newline='', encoding='utf8') as handle:
        writer = csv.writer(handle)
        writer.writerow(['date2', 'conc', 'pm2.5_cf_1_a', 'pm2.5_cf_1_b', 'humidity_a', 'temp_Celsius'])
        for hour in range(400):
            writer.writerow([(origin+timedelta(hours=hour)).isoformat(),
                5 if hour < 301 else future_target, 10, 12, 70, 25])


def test_physical_features_scalar_batch_dtype_and_proxy_independence():
    raw = np.array([42., 2., .7, 25., 70., 20., 420., 100.], np.float32)
    actual = study.physical_features(raw)
    np.testing.assert_array_equal(actual, study.physical_features(raw[None, :])[0])
    assert actual.dtype == np.float32
    raw[[2, 5, 6, 7]] = np.nan
    np.testing.assert_array_equal(study.physical_features(raw), actual)


@pytest.mark.parametrize('invalid', [None, np.ones(4), np.ones((2, 4)),
    [42., 2., .7, 25., np.inf, 20., 420., 100.],
    [42., 2., .7, 25., -1., 20., 420., 100.]])
def test_invalid_physical_features_fail_explicitly(invalid):
    with pytest.raises(ValueError):
        study.physical_features(invalid)


def test_humidity_at_and_above_upper_bound():
    raw = np.array([42, 2, .7, 25, 100, 20, 420, 100], np.float32)
    assert study.physical_features(raw)[3] == 100
    raw[4] = np.nextafter(np.float32(100), np.float32(np.inf))
    with pytest.raises(ValueError, match='physical'):
        study.physical_features(raw)


def test_source_time_gap_and_future_labels_cannot_change_fit(tmp_path):
    before, changed = tmp_path/'before.csv', tmp_path/'changed.csv'
    source(before)
    source(changed, future_target=999.)
    a, b = study.prepare_source_folds(before), study.prepare_source_folds(changed)
    for first, second in zip(a[:3], b[:3]):
        np.testing.assert_array_equal(first, second)
    assert a[0].shape[1] == 4
    assert a[0].dtype == a[1].dtype == np.float32
    assert datetime.fromisoformat(a[3]['selection_start'])-datetime.fromisoformat(a[3]['fit_end']) > timedelta(hours=48)
    np.testing.assert_array_equal(a[0][0], [11, 2, 25, 70])


@pytest.mark.parametrize('gap', [0, 47.99, np.nan, np.inf, True])
def test_unsafe_elapsed_gap_is_rejected(tmp_path, gap):
    with pytest.raises(ValueError, match='gap'):
        study.prepare_source_folds(tmp_path/'unused.csv', gap_hours=gap)


def test_malformed_source_does_not_get_silently_dropped(tmp_path):
    path = tmp_path/'bad.csv'
    path.write_text('date2,conc\nnot-a-date,NaN\n', encoding='utf8')
    with pytest.raises(ValueError, match='Malformed'):
        study.prepare_source_folds(path)


@pytest.mark.parametrize('folder', ['esp/include', 'mlops/models', 'mlops/data', 'pi'])
def test_research_algorithms_cannot_write_active_deployment(folder):
    with pytest.raises(ValueError, match='separate'):
        study.run('not-read.csv', study.ROOT/folder/'forbidden-experiment')
