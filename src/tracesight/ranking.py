"""Evaluator-only ranking metrics, including retrieval failures."""


def ranking_metrics(records):
    """IDs unique; each ranking must be a permutation of the frozen candidates."""
    seen = set()
    ranks = []
    for r in records:
        incident, candidates, roots, order = (r[k] for k in ('incident', 'candidates', 'roots', 'ranking'))
        if (incident in seen or not incident or not roots or not candidates
                or len(set(candidates)) != len(candidates) or len(set(order)) != len(order)
                or set(order) != set(candidates)):
            raise ValueError('Expected one complete candidate ranking per incident')
        seen.add(incident)
        ranks.append(next((i for i, s in enumerate(order, 1) if s in roots), None))
    present = [r for r in ranks if r is not None]
    def metrics(rs):
        n = len(rs)
        return dict(top1=sum(r == 1 for r in rs)/n if n else None,
                    top3=sum(r is not None and r <= 3 for r in rs)/n if n else None,
                    mrr=sum(1/r for r in rs if r is not None)/n if n else None)
    return dict(incidents=len(ranks), root_present=len(present), root_absent=len(ranks)-len(present),
                all_eligible=metrics(ranks), root_present_only=metrics(present))
