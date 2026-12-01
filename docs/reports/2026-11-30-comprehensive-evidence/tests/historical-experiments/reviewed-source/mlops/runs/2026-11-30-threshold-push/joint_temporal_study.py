"""Joint physical-history experiment. No benchmark test CSV is opened.

Reproduce legacy inputs exactly to restore stream timestamps, then replay only
raw physical channels. IDs route state but never enter model features. Research
sources do not add any station requirement to the exhibition runtime.
"""
import argparse
import csv
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import sys

import joblib
import numpy as np
from catboost import CatBoostRegressor
from threadpoolctl import threadpool_limits

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))
from mlops.scripts import data_fusion_multisensor as producer
from mlops.scripts.causal_calibration import CausalFeatures,residual_features
from mlops.scripts.train_and_quantize_standard_mlp_lite import firmware_sensor_values,regression_metrics

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output',required=True,type=Path)
args=parser.parse_args()
OUT=args.output.resolve()
if any(OUT.is_relative_to(ROOT/p) for p in ('esp','pi','mlops/models','mlops/data')):
    raise ValueError('Joint experiments must stay separate from active deployment')
OUT.mkdir(exist_ok=False)
FIELDS=['pm_avg','diff_pm','r_pm','temp','rh','dew_point','co2','gas_proxy','ref_pm25']
def read(name):
    with (ROOT/'mlops/data'/name).open(encoding='utf8',newline='') as handle:
        return list(csv.DictReader(handle))
def hour(text):
    dt=datetime.fromisoformat(text.replace('Z','+00:00'))
    if dt.tzinfo: dt=dt.astimezone(timezone.utc).replace(tzinfo=None)
    return (dt-datetime(1970,1,1)).total_seconds()/3600
def project(row):
    pm,_=firmware_sensor_values(float(row['pm_avg']),float(row['diff_pm']),float(row['r_pm']))
    return np.asarray([pm,float(row['diff_pm']),float(row['temp']),float(row['rh'])],np.float64)
def group_metadata(rows,stamp_key):
    groups=defaultdict(list)
    for row in rows: groups[row['station_id']].append(row)
    train,test=[],[]
    for key,values in groups.items():
        boundary=int(.7*len(values))
        train.extend([(key,hour(r[stamp_key])) for r in values[:boundary]])
        test.extend([(key,hour(r[stamp_key])) for r in values[min(len(values),boundary+48):]])
    return train,test

env=producer.MultiNoiseEnvironment(seed=42)
agrows=[r for r in read('airgradient_world_multisensor.csv')
        if 0<float(r['pm02'])<=600 and float(r['rh_pct'])>0]
ag=producer.process_airgradient_world(str(ROOT/'mlops/data/airgradient_world_multisensor.csv'),env)
assert len(ag)==len(agrows)
agmeta=[('ag:'+r['location_id'],hour(r['timestamp'])) for r in agrows]
txtrain,txtest=producer.process_thanhxuan_with_multi_noise(
    str(ROOT/'mlops/data/hanoi_thanhxuan_multistation_real.csv'),env)
txmeta,txtestmeta=group_metadata(read('hanoi_thanhxuan_multistation_real.csv'),'time')
hntrain,hntest=producer.process_hanoi_regional_5yr(
    str(ROOT/'mlops/data/hanoi_regional_5yr_continuous.csv'),env)
hnmeta,hntestmeta=group_metadata(read('hanoi_regional_5yr_continuous.csv'),'timestamp')
assert len(txtrain)==len(txmeta) and len(hntrain)==len(hnmeta)
assert len(txtest)==len(txtestmeta) and len(hntest)==len(hntestmeta)
nag=int(.75*len(ag))
records=[(r,'ag:'+key,t) for r,(key,t) in zip(ag[:nag],agmeta[:nag])]
records += [(r,'tx:'+key,t) for r,(key,t) in zip(txtrain,txmeta)]
records += [(r,'hn:'+key,t) for r,(key,t) in zip(hntrain,hnmeta)]
random.Random(42).shuffle(records)
fused=read('multisensor_training_set.csv')[:-15000]
expected=np.asarray([[float(r[k]) for k in FIELDS] for r in fused],np.float64)
actual=np.asarray([[r[k] for k in FIELDS] for r,_,_ in records],np.float64)
if not np.array_equal(expected,actual):
    raise ValueError('Exact simulation lineage reproduction failed; no approximate joins')
