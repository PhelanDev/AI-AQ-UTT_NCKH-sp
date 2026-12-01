from pathlib import Path
import json, joblib, numpy as np, warnings, gc
root=Path(r'D:\AQ'); out=Path(r'C:\Users\LEGION\AppData\Local\Temp\aq-comprehensive-20261130-main\joblib-inspection.jsonl')
with out.open('w',encoding='utf-8') as f:
 for path in sorted((root/'mlops/runs').rglob('*.joblib')):
  row={'path':path.relative_to(root).as_posix(),'inspection':'deserialized local historical experiment; structural attributes only, no retraining'}
  try:
   with warnings.catch_warnings(record=True) as warn:
    obj=joblib.load(path)
   row['warnings']=[str(w.message) for w in warn]
   seen=set(); models=[];arrays=[]
   def visit(value,label,depth=0):
    if id(value) in seen or depth>5:return
    seen.add(id(value))
    if isinstance(value,np.ndarray):
     r={'label':label,'shape':list(value.shape),'dtype':str(value.dtype)}
     if value.dtype.kind in 'biufc':r['all_finite']=bool(np.isfinite(value).all())
     arrays.append(r)
    elif isinstance(value,dict):
     for k,v in value.items():visit(v,label+'.'+str(k),depth+1)
    elif isinstance(value,(list,tuple)):
     for i,v in enumerate(value):visit(v,label+f'[{i}]',depth+1)
    elif hasattr(value,'predict'):
     r={'label':label,'class':type(value).__module__+'.'+type(value).__name__}
     for a in ['n_features_in_','n_outputs_','n_estimators','tree_count_','feature_names_in_']:
      try:
       v=getattr(value,a)
       if isinstance(v,np.ndarray):v=v.tolist()
       elif isinstance(v,np.generic):v=v.item()
       if isinstance(v,(str,int,float,list,bool,type(None))):r[a]=v
      except Exception:pass
     models.append(r)
   visit(obj,'root')
   row.update(status='loaded',root_type=type(obj).__name__,models=models,arrays=arrays)
   del obj;gc.collect()
  except Exception as exc:row.update(status='error',error_type=type(exc).__name__,error=str(exc))
  f.write(json.dumps(row,ensure_ascii=False)+'\n'); f.flush()
  print(row['path'],row['status'],len(row.get('models',[])),flush=True)
