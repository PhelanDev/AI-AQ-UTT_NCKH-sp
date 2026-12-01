"""Execute exact exporter tail using synthetic outputs and in-memory writes."""
import ast, copy, io, json, pathlib, sys, types
import numpy as np
ROOT=pathlib.Path('D:/AQ')
OUT=pathlib.Path(__file__).resolve().parent
p=ROOT/'mlops/scripts/train_central_forecaster.py'
tree=ast.parse(p.read_text(encoding='utf-8-sig'))
fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='train_forecaster')
body=copy.deepcopy([n for n in fn.body if n.lineno>=331])
probe=ast.FunctionDef(name='exporter_tail',args=ast.arguments(posonlyargs=[],args=[],kwonlyargs=[],kw_defaults=[],defaults=[]),body=body,decorator_list=[])
module=ast.fix_missing_locations(ast.Module(body=[probe],type_ignores=[]))
class Sink(io.StringIO):
    def close(self):pass
sink=Sink();writes=[]
def capture_open(path,mode,**kwargs):
    writes.append({'path':path,'mode':mode});return sink
ns=dict(np=np,py_out=np.zeros((1,24,2),np.float32),onnx_out=np.ones((1,24,2),np.float32),total_params=1,best_metrics={},best_horizon_std=[],calibrate_model=lambda *a,**k:{'probe':'no real calibration'},model=object(),X_cal=None,Y_cal=None,feat_min=np.zeros(14,np.float32),feat_max=np.ones(14,np.float32),save_pt='in-memory-candidate.pt',calibration_provenance={},save_params='in-memory-candidate-metadata.json',open=capture_open,json=json)
exec(compile(module,str(p),'exec'),ns)
_,meta=ns['exporter_tail']()
uses=[]
for relative,function in [('mlops/scripts/train_central_forecaster.py','train_forecaster'),('mlops/scripts/train_single_station_forecaster.py','train_and_export')]:
    t=ast.parse((ROOT/relative).read_text(encoding='utf-8-sig'))
    f=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name==function)
    uses.append({'path':relative,'references':[n.lineno for n in ast.walk(f) if isinstance(n,ast.Name) and n.id=='parity_diff'],'conditional_uses':[n.lineno for n in ast.walk(f) if isinstance(n,(ast.If,ast.Assert)) and any(isinstance(c,ast.Name) and c.id=='parity_diff' for c in ast.walk(n.test))]})
result={'probe':'m2_accepts_synthetic_parity_violation','injected_max_abs_difference':1.,'documented_tolerance':1e-4,'returned_successfully':True,'recorded_parity_diff':meta['parity_diff'],'intercepted_metadata_writes':writes,'metadata_json_parsed':json.loads(sink.getvalue())['parity_diff']==1.,'parity_ast_references':uses,'no_training_export_or_artifact_writes':True}
(OUT/'publication-controls.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result))
