import json
from pathlib import Path
import pytest
from tracesight.model import from_dict
from tracesight.integration import with_learned_scores,score_and_infer
from tracesight.decision_evaluation import evaluate_decisions
ROOT=Path(__file__).parents[1]

def problem():return from_dict(json.loads((ROOT/'examples/joint_stable.json').read_text()))

def test_integration_preserves_scope():
    p=problem();base={s:.5 for s in p.services};q=with_learned_scores(p,base,scorer_reference='fixture',history_weight=.1,weight_reference='fixture')
    assert p.constraints==q.constraints and p.variables==q.variables and p.services==q.services and p.scope==q.scope
    assert q.base==base and p.base!=q.base
    assert all(abs(a.value*.1-b.value)<1e-9 for a,b in zip(p.terms,q.terms))
    assert score_and_infer(p,base,scorer_reference='fixture',history_weight=.1,weight_reference='fixture')['complete']

def test_missing_candidate_rejected():
    with pytest.raises(ValueError):with_learned_scores(problem(),{},scorer_reference='fixture',history_weight=1,weight_reference='fixture')

def test_incomplete_never_stable():
    p=problem(); r=score_and_infer(p,{s:.5 for s in p.services},scorer_reference='fixture',history_weight=1,weight_reference='fixture',max_assignments=1)
    assert r['status']=='computation_incomplete' and not r['stable_first']

def test_denominators():
    def rec(i,roots,status,winner=[],shortlist=[]):return dict(incident=str(i),roots=roots,candidates=['A','B'],output=dict(status=status,stable_first=winner,undominated_candidates=shortlist,complete=status!='computation_incomplete'))
    r=evaluate_decisions([rec(1,['A'],'stable',['A']),rec(2,['C'],'stable',['B']),rec(3,['B'],'ambiguous',shortlist=['A','B']),rec(4,['A'],'conflict'),rec(5,['A'],'computation_incomplete')]);assert r['coverage']==.4 and r['firm_error_any_required']==.5 and r['root_present_incidents']==4 and r['ambiguous_shortlist_any_root_rate']==1 and r['computation_incomplete_rate']==.2
    r=evaluate_decisions([rec(1,['A'],'conflict')]);assert r['firm_error_any_required'] is None and r['coverage']==0

def test_duplicate_incident_rejected():
    r=dict(incident='1',roots=['A'],candidates=['A'],output=dict(status='stable',stable_first=['A'],complete=True))
    with pytest.raises(ValueError):evaluate_decisions([r,r])
