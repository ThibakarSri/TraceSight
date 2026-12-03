import importlib.util
from pathlib import Path
import pandas as pd
import pytest
spec=importlib.util.spec_from_file_location('screen',Path(__file__).parents[1]/'experiments/witness_verification/screen.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
T='a'*32; S='b'*16

def frames(message='Charge request received.', service='payment', trace=T, span=S):
    log=pd.DataFrame([dict(trace_id=trace,span_id=span,service_name=service,message=message)])
    sp=pd.DataFrame([dict(trace_id=T,span_id=S,service_name='payment',span_name='Charge')])
    return log,sp

@pytest.mark.parametrize('message,rule',[('Charge request received.','WR-06'),('Transaction complete.','WR-07')])
def test_candidate_is_never_verified(message,rule):
    l,s=frames(message); r,c=m.screen_frames(l,s,'i','otel-demo');assert r['exact_match_log_rows']==1
    assert c[0]['candidate_rule']==rule and c[0]['context_status']=='unique_context'
    assert not c[0]['verified'] and not c[0]['execution_constraint_enabled']

def test_duplicate_context():
    l,s=frames();r,c=m.screen_frames(l,pd.concat([s,s]),'i','otel-demo');assert c[0]['context_status']=='duplicate_context' and not c[0]['verified']

def test_unmatched_context():
    l,s=frames(span='c'*16);r,c=m.screen_frames(l,s,'i','otel-demo');assert c[0]['context_status']=='unmatched_context' and r['exact_match_log_rows']==0

def test_zero_id_invalid():
    l,s=frames(trace='0'*32);assert m.screen_frames(l,s,'i','otel-demo')[0]['exact_match_log_rows']==0

@pytest.mark.parametrize('message,service,system',[('success','payment','otel-demo'),('Charge request received.','checkout','otel-demo'),('Charge request received.','payment','ts')])
def test_wrong_source_or_generic(message,service,system):
    l,s=frames(message,service);assert not m.screen_frames(l,s,'i',system)[1]

def test_empty_no_facts():
    l,s=frames();r,c=m.screen_frames(l.iloc[:0],s,'i','otel-demo');assert r['certified_execution_witnesses']==0 and c==[]
