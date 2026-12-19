"""Screen raw ops-lite records for human semantic review, never certify by text match.

Only explicit abnormal logs/traces are downloaded. No labels or causal graphs.
Outputs are local/private; exact message text can contain identifiers.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import zipfile
import pandas as pd

REVISION = '581eba39d0bfd2d397eded6cd7cbe3303255521a'
REPO = 'anon-ops/ops-lite'
KEY = ['trace_id', 'span_id', 'service_name']
CANDIDATES = {'Charge request received.': 'WR-06', 'Transaction complete.': 'WR-07'}


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1024*1024), b''):
            h.update(b)
    return h.hexdigest()


def historical(archive):
    with zipfile.ZipFile(archive) as z:
        d = pd.read_csv(z.open('cases.csv'))
        summary = json.loads(z.read('summary.json'))
    if summary['revision'] != REVISION or len(d) != 455 or d.name.duplicated().any():
        raise ValueError('Unexpected historical audit identity')
    out = {}
    for system, g in d.groupby('system'):
        out[system] = {'cases': len(g), 'exact_association_cases': int(g.abnormal_exact_matched_log_rows.gt(0).sum()),
          'nonempty_message_cases': int(g.abnormal_log_message_nonempty_rows.gt(0).sum()),
          'nonempty_template_cases': int(g.abnormal_log_template_nonempty_rows.fillna(0).gt(0).sum()),
          'duplicate_span_key_cases': int(g.abnormal_span_key_duplicate_rows.gt(0).sum()),
          'explicit_attempt_column_cases': int(g.abnormal_explicit_attempt_column.eq(True).sum())}
    # Deterministic first 3 cases with association per system. No labels used.
    selected = d[d.abnormal_exact_matched_log_rows.gt(0)].sort_values('name').groupby('system').head(3)
    return {'revision': REVISION, 'historical_audit_sha256': sha(archive), 'systems': out,
            'scope': 'historical structural audit reanalysis; not raw telemetry or event certification',
            'semantic_witnesses_certified': 0}, selected[['name','system']].to_dict('records')


def key(row):
    vals = tuple(str(row.get(k,'')) if pd.notna(row.get(k,'')) else '' for k in KEY)
    if not all(v.strip() for v in vals): return None
    if not re.fullmatch(r'[0-9a-fA-F]{32}', vals[0]) or not re.fullmatch(r'[0-9a-fA-F]{16}', vals[1]): return None
    if set(vals[0]) == {'0'} or set(vals[1]) == {'0'}: return None
    return (vals[0].lower(),vals[1].lower(),vals[2])


def screen_frames(logs, spans, incident, system):
    for df in (logs,spans):
        if not set(KEY).issubset(df.columns): raise ValueError('Missing identity columns')
    if 'message' not in logs: raise ValueError('Missing message column')
    # Preserve physical row numbers. Even identical duplicate rows are flagged for review.
    index = {}
    for i,row in enumerate(spans.to_dict('records')):
        k = key(row)
        if k: index.setdefault(k,[]).append((i,row))
    matches, counts, review = 0, Counter(), []
    for i,row in enumerate(logs.to_dict('records')):
        k = key(row); linked = index.get(k,[]) if k else []
        if linked: matches += 1
        msg = row.get('message')
        if not isinstance(msg,str): continue
        # Exact text only; no generic success/error/timeout heuristics.
        if system != 'otel-demo' or row.get('service_name') != 'payment' or msg.strip() not in CANDIDATES: continue
        state = 'unmatched_context' if not linked else 'duplicate_context' if len(linked)>1 else 'unique_context'
        counts[state]+=1
        span = linked[0][1] if len(linked)==1 else {}
        review.append({'incident':incident,'system':system,'candidate_rule':CANDIDATES[msg.strip()],
          'log_row':i,'span_rows':[x[0] for x in linked],'context_status':state,
          'trace_id':k[0] if k else None,'span_id':k[1] if k else None,'service':row.get('service_name'),
          'message':msg,'span_name':span.get('span_name'),'span_kind':span.get('attr.span_kind'),
          'parent_span_id':span.get('parent_span_id'),'span_status':span.get('attr.status_code'),
          'verified':False,'source_revision_verified':False,'attempt_identity_verified':False,
          'execution_constraint_enabled':False})
    return {'incident':incident,'system':system,'log_rows':len(logs),'span_rows':len(spans),
            'charged_columns':[col for col in spans if col.endswith('demo.payment.charged')],
            'invalid_log_keys':sum(key(row) is None for row in logs.to_dict('records')),
            'invalid_span_keys':len(spans)-sum(map(len,index.values())),
            'repeated_span_keys':sum(len(group)>1 for group in index.values()),
            'exact_match_log_rows':matches,'candidate_log_rows':len(review),'candidate_context_counts':dict(counts),
            'certified_execution_witnesses':0}, review


def main():
    p=argparse.ArgumentParser(); p.add_argument('--audit-archive',type=Path,required=True); p.add_argument('--raw-root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--download',action='store_true');p.add_argument('--all-otel',action='store_true',help='Screen all 32 historical OTel incidents instead of 3 OTel samples (development only)');
    p.add_argument('--ledger', type=Path, help='Limit screening to the eight exposed OTel pilot groups')
    a=p.parse_args()
    hist,cases=historical(a.audit_archive)
    if a.ledger:
        if a.all_otel:
            p.error("Cannot broaden a pilot screen")
        ledger = json.loads(a.ledger.read_text())
        if ledger["audit_sha256"] != sha(a.audit_archive):
            p.error("Wrong audit archive")
        cases = [{"name": row["group"], "system": row["system"]}
                 for row in ledger["groups"] if row["pilot"] is True
                 and row["system"] == "otel-demo" and row["partition"] == "development"]
        if len({c["name"] for c in cases}) != 8 or len(cases) != 8:
            p.error("Expected eight OTel development groups")
    if a.all_otel:
        with zipfile.ZipFile(a.audit_archive) as z: d=pd.read_csv(z.open('cases.csv'))
        cases=[c for c in cases if c['system']!='otel-demo']+d[d.system.eq('otel-demo')][['name','system']].sort_values('name').to_dict('records')
    a.output.mkdir(parents=True,exist_ok=True)
    (a.output/'historical_screen.json').write_text(json.dumps(hist,indent=2))
    (a.output/'selected_development_cases.json').write_text(json.dumps(cases,indent=2))
    reports=[]; candidates=[]; errors=[]
    for c in cases:
        name=c['name']; system=c['system']
        if not re.fullmatch(r'[A-Za-z0-9_-]+',name): raise ValueError('Unsafe case path')
        try:
            paths=[]
            for file in ('abnormal_logs.parquet','abnormal_traces.parquet'):
                rel=f'cases/{name}/{file}'
                if a.download:
                    from huggingface_hub import hf_hub_download
                    path=Path(hf_hub_download(repo_id=REPO,repo_type='dataset',revision=REVISION,filename=rel,local_dir=a.raw_root))
                else: path=a.raw_root/rel
                paths.append(path)
            logs,spans=(pd.read_parquet(x) for x in paths)
            report,rows=screen_frames(logs,spans,name,system)
            hashes={'logs_sha256':sha(paths[0]),'traces_sha256':sha(paths[1])}
            report.update(hashes);report['download_revision']=REVISION if a.download else 'local bytes; correspondence unverified'
            for row in rows: row.update(hashes); row['dataset_revision_requested']=REVISION
            reports.append(report);candidates.extend(rows)
        except Exception as exc:
            errors.append({'incident':name,'error':type(exc).__name__+': '+str(exc)})
    result={'selected_cases':len(cases),'processed_cases':len(reports),'failed_cases':len(errors),
            'candidate_rows':len(candidates),'certified_execution_witnesses':0,'reports':reports,'errors':errors,
            'status':'manual_semantic_review_required' if reports else 'blocked_no_raw_data'}
    (a.output/'screen_summary.json').write_text(json.dumps(result,indent=2,default=str))
    (a.output/'candidate_records_PRIVATE.jsonl').write_text(''.join(json.dumps(x,default=str)+'\n' for x in candidates))
    print(json.dumps({k:v for k,v in result.items() if k not in ('reports','errors')},indent=2))
    if not reports: raise SystemExit(2)

if __name__=='__main__': main()
