"""UX-3621: elements whose commands an action cache answered in one run and not in the other.

Their time is a lookup's, so `bga compare` sets them aside and reads the candidate as if they had taken their baseline time.
"""

from typing import Optional

from .plural import named_some, plural
from .units import US_PER_S

NAMED = 3
PRESENCE = 'reused'
PARTLY = 0.9
UNREAD = "one run took stored output for elements the other built, and no record of the tasks says what that did to the total"
UNREAD_LOGS = "one run could take stored output, and not every build log that would name those elements was read"


def _counts(found) -> Optional[dict]:
    whole = isinstance(found, dict) and all(isinstance(found.get(name), int) for name in ('answered', 'ran'))
    return found if whole and found['answered'] > 0 else None


def recorded(run_context) -> dict:
    """What `run_instance` carries of a capture's `reused_commands`: nothing where no command was answered or could be unseen."""
    block = getattr(run_context, 'reused_commands', None)
    block = block if isinstance(block, dict) else {}
    found = block.get('elements')
    found = {uid: row for uid, row in found.items() if _counts(row)} if isinstance(found, dict) else {}
    unread = block.get('logs_unread') if block.get('asked') else None
    return {**({'reused_commands': found} if found else {}), **({'reused_logs_unread': unread} if unread else {})}


def _of(result) -> dict[str, dict]:
    return (getattr(result, 'run_instance', None) or {}).get('reused_commands') or {}


def whole(found: dict[str, dict]) -> list[str]:
    """The elements none of whose commands ran."""
    return sorted(uid for uid, row in found.items() if not row['ran'])


def logs_unread(*results) -> bool:
    return any((getattr(result, 'run_instance', None) or {}).get('reused_logs_unread') for result in results)


def said(instance: dict) -> list[str]:
    """One run's own lines: the elements whose time is a lookup's, and those it is a part of."""
    found = instance.get('reused_commands') or {}
    took, lines = whole(found), []
    if took:
        times = 'its time is' if len(took) == 1 else 'their times are'
        lines.append(
            f"Reused: {plural(len(took), 'element')} took stored output, so {times} a lookup's: {named_some(took, NAMED)}"
        )
    if partly := sorted(set(found) - set(took)):
        lines.append(
            f"Reused: {plural(len(partly), 'element')} took stored output for some commands and ran the others: "
            f"{named_some(partly, NAMED)}"
        )
    if unread := instance.get('reused_logs_unread'):
        lines.append(
            f"Reused: {plural(unread, 'build log')} could not be read, so more elements may have taken stored output"
        )
    return lines


def _side(was: Optional[dict], now: Optional[dict], before: Optional[int], after: Optional[int]) -> Optional[str]:
    """The run whose time for one element is stored output's and cannot be compared, if one is.

    An element that ran nothing is that run's. One that ran a part (BuildStream runs a dependency's integration commands
    before the element's own) did work of its own: it stays, unless the candidate skipped more and is clearly faster for it."""
    if bool(was and not was['ran']) != bool(now and not now['ran']):
        return 'baseline' if was and not was['ran'] else 'candidate'
    skipped = set((now or {}).get('answered_at') or ()) - set((was or {}).get('answered_at') or ())
    if now and now['ran'] and skipped and (after or 0) < PARTLY * (before or 0):
        return 'candidate'
    return None


def set_aside(baseline, candidate, before: dict, after: dict) -> dict[str, str]:
    """`{uid: the run that took stored output for it}` over the elements both runs built."""
    was, now = _of(baseline), _of(candidate)
    sides = {
        uid: _side(was.get(uid), now.get(uid), before[uid], after[uid])
        for uid in sorted(set(was) | set(now))
        if uid in before and uid in after
    }
    return {uid: side for uid, side in sides.items() if side}


def ran(before: dict, after: dict, aside: dict[str, str]) -> tuple[dict, dict]:
    """The times of what both runs built themselves, and of what only one of them has."""
    return (
        {uid: us for uid, us in before.items() if uid not in aside},
        {uid: us for uid, us in after.items() if uid not in aside},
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
