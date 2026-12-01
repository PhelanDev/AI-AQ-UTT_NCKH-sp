"""Numerical and publication contracts; no optimization or active-model writes."""
import ast
import inspect

import numpy as np
import pytest

from mlops.scripts import train_and_quantize_standard_mlp_lite as lite
from mlops.scripts import train_central_autoencoder as ae


def test_domain_loss_gives_equal_relative_error_equal_influence():
    # Equal relative squared errors must not favor the large-PM/large domain.
    ref = np.array([10, 30] * 8 + [1, 3], np.float32)
    domains = np.array([False] * 16 + [True] * 2)
    pm_weight, c_weight = lite.domain_loss_weights(ref, domains)
    assert pm_weight.dtype == c_weight.dtype == np.float32
    error = np.where(domains, 1., 10.)
    np.testing.assert_allclose((pm_weight * error**2)[~domains].sum(),
                               (pm_weight * error**2)[domains].sum(), rtol=1e-6)
    np.testing.assert_allclose(c_weight[~domains].sum(), c_weight[domains].sum())


def test_domain_weights_column_and_flat_targets_agree():
    y = np.array([1, 3, 20, 40], np.float32)
    domain = np.array([True, True, False, False])
    for a, b in zip(lite.domain_loss_weights(y, domain),
                    lite.domain_loss_weights(y[:, None], domain)):
        np.testing.assert_array_equal(a, b)


@pytest.mark.parametrize('targets,domains', [
    ([1, np.nan, 2, 3], [True, True, False, False]),
    ([1, np.inf, 2, 3], [True, True, False, False]),
    ([1, 2, 3], [True, False]),
    ([1, 2], [True, True]),
    ([1, 2, 3, 4], [0, 0, 1, 1]),
    (None, [True, False]),
])
def test_domain_weights_reject_invalid_targets_or_domains(targets, domains):
    with pytest.raises(ValueError, match='target|domain'):
        lite.domain_loss_weights(targets, domains)


def test_constant_targets_have_finite_nonzero_loss_weights():
    weights, _ = lite.domain_loss_weights(np.ones(6, np.float32),
                                         np.array([False]*4 + [True]*2))
    assert np.isfinite(weights).all() and np.all(weights > 0)


def test_checkpoint_score_protects_the_worst_domain_and_wet_subset():
    assert lite.validation_checkpoint_score({'r2': .95}, {'r2': .4}, {'r2': .8}) == .4
    assert lite.validation_checkpoint_score({'r2': .9}, {'r2': .85}, {'r2': .3}) == .3
    with pytest.raises(ValueError, match='finite'):
        lite.validation_checkpoint_score({'r2': np.nan}, {'r2': .8})


def test_selected_checkpoint_is_restored_before_test_without_a_second_fit():
    tree = ast.parse(inspect.getsource(lite.main))
    test_load = next(node.lineno for node in ast.walk(tree) if isinstance(node, ast.Call)
                     and isinstance(node.func, ast.Name) and node.func.id == 'load_dataset'
                     and any(isinstance(arg, ast.Name) and arg.id == 'test_csv' for arg in node.args))
    restores = [node.lineno for node in ast.walk(tree) if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute) and node.func.attr == 'load_state_dict']
    assert restores and max(restores) < test_load
    assert not any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                   and node.func.id == 'fit_epochs' for node in ast.walk(tree))
    source = inspect.getsource(lite.main)
    assert 'x_min = validation_min' in source and 'x_max = validation_max' in source


def varied_stations(count=80, stations=3):
    rng = np.random.default_rng(2026)
    return rng.uniform(1, 100, (count, stations, 6)).astype(np.float32)


def test_station_diagnostics_find_copied_groups_and_keep_svd_diagnostic_only():
    data = varied_stations(stations=4)
    data[:, 2] = data[:, 0]
    report = ae.multistation_data_quality(data)
    assert report['distinct_station_series_count'] == 3
    assert report['duplicate_station_groups'] == [['STATION_01', 'STATION_03']]
    assert report['checks']['distinct_station_series'] is False
    assert report['spectral_diagnostic']['used_as_independence_gate'] is False
    with pytest.raises(ValueError, match='distinct|duplicate|independen'):
        ae.require_multistation_quality(report, required_stations=4)


def test_station_diagnostics_detect_affine_copies_even_without_exact_duplicates():
    data = varied_stations(stations=3)
    data[:, 2] = data[:, 0] * np.float32(1.5) + np.arange(6, dtype=np.float32)
    report = ae.multistation_data_quality(data)
    assert not report['duplicate_station_groups']
    assert ['STATION_01', 'STATION_03'] in report['affine_station_groups']
    assert report['checks']['no_affine_station_copies'] is False


def test_one_float32_ulp_cannot_disguise_a_copied_station_as_independent():
    data = varied_stations(stations=3)
    data[:, 2] = np.nextafter(data[:, 0], np.float32(np.inf))
    report = ae.multistation_data_quality(data)
    assert report['duplicate_station_groups'] == []
    assert ['STATION_01', 'STATION_03'] in report['affine_station_groups']
    with pytest.raises(ValueError, match='affine'):
        ae.require_multistation_quality(report, required_stations=3)


