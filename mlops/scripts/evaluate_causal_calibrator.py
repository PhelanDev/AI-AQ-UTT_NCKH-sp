"""Evaluate a frozen physical/causal ensemble without publishing any model.

Historical test use is explicit. Hashes bind models, raw source and the feature
encoder before labels are opened. The simulation CSV has no stream identities:
each simulation row is evaluated as a cold start, with no invented history.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import random
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mlops.scripts.causal_calibration import (
    CausalFeatures, acceptance_checks, read_causal_source, residual_features,
)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_recipe(path, source):
    recipe = json.loads(Path(path).read_text(encoding='utf8'))
    if recipe.get('schema_version') != 1 or recipe.get('published') is not False:
        raise ValueError('Expected a frozen, non-published experimental recipe')
    if digest(source) != recipe['provenance']['source_sha256']:
        raise ValueError('Physical source hash changed after model selection')
    encoder = recipe['feature_encoder']
    if (ROOT/encoder['path']).resolve() != Path(__file__).with_name('causal_calibration.py').resolve():
        raise ValueError('Unexpected physical feature encoder')
    if digest(ROOT/encoder['path']) != encoder['sha256']:
        raise ValueError('Feature encoder hash changed after model selection')
    policy = recipe.get('history_policy', {})
    if policy.get('windows') != [2., 6., 24.] or policy.get('max_gap_hours') != 24.:
        raise ValueError('Unsupported history windows or gap for schema 1')
    CausalFeatures(duplicate_temperature_tolerance=policy.get('duplicate_temperature_tolerance', 0.))
    components = recipe.get('components')
    if not isinstance(components, list) or not components:
        raise ValueError('Expected frozen ensemble components')
    weights = []
    for component in components:
        weight = component['weight']
        if (isinstance(weight, bool) or not isinstance(weight, (int, float))
                or not np.isfinite(weight) or weight < 0
                or component['family'] not in ('forest', 'static', 'causal')):
            raise ValueError('Invalid frozen ensemble weights or family')
        if digest(ROOT/component['path']) != component['sha256']:
            raise ValueError('Model hash changed after model selection')
        weights.append(weight)
    baseline = np.asarray(recipe.get('baseline_weights'), np.float64)
    if abs(sum(weights)-1) > 1e-8 or baseline.shape != (4,) or not np.isfinite(baseline).all():
        raise ValueError('Expected a convex ensemble and finite affine baseline')
    return recipe


def historical_lineage(fused_csv, source_csv, *, tail_size=3000):
    """Exact legacy sampling and numeric equality, never nearest-neighbor joins."""
    if type(tail_size) is not int or tail_size < 1:
        raise ValueError('Historical tail size must be a positive integer')
    source = []
    with Path(source_csv).open(encoding='utf-8-sig', newline='') as handle:
        for index, row in enumerate(csv.DictReader(handle)):
            ref, a, b, rh, temp = [float(row[k]) for k in
                ('conc', 'pm2.5_cf_1_a', 'pm2.5_cf_1_b', 'humidity_a', 'temp_Celsius')]
            if np.isfinite([ref, a, b, rh, temp]).all() and ref > .5 and min(a, b) > .5 and rh > 5:
                source.append((datetime.fromisoformat(row['date2']), index,
                    (round((a+b)/2, 2), round(abs(a-b), 2), temp, rh, round(ref, 2))))
    source.sort(key=lambda row: row[0])
    if not source:
        raise ValueError('No eligible source rows for historical lineage')
    cutoff = source[int(.75*len(source))][0]
    train = [r for r in source if r[0] <= cutoff]
    test = [r for r in source if r[0] > cutoff+timedelta(hours=48)]
    rng = random.Random(42)
    rng.sample(train, min(15000, len(train)))
    sample = rng.sample(test, min(tail_size, len(test)))
    with Path(fused_csv).open(encoding='utf-8-sig', newline='') as handle:
        fused = list(csv.DictReader(handle))
    if len(sample) != tail_size or len(fused) < tail_size:
        raise ValueError('Require the complete historical EPA test tail')
    lineage = {}
    for offset, (actual, expected) in enumerate(zip(fused[-tail_size:], sample)):
        numeric = tuple(float(actual[k]) for k in ('pm_avg', 'diff_pm', 'temp', 'rh', 'ref_pm25'))
        if numeric != expected[2]:
            raise ValueError(f'Historical source lineage mismatch at test row {offset}')
        lineage[len(fused)-tail_size+offset] = expected[1]
    return lineage


def predict(recipe, physical, causal):
    import joblib
    physical = np.asarray(physical, np.float32)
    causal = np.asarray(causal, np.float32)
    static = residual_features(physical)
    if (physical.ndim != 2 or causal.shape != (len(physical), 19)
            or not np.isfinite(causal).all()
            or not np.allclose(causal[:, :4], physical, rtol=0, atol=1e-4)):
        raise ValueError('Causal feature matrix must match the current physical readings')
    pm, _, temp, rh = physical.T
    base = np.column_stack([pm, rh, temp, np.ones(len(physical))]) @ recipe['baseline_weights']
    prediction = np.zeros(len(physical), np.float64)
    for component in recipe['components']:
        if component['weight'] == 0:
            continue
        saved = joblib.load(ROOT/component['path'])
        if component['family'] == 'forest':
            output = saved.predict(physical)
        else:
            model_input = static if component['family'] == 'static' else causal
            output = base+saved['model'].predict(model_input)
        if np.asarray(output).shape != prediction.shape or not np.isfinite(output).all():
            raise ValueError('Malformed model output')
        prediction += component['weight']*np.maximum(0, output)
    return prediction


def evaluate(manifest, source, historical_test, output):
    output = Path(output).resolve()
    if any(output.is_relative_to(ROOT/p) for p in ('esp', 'pi', 'mlops/models', 'mlops/data')):
        raise ValueError('Evaluation output must be separate from active deployment and data')
    recipe = load_recipe(manifest, source)  # All frozen artifacts checked before test labels.
    output.mkdir(parents=True, exist_ok=False)
    from mlops.scripts.train_and_quantize_standard_mlp_lite import load_dataset, regression_metrics
    lineage = historical_lineage(historical_test, source)
    raw, _, targets, epa, indices = load_dataset(historical_test, domain_tail=3000,
        return_domains=True, return_row_indices=True)
    physical = raw[:, [0, 1, 3, 4]]
    # The shuffled simulation benchmark has no valid history. Reset every row.
    cold = np.stack([CausalFeatures().update(row, 0.) for row in physical])
    replay = read_causal_source(source, duplicate_temperature_tolerance=
                                recipe['history_policy'].get('duplicate_temperature_tolerance', 0.))
    locations = {int(k): i for i, k in enumerate(replay['source_row_indices'])}
    causal = cold.copy()
    for position in np.flatnonzero(epa):
        source_index = lineage[int(indices[position])]
        causal[position] = replay['features'][locations[source_index]]
    prediction = predict(recipe, physical, causal)
    masks = dict(overall=np.ones(len(raw), bool), epa=epa, wet=raw[:, 4] > 75, simulation=~epa)
    domains = {name: dict(samples=int(mask.sum()), **regression_metrics(targets[mask, 0], prediction[mask]))
               for name, mask in masks.items()}
    checks = acceptance_checks(domains)
    report = dict(schema_version=1, manifest_sha256=digest(manifest),
        source_sha256=digest(source), historical_test_sha256=digest(historical_test),
        selection_metrics=recipe['selection_metrics'], domains=domains, quality_checks=checks,
        quality_passed=all(checks.values()), published=False, active_model_weights_updated=False,
        native_verified=False, scope='Python/Pi experiment; not an ESP release',
        history_policy='Causal measured raw history for EPA; cold start for every simulation row',
        duplicate_temperature_tolerance=recipe['history_policy'].get('duplicate_temperature_tolerance', 0.),
        tolerated_temperature_duplicates=replay['tolerated_temperature_duplicates'],
        historical_test_opened=True,
        target_history_used=False, site_or_sensor_features_used=False,
        matched_epa_test_rows=len(lineage),
        test_scope='Repeatedly inspected historical periods; not independent field acceptance')
    np.savez_compressed(output/'predictions.npz', prediction=prediction, target=targets[:, 0],
        epa=epa, wet=masks['wet'], csv_row_indices=indices)
    (output/'evaluation.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf8')
    print(json.dumps(report, indent=2))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True, type=Path)
    parser.add_argument('--source', type=Path, default=ROOT/'mlops/data/real_collocation_hourly.csv')
    parser.add_argument('--historical-test', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    evaluate(args.manifest, args.source, args.historical_test, args.output)
