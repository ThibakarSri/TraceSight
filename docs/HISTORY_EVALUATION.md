# History evaluation and telemetry loss

This development phase builds on the observed scoring branch (PR #2). The research question remains open because the eight exposed OTel cases have no approved execution witnesses. The masking study below measures observed-feature sensitivity only.

## Development findings

Each incident kept its original out-of-fold paired LR scorer (C = 0.1), candidate inventory and normal window. We re-extracted features after removing abnormal client spans. Only the evaluator read required root labels. Replaying the unmodified inputs had to reproduce every stored score. Both experiment runs produced identical private manifests and aggregate files.

| Variant | Client spans removed | Top-1 | Top-2 | Top-3 | Top-5 | MRR |
|---|---:|---:|---:|---:|---:|---:|
| Original | 0 | 7/8 | 8/8 | 8/8 | 8/8 | .9375 |
| 50% probability, seed 17 | 4111 | 7/8 | 8/8 | 8/8 | 8/8 | .9375 |
| 50% probability, seed 42 | 4207 | 7/8 | 7/8 | 8/8 | 8/8 | .9167 |
| 50% probability, seed 73 | 4137 | 7/8 | 8/8 | 8/8 | 8/8 | .9375 |
| All client spans | 8353 | 4/8 | 4/8 | 5/8 | 7/8 | .6188 |

The error-rate comparator missed Top-1 in every variant. All 8 observed LR rankings had a unique leader under every mask. Removing all client spans increased incorrect first choices from 1 to 4. A unique observed leader carries no execution certificate. Each seed reuses the same eight incidents. This intervention changes caller features, span aggregates and log joins together. It cannot isolate their separate effects or establish why telemetry was originally missing.

Reproduce from the repository root after running the comparison in OBSERVED_SCORING.md with the ml and dev extras installed.

```bash
PYTHONPATH=src python -m experiments.learned_scoring.masking_study \
  "$LEDGER" "$RAW" "$LABELS" local_runs/scoring/paired_PRIVATE.json local_runs/masks
python -m pytest -q
python experiments/controlled_missingness/run_experiment.py
```

## History policy and controls

The default policy preserves explicit terms. To try the experimental policy, add `"history_policy": "progress_fraction_v1"` to the private diagnosis configuration in NEXT_PHASE.md. Supply empty terms and term_sources. Every attempt must have a reviewed witness in the original case. Independent attempt identity and stage order remain human attestations. Keep these fixed across masks. The Python API accepts masked_sources for log references and masked_spans for span references. The completion_mask helper selects reviewed operation successes only.

For each candidate service, the history contribution is the fraction of its distinct modelled attempts with entry yes and completion no in that particular feasible state. Services with no modelled attempts contribute zero. The score equals the observed LR score plus the history weight times that fraction. This bounds the adjustment by the chosen nonnegative weight. A missing completion allows multiple states. The rule assumes unfinished work increases suspicion and requires empirical validation. Normalising attempts prevents repeated witnesses increasing the maximum adjustment. Correlation between observed and historical features can still affect the result.

```bash
tracesight diagnose "$CASE_DIR" "$PRIVATE_CONFIG" "$FROZEN_SCORER" \
  --compare --weight-grid 0 0.1 0.25 0.5 1 --max-assignments 100000 \
  --time-limit 10 --out local_runs/diagnosis.json
```

The grid is exploratory. Each weight starts from the original unscaled problem. The configured weight remains unchanged. The six controls are observed LR, mean log/span error rate (unavailable rates contribute zero), verified success discount, first compatible history in domain order, fixed error-rate base with identical weighted terms, and independent score ranges. The simple success rule discounts a service once if a reviewed operation succeeded. It cannot establish service health. Ties within tolerance abstain, with alphabetical order used only for point ranking metrics. Conflicts and truncated searches supply no history winner. The gate withholds comparison and sweep results on ineligible incidents.

The CLI records input hashes, Python allocations, process peak RSS on Linux/macOS and elapsed time before output writing. Each inference call has its own assignment and time limits. The limit is checked between assignments and before certification. Total runtime can exceed one search limit. Enumeration grows as the product of domain sizes with quadratic pair comparisons per feasible history. Tests compare margins and statuses to a separate rational-arithmetic oracle on 64 generated problems.

## Remaining evidence

T29–36 and T38–46 now have software support at varying stages. Real history calibration, verified completion interventions, the T37 demonstration, full matched evaluation, resource thresholds and final evaluation freeze still require approved evidence and independent groups. No final weight was chosen. AI-assisted development and analysis. Keep private fold and case outputs outside Git.
