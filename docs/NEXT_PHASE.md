# Development continuation: T20 onward

AI-assisted development, 19 December 2026. Review before merging. This adds reusable software and exploratory development evidence, not a validated G9 result.

| Task | Progress | Evidence / remaining gate |
|---|---|---|
| T08–09, T12–13, T18–19 | Still blocked/partial | No deployment-matched instrumentation or independent retry association. No fabricated approvals. |
| T20 | Implemented interface | `history.compile_case` creates namespaced attempt variables, stage-order constraints and reviewed surviving witnesses. Real reviewed scope unavailable. |
| T21 | Tested | Positive, masked, restored, wrong-attempt and missing-scope checks in test_next_phase.py. Existing conflict and budget tests retained. |
| T22 | Blocked | Real source cross-check requires G1. |
| T23 | Implemented and exercised | Candidate-aligned eight-feature extractor on normalized log/span records. |
| T24 | Partial | Availability counts below; no additional metrics or new features validated. |
| T25 | Development only | Leave-one-exposed-group-out manifest. Related-run identity and untouched final split remain unverified. |
| T26–27 | Exploratory run completed | Two LR regularizations and error-rate control; all-eligible and root-present metrics separated. Not a final model selection. |
| T28 | Recorded | This report, private feature and partition outputs under local_runs. |
| T29–31 | Partial | User-declared conditional terms supported; no empirically validated history weight or conditional score semantics. |
| T32 | Implemented interface | Portable hashed JSON scorer, explicit missing indicators, fold-only training. Final frozen model not selected. |
| T33–36 | Partial | Gated diagnosis pipeline, CLI, explicit score provenance and execution facts; synthetic integration tests. Real demonstration, independent optimized solver and peak RSS remain open. |
| T37+ | Open | No real semantic eligibility; no full comparative G9 experiment. |

## Real observed-feature development run

Eight previously exposed OTel pilot groups; normal-window service inventory union abnormal services; 144 candidate rows. Required root present in all eight. No new holdout. No verified attempts in any of the eight. Feature counts with nonmissing values: log count 144, log error rate 65, span count 144, span error rate 98, HTTP 5xx rate 63, median duration 98, p95 duration 98, valid unique join fraction 64. A zero observed count does not assert no execution, and unavailable rates remain missing until fold-specific imputation.

| Method | Top-1 | Top-3 | MRR |
|---|---:|---:|---:|
| LR C=0.1 | 0/8 | 0/8 | 0.1569 |
| LR C=1 | 0/8 | 0/8 | 0.1521 |
| Observed error-rate control | 0/8 | 0/8 | 0.0649 |

All rows are development diagnostics, not independently validated results. Different normalized features and sample from the historical 90-case pilot; comparisons across those runs are invalid. Missing-indicator imputation, scaling and LR fit only on seven development groups per fold. Candidate generation and feature extraction use no labels; case identifiers are not model features. Related fault runs may still be correlated. The low rank performance is a warning against selecting this scorer for final evaluation without broader development validation.

## Reproduction

Install `.[ml,dev]`, then use the same private ledger, raw root and evaluator root described in DECEMBER.md:

```bash
python -m pytest -q
python experiments/controlled_missingness/run_experiment.py
PYTHONPATH=src python experiments/learned_scoring/development_features.py "$LEDGER" "$RAW" "$LABELS" local_runs/development_next
```

New private case diagnosis interface:

```bash
tracesight diagnose "$CASE_DIR" "$PRIVATE_CONFIG" "$FROZEN_SCORER" --out local_runs/diagnosis.json
```

Config requires system, inventory (candidate service names), reviews (Review fields), attempts (scope plus independent identity and stage-order references), terms (explicit history-dependent score terms), term_sources, history_weight and weight_reference. Scorer JSON uses FrozenScorer.payload(). Without at least one matching reviewed witness on the original case, pipeline returns semantic_gate_blocked, no stable recommendation. Never use fabricated attempts or witness approvals. Masked variants retain a pre-reviewed scope, remove selected log records, recompute observed features with the same scorer, and keep the exact candidate set. For a fixed-base semantic ablation, use compile_case/infer with the same base scores. Unknown completion is not a verified terminal failure.

Development environment: Python 3.12, pandas 3.1.2, pyarrow 26.0.1, scikit-learn 1.10.0, pytest 9.2.0. These differ from historical runs; the C deprecation warning is known. Private logs and per-case outputs are excluded from Git.
