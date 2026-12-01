import os,sys,json,time,tempfile
from pathlib import Path
import numpy as np, torch
sys.path.insert(0,str(Path.cwd()))
torch.set_num_threads(1)
from pi.forecasting_engine import calculate_metrics
from pi.simulator import AtmosphericSimulator
from pi.config import STATIONS
from pi.web_server import AQServerState
from pi.telemetry_store import validate_packet
from pi.central_engine import CentralAIEngine
out=Path(os.environ['TEMP'])/'aq-comprehensive-20261130-main'; report={}
report['constant_metrics']=calculate_metrics(np.zeros(24),np.full(24,100.))
try:
 AtmosphericSimulator(stations=STATIONS[:1]).step(0.)
 report['one_station_simulator']='unexpected success'
except Exception as e: report['one_station_simulator']={'type':type(e).__name__,'error':str(e)}
class ProbeEngine:
 required_channels=('pm25','pm10','temp_c','rh_percent')
 deployment_mode='probe'
 models_ready=True
 def process_telemetry_frame(self,*args,**kwargs):
  return {'forecast':{'pm25_pred':[20.]*24}, 'anomaly':{}}
with tempfile.TemporaryDirectory(prefix='aq-probe-demo-') as d:
 p=Path(d)/'history.db'
 demo=AQServerState(engine=ProbeEngine(),demo_mode=True,database_path=p); demo.store.close()
 live=AQServerState(engine=ProbeEngine(),demo_mode=False,database_path=p)
 report['demo_database_reused_as_production']={'rows':len(live.store.rows()),'status':live.telemetry_snapshot()['data_status'],'demo_mode':live.telemetry_snapshot()['demo_mode'],'forecast_status':live.last_cycle_result['status']}
 live.store.close()
with tempfile.TemporaryDirectory(prefix='aq-probe-checkpoint-') as d:
 cp=Path(d)/'custom.pt'
 state=torch.load('mlops/models/central_forecaster.pt',map_location='cpu',weights_only=True)
 state={k:torch.zeros_like(v) for k,v in state.items()}; state['fc.bias'].fill_(.75)
 torch.save(state,cp)
 meta=json.loads(Path('mlops/models/central_forecaster_params.json').read_text(encoding='utf-8'))
 meta['feat_min'][0]=-123.; cp.with_name('custom_params.json').write_text(json.dumps(meta),encoding='utf-8')
 engine=CentralAIEngine(forecaster_weights=str(cp),use_onnx=True)
 x=np.ones((1,24,14),dtype=np.float32)*.5
 pt=engine.forecaster(torch.from_numpy(x)).detach().numpy()
 ox=engine.onnx_forecaster_session.run(None,{'input_timeseries':x})[0]
 report['custom_checkpoint_binding']={'requested_checkpoint':str(cp),'loaded_torch_output_first':pt[0,0].tolist(),'actual_onnx_model_path':str(engine.onnx_forecaster_session._model_path),'onnx_output_first':ox[0,0].tolist(),'max_abs_diff':float(np.max(np.abs(pt-ox))),'custom_normalizer_min':-123.,'runtime_normalizer_min':float(engine.feat_min[0])}
(out/'runtime-probes.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(report,indent=2,ensure_ascii=False))
