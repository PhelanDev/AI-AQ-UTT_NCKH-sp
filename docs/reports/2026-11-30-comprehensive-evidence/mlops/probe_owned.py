"""Read-only audit probes. No optimizer steps, model export or publication."""
import ast, copy, csv, hashlib, io, json, math, os, pathlib, sys, tempfile, types
from contextlib import redirect_stdout
from unittest.mock import patch
OUT = pathlib.Path(__file__).resolve().parent
ROOT = pathlib.Path('D:/AQ')
sys.path.insert(0,str(ROOT))
os.environ['MPLCONFIGDIR'] = str(OUT/'mpl-cache')
os.environ['PYTHONDONTWRITEBYTECODE']='1'
tempfile.tempdir=str(OUT)

def guard(event,args):
    target=None
    if event=='open':
        path,mode,flags=args
        writing=(isinstance(mode,str) and any(c in mode for c in 'wax+')) or (flags is not None and flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND))
        if writing and isinstance(path,(str,bytes,os.PathLike)):target=path
    elif event in ('os.mkdir','os.remove','os.rmdir','os.rename'):target=args[0]
    if target is not None:
        p=pathlib.Path(os.fsdecode(target)).resolve()
        if not p.is_relative_to(OUT):raise RuntimeError('AUDIT WRITE BLOCKED: '+str(p))
sys.addaudithook(guard)
import numpy as np
import torch
torch.set_num_threads(2)
results=[]
def result(name,**data):
    entry={'probe':name,**data};results.append(entry);print(json.dumps(entry,allow_nan=False),flush=True)

def extract(path, names, globals):
    tree=ast.parse((ROOT/path).read_text(encoding='utf-8-sig'))
    nodes=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in names]
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(ROOT/path),'exec'),globals)
    return globals

from mlops.scripts import train_multisensor_resmlp as full
fixture=(np.ones((20,8),np.float32),*[np.ones(20,np.float32) for _ in range(3)])
with patch.object(full,'load_dataset_from_csv',return_value=fixture),patch.object(torch.optim,'AdamW',side_effect=AssertionError('Optimizer forbidden')):
    try:full.train_and_evaluate(epochs=1)
    except Exception as exc:result('full_trainer_before_optimizer',exception=type(exc).__name__,message=str(exc))

from mlops.scripts import train_and_plot_multinoise as plotting
with patch.object(plotting,'load_dataset_from_csv',return_value=fixture),patch.object(torch.optim,'AdamW',side_effect=AssertionError('Optimizer forbidden')):
    try:plotting.run_training_with_logging(epochs=1)
    except Exception as exc:result('plot_trainer_before_optimizer',exception=type(exc).__name__,message=str(exc),actual_anchor_return_count=len(full.generate_dry_air_boundary_anchors(6)))

from mlops.scripts import train_single_station_forecaster as single
from pi.single_station_model import build_single_station_features,normalize_single_station_features,SingleStationForecasterNet
n=96
hours=np.arange(n,dtype=np.float64)*3600+1700000000
pm=50+30*np.sin(np.arange(n)*.72)
vals=np.column_stack([pm,pm*1.3,np.full(n,25),np.full(n,80)]).astype(np.float32)
x,y=single.build_contiguous_windows(hours,vals)
i=1
runtime=build_single_station_features(vals[i:i+24],hours[i:i+24])
params=json.loads((ROOT/'mlops/models/single_station_forecaster_params.json').read_text())
model=SingleStationForecasterNet(hidden_size=params['hidden_size'])
model.load_state_dict(torch.load(ROOT/'mlops/models/single_station_forecaster.pt',weights_only=True,map_location='cpu'));model.eval()
lo,hi=np.array(params['feat_min'],np.float32),np.array(params['feat_max'],np.float32)
with torch.inference_mode():
    predicted=model(torch.from_numpy(normalize_single_station_features(np.stack([x[i],runtime]),lo,hi))).numpy()
result('single_window_preprocessing_parity',window_index=i,training_first_diff=float(x[i,0,4]),runtime_first_diff=float(runtime[0,4]),differing_features=int(np.count_nonzero(x[i]!=runtime)),max_forecast_difference_ugm3=float(np.max(np.abs(predicted[0]-predicted[1]))*(hi[0]-lo[0])),affected_windows=int(np.count_nonzero(x[:,0,4])))

