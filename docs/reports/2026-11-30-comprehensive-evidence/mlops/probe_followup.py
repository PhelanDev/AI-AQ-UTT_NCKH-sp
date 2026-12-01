"""Follow-up read-only audit: holdout inference, lineage, release inventory."""
import ast, hashlib, json, os, pathlib, sys, tempfile
from unittest.mock import patch
OUT=pathlib.Path(__file__).resolve().parent
ROOT=pathlib.Path('D:/AQ')
sys.path.insert(0,str(ROOT))
os.environ['MPLCONFIGDIR']=str(OUT/'mpl-cache')
os.environ['PYTHONDONTWRITEBYTECODE']='1'
tempfile.tempdir=str(OUT)
def guard(event,args):
    target=None
    if event=='open':
        path,mode,flags=args
        writing=(isinstance(mode,str) and any(c in mode for c in 'wax+')) or (flags is not None and flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND))
        if writing and isinstance(path,(str,bytes,os.PathLike)):target=path
    elif event in ('os.mkdir','os.remove','os.rmdir','os.rename','os.replace'):target=args[0]
    if target is not None and not pathlib.Path(os.fsdecode(target)).resolve().is_relative_to(OUT):
        raise RuntimeError('AUDIT WRITE BLOCKED: '+str(target))
sys.addaudithook(guard)
import numpy as np
import torch
torch.set_num_threads(2)
results=[]
def record(name,**data):
    row={'probe':name,**data};results.append(row);print(json.dumps(row,allow_nan=False),flush=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
with patch.object(torch.optim,'AdamW',side_effect=RuntimeError('AUDIT: optimizer forbidden')), patch.object(torch.onnx,'export',side_effect=RuntimeError('AUDIT: export forbidden')):
    from mlops.scripts import train_single_station_forecaster as single
    from pi.single_station_model import SingleStationForecasterNet,normalize_single_station_features
    params=json.loads((ROOT/'mlops/models/single_station_forecaster_params.json').read_text())
    calibration=json.loads((ROOT/'mlops/models/single_station_forecaster_interval_calibration.json').read_text())['interval_calibration']
    frozen_paths=[ROOT/'mlops/models'/name for name in ('single_station_forecaster.pt','single_station_forecaster.onnx','single_station_forecaster_params.json','single_station_forecaster_interval_calibration.json')]
    before={str(p.relative_to(ROOT)):sha(p) for p in frozen_paths}
    stations,dropped=single.load_vietnam_4ch_stations()
    windows=[];truth=[];ranges={};folds={}
    for sid,(t,v) in stations.items():
        folds[sid]=single.split_station_chronological(t,v,gap_hours=48)
        x,y=single.build_contiguous_windows(*folds[sid]['test'],stride=4)
        windows.append(x);truth.append(y)
        ranges[sid]={k:{'start_epoch':float(tt[0]),'end_epoch':float(tt[-1]),'rows':len(tt)} for k,(tt,vv) in folds[sid].items()}
    X=np.concatenate(windows);Y=np.concatenate(truth)
    lo=np.asarray(params['feat_min'],np.float32);hi=np.asarray(params['feat_max'],np.float32)
    model=SingleStationForecasterNet(in_features=params['in_features'],hidden_size=params['hidden_size'],out_steps=params['out_steps'])
    model.load_state_dict(torch.load(frozen_paths[0],weights_only=True,map_location='cpu'));model.eval()
    def prediction(x):
        n=normalize_single_station_features(x,lo,hi);parts=[]
        with torch.inference_mode():
            for start in range(0,len(n),512):
                parts.append(np.maximum(0.,model(torch.from_numpy(n[start:start+512])).numpy()*float(hi[0]-lo[0])+float(lo[0])))
        return np.concatenate(parts)
    pred=prediction(X)
    Xruntime=X.copy();Xruntime[:,0,4]=0.
    runtime_pred=prediction(Xruntime)
    q10=np.asarray(calibration['residual_q10'],np.float64);q90=np.asarray(calibration['residual_q90'],np.float64)
    def coverage(p):return float(np.mean((Y>=np.maximum(0.,p+q10))&(Y<=np.maximum(0.,p+q90))))
    metrics=single._horizon_metrics(Y,pred);runtime_metrics=single._horizon_metrics(Y,runtime_pred)
    ground_start,ground_end=ranges['HANOI_GROUND']['test']['start_epoch'],ranges['HANOI_GROUND']['test']['end_epoch']
    overlapping={sid:int(np.count_nonzero((folds[sid]['train'][0]>=ground_start)&(folds[sid]['train'][0]<=ground_end))) for sid in folds if sid!='HANOI_GROUND'}
    record('fresh_single_station_holdout',samples=len(X),stations=list(stations),dropped=dropped,trainer_features_metrics=metrics,trainer_features_coverage=coverage(pred),metadata_metric_deltas={k:float(metrics[k]-params['holdout_test_metrics']['neural'][k]) for k in ('mae_overall','rmse_overall','r2_overall')},runtime_features_metrics=runtime_metrics,runtime_features_coverage=coverage(runtime_pred),runtime_vs_trainer_max_prediction_delta_ugm3=float(np.max(np.abs(runtime_pred-pred))),different_first_differences=int(np.count_nonzero(X[:,0,4])),fold_ranges=ranges,regional_training_timestamps_inside_ground_test=overlapping,artifacts_unchanged=before=={str(p.relative_to(ROOT)):sha(p) for p in frozen_paths})
    from mlops.scripts.collocation_lineage import recover_epa_training_lineage
    from mlops.scripts.train_multisensor_resmlp import split_selection_holdout
    lineage=recover_epa_training_lineage(ROOT/'mlops/data/multisensor_training_set.csv',ROOT/'mlops/data/real_collocation_hourly.csv')
    (fit,),(val,),domain=split_selection_holdout((np.arange(15000),))
    ts=np.asarray([row['timestamp'] for row in lineage])
    fit_ts,val_ts=ts[fit],ts[val]
    record('full_resmlp_epa_selection_time_overlap',source='mlops/data/real_collocation_hourly.csv',fused_train='mlops/data/multisensor_training_set.csv',exact_numeric_lineage_matched=len(lineage),fit_count=len(fit),validation_count=len(val),fit_range=[str(min(fit_ts)),str(max(fit_ts))],validation_range=[str(min(val_ts)),str(max(val_ts))],shared_timestamps=len(set(fit_ts)&set(val_ts)),fit_rows_at_or_after_validation_start=int(np.count_nonzero(fit_ts>=min(val_ts))),latest_fit_after_first_validation=bool(max(fit_ts)>min(val_ts)))
    tree=ast.parse((ROOT/'mlops/scripts/artifact_release.py').read_text(encoding='utf-8-sig'))
    fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='central_artifact_report')
    spec=next(n for n in fn.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='specifications' for t in n.targets))
    stems=[ast.literal_eval(elt.elts[1]) for elt in spec.value.elts]
    runtime=(ROOT/'pi/single_station_engine.py').read_text()
    record('all_models_missing_single_station',central_inventory_stems=stems,system_adds=['M1_Edge_TinyML_ESP32S3'],missing_stem='single_station_forecaster',active_artifacts_exist=all(p.exists() for p in frozen_paths),runtime_default_uses_it='DEFAULT_SINGLE_WEIGHTS = _MODELS_DIR / "single_station_forecaster.pt"' in runtime,omitted='single_station_forecaster' not in stems,specification_line=spec.lineno)
(OUT/'followup-probes.json').write_text(json.dumps(results,indent=2,allow_nan=False)+'\n',encoding='utf-8')

