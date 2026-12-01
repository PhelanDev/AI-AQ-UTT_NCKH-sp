import sys, pathlib, types, importlib, importlib.util, importlib.abc, unittest, io, json, contextlib, hashlib
ROOT=pathlib.Path(r"D:\AQ")
OUT=pathlib.Path(__file__).parent
sys.path.insert(0,str(ROOT))
sys.dont_write_bytecode=True

def load(name,rel):
 spec=importlib.util.spec_from_file_location(name,ROOT/rel)
 mod=importlib.util.module_from_spec(spec);sys.modules[name]=mod;spec.loader.exec_module(mod);return mod

def e2e():
 blocked={"pi.simulator","pi.data_pipeline","pi.spatial_temporal_engine","pi.forecasting_engine","pi.anomaly_engine","pi.central_engine","pi.export_onnx","pi.benchmark_pi5"}
 attempts=[]
 class BlockProduction(importlib.abc.MetaPathFinder):
  def find_spec(self,fullname,path=None,target=None):
   if fullname in blocked:
    attempts.append(fullname);raise ModuleNotFoundError("Audit injection: production unavailable: "+fullname)
 sys.meta_path.insert(0,BlockProduction())
 pkg=types.ModuleType("tests");pkg.__path__=[str(ROOT/"tests")];sys.modules["tests"]=pkg
 mods=[importlib.import_module("tests.e2e."+n) for n in ["test_tier1_features","test_tier2_boundaries","test_tier3_combinations","test_tier4_scenarios"]]
 stream=io.StringIO();suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromModule(m) for m in mods)
 result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
 (OUT/"probe-e2e.log").write_text(stream.getvalue(),encoding="utf-8")
 return {"tests_run":result.testsRun,"failures":len(result.failures),"errors":len(result.errors),"skipped":result.skipped,"production_imports_blocked":attempts,"successful":result.wasSuccessful()}

def parity():
 import numpy as np, torch
 torch.set_num_threads(1)
 mod=load("aq_audit_m2","tests/test_challenger_m2_adversarial.py")
 original=mod.ort.InferenceSession
 def session(*args,**kwargs):
  opts=mod.ort.SessionOptions();opts.intra_op_num_threads=1;opts.inter_op_num_threads=1;kwargs["sess_options"]=opts
  return original(*args,**kwargs)
 mod.ort.InferenceSession=session
 cls=mod.TestChallengerM2ONNXParity;cls.setup_class();inner=cls.ort_sess
 stats={"calls":0,"nan_batches":0,"nan_elements":0}
 class Batch16NaN:
  def run(self,names,inputs):
   ans=inner.run(names,inputs);stats["calls"]+=1
   if next(iter(inputs.values())).shape[0]==16:
    stats["nan_batches"]+=1;stats["nan_elements"]+=ans[0].size;ans[0]=np.full_like(ans[0],np.nan)
   return ans
 cls.ort_sess=Batch16NaN()
 cls().test_m2_onnx_pytorch_numerical_parity_1000_batches()
 return {**stats,"original_test_returned_successfully":True}

def epa():
 import torch, numpy as np
 torch.set_num_threads(1)
 mod=load("aq_audit_epa","tests/adversarial_epa_m1_test.py")
 class ZeroCoefficient(torch.nn.Module):
  def __init__(self,*args,**kwargs):super().__init__()
  def load_state_dict(self,*args,**kwargs):return None
  def forward(self,x):return torch.zeros((len(x),1),dtype=x.dtype)
 mod.MultiSensorResMLP=ZeroCoefficient
 results=[];orig=mod.compute_metrics
 def metrics(y,p):
  r=orig(y,p);results.append(r);return r
 mod.compute_metrics=metrics
 mod.test_epa_current_test_set_bins()
 return {"original_test_returned_successfully":True,"metrics":results,"injection":"all calibrated PM predictions are zero"}

def intervals():
 import torch
 torch.set_num_threads(1)
 mod=load("aq_audit_interval","tests/test_challenger_m2_adversarial.py")
 orig=mod.ort.InferenceSession
 def session(*args,**kwargs):
  opts=mod.ort.SessionOptions();opts.intra_op_num_threads=1;opts.inter_op_num_threads=1;kwargs["sess_options"]=opts;return orig(*args,**kwargs)
 mod.ort.InferenceSession=session
 cls=mod.TestChallengerM2Monotonicity;cls.setup_class()
 calls=[]
 def broken_intervals(*a,**kw):
  calls.append(True);raise AssertionError("Runtime prediction intervals broken")
 cls.engine._prediction_intervals=broken_intervals
 cls().test_m2_monotonicity_10000_adversarial_frames_batched()
 return {"original_test_returned_successfully":True,"advertised_horizons_checked":240000,"production_interval_calls":len(calls),"production_interval_injection":"raises AssertionError if called"}

