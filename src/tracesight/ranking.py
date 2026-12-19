"""Evaluator-only ranking metrics, including retrieval failures."""


def ranking_metrics(records):
    """IDs unique; each ranking must be a permutation of the frozen candidates."""
    seen = set()
    ranks = []
    for r in records:
        incident, candidates, roots, order = (
            r[k] for k in ("incident", "candidates", "roots", "ranking")
        )
        if (
            incident in seen
            or not incident
            or not roots
            or not candidates
            or len(set(candidates)) != len(candidates)
            or len(set(order)) != len(order)
            or set(order) != set(candidates)
        ):
            raise ValueError("Expected one complete candidate ranking per incident")
        seen.add(incident)
        ranks.append(next((i for i, s in enumerate(order, 1) if s in roots), None))
    return summarize_ranks(ranks)


def summarize_ranks(ranks):
    """None counts as a miss for an incident without a represented root."""
    ranks = list(ranks)
    if any(r is not None and (type(r) is not int or r < 1) for r in ranks):
        raise ValueError("Ranks must be positive integers or absent")
    present = [r for r in ranks if r is not None]

    def metrics(rs):
        n = len(rs)
        hits = {
            f"top{k}": sum(r is not None and r <= k for r in rs) / n if n else None
            for k in (1, 2, 3, 5)
        }
        return hits | {"mrr": sum(1 / r for r in rs if r is not None) / n if n else None}

    return {
        "incidents": len(ranks),
        "root_present": len(present),
        "root_absent": len(ranks) - len(present),
        "all_eligible": metrics(ranks),
        "root_present_only": metrics(present),
    }
