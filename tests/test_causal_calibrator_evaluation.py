"""Freeze, source-join and no-publication contracts for causal experiments."""
import csv
from datetime import datetime, timedelta
import json
import random
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from mlops.scripts import evaluate_causal_calibrator as study
from mlops.scripts.causal_calibration import CausalFeatures


@pytest.mark.parametrize('folder', ['esp/include', 'pi', 'mlops/models', 'mlops/data'])
def test_evaluation_cannot_write_active_paths(folder):
    with pytest.raises(ValueError, match='separate'):
        study.evaluate('not-read.json', 'not-read.csv', 'not-read.csv', study.ROOT/folder/'candidate')


@pytest.mark.parametrize('tail', [0, -1, True, 1.5, None])
def test_invalid_historical_tail_is_rejected_before_opening_data(tail):
    with pytest.raises(ValueError, match='tail'):
        study.historical_lineage('not-read.csv', 'not-read.csv', tail_size=tail)


def test_exact_source_join_preserves_sampling_order_and_rejects_drift(tmp_path):
    source, fused = tmp_path/'source.csv', tmp_path/'fused.csv'
    origin = datetime(2024, 1, 1)
    rows = []
    with source.open('w', newline='', encoding='utf8') as handle:
        writer = csv.writer(handle)
        writer.writerow(['date2', 'conc', 'pm2.5_cf_1_a', 'pm2.5_cf_1_b', 'humidity_a', 'temp_Celsius'])
        for i in range(400):
            row = [(origin+timedelta(hours=i)).isoformat(), 5+i*.01, 10+i, 12+i, 70, 25]
            rows.append(row)
            writer.writerow(row)
    rng = random.Random(42)
    rng.sample(rows[:301], 301)
    selected = rng.sample(list(enumerate(rows))[349:], 4)
    with fused.open('w', newline='', encoding='utf8') as handle:
        writer = csv.writer(handle)
        writer.writerow(['pm_avg', 'diff_pm', 'temp', 'rh', 'ref_pm25'])
        writer.writerows([[11+i, 2, 25, 70, round(r[1], 2)] for i,r in selected])
    assert list(study.historical_lineage(fused, source, tail_size=4).values()) == [i for i,r in selected]
    fused.write_text(fused.read_text().replace(',2,25,', ',3,25,', 1), encoding='utf8')
    with pytest.raises(ValueError, match='mismatch'):
        study.historical_lineage(fused, source, tail_size=4)


def recipe_files(tmp_path):
    source, model = tmp_path/'source.csv', tmp_path/'model.joblib'
    source.write_text('frozen-source', encoding='utf8')
    model.write_bytes(b'frozen-model')
    encoder = study.ROOT/'mlops/scripts/causal_calibration.py'
    recipe = dict(schema_version=1, published=False,
        provenance={'source_sha256': study.digest(source)},
        feature_encoder={'path': str(encoder), 'sha256': study.digest(encoder)},
        baseline_weights=[.5, -.1, 0., 2.],
        history_policy={'windows': [2., 6., 24.], 'max_gap_hours': 24.,
                        'duplicate_temperature_tolerance': .001},
        components=[{'path': str(model), 'sha256': study.digest(model),
                     'family': 'forest', 'weight': 1.}])
    path = tmp_path/'recipe.json'
    path.write_text(json.dumps(recipe), encoding='utf8')
    return path, source, model, recipe


def test_freeze_hashes_verified_before_loading_models(tmp_path):
    path, source, model, recipe = recipe_files(tmp_path)
    assert study.load_recipe(path, source) == recipe
    model.write_bytes(b'changed-model')
    with pytest.raises(ValueError, match='Model hash'):
        study.load_recipe(path, source)
    source.write_text('changed-source', encoding='utf8')
    with pytest.raises(ValueError, match='source hash'):
        study.load_recipe(path, source)


@pytest.mark.parametrize('weight', [True, '1', -1, np.nan, np.inf, .8])
def test_invalid_or_nonconvex_ensemble_is_rejected(tmp_path, weight):
    path, source, _, recipe = recipe_files(tmp_path)
    recipe['components'][0]['weight'] = weight
    path.write_text(json.dumps(recipe), encoding='utf8')
    with pytest.raises(ValueError):
        study.load_recipe(path, source)


def test_window_metadata_cannot_reinterpret_trained_features(tmp_path):
    path, source, _, recipe = recipe_files(tmp_path)
    recipe['history_policy']['windows'] = [1., 3., 12.]
    path.write_text(json.dumps(recipe), encoding='utf8')
    with pytest.raises(ValueError, match='history'):
        study.load_recipe(path, source)


def test_predict_preserves_affine_baseline_and_ensemble_contract(monkeypatch):
    class LinearPredictor:
        def __init__(self, scale):
            self.scale = scale
        def predict(self, inputs):
            return inputs[:, 0]*self.scale
    def load(path):
        return LinearPredictor(.25) if path.name == 'forest' else {'model': LinearPredictor(.1)}
    monkeypatch.setitem(sys.modules, 'joblib', SimpleNamespace(load=load))
    physical = np.array([[20, 1, 25, 70], [30, 2, 26, 75]], np.float32)
    state = CausalFeatures()
    causal = np.stack([state.update(row, i) for i,row in enumerate(physical)])
    recipe = dict(baseline_weights=[.5, -.1, 0., 2.], components=[
        {'path': 'forest', 'family': 'forest', 'weight': .5},
        {'path': 'causal', 'family': 'causal', 'weight': .5}])
    actual = study.predict(recipe, physical, causal)
    expected = .5*physical[:, 0]*.25+.5*(physical[:, 0]*.6-.1*physical[:, 3]+2)
    np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-6)
    for index in range(len(physical)):
        np.testing.assert_array_equal(actual[index:index+1],
            study.predict(recipe, physical[index:index+1], causal[index:index+1]))
    causal[0, 0] = 999
    with pytest.raises(ValueError, match='match'):
        study.predict(recipe, physical, causal)
