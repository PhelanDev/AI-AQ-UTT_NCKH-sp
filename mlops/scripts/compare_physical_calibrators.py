"""Compare four-channel PM calibrators without changing deployed artifacts.

Optional dependencies: mlops/requirements-experiments.txt. Models are selected on
the final tenth of the legacy EPA training period, with a >48h elapsed gap. A
historical-test evaluation is opt-in and occurs only after the selected artifact
is serialized and hashed. This is a Python/Pi experiment, not an ESP release.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from mlops.scripts.train_and_quantize_standard_mlp_lite import (
    firmware_sensor_values, load_dataset, regression_metrics,
)

FEATURES = ('pm_used', 'dual_pm_abs_diff', 'temp_c', 'rh_percent')


def physical_features(raw):
    """Select installed channels from the exact legacy firmware feature order."""
    values = np.asarray(raw, dtype=np.float32)
    if values.ndim not in (1, 2) or values.shape[-1] != 8:
        raise ValueError('Expected feature shape (8,) or (N,8)')
    selected = values[..., [0, 1, 3, 4]]
    if (not np.isfinite(selected).all() or np.any(selected[..., :2] < 0)
            or np.any(selected[..., 2] < -40) or np.any(selected[..., 2] > 125)
            or np.any(selected[..., 3] < 0) or np.any(selected[..., 3] > 100)):
        raise ValueError('Expected finite physical PM, temperature and RH')
    return selected


def prepare_source_folds(source_csv, *, gap_hours=48):
    if isinstance(gap_hours, bool) or not np.isfinite(gap_hours) or gap_hours < 48:
        raise ValueError('Require a finite gap of at least 48 hours')
    rows = []
    with Path(source_csv).open(encoding='utf-8-sig', newline='') as handle:
        for row in csv.DictReader(handle):
            try:
                ref, a, b, rh, temp = [float(row[k]) for k in
                    ('conc', 'pm2.5_cf_1_a', 'pm2.5_cf_1_b', 'humidity_a', 'temp_Celsius')]
                stamp = datetime.fromisoformat(row['date2'])
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError('Malformed physical collocation row') from exc
            if not np.isfinite([ref, a, b, rh, temp]).all():
                raise ValueError('Physical collocation values must be finite')
            # Reproduce the pre-existing EPA producer eligibility and cutoff.
            if ref > .5 and min(a, b) > .5 and rh > 5:
                rows.append((stamp, ref, a, b, rh, temp))
    rows.sort(key=lambda row: row[0])
    if len(rows) < 100:
        raise ValueError('Insufficient physical source history')
    legacy_cutoff = rows[int(.75*len(rows))][0]
    rows = [r for r in rows if r[0] <= legacy_cutoff]
    selection_start = rows[int(.9*len(rows))][0]
    boundary = selection_start-timedelta(hours=float(gap_hours))
    features, targets, fitting, timestamps = [], [], [], []
    for stamp, ref, a, b, rh, temp in rows:
        if boundary <= stamp < selection_start:
            continue
        mean, diff = round((a+b)/2, 2), round(abs(a-b), 2)
        used, _ = firmware_sensor_values(mean, diff, .7)
        if used <= .5:
            continue
        raw = [used, diff, 0, temp, rh, 0, 0, 0]
        features.append(physical_features(raw))
        targets.append(ref)
        fitting.append(stamp < boundary)
        timestamps.append(stamp)
    X, y, fit = np.asarray(features, np.float32), np.asarray(targets, np.float32), np.asarray(fitting)
    if fit.sum() < 30 or (~fit).sum() < 10:
        raise ValueError('Insufficient fit/selection history after elapsed-time purge')
    meta = {'fit_rows': int(fit.sum()), 'selection_rows': int((~fit).sum()),
        'fit_end': max(t for t, f in zip(timestamps, fit) if f).isoformat(),
        'selection_start': selection_start.isoformat(), 'gap_hours': float(gap_hours),
        'legacy_source_train_cutoff': legacy_cutoff.isoformat(),
        'features': list(FEATURES),
        'source_sha256': hashlib.sha256(Path(source_csv).read_bytes()).hexdigest()}
    return X, y, fit, meta


def candidates():
    from sklearn.ensemble import HistGradientBoostingRegressor, ExtraTreesRegressor, RandomForestRegressor
    for leaves in (63, 127):
        yield f'hgb{leaves}', HistGradientBoostingRegressor(max_iter=500, max_leaf_nodes=leaves,
            learning_rate=.07, min_samples_leaf=30, l2_regularization=10,
            early_stopping=False, random_state=42)
    yield 'extra_trees', ExtraTreesRegressor(n_estimators=180, min_samples_leaf=5,
        n_jobs=3, random_state=42)
    yield 'random_forest', RandomForestRegressor(n_estimators=120, min_samples_leaf=5,
        max_samples=.8, n_jobs=3, random_state=42)


def run(source_csv, output, historical_test=None):
    output = Path(output).resolve()
    # Experiments never write firmware or active model directories.
    if any(output.is_relative_to(path) for path in (ROOT/'esp', ROOT/'mlops/models', ROOT/'mlops/data', ROOT/'pi')):
        raise ValueError('Experiment output must be separate from active artifacts and data')
    import joblib
    import sklearn
    from threadpoolctl import threadpool_limits
    output.mkdir(parents=True, exist_ok=False)
    X, y, fit, provenance = prepare_source_folds(source_csv)
    experiments, best = [], -float('inf')
    with threadpool_limits(limits=3):
        for name, model in candidates():
            model.fit(X[fit], y[fit])
            metrics = regression_metrics(y[~fit], np.maximum(0, model.predict(X[~fit])))
            record = {'algorithm': name, 'metrics': metrics}
            experiments.append(record)
            print(json.dumps(record), flush=True)
            if metrics['r2'] > best:
                best, selected = metrics['r2'], record
                joblib.dump(model, output/'selected.joblib')
        report = dict(provenance=provenance, experiments=experiments, selected=selected,
            sklearn_version=sklearn.__version__, numpy_version=np.__version__, published=False,
            target_platform='Python/Pi experiment; not ESP firmware',
            test_scope='previously inspected historical periods; not independent field acceptance')
        frozen = output/'selection.json'
        frozen.write_text(json.dumps(report, indent=2)+'\n', encoding='utf8')
        report['frozen_artifact_hashes'] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                          for p in (frozen, output/'selected.joblib')}
        if historical_test is not None:
            model = joblib.load(output/'selected.joblib')
            raw, _, target, epa = load_dataset(historical_test, domain_tail=3000, return_domains=True)
            prediction = np.maximum(0, model.predict(physical_features(raw)))
            report['historical_test'] = {name: regression_metrics(target[mask, 0], prediction[mask])
                for name, mask in {'overall': np.ones(len(raw), bool), 'epa': epa,
                                   'wet': raw[:, 4] > 75}.items()}
            report['quality_passed'] = bool(report['historical_test']['epa']['r2'] >= .795
                and report['historical_test']['epa']['mae'] <= 3
                and report['historical_test']['overall']['r2'] >= .8
                and report['historical_test']['wet']['r2'] >= .8)
        (output/'evaluation.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=ROOT/'mlops/data/real_collocation_hourly.csv')
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--historical-test', type=Path)
    args = parser.parse_args()
    run(args.source, args.output, args.historical_test)
