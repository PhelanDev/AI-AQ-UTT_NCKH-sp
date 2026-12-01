"""Bounded historical source probes. Never import trainer modules or train/export."""
import ast
import csv
import hashlib
import io
import json
import os
import pathlib
import sys
import types
from datetime import datetime, timedelta
from unittest.mock import patch

ROOT = pathlib.Path('D:/AQ')
OUT = pathlib.Path(__file__).resolve().parent
sys.dont_write_bytecode = True

def guard(event, args):
    target = None
    if event == 'open':
        name, mode, flags = args
        if ((isinstance(mode, str) and any(c in mode for c in 'wax+'))
                or (flags is not None and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))):
            if isinstance(name, (str, bytes, os.PathLike)):
                target = name
    elif event in ('os.mkdir', 'os.remove', 'os.rmdir', 'os.rename'):
        target = args[0]
    if target is not None:
        dest = pathlib.Path(os.fsdecode(target)).resolve()
        if not dest.is_relative_to(OUT):
            raise RuntimeError('AUDIT WRITE BLOCKED: ' + str(dest))

sys.addaudithook(guard)
import numpy as np

entries = json.loads((OUT / 'unique-comparisons.json').read_text())
results = []
def historical(prefix):
    return next(r['path'] for r in entries if r['sha256'].startswith(prefix))

def function(path, name, namespace):
    data = (ROOT / path).read_bytes()
    tree = ast.parse(data.decode('utf-8-sig'), filename=path)
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.Module(body=[node], type_ignores=[]), path, 'exec'), namespace)
    return namespace[name]

def record(name, **data):
    result = {'probe': name, **data}
    results.append(result)
    print(json.dumps(result, allow_nan=False), flush=True)

# Exact archived and current AQI function bodies; import no runtime engines.
old_path = historical('6ad3250f8f3d')
old_calc = function(old_path, 'calc_vn_aqi_pm25', {})
runtime_calc = function('pi/spatial_temporal_engine.py', '_vectorized_vn_aqi_pm25', {'np': np})
current_calc = function('mlops/scripts/train_unified_central_ai.py', 'calc_vn_aqi_pm25',
                        {'np': np, '_vectorized_vn_aqi_pm25': runtime_calc})
values = np.array([0., 25., 50., 80., 150., 250., 350., np.nextafter(350., np.inf), 400., 450., 500.])
old_values = np.array([old_calc(float(v)) for v in values])
runtime_values = runtime_calc(values)
current_values = np.array([current_calc(float(v)) for v in values])
assert np.array_equal(runtime_values, current_values)
assert old_calc(400.) == 450. and np.isclose(runtime_calc([400.])[0], 433.3333333333333)
assert old_calc(450.) == 500. and np.isclose(runtime_calc([450.])[0], 466.6666666666667)
record('archived_aqi_runtime_parity', historical_path=old_path, historical_line=51,
       current_path='mlops/scripts/train_unified_central_ai.py', current_line=48,
       values=[{'pm25': float(pm), 'historical_training_aqi': float(a),
                'runtime_aqi': float(b), 'current_training_aqi': float(c)}
               for pm, a, b, c in zip(values, old_values, runtime_values, current_values)],
       current_scalar_batch_exact_parity=True)

# A complete, finite 360-hour CSV of eight identically copied station series.
# This fixture exists only in memory; it proves source-identity enforcement,
# without rescanning Main's real datasets or invoking an optimizer.
csv_stream = io.StringIO()
writer = csv.DictWriter(csv_stream, fieldnames=['station_id', 'time', 'pm25', 'pm10',
                        'temperature_c', 'relative_humidity', 'co2_ppm', 'gas_proxy'])
writer.writeheader()
for i in range(360):
    stamp = (datetime(2024, 1, 1) + timedelta(hours=i)).isoformat()
    for station in range(1, 9):
        writer.writerow(dict(station_id=f'STATION_{station:02d}', time=stamp,
            pm25=40 + 10*np.sin(i*.17), pm10=60 + 8*np.sin(i*.13),
            temperature_c=25 + np.sin(i*.11), relative_humidity=70 + 5*np.sin(i*.07),
            co2_ppm=450 + 12*np.sin(i*.19), gas_proxy=110 + 5*np.sin(i*.23)))
payload = csv_stream.getvalue()
old_m3 = historical('1e3cd92c7a4c')
namespace = {'np': np, 'csv': csv, 'datetime': datetime}
prepare = function(old_m3, 'prepare_48d_multistation_dataset', namespace)
with patch('builtins.open', return_value=io.StringIO(payload)):
    prepared = prepare(csv_path='memory-only-station-fixture.csv', return_metadata=True)
quality_ns = {'np': np}
quality = function('mlops/scripts/train_central_autoencoder.py', 'multistation_data_quality', quality_ns)
require = function('mlops/scripts/train_central_autoencoder.py', 'require_multistation_quality', quality_ns)
report = quality(prepared[0] * np.maximum(prepared[3] - prepared[2], 1e-6) + prepared[2])
assert report['distinct_station_series_count'] == 1 and report['passed'] is False

class OptimizerForbidden(RuntimeError):
    pass
optimizer_calls = []
def forbidden_optimizer(*args, **kwargs):
    optimizer_calls.append({'args_count': len(args), 'kwargs': kwargs})
    raise OptimizerForbidden('stopped at optimizer constructor; no optimization occurred')

