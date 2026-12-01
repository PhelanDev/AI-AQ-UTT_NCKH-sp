"""Compare a new tree algorithm on the original eight-channel feature contract."""
import json
import sys
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from mlops.scripts import train_and_quantize_standard_mlp_lite as lite
from mlops.scripts.collocation_lineage import recover_epa_training_lineage, chronological_epa_selection
OUT = Path(__file__).parent / 'eight-feature-study'
OUT.mkdir(exist_ok=True)
X, _, y, domains, indices = lite.load_dataset(ROOT / 'mlops/data/multisensor_training_set.csv',
    domain_tail=15000, return_domains=True, return_row_indices=True)
lineage = recover_epa_training_lineage(ROOT / 'mlops/data/multisensor_training_set.csv',
                                     ROOT / 'mlops/data/real_collocation_hourly.csv')
ef, ev, split = chronological_epa_selection(lineage, indices, domains)
sim = np.flatnonzero(~domains)
np.random.default_rng(42).shuffle(sim)
n = round(.1*len(sim))
fit, val = np.concatenate([sim[n:], ef]), np.concatenate([sim[:n], ev])
w, _ = lite.domain_loss_weights(y[fit], domains[fit])
w /= w.mean()
records, best = [], -float('inf')
with threadpool_limits(limits=3):
    for leaves in (15, 31, 63):
        model = HistGradientBoostingRegressor(max_iter=700, max_leaf_nodes=leaves,
            learning_rate=.07, min_samples_leaf=30, l2_regularization=1,
            early_stopping=False, random_state=42)
        model.fit(X[fit], y[fit,0], sample_weight=w)
        pred = np.maximum(0, model.predict(X[val]))
        wet = X[val,4]>75
        metrics = {'simulation': lite.regression_metrics(y[val[:n],0], pred[:n]),
            'epa': lite.regression_metrics(y[ev,0], pred[n:]),
            'wet': lite.regression_metrics(y[val,0][wet], pred[wet])}
        record = {'leaves': leaves, 'metrics': metrics}
        records.append(record)
        score = min(m['r2'] for m in metrics.values())
        if score > best:
            best, selected = score, record
            joblib.dump(model, OUT / 'selected.joblib')
        print(json.dumps(record), flush=True)
        (OUT/'selection.json').write_text(json.dumps(dict(selected=selected, experiments=records,
            split=split, historical_test_opened=False, published=False,
            caveat='Legacy EPA gas and PM ratio inputs are proxies; not available on physical prototype'),
            indent=2)+'\n', encoding='utf8')
