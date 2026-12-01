from pathlib import Path
import json, os, hashlib
import numpy as np, torch, onnx
root=Path.cwd(); out=Path(os.environ['TEMP'])/'aq-comprehensive-20261130-main'; records=[]
for p in sorted((root/'mlops/models').iterdir()):
 rec={'path':p.relative_to(root).as_posix(),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
 try:
  if p.suffix=='.json':
   d=json.loads(p.read_text(encoding='utf-8')); rec['metadata']=d
  elif p.suffix=='.pt':
   d=torch.load(p,map_location='cpu',weights_only=True)
   rec['tensors']={k:{'shape':list(v.shape),'dtype':str(v.dtype),'finite':bool(torch.isfinite(v).all()),'numel':v.numel()} for k,v in d.items() if isinstance(v,torch.Tensor)}
  elif p.suffix=='.onnx':
   m=onnx.load(str(p)); onnx.checker.check_model(m,full_check=True)
   rec['inputs']={v.name:[d.dim_value or d.dim_param for d in v.type.tensor_type.shape.dim] for v in m.graph.input}; rec['outputs']={v.name:[d.dim_value or d.dim_param for d in v.type.tensor_type.shape.dim] for v in m.graph.output}; rec['checker']='passed'
  rec['status']='read'
 except Exception as e: rec['status']='error'; rec['error']=str(e)
 records.append(rec)
 print(p.name,rec['status'],flush=True)
(out/'models.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
for p in sorted((root/'mlops/runs').rglob('*.npz')):
 with np.load(p,allow_pickle=False) as f:
  rec={'path':p.relative_to(root).as_posix(),'arrays':{k:{'shape':list(f[k].shape),'dtype':str(f[k].dtype),'finite':bool(np.isfinite(f[k]).all()) if np.issubdtype(f[k].dtype,np.number) else None} for k in f.files}}
 with (out/'npz.jsonl').open('a',encoding='utf-8') as f: f.write(json.dumps(rec)+'\n')
print('done')
