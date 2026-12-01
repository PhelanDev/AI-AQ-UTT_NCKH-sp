"""Physical-only joint-domain residual regression; selection data only."""
import json
import sys
from pathlib import Path

import joblib
import numpy as np
from catboost import CatBoostRegressor
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from mlops.scripts.train_and_quantize_standard_mlp_lite import load_dataset, regression_metrics

OUT = Path(__file__).parent/'joint'
OUT.mkdir(exist_ok=False)
data = np.load(OUT.parent/'source_folds.npz')
raw, _, target, epa = load_dataset(ROOT/'mlops/data/multisensor_training_set.csv',
                                  domain_tail=15000, return_domains=True)
indices = np.flatnonzero(~epa)
np.random.default_rng(42).shuffle(indices)
nval = round(.1*len(indices))
X = np.concatenate([data['X'], raw[indices, :][:, [0, 1, 3, 4]]])
y = np.concatenate([data['y'], target[indices, 0]])
domains = np.arange(len(X)) < len(data['X'])
fit = np.concatenate([data['fit'], np.arange(len(indices)) >= nval])
pm, diff, temp, rh = X.T
F = np.column_stack([X, np.log1p(pm), diff/(pm+1), pm*rh/100,
                     pm*rh/np.maximum(100-rh, 1), pm*temp/30]).astype(np.float32)
baseline = np.column_stack([pm, rh, temp, np.ones(len(X))]) @ data['base_weights']
masks = dict(epa=domains[~fit], simulation=~domains[~fit], wet=rh[~fit]>75,
             overall=np.ones(np.sum(~fit), bool))
def measure(pred):
    return {k:regression_metrics(y[~fit][m], pred[m]) for k,m in masks.items()}
def score(metrics):
    return min(metrics['epa']['r2']-.795, metrics['wet']['r2']-.8,
               metrics['overall']['r2']-.8, (3-metrics['epa']['mae'])/3)
records = []
best = -np.inf
with threadpool_limits(limits=3):
    for exponent in (0., .5, 1.):
        weight = np.empty(fit.sum(), np.float64)
        for d in (False, True):
            m = domains[fit] == d
            weight[m] = .5/m.sum()/max(1, np.var(y[fit][m]))**exponent
        weight /= weight.mean()
        model = CatBoostRegressor(iterations=1800, depth=7, learning_rate=.04,
            l2_leaf_reg=30, loss_function='RMSE', random_seed=42,
            thread_count=3, allow_writing_files=False, verbose=False)
        model.fit(F[fit], (y-baseline)[fit], sample_weight=weight)
        local_best = -np.inf
        for iteration in range(100, 1801, 100):
            pred = np.maximum(0, baseline[~fit]+model.predict(F[~fit], ntree_end=iteration))
            metrics = measure(pred)
            value = score(metrics)
            if value > local_best:
                local_best = value
                selected_iter, selected_metrics = iteration, metrics
        model.shrink(selected_iter)
        record = dict(exponent=exponent, iterations=selected_iter,
                      metrics=selected_metrics, score=local_best)
        records.append(record)
        print(json.dumps(record), flush=True)
        joblib.dump(dict(model=model, baseline_weights=data['base_weights']),
                    OUT/f'catboost-exponent-{exponent}.joblib')
        if local_best > best:
            best, selected = local_best, record
        (OUT/'selection.json').write_text(json.dumps(dict(
            selection_rule='max minimum EPA R2, EPA MAE, overall and wet gate margin',
            physical_channels_only=True, source_fit=int(data['fit'].sum()),
            source_selection=int((~data['fit']).sum()), simulation_fit=int((fit&~domains).sum()),
            simulation_selection=nval, experiments=records, selected=selected,
            historical_test_opened=False, published=False), indent=2)+'\n', encoding='utf8')