@pytest.mark.parametrize('required', [2, 4, True, None])
def test_independent_station_count_is_an_exact_contract(required):
    report = ae.multistation_data_quality(varied_stations(stations=3))
    with pytest.raises(ValueError, match='requirement'):
        ae.require_multistation_quality(report, required_stations=required)


def test_shared_weather_does_not_make_distinct_pm_stations_into_copies():
    data = varied_stations(stations=3)
    data[:, :, 2:4] = data[:, :1, 2:4]
    report = ae.multistation_data_quality(data)
    assert report['checks']['distinct_station_series'] is True
    assert report['checks']['no_affine_station_copies'] is True
    ae.require_multistation_quality(report, required_stations=3)


def test_station_flattened_and_grouped_contract_matches_and_does_not_mutate():
    data = varied_stations(stations=8)
    before = data.copy()
    assert ae.multistation_data_quality(data) == ae.multistation_data_quality(data.reshape(80, 48))
    np.testing.assert_array_equal(data, before)


@pytest.mark.parametrize('bad', [None, np.ones(48), np.ones((1, 48)), np.empty((0, 48)),
                                np.ones((10, 47)), np.full((10, 48), np.nan),
                                np.full((10, 48), np.inf)])
def test_station_quality_rejects_invalid_shapes_or_nonfinite_data(bad):
    with pytest.raises(ValueError, match='shape|finite|frames'):
        ae.multistation_data_quality(bad)


def test_station_quality_is_invariant_to_row_order_and_seed():
    data = varied_stations(stations=3)
    data[:, 2] = data[:, 0]
    original = ae.multistation_data_quality(data)
    reverse = ae.multistation_data_quality(data[::-1])
    for key in ('duplicate_station_groups', 'affine_station_groups', 'checks'):
        assert original[key] == reverse[key]


def test_retraining_rejects_duplicate_sources_before_optimizer_or_writes(tmp_path, monkeypatch):
    from mlops.scripts import retrain_verified_models as retrain
    data = varied_stations(count=100, stations=8)
    data[:, 2] = data[:, 0]
    lo, hi = data.min(axis=0).ravel(), data.max(axis=0).ravel()
    quality = ae.multistation_data_quality(data)
    normalized = (data.reshape(100, 48) - lo) / (hi - lo)
    prepared = (normalized, normalized[:5], lo, hi,
                {'dataset_quality': quality}, data[:5].reshape(5, 48))
    monkeypatch.setattr(ae, 'prepare_48d_multistation_dataset', lambda **kwargs: prepared)
    monkeypatch.setattr(ae, 'train_autoencoder',
                        lambda **kwargs: pytest.fail('optimizer started on duplicate sources'))
    result = retrain.run_m3(tmp_path)
    assert result['published'] is False and result['release_decision'] == 'rejected'
    assert result['data_provenance']['dataset_quality']['duplicate_station_groups'] == quality['duplicate_station_groups']
    assert not list(tmp_path.iterdir())


def test_m3_recomputes_quality_instead_of_trusting_forged_metadata(tmp_path, monkeypatch):
    from mlops.scripts import retrain_verified_models as retrain
    data = varied_stations(count=100, stations=8)
    fake_quality = ae.multistation_data_quality(data)
    data[:, 2] = data[:, 0]
    lo, hi = data.min(axis=0).ravel(), data.max(axis=0).ravel()
    normalized = (data.reshape(100, 48) - lo) / (hi - lo)
    prepared = (normalized, normalized[:5], lo, hi,
                {'dataset_quality': fake_quality}, normalized[:5])
    monkeypatch.setattr(ae, 'prepare_48d_multistation_dataset', lambda **kwargs: prepared)
    monkeypatch.setattr(ae, 'train_autoencoder', lambda **kwargs: pytest.fail('forged metadata bypassed check'))
    assert retrain.run_m3(tmp_path)['published'] is False


def test_legacy_autoencoder_trainer_cannot_overwrite_models_from_duplicate_sources(tmp_path, monkeypatch):
    data = varied_stations(count=100, stations=8)
    data[:, 2] = data[:, 0]
    lo, hi = data.min(axis=0).ravel(), data.max(axis=0).ravel()
    normalized = (data.reshape(100, 48) - lo) / (hi - lo)
    prepared = (normalized, normalized[:5], lo, hi, {})
    monkeypatch.setattr(ae.torch, 'save', lambda *args, **kwargs: pytest.fail('write occurred before data check'))
    with pytest.raises(ValueError, match='duplicate|independent|Independent'):
        ae.train_autoencoder(prepared_data=prepared, save_pt=str(tmp_path / 'weights.pt'),
                             save_onnx=str(tmp_path / 'weights.onnx'), save_params=str(tmp_path / 'params.json'))
    assert not list(tmp_path.iterdir())


def test_inventory_discloses_current_m3_data_readiness_without_changing_receipt():
    from mlops.scripts import artifact_release as release
    report = release.central_artifact_report(release.ROOT)['M3_Autoencoder_Pi5']
    current = report['current_training_data_check']
    quality = current['quality']
    assert current['eight_distinct_series_requirement_met'] == (quality['station_count'] == 8 and quality['passed'])
    assert 'insufficient' in current['field_measurement_provenance']
    assert report['checkpoint_onnx_parity']['passed'] is True