class DummyModel:
    def __init__(self, **kwargs):
        self.identity = 'fresh-model'
    def parameters(self):
        return []
    def load_state_dict(self, state):
        self.identity = state['identity']

fake_torch = types.SimpleNamespace(tensor=np.asarray,
    optim=types.SimpleNamespace(AdamW=forbidden_optimizer), manual_seed=lambda seed: None)
train_ns = {'np': np, 'torch': fake_torch,
            'TensorDataset': lambda *a: a, 'DataLoader': lambda *a, **kw: a,
            'MultiStationDeepAutoencoder': DummyModel,
            'multistation_data_quality': quality, 'require_multistation_quality': require}
old_trainer = function(old_m3, 'train_autoencoder', dict(train_ns))
try:
    old_trainer(epochs=1, prepared_data=prepared)
except OptimizerForbidden as exc:
    old_outcome = str(exc)
else:
    raise AssertionError('expected baseline to reach forbidden optimizer')
assert len(optimizer_calls) == 1
current_trainer = function('mlops/scripts/train_central_autoencoder.py', 'train_autoencoder', dict(train_ns))
try:
    current_trainer(epochs=1, prepared_data=prepared)
except ValueError as exc:
    current_outcome = str(exc)
else:
    raise AssertionError('expected current trainer to reject duplicate input first')
assert len(optimizer_calls) == 1
record('baseline_m3_duplicate_station_acceptance', historical_path=old_m3,
       historical_prepare_line=133, historical_optimizer_line=230,
       fixture_rows=360*8, train_shape=list(prepared[0].shape), validation_shape=list(prepared[1].shape),
       historical_claim='actual 8-station frames', distinct_station_series=report['distinct_station_series_count'],
       quality_checks=report['checks'], duplicate_station_groups=report['duplicate_station_groups'],
       historical_outcome=old_outcome, current_outcome=current_outcome,
       historical_optimizer_attempts=1, current_optimizer_attempts=0, optimizer_steps=0)

guard_results = []
for item in entries:
    if item['current_path'] != 'mlops/scripts/train_central_autoencoder.py' or item['path'] == old_m3:
        continue
    local_ns = dict(train_ns)
    function(item['path'], 'multistation_data_quality', local_ns)
    function(item['path'], 'require_multistation_quality', local_ns)
    trainer = function(item['path'], 'train_autoencoder', local_ns)
    before_count = len(optimizer_calls)
    try:
        trainer(epochs=1, prepared_data=prepared)
    except ValueError as exc:
        outcome = str(exc)
    else:
        raise AssertionError('default historical guard did not reject duplicates')
    assert len(optimizer_calls) == before_count
    row = {'path': item['path'], 'sha256': item['sha256'],
           'default_rejects_duplicates_before_optimizer': True, 'message': outcome}
    if 'allow_redundant_research_data' in trainer.__code__.co_varnames:
        try:
            trainer(epochs=1, prepared_data=prepared, allow_redundant_research_data=True)
        except OptimizerForbidden:
            row['explicit_research_override_reaches_optimizer_stub'] = True
        else:
            raise AssertionError('override unexpectedly returned')
    guard_results.append(row)
record('other_historical_m3_default_guards', versions=guard_results,
       classification='verified defaults reject duplicate inputs; explicit documented research override is not an unguarded release bypass',
       real_optimizer_calls=0, optimizer_steps=0)

# Record the changed checkpoint-selection contract without training: execute
# only each source's exact post-selection tail with marker model objects.
lite_path = historical('c8f56ea792a5')
def tail(path, first, last, ns):
    tree = ast.parse((ROOT / path).read_text(encoding='utf-8-sig'))
    main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'main')
    nodes = [n for n in main.body if first <= n.lineno <= last]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), path, 'exec'), ns)
    return ns

refit_calls = []
def fake_refit(model, *args, **kwargs):
    refit_calls.append({'epochs': args[4], 'seed': args[5], 'correction_version': kwargs['correction_version']})
    model.identity = 'refit-model'

selected = DummyModel()
selected.identity = 'selected-checkpoint'
fixture = np.vstack([np.zeros((2, 8)), np.full((1, 8), 100.)]).astype(np.float32)
common = dict(np=np, torch=fake_torch, X_train=fixture, best_epoch=3, y_pm_train=np.zeros((3, 1)),
              y_c_train=np.zeros((3, 1)), correction_version=2, StandardMLPLite=DummyModel,
              fit_epochs=fake_refit)
before = dict(common, model=selected)
tail(lite_path, 363, 371, before)
after = dict(common, model=selected, best_state={'identity': 'selected-checkpoint'},
             validation_indices=[2], validation_min=np.zeros(8), validation_max=np.ones(8))
tail('mlops/scripts/train_and_quantize_standard_mlp_lite.py', 435, 441, after)
assert before['model'] is not selected and after['model'] is selected
assert refit_calls == [{'epochs': 3, 'seed': 4242, 'correction_version': 2}]
record('historical_lite_selection_semantic_difference', classification='historical validation-provenance caveat; not an active defect',
       historical_path=lite_path, historical_line=363,
       historical_export_model_identity=before['model'].identity,
       historical_scaler_max=float(before['x_max'][0]), refit_stub_calls=refit_calls,
       current_export_model_identity=after['model'].identity,
       current_scaler_max=float(after['x_max'][0]),
       real_training_calls=0, real_optimizer_calls=0)

(OUT / 'historical-probes.json').write_text(json.dumps(results, indent=2, allow_nan=False) + '\n', encoding='utf-8')
