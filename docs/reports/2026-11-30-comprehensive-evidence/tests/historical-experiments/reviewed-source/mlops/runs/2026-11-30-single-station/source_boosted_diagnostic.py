"""Physical-channel algorithms on genuine EPA labels; train/selection only."""
import csv
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor, ExtraTreesRegressor, RandomForestRegressor
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from mlops.scripts.train_and_quantize_standard_mlp_lite import firmware_sensor_values, regression_metrics
OUT = Path(__file__).parent / 'physical-source-study'
OUT.mkdir(exist_ok=True)
rows = []
with (ROOT / 'mlops/data/real_collocation_hourly.csv').open(encoding='utf8') as handle:
    for row in csv.DictReader(handle):
        try:
            ref, a, b, rh, temp = [float(row[k]) for k in
                ['conc', 'pm2.5_cf_1_a', 'pm2.5_cf_1_b', 'humidity_a', 'temp_Celsius']]
            if np.isfinite([ref,a,b,rh,temp]).all() and ref>.5 and min(a,b)>.5 and rh>5:
                rows.append((datetime.fromisoformat(row['date2']), ref, a, b, rh, temp))
        except (ValueError, KeyError):
            continue
rows.sort(key=lambda row: row[0])
cutoff = rows[int(.75*len(rows))][0]
rows = [r for r in rows if r[0] <= cutoff]
start = rows[int(.9*len(rows))][0]
features, targets, fitting = [], [], []
for timestamp, ref, a, b, rh, temp in rows:
    if start-timedelta(hours=48) <= timestamp < start:
        continue
    mean, diff = round((a+b)/2, 2), round(abs(a-b), 2)
    pm, _ = firmware_sensor_values(mean, diff, .7)
    if pm <= .5:
        continue
    features.append([pm, diff, temp, rh])
    targets.append(ref)
    fitting.append(timestamp < start)
X, y, fit = np.asarray(features, np.float32), np.asarray(targets, np.float32), np.asarray(fitting)
records = []
best = -float('inf')
models = [
    ('hgb63', HistGradientBoostingRegressor(max_iter=500, max_leaf_nodes=63,
        learning_rate=.07, min_samples_leaf=30, l2_regularization=10,
        early_stopping=False, random_state=42)),
    ('hgb127', HistGradientBoostingRegressor(max_iter=500, max_leaf_nodes=127,
        learning_rate=.07, min_samples_leaf=30, l2_regularization=10,
        early_stopping=False, random_state=42)),
    ('extra_trees', ExtraTreesRegressor(n_estimators=180, min_samples_leaf=5,
        n_jobs=3, random_state=42)),
    ('random_forest', RandomForestRegressor(n_estimators=120, min_samples_leaf=5,
        max_samples=.8, n_jobs=3, random_state=42)),
]
print('Physical source fit/selection:', int(fit.sum()), int((~fit).sum()), flush=True)
with threadpool_limits(limits=3):
    for name, model in models:
        model.fit(X[fit], y[fit])
        pred = model.predict(X[~fit])
        metrics = regression_metrics(y[~fit], pred)
        record = dict(algorithm=name, metrics=metrics)
        records.append(record)
        if metrics['r2'] > best:
            best = metrics['r2']
            selected = record
            joblib.dump(model, OUT / 'selected.joblib')
        print(json.dumps(record), flush=True)
        (OUT / 'selection.json').write_text(json.dumps(dict(
            fit_rows=int(fit.sum()), selection_rows=int((~fit).sum()),
            selection_start=start.isoformat(), gap_hours=48,
            features=['pm_used', 'dual_pm_abs_diff', 'temp_c', 'rh_percent'],
            selected=selected, experiments=records, published=False,
            historical_test_opened=False), indent=2)+'\n', encoding='utf8')
