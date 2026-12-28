"""UX-3621: elements whose commands an action cache answered in one run and not in the other.

Their time is a lookup's, so `bga compare` sets them aside. What the build would have taken with them built is not measured: it is at
least the measured total, and at most that and their time in the other run. A direction is named, and a gate fails, only where both ends agree.
"""

from typing import Optional

from .plural import named_some, plural
from .units import US_PER_S

NAMED = 3
PRESENCE = 'reused'
PARTLY = 0.9
UNNEEDED = 'not_built_in_candidate'
UNREAD_LOGS = "one run could take stored output, and not every build log that would name those elements was read"


def _counts(found) -> Optional[dict]:
    whole = isinstance(found, dict) and all(isinstance(found.get(name), int) for name in ('answered', 'ran'))
    at = found.get('answered_at', []) if whole else None
    if not (isinstance(at, list) and all(isinstance(one, int) for one in at)):
        return None
    return found if found['answered'] > 0 and found['ran'] >= 0 else None


def recorded(run_context) -> dict:
    """What `run_instance` carries of a capture's `reused_commands`: nothing where no command was answered or could be unseen."""
    block = getattr(run_context, 'reused_commands', None)
    block = block if isinstance(block, dict) else {}
    found = block.get('elements')
    found = {uid: row for uid, row in found.items() if _counts(row)} if isinstance(found, dict) else {}
    unread = block.get('logs_unread') if block.get('asked') else None
    unread = unread if isinstance(unread, int) and unread > 0 else None
    return {**({'reused_commands': found} if found else {}), **({'reused_logs_unread': unread} if unread else {})}


def _of(result) -> dict[str, dict]:
    return (getattr(result, 'run_instance', None) or {}).get('reused_commands') or {}


def whole(found: dict[str, dict]) -> list[str]:
    """The elements none of whose commands ran."""
    return sorted(uid for uid, row in found.items() if not row['ran'])


def _what_ran(instance: dict) -> Optional[dict]:
    """`{uid: which of its commands were answered}`, True for all of them; None where that is not known."""
    if instance.get('reused_logs_unread'):
        return None
    found = instance.get('reused_commands') or {}
    ran = {uid: not row['ran'] or sorted(row.get('answered_at') or ()) for uid, row in found.items()}
    return ran if all(ran.values()) else None


def alike(one: dict, other: dict) -> bool:
    """Both `run_instance`s are known to have taken stored output for the same commands, so their times vary for other reasons."""
    ran = _what_ran(one)
    return ran is not None and ran == _what_ran(other)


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


def _skipped(was: Optional[dict], now: Optional[dict], before: float, after: float) -> tuple[float, float]:
    """The most that one element's stored output can have saved the baseline and the candidate."""
    nothing_ran = [bool(row and not row['ran']) for row in (was, now)]
    if any(nothing_ran):
        return max(after - before, 0) if not nothing_ran[1] else 0, max(before - after, 0) if not nothing_ran[0] else 0
    old, new = (set((row or {}).get('answered_at') or ()) for row in (was, now))
    if not (old or new) and (was or now):  # which commands they were is not recorded
        return after if was else 0, before if now else 0
    return after if old - new else 0, before if new - old else 0


def skipped(baseline, candidate, before: dict, after: dict, ratio: float) -> dict[str, tuple[float, float]]:
    """`{uid: _skipped}` of the elements whose two runs did not run the same commands, each on its own run's speed."""
    was, now = _of(baseline), _of(candidate)
    found = {}
    for uid in sorted((set(was) | set(now)) & set(before) & set(after)):
        old, new = _skipped(was.get(uid), now.get(uid), (before[uid] or 0) * ratio, after[uid] or 0)
        if old or new:
            found[uid] = (old / ratio, new)
    return found


def untimed(baseline, candidate, before: dict, after: dict) -> set[str]:
    """The elements whose two times say nothing of the machine: a lookup's in either run, or of different commands."""
    looked_up = {uid for result in (baseline, candidate) for uid in whole(_of(result))}
    return looked_up | set(skipped(baseline, candidate, before, after, 1))


def without(times: dict, left_out) -> dict:
    return {uid: us for uid, us in times.items() if uid not in left_out}


def block(aside: dict[str, str], saved: dict, before: dict, after: dict) -> Optional[dict]:
    """The published block, before a verdict has read it."""
    if not aside and not saved:
        return None
    partly = {uid: 'baseline' if old else 'candidate' for uid, (old, _) in saved.items() if uid not in aside}
    return {
        'elements': aside,
        **({'partly': partly} if partly else {}),
        'baseline_us': sum(before[uid] or 0 for uid in aside),
        'candidate_us': sum(after[uid] or 0 for uid in aside),
        'baseline_saved_us': round(sum(old for old, _ in saved.values())),
        'candidate_saved_us': round(sum(new for _, new in saved.values())),
    }


