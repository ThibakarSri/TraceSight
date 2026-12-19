"""Exposed OTel development cases only. Never open reserved groups.
Feature creation and label attachment are separate steps. Outputs stay private.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import pandas as pd
from tracesight.telemetry import load_case, valid_identifier
from tracesight.features import extract, FEATURES
from tracesight.ranking import ranking_metrics
from tracesight.scoring import fit
from tracesight.history import compile_case, SemanticGateBlocked


def prepare(ledger, root):
    result = []
    for row in ledger['groups']:
        if row['partition'] != 'development' or not row['pilot'] or row['system'] != 'otel-demo':
            continue
        group = row['group']
        if not re.fullmatch(r'[A-Za-z0-9_-]+', group):
            raise ValueError('Invalid group')
        directory = root / 'cases' / group
        inventory = set()
        from tracesight.adapters import file_hash
        normal_hashes = {}
        for kind in ('logs', 'traces'):
            path = directory / f'normal_{kind}.parquet'
            normal_hashes[kind] = file_hash(path)
            names = pd.read_parquet(path, columns=['service_name']).service_name
            inventory.update(v.strip() for v in names if isinstance(v, str) and valid_identifier(v.strip()))
        case = load_case(directory, row['system'], topology=inventory)
        rows = extract(case)
        try:
            compile_case(case, [], [], {s: 0 for s in case.candidates}, base_reference='development gate check')
        except SemanticGateBlocked:
            gate = 'blocked_no_reviewed_attempts'
        else:
            raise AssertionError('Unreviewed case unexpectedly modelled')
        result.append(dict(group=group, incident=case.incident, candidates=list(case.candidates),
                           hashes=case.hashes, normal_hashes=normal_hashes, features=rows, gate=gate))
    return result


def evaluate(cases, labels):
    if len(cases) < 3 or len({r['incident'] for r in cases}) != len(cases):
        raise ValueError('Need distinct development groups')
    roots = {}
    for row in cases:
        label = json.loads((labels / 'cases' / row['group'] / 'label.json').read_text())
        if label['case'] != row['group'] or label['system'] != 'otel-demo':
            raise ValueError('Label mismatch')
        roots[row['incident']] = [f['service'] for f in label['faults'] if f['role'] == 'required']
        if not roots[row['incident']]:
            raise ValueError('Missing required labels')
    predictions = {k: [] for k in ('lr_c_0.1', 'lr_c_1', 'error_rate')}
    partitions = []
    for test in cases:
        train = [r for r in cases if r['incident'] != test['incident']]
        ids = sorted(r['incident'] for r in train)
        reference = sha256(json.dumps(ids).encode()).hexdigest()
        x, y = [], []
        for r in train:
            for s, features in r['features'].items():
                x.append(features)
                y.append(int(s in roots[r['incident']]))
        partitions.append(dict(train=ids, validation=test['incident']))
        for c in (.1, 1):
            model = fit(x, y, training_reference=reference, c=c)
            scores = model.predict(test['features'])
            predictions[f'lr_c_{c}'].append(_rank(test, roots, scores))
        scores = {s: (f['log_error_rate'] or 0) + (f['span_error_rate'] or 0)
                  for s, f in test['features'].items()}
        predictions['error_rate'].append(_rank(test, roots, scores))
    return {'status': 'exploratory_development_leave_one_group_out',
            'cases': len(cases), 'rows': sum(len(r['candidates']) for r in cases),
            'observed_feature_values': {k: sum(f[k] is not None for r in cases for f in r['features'].values()) for k in FEATURES},
            'semantic_gate_blocked': sum(r['gate'] == 'blocked_no_reviewed_attempts' for r in cases),
            'metrics': {k: ranking_metrics(v) for k, v in predictions.items()}}, partitions


def _rank(row, roots, scores):
    return dict(incident=row['incident'], candidates=row['candidates'], roots=roots[row['incident']],
                ranking=sorted(scores, key=lambda s: (-scores[s], s)))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('ledger', type=Path)
    p.add_argument('raw', type=Path)
    p.add_argument('labels', type=Path)
    p.add_argument('output', type=Path)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    cases = prepare(json.loads(a.ledger.read_text()), a.raw)
    (a.output / 'features_PRIVATE.json').write_text(json.dumps(cases, allow_nan=False, indent=2))
    report, partitions = evaluate(cases, a.labels)
    (a.output / 'partitions_PRIVATE.json').write_text(json.dumps(partitions, indent=2))
    (a.output / 'aggregate.json').write_text(json.dumps(report, allow_nan=False, indent=2))
    print(json.dumps(report, indent=2))
