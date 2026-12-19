# Observed service scoring experiments

## What changed

Five of eight previously exposed OTel incidents had no abnormal log or span rows for the required service. They shared the same eight-feature vector with other services absent from that window. The baseline broke ties alphabetically. For LR at C=0.1, ordering ties in the root's favour could have changed Top-1 from 0/8 to 4/8. Such a tie policy uses labels and is only a sensitivity bound.

The new schema adds 12 features to the existing eight. It compares log and span shares, error rates, HTTP 5xx rates, join fractions and log-transformed latency quantiles between abnormal and normal windows. It also measures caller count, caller error rate and changes in caller errors and p95 latency. Traffic shares describe relative observation volume. A missing denominator remains unknown.

A normal-window client span must match a server span via a unique parent ID in the same trace. Multiple observed targets for one caller and operation disable that route. The experiment assumes the route remains useful during the abnormal window. Routing changes and incomplete traces can invalidate that assumption. These features affect scores only. They add no execution constraints.

## Eight development incidents

Each fold trains on seven incidents. The 144 candidate rows use the same union of service names from both windows for every method. Each incident has one required root. The table reports counts out of eight.

| Method | Top-1 | Top-2 | Top-3 | Top-5 | MRR |
|---|---:|---:|---:|---:|---:|
| Error rate | 0 | 0 | 0 | 0 | .0649 |
| Original LR, C=0.1 | 0 | 0 | 0 | 2 | .1569 |
| Original LR, C=1 | 0 | 0 | 0 | 2 | .1521 |
| Paired LR without caller features, C=0.1 | 3 | 4 | 6 | 8 | .5771 |
| Caller error rate alone | 0 | 6 | 6 | 6 | .3913 |
| Paired LR, either C | 7 | 8 | 8 | 8 | .9375 |
| Paired random forest | 8 | 8 | 8 | 8 | 1.0000 |

The paired LR and forest had no ties at the root. A second stress test grouped all incidents sharing the same labelled root service into one validation fold. This produced four folds. The paired LR and forest retained the same results, while LR without caller features fell to 0/8 Top-1. Group labels only determine this split. Services may still appear as negative candidates in training. Caller errors alone tied on all eight cases. The observed gain warrants testing the route assumption on independent deployments.

## Separate historical comparison

A five-fold comparison uses the archived eight-feature table for 90 exposed incidents, including the eight above. The archive lacks paired-window features. After excluding 13 blank service rows with target zero, 1,786 rows remained. Only 65 incidents had a positive candidate. The other 25 count as misses in the table.

| Method | Top-1 | Top-2 | Top-3 | Top-5 | MRR |
|---|---:|---:|---:|---:|---:|
| Error rate | 11/90 | 20/90 | 21/90 | 26/90 | .2309 |
| LR, C=0.1 | 11/90 | 20/90 | 25/90 | 38/90 | .2486 |
| LR, C=1 | 10/90 | 19/90 | 26/90 | 37/90 | .2425 |
| Random forest | 32/90 | 42/90 | 47/90 | 53/90 | .4576 |

These experiments use overlapping development data with different candidate and feature definitions. Do not pool them. The eight-case results informed feature design. Generalisation, deployment-matched witnesses, history calibration and end-to-end G9 performance remain unverified.

## Reproduce privately

Install the ml and dev extras. Set paths as described in DECEMBER.md. LEDGER is the existing exposure ledger. PILOT points to the archived pilot ZIP. Omit the archive option for paired windows only.

```bash
PYTHONPATH=src python -m experiments.learned_scoring.compare_observed \
  "$LEDGER" "$RAW" "$LABELS" local_runs/scoring --archive "$PILOT"
python -m pytest -q
python experiments/controlled_missingness/run_experiment.py
```

Local runs used Python 3.12, pandas 2.2.3, PyArrow 20.0.0 and scikit-learn 1.8.0. Each fold fits imputation and training transforms only on training rows. The forest uses 150 trees, minimum leaf size two and seed 42. Only numeric feature columns enter the models. The two simple rate controls use zero for unavailable rates. Equal scores use service name order. The aggregate JSON includes both tie extremes and separate root-present metrics.

Private fold files contain scores, split membership and LR payloads. The diagnose command accepts the paired LR payload under tracesight-window-lr-v2 and loads normal files automatically. Existing v1 scorers still use abnormal features alone. Observed explanations show the intercept and per-feature contributions to log odds. Replaying each validation fold through the diagnosis configuration reproduced all eight paired LR score maps. All eight returned semantic_gate_blocked with empty reviews. Random forest remains an experimental comparator. No final model or history weight was selected.

AI-assisted implementation and analysis. Keep private outputs outside version control.
