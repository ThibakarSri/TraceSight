# Real-data witness verification — gate 1

The historical structural audit is not a witness certification. This experiment identifies candidate observations from the pinned dataset for independent review. It never produces a verified execution fact solely because a message or span matches. It scans the two upstream Payment candidate messages only in the OTel Demo payment service; other systems are structural controls. Exact matching is deliberately conservative; decorated or structured message forms may be missed. A zero match is not proof of absence. All raw outputs are private development records.

## Run locally or in Colab
Python 3.11+; install `python -m pip install -e '.[data,dev]' huggingface_hub`. Keep the original `TraceSight_OpenRCA_Full_Structural_Audit_2026-11-01.zip` in a private directory. Run from repository root, substituting its real local path:

```bash
python experiments/witness_verification/screen.py \
  --audit-archive /path/to/TraceSight_OpenRCA_Full_Structural_Audit_2026-11-01.zip \
  --raw-root raw --output local_runs/witness_review --download
```

For already downloaded raw files omit `--download`; expected layout is `raw/cases/<case>/abnormal_logs.parquet` and `abnormal_traces.parquet`. Local bytes are hashed but pinned-revision correspondence is not established merely by providing a local path. By default the script selects the lexicographically first three associated cases per system from the historical audit, without root labels. For wider OTel screening, add `--all-otel` (32 OTel incidents plus six structural controls). Reserve genuinely untouched incident groups for final evaluation before looking at more raw records. Every inspected incident is development-exposed. Download only after confirming permitted use and institutional requirements. Never publish `local_runs/` or `raw/`.

## Read outputs
- `historical_screen.json`: aggregate reanalysis of original 455-case report.
- `selected_development_cases.json`: IDs for development tracking only.
- `screen_summary.json`: processed, failed, matching and candidate counts; hashes and provenance.
- `candidate_records_PRIVATE.jsonl`: original log and span row references, exact message and context status, all unverified. No raw content in public outputs.

## Manual evidence gate (not automated)
For each candidate, complete `review_template.csv` privately. Use the dataset deployment image digest/build metadata or an independently traceable source revision matching that deployment; a current upstream main branch or dataset release ID alone is insufficient. Review exact emission site, path ordering, semantics and instrumentation version. Establish the same incident, request, operation and attempt using independent evidence; a trace/span triple alone is not proof of retry identity. Confirm unique context or resolve duplicates with a documented rule. Retain positive and negative examples (including unmatched, wrong retry, conflicting and missing records). Record source commit/path/line, record hashes/row references, what is and is not entailed, reviewer and decision. If any required condition is missing, keep the candidate disabled. Do not promote a Transaction complete log to successful operation return merely because its text sounds conclusive. Only an approved rule with scope mapping and provenance can be translated into the existing witness compiler; no application rule is automatically enabled here. A source-site reached witness may require a new modeled variable rather than the existing `completed=yes` variable.

## Present status
The historical report was reanalysed; the raw scan could not run on actual Parquet data in this environment. No verified application execution rules yet. Nine synthetic screening tests exercise exact matches, ambiguity, invalid context, source filtering and absence. Do not claim real-data semantic certification. If source deployment or retry mapping remains unavailable, narrow the claim to verified observation types or redesign the dataset plan with supervisor approval; never manufacture execution facts.
