"""Repeat historical LR pilot from its archived feature CSV, NOT a new held-out benchmark."""
import argparse,hashlib,json,zipfile
from pathlib import Path
import pandas as pd
import numpy as np
import sklearn
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from real_data_pilot import FEATURES,stable_hash

def run(archive):
    with zipfile.ZipFile(archive) as z:
        raw=z.read('tracesight/pilot_output/service_features.csv')
        from io import BytesIO
        d=pd.read_csv(BytesIO(raw))
        previous=json.loads(z.read('tracesight/pilot_output/results.json'))
    if d.duplicated(['case','service']).any() or not set(d.target.unique()) <= {0,1}: raise ValueError('Invalid rows')
    ids=sorted(d.case.unique(),key=stable_hash); cut=max(1,int(.7*len(ids)))
    train=d[d.case.isin(ids[:cut])].copy(); test=d[d.case.isin(ids[cut:])].copy()
    assert not set(train.case)&set(test.case)
    pipe=make_pipeline(SimpleImputer(strategy='constant',fill_value=0,add_indicator=True),StandardScaler(),LogisticRegression(max_iter=1000,class_weight='balanced',random_state=0))
    pipe.fit(train[FEATURES],train.target)
    test['lr']=pipe.predict_proba(test[FEATURES])[:,1]
    test['error']=test.log_error_rate.fillna(0)+test.span_error_rate.fillna(0)
    def metrics(column):
        ranks=[]
        for _,g in test.groupby('case'):
            ordered=g.sort_values([column,'service'],ascending=[False,True]);hit=np.flatnonzero(ordered.target.to_numpy());
            if len(hit): ranks.append(int(hit[0]+1))
        return {'root_present_cases':len(ranks),'top1_hits':sum(x==1 for x in ranks),'top3_hits':sum(x<=3 for x in ranks),'mrr':float(np.mean([1/x for x in ranks]))}
    return {'status':'historical_development_replay_not_final_evaluation','feature_sha256':hashlib.sha256(raw).hexdigest(),'sklearn_version':sklearn.__version__,'cases':len(ids),'train_cases':len(ids[:cut]),'held_out_cases':len(ids[cut:]),'train_rows':len(train),'held_out_rows':len(test),'lr':metrics('lr'),'error_rate':metrics('error'),'prior_report':{k:previous[k] for k in ['logistic_regression','simple_error_rate']},'real_history_integration':False}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=run(a.archive);a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
