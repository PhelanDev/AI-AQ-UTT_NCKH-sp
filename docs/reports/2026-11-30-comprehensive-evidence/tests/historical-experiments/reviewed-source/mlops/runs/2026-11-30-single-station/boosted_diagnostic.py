"""Train/selection-only experiment. Never reads the historical test set."""
import csv
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from mlops.scripts import train_and_quantize_standard_mlp_lite as lite
from mlops.scripts.collocation_lineage import recover_epa_training_lineage, chronological_epa_selection

OUT = Path(__file__).parent / 'normalized-weight-study'
OUT.mkdir(exist_ok=True)
X, _, y, domains, indices = lite.load_dataset(
    ROOT / 'mlops/data/multisensor_training_set.csv', domain_tail=15000,
    return_domains=True, return_row_indices=True)
lineage = recover_epa_training_lineage(ROOT / 'mlops/data/multisensor_training_set.csv',
                                     ROOT / 'mlops/data/real_collocation_hourly.csv')
epa_fit, epa_val, split = chronological_epa_selection(lineage, indices, domains)
simulation = np.flatnonzero(~domains)
np.random.default_rng(42).shuffle(simulation)
nval = round(.1 * len(simulation))
val = np.concatenate([simulation[:nval], epa_val])
fit = np.concatenate([simulation[nval:], epa_fit])
seen = {row['source_row_index'] for row in lineage}
boundary = datetime.fromisoformat(split['selection_start']) - timedelta(hours=48)
extra = []
with (ROOT / 'mlops/data/real_collocation_hourly.csv').open(encoding='utf8') as handle:
    for index, row in enumerate(csv.DictReader(handle)):
        try:
            if index in seen or datetime.fromisoformat(row['date2']) >= boundary:
                continue
            ref, a, b, rh, temp = [float(row[k]) for k in
                ['conc', 'pm2.5_cf_1_a', 'pm2.5_cf_1_b', 'humidity_a', 'temp_Celsius']]
            if (not np.isfinite([ref, a, b, rh, temp]).all()
                    or not (ref > .5 and min(a, b) > .5 and rh > 5)):
                continue
            pm, diff = round((a+b)/2, 2), round(abs(a-b), 2)
            used, _ = lite.firmware_sensor_values(pm, diff, .7)
            if used > .5:
                extra.append([used, diff, temp, rh, ref])
        except (ValueError, KeyError):
            continue
extra = np.asarray(extra, np.float32)
# Use only physically available PM, dual-sensor difference, temperature and RH.
# No timestamp, sensor/site ID, synthetic PM ratio, or synthetic gases as features.
features = np.concatenate([X[:, [0, 1, 3, 4]], extra[:, :4]])
target = np.concatenate([y[:, 0], extra[:, 4]])
domains = np.concatenate([domains, np.ones(len(extra), bool)])
fit = np.concatenate([fit, np.arange(len(X), len(features))])
weights, _ = lite.domain_loss_weights(target[fit], domains[fit])
weights /= weights.mean()
wet = features[val, 3] > 75
records = []
best = -float('inf')
with threadpool_limits(limits=3):
    for leaves, l2 in [(15, 1), (31, 1), (63, 10), (31, 100)]:
        model = HistGradientBoostingRegressor(
            max_iter=600, max_leaf_nodes=leaves, learning_rate=.07,
            min_samples_leaf=40, l2_regularization=l2,
            early_stopping=False, random_state=42)
        model.fit(features[fit], target[fit], sample_weight=weights)
        prediction = np.maximum(0, model.predict(features[val]))
        metrics = {
            'simulation': lite.regression_metrics(target[val[:nval]], prediction[:nval]),
            'epa': lite.regression_metrics(target[epa_val], prediction[nval:]),
            'wet': lite.regression_metrics(target[val][wet], prediction[wet]),
            'overall': lite.regression_metrics(target[val], prediction),
        }
        score = min(m['r2'] for name, m in metrics.items() if name != 'overall')
        record = dict(leaves=leaves, l2=l2, score=score, metrics=metrics)
        records.append(record)
        print(json.dumps(record), flush=True)
        if score > best:
            best = score
            joblib.dump(model, OUT / 'boosted-selected.joblib')
            selected = record
        (OUT / 'boosted-selection.json').write_text(json.dumps(dict(
            algorithm='histogram gradient boosted regression; direct nonnegative PM',
            features=['pm_used', 'dual_pm_abs_diff', 'temp_c', 'rh_percent'],
            fit_rows=len(fit), selection_rows=len(val), additional_measured_labels=len(extra),
            split=split, selected=selected, experiments=records,
            historical_test_opened=False, published=False), indent=2) + '\n', encoding='utf8')
