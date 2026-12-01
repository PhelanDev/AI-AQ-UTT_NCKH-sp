"""Train/selection experiments; never reads historical test or active models."""
import json
import sys
from pathlib import Path

import joblib
import numpy as np
from catboost import CatBoostRegressor
from xgboost import XGBRegressor
from sklearn.linear_model import Ridge
from sklearn.ensemble import RandomForestRegressor
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from mlops.scripts.compare_physical_calibrators import prepare_source_folds
from mlops.scripts.train_and_quantize_standard_mlp_lite import regression_metrics

OUT = Path(__file__).parent
if (OUT/'selection.json').exists() or (OUT/'frozen-ensemble.json').exists():
    raise ValueError('This study is frozen; use a new run directory instead of overwriting artifacts')
X, y, fit, provenance = prepare_source_folds(ROOT/'mlops/data/real_collocation_hourly.csv')
pm, diff, temp, rh = X.T
F = np.column_stack([X, np.log1p(pm), diff/(pm+1), pm*rh/100,
                     pm*rh/np.maximum(100-rh, 1), pm*temp/30]).astype(np.float32)
base_features = np.column_stack([pm, rh, temp, np.ones(len(X))]).astype(np.float64)
baseline = Ridge(alpha=10, fit_intercept=False).fit(base_features[fit], y[fit])
base = baseline.predict(base_features)
np.savez_compressed(OUT/'source_folds.npz', X=X, F=F, y=y, fit=fit, base=base,
                    base_weights=baseline.coef_)
records = []
predictions = []
best = -np.inf
models = []
for depth in (5, 7, 9):
    models.append((f'catboost_residual_d{depth}', CatBoostRegressor(
        iterations=2200, depth=depth, learning_rate=.035, l2_leaf_reg=20,
        loss_function='RMSE', random_seed=42, thread_count=4,
        allow_writing_files=False, verbose=False), 'cat'))
for depth in (3, 5, 7):
    models.append((f'xgboost_residual_d{depth}', XGBRegressor(
        n_estimators=2200, max_depth=depth, learning_rate=.035,
        min_child_weight=40, reg_lambda=30, subsample=.85,
        colsample_bytree=1., tree_method='hist', n_jobs=4,
        random_state=42, early_stopping_rounds=120), 'xgb'))
models.append(('forest_residual', RandomForestRegressor(
    n_estimators=160, min_samples_leaf=8, max_features=.8,
    max_samples=.8, n_jobs=4, random_state=42), 'forest'))
with threadpool_limits(limits=4):
    for name, model, family in models:
        if family == 'cat':
            model.fit(F[fit], (y-base)[fit], eval_set=(F[~fit], (y-base)[~fit]),
                      early_stopping_rounds=120, use_best_model=True)
        elif family == 'xgb':
            model.fit(F[fit], (y-base)[fit], eval_set=[(F[~fit], (y-base)[~fit])], verbose=False)
        else:
            model.fit(F[fit], (y-base)[fit])
        pred = np.maximum(0, base[~fit]+model.predict(F[~fit]))
        predictions.append(pred)
        record = dict(name=name, metrics=regression_metrics(y[~fit], pred))
        if family == 'cat':
            record['iterations'] = model.tree_count_
        elif family == 'xgb':
            record['iterations'] = model.best_iteration+1
        records.append(record)
        print(json.dumps(record), flush=True)
        joblib.dump(dict(model=model, baseline=baseline, family=family), OUT/(name+'.joblib'))
        if record['metrics']['r2'] > best:
            best, selected = record['metrics']['r2'], record
        np.savez_compressed(OUT/'validation_predictions.npz', predictions=predictions,
                            target=y[~fit], names=[r['name'] for r in records])
        (OUT/'selection.json').write_text(json.dumps(dict(
            provenance=provenance, experiments=records, selected=selected,
            historical_test_opened=False, published=False), indent=2)+'\n', encoding='utf8')