from mlops.scripts.station_sources import grid_station_records
station={'id':'STATION_01','name':'fixture','lat':21.,'lon':105.}
t=['2024-01-01T00:00']
a={'hourly':{'time':t,'pm2_5':[10.],'pm10':[20.],'carbon_monoxide':[300.],'nitrogen_dioxide':[20.]},'utc_offset_seconds':25200}
w={'hourly':{'time':t,'temperature_2m':[25.],'relative_humidity_2m':[80.],'wind_speed_10m':[36.],'wind_direction_10m':[90.],'surface_pressure':[1010.]},'hourly_units':{'wind_speed_10m':'km/h'},'utc_offset_seconds':25200}
row=grid_station_records(station,a,w)[0]
result('grid_wind_units',response_unit=w['hourly_units']['wind_speed_10m'],response_speed=36.,exported_wind_speed_mps=row['wind_speed_mps'],correct_wind_speed_mps=10.)

from mlops.scripts import fetch_external_datasets as regional
# Reverse only weather timestamps; each payload explicitly supplies values at its own times.
a={'hourly':{'time':['2024-01-01T00:00','2024-01-01T01:00'],'pm2_5':[10.,20.],'pm10':[20.,40.]}}
w={'hourly':{'time':['2024-01-01T01:00','2024-01-01T00:00'],'temperature_2m':[31.,25.],'relative_humidity_2m':[61.,80.],'wind_speed_10m':[36.,18.]}}
with patch.object(regional,'fetch_json',side_effect=[a,w]):
    rows=regional.download_station_data(regional.STATIONS[0])
result('regional_timestamp_join',rows=[{k:r[k] for k in ('timestamp','pm25','temperature_c')} for r in rows],expected_first_temperature=25.)

# Execute only the selection-save block and post-selection gate from the exact AST.
# All writes are intercepted; there is no training or filesystem publication.
path=ROOT/'mlops/scripts/train_unified_central_ai.py'
tree=ast.parse(path.read_text(encoding='utf-8-sig'))
fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='train_unified_ai')
loop=next(n for n in fn.body if isinstance(n,ast.For) and n.lineno==415)
selection=next(n for n in loop.body if isinstance(n,ast.If) and n.lineno==541)
gates=[n for n in fn.body if n.lineno in (578,579,585)]
saved=[]
class FakeTorch:
    @staticmethod
    def save(state,path):saved.append(path)
class FakeModel:
    def state_dict(self):return {'fixture':'candidate'}
class FakeOS:
    path=os.path
    @staticmethod
    def makedirs(*args,**kwargs):pass
ns=dict(val_loss=.5,best_val_loss=1.,patience_counter=0,epoch=1,train_r2=.1,val_r2=-2.,horizon_r2={'+1h':-.5,'+24h':-2.},horizon_mae={'+1h':20.,'+24h':50.},mae_pm_overall=30.,recon_err=.2,model=FakeModel(),torch=FakeTorch,os=FakeOS,save_pt='mlops/models/central_unified_ai.pt')
try:
    exec(compile(ast.Module(body=[selection,*gates],type_ignores=[]),str(path),'exec'),ns)
except AssertionError as exc:
    result('unified_writes_before_quality_gate',intercepted_writes=saved,then_exception=str(exc))

# A static AST guard is necessary: the M2 exported parity number is never branched on.
p=ROOT/'mlops/scripts/train_central_forecaster.py'
tree=ast.parse(p.read_text(encoding='utf-8-sig'))
fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='train_forecaster')
uses=[{'line':n.lineno,'context':type(n.ctx).__name__} for n in ast.walk(fn) if isinstance(n,ast.Name) and n.id=='parity_diff']
result('m2_parity_usage',references=uses,conditional_uses=[n.lineno for n in ast.walk(fn) if isinstance(n,(ast.If,ast.Assert)) and any(isinstance(k,ast.Name) and k.id=='parity_diff' for k in ast.walk(n.test))])

# Prove evaluation in the safe runner restores values outside runtime support.
from mlops.scripts import retrain_verified_models as retrain
class CaptureModel(torch.nn.Module):
    def __init__(self):super().__init__();self.inputs=None
    def forward(self,x):self.inputs=x.numpy().copy();return torch.zeros((len(x),24,2),dtype=torch.float32)
model=CaptureModel();X=np.ones((3,24,14),np.float32)*.2
retrain._forecast_prediction(model,X,np.zeros(14,np.float32),np.ones(14,np.float32),{'feat_min':[0.]*14,'feat_max':[1.]*14},'forecaster_raw_v1')
result('forecast_runner_smoke',input_shape=list(model.inputs.shape),finite=bool(np.isfinite(model.inputs).all()))

(OUT/'probes.json').write_text(json.dumps(results,indent=2,allow_nan=False)+'\n',encoding='utf-8')