def alone(baseline, candidate, before: dict, after: dict, not_both: dict[str, str]) -> Optional[dict]:
    """`UX-3622`: the elements only one run timed and took stored output for. What building them takes was measured in neither.
    One that the candidate's graph still has, and that it did not need to build, is left out: it is no part of what is judged."""
    elements, partly, us = {}, {}, {}
    for side, result, own, other in (('baseline', baseline, before, after), ('candidate', candidate, after, before)):
        found = {
            uid: row
            for uid, row in _of(result).items()
            if own.get(uid) is not None and other.get(uid) is None and not_both.get(uid) != UNNEEDED
        }
        for uid in sorted(found):
            (partly if found[uid]['ran'] else elements)[uid] = side
        us[f'{side}_us'] = sum(own[uid] for uid in found)
    if not elements and not partly:
        return None
    return {'elements': elements, **({'partly': partly} if partly else {}), **us}


def alone_line(found: Optional[dict]) -> Optional[str]:
    """Those elements, for every surface that prints a total or calls a gate passed."""
    said = []
    for side, other in (('candidate', 'baseline'), ('baseline', 'candidate')):
        for name, what, part in (('elements', "", ""), ('partly', "some commands of ", "that part of ")):
            uids = [uid for uid, taken in ((found or {}).get(name) or {}).items() if taken == side]
            if uids:
                said.append(
                    f"the {side} took stored output for {what}{plural(len(uids), 'element')} that the {other} did not build, "
                    f"so {part}{'its' if len(uids) == 1 else 'their'} build time is in no total: {named_some(uids, NAMED)}"
                )
    return '; '.join(said) or None


def alone_unjudged(found: Optional[dict]) -> str:
    """What a gate that passed did not judge, in one clause."""
    uids = [*((found or {}).get('elements') or {}), *((found or {}).get('partly') or {})]
    return f"not judged: the build time of {named_some(uids, NAMED)}, taken from stored output" if uids else ""


def ends(
    found: Optional[dict], baseline_total: float, candidate_total: float
) -> tuple[tuple[float, float], tuple[float, float]]:
    """`(baseline, candidate)` where the candidate did best, and where it did worst: every saving against it, then every one for it."""
    found = found or {}
    return (
        (baseline_total + found.get('baseline_saved_us', 0), candidate_total),
        (baseline_total, candidate_total + found.get('candidate_saved_us', 0)),
    )


def read(found: dict, totals: tuple) -> dict:
    """`found` with the two totals that the verdict cites."""
    baseline, candidate = totals
    delta = candidate - baseline
    return {
        **found,
        'read_baseline_us': baseline,
        'read_total_us': candidate,
        'read_delta_us': delta,
        'read_delta_share': delta / baseline if baseline else None,
    }


def totals(document: dict) -> tuple:
    """`(baseline, candidate)` of a comparison as its verdict cites them; measured where nothing was reused."""
    found = document.get('reused') or {}
    measured = ((document.get(side) or {}).get('total_duration_us') for side in ('baseline', 'candidate'))
    return tuple(
        found.get(name, own) for name, own in zip(('read_baseline_us', 'read_total_us'), measured, strict=True)
    )


def of(comparison) -> tuple:
    """`totals` of a `ComparisonResult`, and the difference between them."""
    found = getattr(comparison, 'reused', None) or {}
    if 'read_total_us' in found:
        return found['read_baseline_us'], found['read_total_us'], found['read_total_us'] - found['read_baseline_us']
    baseline = comparison.baseline_metrics.get('total_duration_us')
    delta = (getattr(comparison, 'deltas', None) or {}).get('total_duration_us')
    if delta is None:
        return baseline, (getattr(comparison, 'candidate_metrics', None) or {}).get('total_duration_us'), None
    return baseline, None if baseline is None else baseline + delta, delta


def line(found: Optional[dict], measured: tuple) -> Optional[str]:
    """Which elements were reused, and what the two totals could have been with them built."""
    if not found:
        return None
    said = []
    for side, other in (('candidate', 'baseline'), ('baseline', 'candidate')):
        uids = [uid for uid, taken in found['elements'].items() if taken == side]
        if uids:
            said.append(
                f"the {side} took stored output for {plural(len(uids), 'element')} that the {other} built: "
                f"{named_some(uids, NAMED)}"
            )
        if partly := [uid for uid, taken in found.get('partly', {}).items() if taken == side]:
            said.append(
                f"the {side} took stored output for some commands of {plural(len(partly), 'element')} that the {other} ran: "
                f"{named_some(partly, NAMED)}"
            )
    ranges = [
        f"the {side}'s {total / US_PER_S:.1f}s would be up to {(total + found[f'{side}_saved_us']) / US_PER_S:.1f}s"
        for side, total in zip(('baseline', 'candidate'), measured, strict=True)
        if total is not None and found[f'{side}_saved_us']
    ]
    return f"{'; '.join(said)}{'; with them built, ' if ranges else ''}{' and '.join(ranges)}"
