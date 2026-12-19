"""Evaluator-only decision and coverage metrics; labels never enter inference."""
import math
from collections import Counter

def evaluate_decisions(records):
    """One record per eligible incident for a fixed mask variant.

    `roots` = required labels, `candidates` = same inference candidate set.
    Report any-required-root correctness explicitly; all-root coverage separately.
    No filtering based on presence of root label. Conflict/incomplete never firm.
    """
    n=stable=wrong=root_present=all_roots_present=ambiguous=shortlist_hit=0
    shortlist_sizes=[]; statuses=Counter(); seen=set(); seconds=[]
    for r in records:
        incident=r['incident']; candidates=set(r['candidates']); roots=set(r['roots']); out=r['output'];status=out['status']
        if incident in seen or not candidates or not roots: raise ValueError('Need unique eligible incident, nonempty candidates and required labels')
        seen.add(incident); n+=1;root_present+=bool(roots&candidates);all_roots_present+=roots<=candidates
        if status not in {'stable','ambiguous','conflict','computation_incomplete'}: raise ValueError('Unknown decision status')
        statuses[status]+=1
        winner=out.get('stable_first',[])
        if status=='stable':
            if len(winner)!=1 or winner[0] not in candidates or not out.get('complete'): raise ValueError('Invalid stable decision')
            stable+=1;wrong+=winner[0] not in roots
        elif winner: raise ValueError('Nonstable decision must not claim winner')
        if status=='ambiguous':
            shortlist=out.get('undominated_candidates',[])
            if not shortlist or len(set(shortlist))!=len(shortlist) or not set(shortlist)<=candidates: raise ValueError('Invalid shortlist')
            ambiguous+=1;shortlist_hit+=bool(set(shortlist)&roots);shortlist_sizes.append(len(shortlist))
        if 'end_to_end_seconds' in r:
            value=float(r['end_to_end_seconds']);
            if not math.isfinite(value) or value<0:raise ValueError('Invalid timing')
            seconds.append(value)
    return {'eligible_incidents':n,'root_present_incidents':root_present,'all_required_roots_present_incidents':all_roots_present,
            'stable_decisions':stable,'wrong_stable_decisions':wrong,'firm_error_any_required':wrong/stable if stable else None,
            'coverage':stable/n if n else None,'statuses':dict(statuses),'ambiguous_shortlist_any_root_rate':shortlist_hit/ambiguous if ambiguous else None,
            'mean_ambiguous_shortlist_size':sum(shortlist_sizes)/ambiguous if ambiguous else None,
            'computation_incomplete_rate':statuses['computation_incomplete']/n if n else None,
            'mean_end_to_end_seconds':sum(seconds)/n if n and len(seconds)==n else None}


def candidate_coverage(records, aliases=None):
    """Evaluate required roots after inference, once per incident per variant."""
    from .telemetry import canonical

    seen = set()
    any_hit = all_hit = found = total = 0
    for incident, candidates, required in records:
        if not incident or incident in seen or isinstance(required, str) or isinstance(candidates, str):
            raise ValueError("Expected unique incidents and service collections")
        seen.add(incident)
        roots = {canonical(s, aliases or {}) for s in required}
        if not roots:
            raise ValueError("Missing required labels")
        hits = roots.intersection(candidates)
        any_hit += bool(hits)
        all_hit += hits == roots
        found += len(hits)
        total += len(roots)
    return dict(incidents=len(seen), any_root=any_hit, all_roots=all_hit,
                root_absent=len(seen)-any_hit, found=found, required=total,
                recall=found/total if total else None)
