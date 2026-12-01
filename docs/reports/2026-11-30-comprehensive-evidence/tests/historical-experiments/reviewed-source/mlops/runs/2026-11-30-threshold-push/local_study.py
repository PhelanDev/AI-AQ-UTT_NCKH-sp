"""Local affine residual interpolation, validation-only algorithm comparison."""
import json
import sys
from pathlib import Path

import joblib
import numpy as np
from scipy.spatial import cKDTree
from scipy.optimize import minimize
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from mlops.scripts.train_and_quantize_standard_mlp_lite import regression_metrics

OUT = Path(__file__).parent
if (OUT/'local-selection.json').exists():
    raise ValueError('This study is frozen; do not overwrite its recorded selection')
d = np.load(OUT/'source_folds.npz')
X, y, fit, base = [d[k] for k in ('X', 'y', 'fit', 'base')]
pm, diff, temp, rh = X.T
distance_features = np.column_stack([np.log1p(pm), np.log1p(diff), temp/15, rh/20])
records = []
predictions = []
with threadpool_limits(limits=3):
    for scale in ([1., .5, 1., 1.], [1., 1., 1., 1.]):
        points = (distance_features*np.array(scale)).astype(np.float64)
        tree = cKDTree(points[fit])
        distance, neighbors = tree.query(points[~fit], k=512, workers=3)
        for k in (32, 128, 512):
            pred = np.empty((~fit).sum(), np.float64)
            for start in range(0, len(pred), 256):
                end = min(start+256, len(pred))
                idx = neighbors[start:end, :k]
                delta = points[fit][idx]-points[~fit][start:end, None, :]
                Z = np.concatenate([np.ones((*delta.shape[:2], 1)), delta], axis=-1)
                dist = distance[start:end, :k]
                w = np.exp(-.5*(dist/np.maximum(dist[:, -1:], .02))**2)
                A = np.einsum('nki,nkj,nk->nij', Z, Z, w)
                A += np.eye(5)[None, :, :]*.1
                rhs = np.einsum('nki,nk,nk->ni', Z, (y-base)[fit][idx], w)
                coef = np.linalg.solve(A, rhs[..., None])[..., 0]
                pred[start:end] = np.maximum(0, base[~fit][start:end]+coef[:, 0])
            name = f'local_affine_k{k}_diffscale{scale[1]}'
            record = dict(name=name, metrics=regression_metrics(y[~fit], pred))
            records.append(record)
            predictions.append(pred)
            print(json.dumps(record), flush=True)
    # The previous forest is evaluated on exactly the same source validation fold.
    model = joblib.load(ROOT/'mlops/runs/2026-11-30-single-station/verified-physical-source/selected.joblib')
    rf = np.maximum(0, model.predict(X[~fit]))
    records.append(dict(name='previous_random_forest', metrics=regression_metrics(y[~fit], rf)))
    predictions.append(rf)
    earlier = np.load(OUT/'validation_predictions.npz')
    P = np.column_stack([*predictions, *earlier['predictions']])
    names = [r['name'] for r in records]+earlier['names'].tolist()
    objective = lambda w: np.mean((P@w-y[~fit])**2)
    result = minimize(objective, np.ones(P.shape[1])/P.shape[1],
        bounds=[(0, 1)]*P.shape[1], constraints=[dict(type='eq', fun=lambda w:w.sum()-1)],
        method='SLSQP', options=dict(ftol=1e-10, maxiter=1000))
    if not result.success:
        raise RuntimeError(result.message)
    ensemble = dict(weights=dict(zip(names, result.x.tolist())),
                    metrics=regression_metrics(y[~fit], P@result.x))
    print(json.dumps(dict(ensemble=ensemble)), flush=True)
    (OUT/'local-selection.json').write_text(json.dumps(dict(experiments=records,
        ensemble=ensemble, historical_test_opened=False, published=False), indent=2)+'\n', encoding='utf8')
