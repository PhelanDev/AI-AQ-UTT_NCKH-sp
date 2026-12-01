"""One historical-test read after physical-source algorithm selection froze."""
import hashlib
import json
import sys
from pathlib import Path

import joblib
import numpy as np
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from mlops.scripts.train_and_quantize_standard_mlp_lite import load_dataset, regression_metrics
OUT = Path(__file__).parent / 'physical-source-study'
selection = json.loads((OUT / 'selection.json').read_text())
frozen = {name: hashlib.sha256((OUT/name).read_bytes()).hexdigest()
          for name in ('selection.json', 'selected.joblib')}
model = joblib.load(OUT / 'selected.joblib')
X, _, y = load_dataset(ROOT / 'mlops/data/multisensor_test_set.csv')
with threadpool_limits(limits=3):
    pred = np.maximum(0, model.predict(X[:, [0, 1, 3, 4]]))
report = {'selected_before_test': selection['selected'], 'frozen_artifact_hashes': frozen,
    'test_scope': 'previously inspected historical test; not independent field acceptance',
    'test': {'epa': regression_metrics(y[-3000:,0], pred[-3000:]),
             'overall': regression_metrics(y[:,0], pred),
             'wet': regression_metrics(y[X[:,4]>75,0], pred[X[:,4]>75])},
    'published': False, 'target_platform': 'Python/Pi experiment; not ESP firmware'}
(OUT / 'frozen-test-evaluation.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf8')
print(json.dumps(report, indent=2))
