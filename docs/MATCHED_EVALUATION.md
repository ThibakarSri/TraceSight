# Testing the TraceSight hypothesis

Does retaining compatible histories reduce wrong firm diagnoses at matched
decision coverage after hiding reviewed completion events? This development
study separates that question from observed ranking performance.

## Development findings

Each system was withheld in turn. Models used the archived eight features
and fitted preprocessing only on the other two systems. The archive was
already exposed during development. A required root absent from the
candidate set counts as a miss. The root-present column limits possible hits.

| Withheld system | Cases | Root present | LR C=0.1 Top-1 | Forest Top-1 | Error rate Top-1 |
|---|---:|---:|---:|---:|---:|
| hs | 32 | 15 | 3 | 10 | 1 |
| otel-demo | 8 | 3 | 0 | 1 | 0 |
| ts | 50 | 47 | 2 | 3 | 10 |
| Total | 90 | 65 | 5 | 14 | 11 |

Performance varies by system. The simple error-rate baseline won on ts.
The archive lacks paired-window features. The 20-feature experiment below
uses a different candidate inventory on eight of these same incidents.

### Keeping the normal window and removing abnormal records

| Removed | Paired LR Top-1 | Unique leaders | Wrong unique leaders |
|---|---:|---:|---:|
| None | 7/8 | 8 | 1 |
| All logs | 7/8 | 8 | 1 |
| All client spans | 4/8 | 8 | 4 |
| All spans | 0/8 | 5 | 5 |
| All logs and spans | 0/8 | 0 | 0 |

Point ranks break ties alphabetically. Unique leaders exclude ties and carry
no execution guarantee. Removing both channels left no unique leaders, so
the firm error rate is undefined. The 17 variants include three seeds at
50% removal probability per intervention. Repeated masks share incidents.
Each case keeps its original out-of-fold scorer and candidate set. Missing
spans also change join features. This stress test cannot identify the cause
of missing data. Two runs reproduced the same transfer and masking aggregates.

Across 136 observed diagnosis calls, median wall and CPU times were both
12.35 ms. Peak process RSS was 351,109,120 bytes in this Linux workspace.
These descriptive measurements include feature extraction and checking
the review gate, exclude file loading from each timed call, and include
imports and loaded data in the process RSS. History search was blocked.

## Paired completion protocol

Screen each case once before masking. Require evidence for every modelled
attempt and at least one reviewed successful completion in scope. Keep
the scorer, normal evidence, candidate inventory, independent attempt
identities, weight and budgets fixed. Hide only those completion logs.
Recompute features and constraints from surviving records. Evaluate original
and masked cohorts separately, including incomplete searches and conflicts.

For each cohort use the joint method's firm count as the target. For the
first-feasible-history and observed-only controls, retain the same number
of unique leaders by decreasing first-to-second score gap. The chosen
incidents can differ. Zero coverage, insufficient control decisions or a
tie at the cutoff makes that comparison inconclusive. Negative joint minus
control error favours joint reasoning. This is a descriptive cohort comparison,
not a deployable threshold. Report shortlist root inclusion and size too.

The eight real cases have no supplied approved attempt reviews. All eight
were excluded. The hypothesis remains open. The zero weight is a control.
No weight has been selected. Do not infer completion from a missing log.

## Reproduction

Install the ml and dev extras. Use the private paths in DECEMBER.md and
the paired fold manifest from OBSERVED_SCORING.md. Run from the repository root.

```bash
export PYTHONPATH=src
FOLDS=local_runs/scoring/paired_PRIVATE.json
python -m experiments.learned_scoring.cross_system "$LEDGER" "$PILOT" local_runs/transfer.json
python -m experiments.learned_scoring.masking_study "$LEDGER" "$RAW" "$LABELS" "$FOLDS" local_runs/stress
python -m experiments.learned_scoring.completion_replay "$LEDGER" "$RAW" "$LABELS" "$FOLDS" local_runs/screen.json --weight 0
```

When independent evidence is available, supply --reviews with a private
JSON object keyed by hashed incident ID. Each value contains reviews and
attempts arrays as in the diagnosis configuration. Use only genuine reviewed
attestations. Repeat per predeclared development weight. Freeze the protocol
and select the weight before independent testing. Keep private manifests local.
