"""Freeze the joint selection, then evaluate exact historical raw streams."""
import argparse
import csv
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

import joblib
import numpy as np

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))
from mlops.scripts import data_fusion_multisensor as producer
from mlops.scripts.causal_calibration import CausalFeatures,read_causal_source,residual_features,acceptance_checks
from mlops.scripts.evaluate_causal_calibrator import digest,historical_lineage
from mlops.scripts.train_and_quantize_standard_mlp_lite import load_dataset,firmware_sensor_values,regression_metrics

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--selection',required=True,type=Path)
parser.add_argument('--output',required=True,type=Path)
args=parser.parse_args()
OUT=args.output.resolve()
if any(OUT.is_relative_to(ROOT/p) for p in ('esp','pi','mlops/models','mlops/data')):
    raise ValueError('Joint evaluation must be separate from active deployment')
OUT.mkdir(exist_ok=False)
selection=json.loads(args.selection.read_text())
if len(selection['experiments'])!=3:
    raise ValueError('The joint selection search is not complete')
chosen=args.selection.parent/f"joint-exponent-{selection['selected']['exponent']}.joblib"
frozen=dict(algorithm='one joint physical/causal CatBoost residual model',
    selected=selection['selected'],selection_sha256=digest(args.selection),
    model=dict(path=str(chosen),sha256=digest(chosen)),
    encoder_sha256=digest(ROOT/'mlops/scripts/causal_calibration.py'),
    producer_sha256=digest(ROOT/'mlops/scripts/data_fusion_multisensor.py'),
    simulator_sha256=digest(ROOT/'mlops/scripts/multi_noise_simulator.py'),
    source_hashes={name:digest(ROOT/'mlops/data'/name) for name in (
        'airgradient_world_multisensor.csv','hanoi_thanhxuan_multistation_real.csv',
        'hanoi_regional_5yr_continuous.csv','real_collocation_hourly.csv')},
    historical_test_opened=False,published=False)
manifest=OUT/'frozen-joint.json'
manifest.write_text(json.dumps(frozen,indent=2)+'\n',encoding='utf8')

FIELDS=['pm_avg','diff_pm','r_pm','temp','rh','dew_point','co2','gas_proxy','ref_pm25']
def read(name):
    with (ROOT/'mlops/data'/name).open(encoding='utf8',newline='') as handle:
        return list(csv.DictReader(handle))
def hour(text):
    stamp=datetime.fromisoformat(text.replace('Z','+00:00'))
    if stamp.tzinfo: stamp=stamp.astimezone(timezone.utc).replace(tzinfo=None)
    return (stamp-datetime(1970,1,1)).total_seconds()/3600
def physical(row):
    pm,_=firmware_sensor_values(float(row['pm_avg']),float(row['diff_pm']),float(row['r_pm']))
    return [pm,float(row['diff_pm']),float(row['temp']),float(row['rh'])]

env=producer.MultiNoiseEnvironment(seed=42)
agraw=[r for r in read('airgradient_world_multisensor.csv') if 0<float(r['pm02'])<=600 and float(r['rh_pct'])>0]
ag=producer.process_airgradient_world(str(ROOT/'mlops/data/airgradient_world_multisensor.csv'),env)
assert len(ag)==len(agraw)
nag=int(.75*len(ag))
txtrain,txtest=producer.process_thanhxuan_with_multi_noise(str(ROOT/'mlops/data/hanoi_thanhxuan_multistation_real.csv'),env)
groups=defaultdict(list)
for r in read('hanoi_thanhxuan_multistation_real.csv'): groups[r['station_id']].append(r)
trainmeta,testmeta=[],[]
for key,rows in groups.items():
    boundary=int(.7*len(rows))
    trainmeta.extend([(key,hour(r['time'])) for r in rows[:boundary]])
    testmeta.extend([(key,hour(r['time'])) for r in rows[boundary+48:]])
assert len(trainmeta)==len(txtrain) and len(testmeta)==len(txtest)
simtest=ag[nag:]+txtest
benchmark=ROOT/'mlops/data/multisensor_test_set.csv'
fused=read('multisensor_test_set.csv')[:-3000]
expected=np.asarray([[float(r[k]) for k in FIELDS] for r in fused])
reproduced=np.asarray([[r[k] for k in FIELDS] for r in simtest])
if not np.array_equal(expected,reproduced):
    raise ValueError('Simulation historical lineage did not match every numeric field')

events=[]
for i,(row,meta) in enumerate(zip(ag,agraw)):
    events.append((row,'ag:'+meta['location_id'],hour(meta['timestamp']),None if i<nag else i-nag))
events.extend((r,'tx:'+key,t,None) for r,(key,t) in zip(txtrain,trainmeta))
events.extend((r,'tx:'+key,t,len(ag)-nag+i) for i,(r,(key,t)) in enumerate(zip(txtest,testmeta)))
simfeatures=np.empty((len(simtest),19),np.float32)
states={}
for row,key,time,index in sorted(events,key=lambda r:(r[1],r[2])):
    values=physical(row)
    if float(row['pm_avg'])<=.5 or values[0]<=.5: continue
    if key not in states: states[key]=CausalFeatures()
    features=states[key].update(values,time)
    if index is not None: simfeatures[index]=features

raw,_,target,epa,indices=load_dataset(benchmark,domain_tail=3000,return_domains=True,return_row_indices=True)
current=raw[:,[0,1,3,4]]
features=np.empty((len(raw),19),np.float32)
features[~epa]=simfeatures[indices[~epa]]
lineage=historical_lineage(benchmark,ROOT/'mlops/data/real_collocation_hourly.csv')
replay=read_causal_source(ROOT/'mlops/data/real_collocation_hourly.csv',duplicate_temperature_tolerance=.001)
locations={int(k):i for i,k in enumerate(replay['source_row_indices'])}
for pos in np.flatnonzero(epa): features[pos]=replay['features'][locations[lineage[int(indices[pos])]]]
if not np.allclose(features[:,:4],current,rtol=0,atol=1e-4):
    raise ValueError('Historical streams disagree with current benchmark inputs')
X=np.column_stack([features,residual_features(current)[:,4:]])
saved=joblib.load(chosen)
pm,_,temp,rh=current.T
base=np.column_stack([pm,rh,temp,np.ones(len(current))])@saved['baseline_weights']
prediction=np.maximum(0,base+saved['model'].predict(X))
masks=dict(epa=epa,simulation=~epa,wet=raw[:,4]>75,overall=np.ones(len(raw),bool))
domains={k:dict(samples=int(m.sum()),**regression_metrics(target[m,0],prediction[m])) for k,m in masks.items()}
checks=acceptance_checks(domains)
report=dict(manifest_sha256=digest(manifest),historical_test_sha256=digest(benchmark),domains=domains,
    quality_checks=checks,quality_passed=all(checks.values()),published=False,native_verified=False,
    historical_test_opened=True,target_history_used=False,site_or_sensor_features_used=False,
    no_gas_or_pm_ratio_features=True,exact_simulation_test_rows=len(fused),matched_epa_test_rows=len(lineage),
    history_policy='Causal raw sensor history for all streams; reset gaps >24h; no gap filling',
    duplicate_temperature_tolerance=.001,tolerated_temperature_duplicates=replay['tolerated_temperature_duplicates'],
    test_scope='Previously inspected historical periods; not independent field acceptance')
np.savez_compressed(OUT/'predictions.npz',prediction=prediction,target=target[:,0],epa=epa,wet=masks['wet'],csv_row_indices=indices)
(OUT/'evaluation.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
print(json.dumps(report,indent=2))
