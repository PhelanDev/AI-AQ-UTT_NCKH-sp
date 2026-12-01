"""Train-only source diagnostic; never opens historical test CSV."""
import csv,json,random,sys
from datetime import datetime,timedelta
from pathlib import Path
import numpy as np,torch
from torch import nn
sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
from mlops.scripts.train_and_quantize_standard_mlp_lite import firmware_sensor_values,regression_metrics
output=Path(__file__).parent
torch.set_num_threads(2);torch.manual_seed(42)
rows=[]
with open('mlops/data/real_collocation_hourly.csv',encoding='utf8') as f:
 for r in csv.DictReader(f):
  try:
   ref,a,b,rh,temp=[float(r[k]) for k in ['conc','pm2.5_cf_1_a','pm2.5_cf_1_b','humidity_a','temp_Celsius']]
   t=datetime.fromisoformat(r['date2'])
   if ref>.5 and min(a,b)>.5 and rh>5:rows.append((t,ref,a,b,rh,temp))
  except ValueError:pass
rows.sort(key=lambda x:x[0]);cut=rows[int(.75*len(rows))][0]
rows=[r for r in rows if r[0]<=cut]
selection_start=rows[int(.9*len(rows))][0]
X=[];y=[];is_fit=[]
for t,ref,a,b,rh,temp in rows:
 if selection_start-t<=timedelta(hours=48) and t<selection_start:continue
 pm=round((a+b)/2,2);diff=round(abs(a-b),2)
 ratio=float(np.clip(.76-.14*rh/100-.05*diff/max(pm,1),.45,.85));used,r=firmware_sensor_values(pm,diff,round(ratio,3))
 if used<=.5:continue
 X.append([np.log1p(used),np.log1p(diff),temp,rh]);y.append(ref);is_fit.append(t<selection_start)
X=np.array(X,np.float32);y=np.array(y,np.float32);is_fit=np.array(is_fit)
mean=X[is_fit].mean(0);sd=np.maximum(X[is_fit].std(0),1e-6)
Xn=torch.from_numpy((X-mean)/sd);Y=torch.from_numpy(y)
idx=np.flatnonzero(is_fit);v=np.flatnonzero(~is_fit)
print('chronological train/selection:',len(idx),len(v),'selection starts',selection_start,flush=True)
for bound in [True,False]:
 torch.manual_seed(42)
 model=nn.Sequential(nn.Linear(4,64),nn.SiLU(),nn.Linear(64,64),nn.SiLU(),nn.Linear(64,1))
 opt=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=1e-4);rng=np.random.default_rng(42)
 pm=torch.expm1(torch.from_numpy(X[:,0]));best=-float('inf');stale=0
 for epoch in range(1,81):
  model.train()
  for batch in np.array_split(rng.permutation(idx),max(1,len(idx)//1024)):
   raw=model(Xn[batch]).squeeze(1)
   pred=pm[batch]*(.25+.8*torch.sigmoid(raw)) if bound else torch.nn.functional.softplus(raw)
   loss=((pred-Y[batch])**2).mean()
   opt.zero_grad();loss.backward();opt.step()
  model.eval()
  with torch.no_grad():
   raw=model(Xn[v]).squeeze(1);pred=pm[v]*(.25+.8*torch.sigmoid(raw)) if bound else torch.nn.functional.softplus(raw)
  m=regression_metrics(y[v],pred.numpy())
  if m['r2']>best:
   best=m['r2'];stale=0
   report={'training_only':True,'architecture':'4-64-64-1 SiLU','bounded':bound,'epoch':epoch,'fit':len(idx),'selection':len(v),'selection_start':selection_start.isoformat(),'metrics':m}
   (output/f'source-diagnostic-{bound}.json').write_text(json.dumps(report,indent=2)+'\n')
  else:stale+=1
  if epoch%10==0:print(bound,epoch,'best',best,'current',m,flush=True)
  if stale>=20:break
 print('DONE',bound,'best',best,flush=True)
