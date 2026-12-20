# Paired development pilot

This study uses the 90 previously exposed OpenRCA 2.0 ops-lite incidents.
The other 365 registry entries are excluded. All comparisons here are exploratory.
The source revision is 581eba39d0bfd2d397eded6cd7cbe3303255521a.

## Reproduce

Install the ml and dev extras and run from the repository root. Use curl for
acquisition. Set LEDGER to the private registry produced by the witness
verification scripts or the pilot-only ledger in the private dataset package.
Use a fresh output directory for each study.

```bash
export PYTHONPATH=src
D=local_runs/paired90
RAW=$D/raw
LABELS=$D/evaluation
python -m experiments.learned_scoring.pilot_data "$LEDGER" "$RAW" "$LABELS"
python -m experiments.learned_scoring.prepare_pilot "$LEDGER" "$RAW" "$D/pilot90" --workers 2
python -m experiments.witness_verification.pilot_links "$LEDGER" "$RAW" "$D/pilot90" "$D/links90"
python -m experiments.learned_scoring.evaluate_pilot "$LEDGER" "$RAW" "$D/pilot90" "$LABELS" "$D"
python -m experiments.learned_scoring.completion_replay "$LEDGER" "$RAW" "$LABELS" "$D/paired_PRIVATE.json" "$D/gate.json" --weight 0
```

Cached Parquet files are checked for readable metadata. Preparation reads all
four inputs, records SHA-256 digests and keeps a fixed union of service names.
The evaluator checks those digests before loading labels. Use a clean cache
to fetch fresh copies. Empty channels remain in the study. Missing rates
stay blank in the feature export and are imputed within training folds.

## Private outputs

- features_PRIVATE.csv has one row per incident and candidate service.
  The first three columns identify the row. Only the remaining 20 numeric
  fields enter the paired model. See src/tracesight/window_features.py.
- roots_PRIVATE.csv stores required services separately, including any that
  never appear as candidates. Do not train on case identifiers or split by row.
- pilot90 stores feature rows, input hashes, deduplicated counts, resolution
  reasons and one example per observed service and operation per incident.
- links90 identifies sampled server contexts with a unique client parent in
  the same trace. Both span IDs must be unique. Row positions are zero-based
  in the original abnormal files. The client row refers to abnormal_traces.parquet.
- paired_PRIVATE.json contains frozen five-fold development predictions and
  scorer provenance. aggregate.json also reports leave-one-system-out transfer.
  The private package omits the original telemetry. Reacquire it with the ledger.

## Interpretation

A unique span association supports structural review. It cannot certify which
retry succeeded or prove deployment identity. Missing reviews block history
inference. Supply independently reviewed evidence using the format described
in MATCHED_EVALUATION.md. The zero-weight screen measures eligibility only.

Five-fold validation groups by incident. Transfer holds out one entire
system per fold. Top-k counts the first exact required service in the first
k positions, using service-name order for ties. Retrieval misses count in the
denominator. This metric does not score the full multi-fault set, optional
targets or equivalent aliases. Compare methods on identical candidate rows.
Keep the dataset, private manifests and answer keys out of public Git.

## Development run

| System | Incidents | Candidate rows | Any root | All roots | With review samples |
|---|---:|---:|---:|---:|---:|
| hs | 32 | 288 | 32 | 32 | 25 |
| otel-demo | 8 | 144 | 8 | 8 | 7 |
| ts | 50 | 1644 | 49 | 49 | 47 |

Six incidents have two required services. The union retrieved 95 of
96 required service memberships. The sampled review found
6986 linked caller/server/log examples across 62 incidents.
Each sample is the first reviewable log per service and operation per incident.
Additional links may exist. No independent attempt reviews were supplied.
The execution-history hypothesis remains open.

| Method | Five-fold Top-1 | Five-fold Top-3 | Transfer Top-1 | Transfer Top-3 |
|---|---:|---:|---:|---:|
| Error rate | 11/90 | 23/90 | 11/90 | 23/90 |
| Eight-feature LR | 16/90 | 39/90 | 5/90 | 20/90 |
| Paired LR without callers | 39/90 | 60/90 | 26/90 | 49/90 |
| Paired LR | 48/90 | 62/90 | 34/90 | 53/90 |
| Paired forest | 58/90 | 72/90 | 47/90 | 57/90 |

All listed LR models use C=0.1. The within-study controls also use the expanded
candidate list. These scores assess observed features only.
