"""UX-3621: elements whose commands an action cache answered in one run and not in the other.

Their time is a lookup's, so `bga compare` sets them aside and reads the candidate as if they had taken their baseline time.
"""

from typing import Optional

from .plural import named_some, plural
from .units import US_PER_S

NAMED = 3
PRESENCE = 'reused'
UNREAD = "one run took stored output for elements the other built, and no record of the tasks says what that did to the total"


def _answered(result) -> dict[str, int]:
    found = (getattr(result, 'run_instance', None) or {}).get('reused_commands') or {}
    return {uid: counts.get('answered') or 0 for uid, counts in found.items()}


def recorded(run_context) -> dict:
    """What `run_instance` carries of a capture's `reused_commands`: nothing where no command was answered."""
    found = (getattr(run_context, 'reused_commands', None) or {}).get('elements')
    return {'reused_commands': found} if found else {}


def said(instance: dict) -> list[str]:
    """One run's own line: the elements whose time is a lookup's."""
    found = sorted(instance.get('reused_commands') or {})
    if not found:
        return []
    took = f"{plural(len(found), 'element')} took stored output, so {'its time is' if len(found) == 1 else 'their times are'} a lookup's"
    return [f"Reused: {took}: {named_some(found, NAMED)}"]


def set_aside(baseline, candidate, before: dict, after: dict) -> dict[str, str]:
    """`{uid: the run that took more stored output}` over the elements both runs built."""
    was, now = _answered(baseline), _answered(candidate)
    return {
        uid: 'candidate' if now.get(uid, 0) > was.get(uid, 0) else 'baseline'
        for uid in sorted(set(was) | set(now))
        if uid in before and uid in after and was.get(uid, 0) != now.get(uid, 0)
    }


def ran(before: dict, after: dict, aside: dict[str, str]) -> tuple[dict, dict]:
    """The times of what each run built itself."""
    return (
        {uid: us for uid, us in before.items() if aside.get(uid) != 'baseline'},
        {uid: us for uid, us in after.items() if aside.get(uid) != 'candidate'},
    )


def read_total(
    aside: dict[str, str], before: dict, after: dict, baseline_total: Optional[float], candidate_total: Optional[float]
) -> Optional[dict]:
    """The published block; `candidate_total` is the one read with those elements at their baseline time, None where unread."""
    if not aside:
        return None
    delta = candidate_total - baseline_total if candidate_total is not None and baseline_total else None
    return {
        'elements': aside,
        'baseline_us': sum(before[uid] or 0 for uid in aside),
        'candidate_us': sum(after[uid] or 0 for uid in aside),
        'read_total_us': candidate_total,
        'read_delta_us': delta,
        'read_delta_share': delta / baseline_total if delta is not None and baseline_total else None,
    }


def totals(document: dict) -> tuple:
    """`(baseline, candidate)` of a comparison as every verdict and gate reads them; measured where nothing was set aside."""
    read = (document.get('reused') or {}).get('read_total_us')
    measured = (document.get('candidate') or {}).get('total_duration_us')
    return (document.get('baseline') or {}).get('total_duration_us'), measured if read is None else read


def of(comparison) -> tuple:
    """`totals` of a `ComparisonResult`, and the difference between them."""
    block = getattr(comparison, 'reused', None) or {}
    baseline = comparison.baseline_metrics.get('total_duration_us')
    delta = block.get('read_delta_us')
    if delta is None:
        delta = (getattr(comparison, 'deltas', None) or {}).get('total_duration_us')
    if delta is None:
        return baseline, (getattr(comparison, 'candidate_metrics', None) or {}).get('total_duration_us'), None
    return baseline, None if baseline is None else baseline + delta, delta


def line(block: Optional[dict], measured_us: Optional[float]) -> Optional[str]:
    """Which elements were set aside, and what the candidate's total is read as."""
    if not block:
        return None
    said = []
    for side, other in (('candidate', 'baseline'), ('baseline', 'candidate')):
        uids = [uid for uid, taken in block['elements'].items() if taken == side]
        if uids:
            said.append(
                f"the {side} took stored output for {plural(len(uids), 'element')} that the {other} built: "
                f"{named_some(uids, NAMED)}"
            )
    took = f"{block['baseline_us'] / US_PER_S:.1f}s in the baseline, {block['candidate_us'] / US_PER_S:.1f}s in the candidate"
    head = f"{'; '.join(said)} ({took})"
    if block['read_total_us'] is None or measured_us is None:
        return head
    return (
        f"{head}, so the candidate's {measured_us / US_PER_S:.1f}s is read as {block['read_total_us'] / US_PER_S:.1f}s, "
        "with their baseline time"
    )