print(json.dumps(dict(exact_simulation_training_rows=len(records))),flush=True)
features=np.empty((len(records),19),np.float32)
states={}
usable=np.asarray([(float(r['pm_avg'])>.5 and project(r)[0]>.5) for r,_,_ in records])
for index in sorted(np.flatnonzero(usable),key=lambda i:(records[i][1],records[i][2])):
    row,key,time=records[index]
    if key not in states: states[key]=CausalFeatures()
    features[index]=states[key].update(project(row),time)
features=features[usable]
target=expected[usable,-1].astype(np.float32)
np.savez_compressed(OUT/'simulation_train_features.npz',features=features,target=target)
source=np.load(OUT.parent/'temporal/folds.npz')
permutation=np.arange(len(features))
np.random.default_rng(42).shuffle(permutation)
nval=round(.1*len(features))
simfit=np.ones(len(features),bool); simfit[permutation[:nval]]=False
causal=np.concatenate([source['X'],features])
X=np.concatenate([causal,residual_features(causal[:,:4])[:,4:]],axis=1)
y=np.concatenate([source['y'],target])
fit=np.concatenate([source['fit'],simfit])
epa=np.arange(len(X))<len(source['y'])
masks=dict(epa=epa[~fit],simulation=~epa[~fit],wet=X[~fit,3]>75,overall=np.ones((~fit).sum(),bool))
baseweights=np.load(OUT.parent/'source_folds.npz')['base_weights']
pm,_,temp,rh=causal[:,:4].T
base=np.column_stack([pm,rh,temp,np.ones(len(X))])@baseweights
records=[]; best=-np.inf
with threadpool_limits(limits=4):
    for exponent in (0.,.5,1.):
        weight=np.empty(fit.sum(),np.float64)
        for group in (False,True):
            mask=epa[fit]==group
            weight[mask]=.5/mask.sum()/max(1,np.var(y[fit][mask]))**exponent
        weight/=weight.mean()
        model=CatBoostRegressor(iterations=2200,depth=8,learning_rate=.04,
            l2_leaf_reg=30,loss_function='RMSE',random_seed=42,thread_count=4,
            allow_writing_files=False,verbose=False)
        model.fit(X[fit],(y-base)[fit],sample_weight=weight)
        local_best=-np.inf
        for iteration in range(100,2201,100):
            pred=np.maximum(0,base[~fit]+model.predict(X[~fit],ntree_end=iteration))
            metrics={k:regression_metrics(y[~fit][m],pred[m]) for k,m in masks.items()}
            score=min(metrics['epa']['r2']-.795,metrics['overall']['r2']-.8,
                metrics['wet']['r2']-.8,(3-metrics['epa']['mae'])/3)
            if score>local_best: local_best,selected_iter,selected_metrics=score,iteration,metrics
        model.shrink(selected_iter)
        record=dict(exponent=exponent,iterations=selected_iter,metrics=selected_metrics,score=local_best)
        records.append(record)
        print(json.dumps(record),flush=True)
        joblib.dump(dict(model=model,baseline_weights=baseweights),OUT/f'joint-exponent-{exponent}.joblib')
        if local_best>best: best,selected=local_best,record
        (OUT/'selection.json').write_text(json.dumps(dict(
            exact_simulation_training_rows=len(fused),usable_simulation_training_rows=int(usable.sum()),
            raw_history_restored=True,features='causal physical 19 + 5 physical transforms',
            no_gas_or_pm_ratio_features=True,source_fit=int(source['fit'].sum()),
            source_selection=int((~source['fit']).sum()),simulation_selection=nval,
            selection_rule='max minimum margin across all four unchanged quality gates',
            experiments=records,selected=selected,published=False,historical_test_opened=False,
            training_csv_sha256=hashlib.sha256((ROOT/'mlops/data/multisensor_training_set.csv').read_bytes()).hexdigest()),
            indent=2)+'\n',encoding='utf8')