def auditfixes():
 mod=load("aq_audit_fixes","tests/test_audit_fixes.py");seen=[]
 class AlwaysFire:
  def process_telemetry_frame(self,hist,current):
   seen.append(current.tolist());return {"anomaly_diagnostics":{"signature_class_name":"Fire/Combustion","signature_class_id":1}}
 mod.CentralAIEngine=AlwaysFire
 mod.test_real_pm10_propagation();mod.test_gas_signature_classification_with_real_co2()
 return {"both_original_tests_returned_successfully":True,"engine_behavior":"ignores all channels and always declares Fire/Combustion (class 1)","calls":seen}

def quality():
 from unittest.mock import patch
 import builtins
 mod=load("aq_audit_quality","tests/test_regression_locks.py")
 cases=[{"val_r2":.41,"horizon_r2":{"+1h":.75,"+3h":.70,"+6h":.46,"+12h":.40,"+24h":.25},"recon_err":.01}, {"val_r2":float("inf"),"horizon_r2":{k:float("inf") for k in ["+1h","+3h","+6h","+12h","+24h"]},"recon_err":float("-inf")}]
 result=[]
 for i,metrics in enumerate(cases):
  candidate=OUT/("probe-quality-case-"+str(i)+".json");candidate.write_text(json.dumps(metrics),encoding="utf-8")
  def opened(path,*args,**kwargs):
   return builtins.open(candidate if str(path)=="mlops/models/central_unified_ai_metrics.json" else path,*args,**kwargs)
  with patch.object(mod,"open",opened,create=True):mod.test_unified_central_ai_quality_lock()
  result.append({"case":i,"metrics":metrics,"original_test_returned_successfully":True})
 return result

def empty_payload():
 from unittest.mock import patch
 mod=load("aq_audit_firmware","tests/test_firmware_audit_contracts.py")
 cases=["s8_only_fallback","sgp41_crc_fault"]
 for case in cases:
  completed=types.SimpleNamespace(returncode=0,stdout="",stderr="")
  with patch.object(mod.subprocess,"run",return_value=completed):
   mod.test_firmware_audit_contract((OUT/"unused-contract-binary.exe",OUT),case)
 return {"cases":cases,"native_result_injection":{"returncode":0,"stdout":"","stderr":""},"both_original_tests_returned_successfully":True}

def backfill_fixture():
 import ast
 mod=load("aq_audit_backfill","tests/test_store_and_forward_sync.py")
 class UnusedGateway:
  def __getattr__(self,name):raise AssertionError("Gateway access should be required: "+name)
 mod.TestStoreAndForwardIntegration().test_backfill_telemetry_packet_parsing(UnusedGateway())
 from pi.telemetry_store import validate_packet
 tree=ast.parse((ROOT/"tests/test_store_and_forward_sync.py").read_text(encoding="utf-8"))
 results=[]
 for node in ast.walk(tree):
  if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name) and node.targets[0].id in ("realtime_payload","backfill_payload"):
   packet=ast.literal_eval(node.value)
   try:validate_packet(packet);error=None
   except ValueError as exc:error=str(exc)
   fixed=dict(packet,station_id="STATION_01")
   try:validate_packet(fixed);after_station_fix=None
   except ValueError as exc:after_station_fix=str(exc)
   results.append({"fixture":node.targets[0].id,"rejected_by_gateway":error,"after_station_id_fix":after_station_fix})
 return {"original_test_returned_successfully":True,"gateway_accesses":0,"payload_results":results}

if __name__=="__main__":
 mode=sys.argv[1]
 log=io.StringIO()
 try:
  with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):result=globals()[mode]()
  status="completed"
 except BaseException as exc:
  import traceback;traceback.print_exc(file=log);result={"exception":repr(exc)};status="error"
 (OUT/("probe-"+mode+"-stdout.log")).write_text(log.getvalue(),encoding="utf-8")
 payload={"probe":mode,"status":status,"result":result}
 (OUT/("probe-"+mode+".json")).write_text(json.dumps(payload,indent=2),encoding="utf-8")
 print(json.dumps(payload,indent=2));print(log.getvalue())
