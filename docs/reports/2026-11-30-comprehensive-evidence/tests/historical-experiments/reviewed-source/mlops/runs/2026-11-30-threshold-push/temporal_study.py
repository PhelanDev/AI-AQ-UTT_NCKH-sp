"""Causal raw-sensor history experiment. No target history or future inputs."""
import csv
from datetime import datetime, timedelta
import json
import sys
from pathlib import Path

import joblib
import numpy as np
from catboost import CatBoostRegressor
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from mlops.scripts.train_and_quantize_standard_mlp_lite import firmware_sensor_values, regression_metrics

OUT = Path(__file__).parent/'temporal'
OUT.mkdir(exist_ok=False)
metadata = json.loads((OUT.parent/'selection.json').read_text())['provenance']
cutoff = datetime.fromisoformat(metadata['legacy_source_train_cutoff'])
start = datetime.fromisoformat(metadata['selection_start'])
boundary = start-timedelta(hours=48)
rows = []
with (ROOT/'mlops/data/real_collocation_hourly.csv').open(encoding='utf8') as handle:
    for index, row in enumerate(csv.DictReader(handle)):
        stamp = datetime.fromisoformat(row['date2'])
        if stamp > cutoff:
            continue
        ref,a,b,rh,temp = [float(row[k]) for k in
            ('conc','pm2.5_cf_1_a','pm2.5_cf_1_b','humidity_a','temp_Celsius')]
        if np.isfinite([a,b,rh,temp]).all() and min(a,b)>.5 and rh>5:
            mean,diff=round((a+b)/2,2),round(abs(a-b),2)
            pm,_=firmware_sensor_values(mean,diff,.7)
            if pm>.5:
                rows.append((stamp,index,row['sensor_index'],[pm,diff,temp,rh],ref))
rows.sort(key=lambda r:(r[0],r[1]))
states={}
X,y,fit,indices=[],[],[],[]
for stamp,index,key,physical,ref in rows:
    current=np.asarray(physical,np.float64)
    if key not in states or (stamp-states[key][0]).total_seconds()>24*3600:
        smoothed=np.tile(current,(3,1))
    else:
        previous_stamp,previous_current,previous_smooth=states[key]
        elapsed=(stamp-previous_stamp).total_seconds()/3600
        if elapsed==0:
            if not np.array_equal(current,previous_current):
                raise ValueError('Conflicting raw readings at the same sensor timestamp')
            smoothed=previous_smooth
        else:
            alpha=1-np.exp(-elapsed/np.array([2.,6.,24.]))
            smoothed=previous_smooth+alpha[:,None]*(current-previous_smooth)
    states[key]=(stamp,current,smoothed)
    if not np.isfinite(ref) or ref<=.5 or boundary<=stamp<start:
        continue
    # Identity is exclusively a stream-state key; never a regression feature.
    X.append(np.r_[current,smoothed.ravel(),current[0]-smoothed[:,0]])
    y.append(ref)
    fit.append(stamp<boundary)
    indices.append(index)
X,y,fit=np.asarray(X,np.float32),np.asarray(y,np.float32),np.asarray(fit,bool)
np.savez_compressed(OUT/'folds.npz',X=X,y=y,fit=fit,source_row_indices=indices)
pm,diff,temp,rh=X[:,:4].T
weights=np.load(OUT.parent/'source_folds.npz')['base_weights']
base=np.column_stack([pm,rh,temp,np.ones(len(X))])@weights
records=[]
best=-np.inf
with threadpool_limits(limits=4):
    for depth in (5,7,9):
        model=CatBoostRegressor(iterations=2200,depth=depth,learning_rate=.035,
            l2_leaf_reg=30,loss_function='RMSE',random_seed=42,thread_count=4,
            allow_writing_files=False,verbose=False)
        model.fit(X[fit],(y-base)[fit],eval_set=(X[~fit],(y-base)[~fit]),
                  early_stopping_rounds=140,use_best_model=True)
        pred=np.maximum(0,base[~fit]+model.predict(X[~fit]))
        record=dict(name=f'causal_catboost_d{depth}',iterations=model.tree_count_,
                    metrics=regression_metrics(y[~fit],pred))
        records.append(record)
        print(json.dumps(record),flush=True)
        joblib.dump(dict(model=model,baseline_weights=weights),OUT/(record['name']+'.joblib'))
        if record['metrics']['r2']>best:
            best,selected=record['metrics']['r2'],record
        (OUT/'selection.json').write_text(json.dumps(dict(
            provenance=metadata,fit_rows=int(fit.sum()),selection_rows=int((~fit).sum()),
            input_features='current physical values, raw EWMA at 2/6/24h, causal PM slopes',
            reset_after_hours=24,stream_key_not_a_feature=True,uses_target_history=False,
            experiments=records,selected=selected,historical_test_opened=False,
            published=False),indent=2)+'\n',encoding='utf8')
