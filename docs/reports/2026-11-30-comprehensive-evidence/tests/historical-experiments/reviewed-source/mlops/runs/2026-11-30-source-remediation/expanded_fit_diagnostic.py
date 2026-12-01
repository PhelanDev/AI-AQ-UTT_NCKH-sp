"""Expand EPA fit only; select on original temporal holdout; freeze before test."""
import csv,json,sys
from datetime import datetime,timedelta
from pathlib import Path
import numpy as np,torch
sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
from mlops.scripts import train_and_quantize_standard_mlp_lite as lite
from mlops.scripts.collocation_lineage import recover_epa_training_lineage,chronological_epa_selection
root=Path(__file__).parent;torch.set_num_threads(2)
X,c,y,d,csv_index=lite.load_dataset('mlops/data/multisensor_training_set.csv',domain_tail=15000,return_domains=True,return_row_indices=True)
lineage=recover_epa_training_lineage('mlops/data/multisensor_training_set.csv','mlops/data/real_collocation_hourly.csv')
efit,eval_idx,split=chronological_epa_selection(lineage,csv_index,d)
simulation=np.flatnonzero(~d);rng=np.random.default_rng(42);rng.shuffle(simulation);nval=round(.1*len(simulation))
val_idx=np.concatenate([simulation[:nval],eval_idx]);fit_idx=np.concatenate([simulation[nval:],efit]);wet=X[val_idx,4]>75
boundary=datetime.fromisoformat(split['selection_start'])-timedelta(hours=48)
seen={row['source_row_index'] for row in lineage};extra=[]
with open('mlops/data/real_collocation_hourly.csv',encoding='utf8') as handle:
 for i,row in enumerate(csv.DictReader(handle)):
  try:
   stamp=datetime.fromisoformat(row['date2'])
   if i in seen or stamp>=boundary:continue
   ref,a,b,rh,temp=[float(row[k]) for k in ['conc','pm2.5_cf_1_a','pm2.5_cf_1_b','humidity_a','temp_Celsius']]
   if not np.isfinite([ref,a,b,rh,temp]).all() or not(ref>.5 and min(a,b)>.5 and rh>5):continue
   pm=round((a+b)/2,2);diff=round(abs(a-b),2)
   ratio=round(float(np.clip(.76-.14*(rh/100)-.05*diff/max(pm,1),.45,.85)),3)
   pm,ratio=lite.firmware_sensor_values(pm,diff,ratio)
   if pm<=.5:continue
   extra.append([pm,diff,ratio,temp,rh,ref])
  except (ValueError,KeyError):continue
extra=np.array(extra,np.float32);noise=np.random.default_rng(4242)
temp=extra[:,3];rh=extra[:,4];alpha=np.float32(17.27)*temp/(np.float32(237.7)+temp)+np.log(np.clip(rh,1,100)/np.float32(100))
dew=np.float32(237.7)*alpha/(np.float32(17.27)-alpha)
additional=np.column_stack([extra[:,:5],dew,np.round(noise.normal(420,10,len(extra)),1),np.round(noise.normal(100,8,len(extra)),1)]).astype(np.float32)
original=len(X);X=np.concatenate([X,additional]);y=np.concatenate([y,extra[:,5:6]]);c=np.concatenate([c,np.clip(extra[:,5:6]/extra[:,0:1],.25,1.05)])
d=np.concatenate([d,np.ones(len(extra),bool)]);fit_idx=np.concatenate([fit_idx,np.arange(original,len(X))])
lo=X[fit_idx].min(0);hi=X[fit_idx].max(0);norm=np.clip((X-lo)/np.maximum(hi-lo,1e-6),0,1)
torch.manual_seed(42);model=lite.StandardMLPLite();opt=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=1e-5)
train=torch.from_numpy(norm[fit_idx]);pm=torch.from_numpy(X[fit_idx,0:1]);rh=torch.from_numpy(X[fit_idx,4:5]);co2=torch.from_numpy(X[fit_idx,6:7]);target=torch.from_numpy(y[fit_idx]);ct=torch.from_numpy(c[fit_idx])
weights=tuple(torch.from_numpy(a) for a in lite.domain_loss_weights(y[fit_idx],d[fit_idx]));order=np.arange(len(fit_idx));train_rng=np.random.default_rng(1042)
best=-float('inf');stale=0;records=[]
print('Expanded fit:',len(fit_idx),'extra measured PM labels:',len(extra),'selection:',len(val_idx),flush=True)
for epoch in range(1,101):
 lite.train_epoch(model,train,pm,rh,co2,target,ct,opt,train_rng,order,batch_size=512,correction_version=2,loss_weights=weights)
 pred=lite.predict_firmware_path(model,norm[val_idx],X[val_idx],correction_version=2)
 sim=lite.regression_metrics(y[val_idx[:nval],0],pred[:nval]);epa=lite.regression_metrics(y[eval_idx,0],pred[nval:]);wet_metrics=lite.regression_metrics(y[val_idx,0][wet],pred[wet]);score=lite.validation_checkpoint_score(sim,epa,wet_metrics)
 record={'epoch':epoch,'score':score,'simulation':sim,'epa':epa,'wet':wet_metrics};records.append(record)
 if score>best+1e-4:
  best=score;stale=0;selected=record;state={k:v.detach().clone() for k,v in model.state_dict().items()}
 else:stale+=1
 if epoch%5==0:print(epoch,score,'best',best,flush=True)
 if stale>=25:break
model.load_state_dict(state);torch.save(state,root/'expanded-fit-diagnostic.pt')
(root/'expanded-fit-diagnostic-scaler.json').write_text(json.dumps({'x_min':lo.tolist(),'x_max':hi.tolist()},indent=2)+'\n')
# Freeze weights and scaler above before opening the historical test CSV.
Xt,_,yt=lite.load_dataset('mlops/data/multisensor_test_set.csv')
pt=lite.predict_firmware_path(model,np.clip((Xt-lo)/np.maximum(hi-lo,1e-6),0,1),Xt,correction_version=2)
report={'architecture':'unchanged 833-parameter Lite','additional_epa_fit_rows':len(extra),'fit_rows':len(fit_idx),'selection':selected,'epochs_run':epoch,'records':records,'source_fit_boundary_exclusive':boundary.isoformat(),'test_scope':'previously inspected historical test, opened after checkpoint freeze','test':{'overall':lite.regression_metrics(yt[:,0],pt),'epa':lite.regression_metrics(yt[-3000:,0],pt[-3000:]),'wet':lite.regression_metrics(yt[Xt[:,4]>75,0],pt[Xt[:,4]>75])},'gas_channels':'random proxies matching legacy training distribution; not measured gases','published':False}
(root/'expanded-fit-diagnostic.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({k:report[k] for k in ['additional_epa_fit_rows','selection','test','published']},indent=2),flush=True)
