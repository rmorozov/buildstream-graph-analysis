"""`UX-4143`: a build judged by the time of each element it built, against that element's own earlier times.

A total follows how much was built, and a review builds only what its change re-keyed. The machine's speed is the median ratio of the
elements to their usual time, so builds of any machine count. That is also what this cannot see: half of them slower at once reads as a
slower machine. The limits were set on the history builds of `docs/audits/round-347.md`, not on the reviews they judge there.
"""

import functools
import os
import statistics
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Optional

from . import reused
from .exceptions import IngestionError
from .plural import named_some, plural
from .units import US_PER_S

#: How many earlier builds `--elements-from-class` reads unless told otherwise.
DEFAULT_WINDOW = 15
#: Fewer earlier builds than this and one unslowed build in ten is over the limit.
MIN_BUILDS = 10
#: Fewer known elements than this and one of them is the machine's speed.
MIN_ELEMENTS = 3
#: The elements' summed time over what their history predicts, in percent, before the gate fails.
LIMIT_PCT = 15.0
#: Shorter than this an element's time is mostly the log's whole seconds.
MIN_ELEMENT_US = 2 * US_PER_S
#: One element stands out at this ratio and this much time over its own usual one, where this many earlier builds built it.
STANDS_OUT_RATIO, STANDS_OUT_US, STANDS_OUT_SEEN = 1.75, 5 * US_PER_S, 3
#: Two builds did one work where what only one of them built is at most this share of its time.
SAME_WORK_PCT = 1

FEW_BUILDS, FEW_ELEMENTS, UNREADABLE = 'few-builds', 'few-elements', 'unreadable'
_FITTED = 20
_NAMED = 3

Times = Mapping[str, int]


def times_of(run_dir: str) -> Optional[Times]:
    """`{element: us in its successful BUILD tasks}`, `None` where the trace cannot be read."""
    path = os.path.join(run_dir, 'trace.json')
    try:
        stat = os.stat(path)
    except OSError:
        return None
    return _times_in(path, stat.st_mtime_ns, stat.st_size)


@functools.lru_cache(maxsize=128)
def _times_in(path: str, _written_ns: int, _size: int) -> Optional[Times]:
    from .ingest.loader import load_trace

    try:
        spans = load_trace(Path(path)).spans
    except (IngestionError, OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    took: dict[str, int] = {}
    for span in spans:
        if span.task_key.task_kind.value == 'BUILD' and span.status in (None, 'SUCCESS'):
            took[span.task_key.element_uid] = took.get(span.task_key.element_uid, 0) + span.dur_us
    return took


def did_one_work(one: Optional[Times], other: Optional[Times]) -> bool:
    """What only one of the two built is at most `SAME_WORK_PCT` of its time. No where either cannot be read."""
    if not one or not other:
        return False
    return all(
        sum(us for uid, us in own.items() if uid not in beside) * 100 <= sum(own.values()) * SAME_WORK_PCT
        for own, beside in ((one, other), (other, one))
    )


def _long(times: Times) -> dict[str, int]:
    return {uid: us for uid, us in times.items() if us >= MIN_ELEMENT_US}


def usual(history: Sequence[Times]) -> tuple[dict[str, float], list[float]]:
    """Each element's median time at speed 1, and each build's speed, fitted in turn until neither moves."""
    speed, middle = [1.0] * len(history), {}
    seen: dict[str, list[int]] = {}
    for at, own in enumerate(history):
        for uid in own:
            seen.setdefault(uid, []).append(at)
    for _ in range(_FITTED):
        middle = {uid: statistics.median(history[at][uid] / speed[at] for at in runs) for uid, runs in seen.items()}
        fitted = []
        for at, own in enumerate(history):
            shared = [us / middle[uid] for uid, us in own.items() if len(seen[uid]) > 1]
            fitted.append(statistics.median(shared) if shared else speed[at])
        if fitted == speed:
            break
        speed = fitted
    return middle, speed


def judge(own: Optional[Times], history: Sequence[Times], limit_pct: Optional[float] = None) -> dict:
    """The published reading of one build: `withheld` says why it was not judged, `verdict_kind` is then `None`."""
    limit = 1 + (LIMIT_PCT if limit_pct is None else limit_pct) / 100
    built = _long(own or {})
    past = [_long(times) for times in history]
    middle, speed = usual(past)
    known = {uid: us for uid, us in built.items() if uid in middle}
    found = {
        'verdict_kind': None,
        'withheld': None,
        'builds_n': len(past),
        'builds_required': MIN_BUILDS,
        'built_n': len(built),
        'judged_n': len(known),
        'judged_required': MIN_ELEMENTS,
        'judged_share': sum(known.values()) / sum(built.values()) if built else None,
        'host_ratio': None,
        'slowest_host_ratio': max(speed, default=None),
        'ratio': None,
        'limit': limit,
        'beyond_us': None,
        'elements': [],
    }
    if own is None:
        return {**found, 'withheld': UNREADABLE}
    if len(past) < MIN_BUILDS:
        return {**found, 'withheld': FEW_BUILDS}
    if len(known) < MIN_ELEMENTS:
        return {**found, 'withheld': FEW_ELEMENTS}
    host = statistics.median(us / middle[uid] for uid, us in known.items())
    predicted = host * sum(middle[uid] for uid in known)
    ratio = sum(known.values()) / predicted
    rows = []
    for uid, us in known.items():
        at_speed = [times[uid] / speed[at] for at, times in enumerate(past) if uid in times]
        expected = host * middle[uid]
        rows.append(
            {
                'element_uid': uid,
                'candidate_us': us,
                'usual_us': round(expected),
                'ratio': us / expected,
                'builds_n': len(at_speed),
                'stands_out': len(at_speed) >= STANDS_OUT_SEEN
                and us >= STANDS_OUT_RATIO * expected
                and us - expected >= STANDS_OUT_US
                and us > host * max(at_speed),
            }
        )
    rows.sort(key=lambda row: (row['usual_us'] - row['candidate_us'], row['element_uid']))
    return {
        **found,
        'verdict_kind': 'regressed' if ratio > limit else 'no_significant_change',
        'host_ratio': host,
        'ratio': ratio,
        'beyond_us': round(sum(known.values()) - predicted),
        'elements': rows,
    }


def read(candidate: str, runs: Iterable[str], limit_pct: Optional[float] = None) -> dict:
    """`judge` over stored runs, less those whose times are not of the same work: other settings, or other stored output."""
    from .compare import _band_source, _settings
    from .counted import _context

    def what(run: str) -> dict:
        return reused.recorded(_context(run))

    own_settings, own_reuse = _settings(Path(candidate)), what(candidate)
    kept, history, left_out = [], [], 0
    for run in runs:
        moved = any(None not in pair and pair[0] != pair[1] for pair in zip(own_settings, _settings(Path(run))))
        times = times_of(run)
        if moved or times is None or not reused.alike(what(run), own_reuse):
            left_out += 1
            continue
        history.append(times)
        kept.append(_band_source(Path(run))['run'])
    return {**judge(times_of(candidate), history, limit_pct), 'builds': kept, 'builds_left_out': left_out}


def failed(found: Optional[dict]) -> bool:
    """The gate's answer, for the exit code and the comment."""
    return bool(found) and found['verdict_kind'] == 'regressed'


def _seconds(us: float) -> str:
    return f"{us / US_PER_S:.1f}s"


def headline(found: dict) -> str:
    """The verdict of a build whose total is not judged beside its elements."""
    if found['withheld']:
        return "NOT JUDGED"
    return "REGRESSED" if failed(found) else "NO SIGNIFICANT CHANGE"


def why_not(found: dict) -> str:
    """Why a build was not judged by its elements."""
    if found['withheld'] == UNREADABLE:
        return "its trace cannot be read"
    if found['withheld'] == FEW_BUILDS:
        left = found.get('builds_left_out')
        aside = f", {left} more had other settings or took other stored output" if left else ""
        return f"{plural(found['builds_n'], 'earlier build')} of its class can be read, {found['builds_required']} are needed{aside}"
    return (
        f"{found['judged_n']} of its {plural(found['built_n'], 'element')} of 2 s or more "
        f"{'was' if found['judged_n'] == 1 else 'were'} built before, {found['judged_required']} are needed"
    )


def line(found: dict) -> str:
    """What the elements took, against what their history predicts."""
    if found['withheld']:
        return f"not judged by its elements: {why_not(found)}"
    over = found['beyond_us']
    return (
        f"{found['judged_n']} of {plural(found['built_n'], 'built element')} have earlier times, and took x{found['ratio']:.2f} what "
        f"those predict ({'+' if over >= 0 else '-'}{_seconds(abs(over))}); the limit is x{found['limit']:.2f}"
    )


def _rows(found: dict) -> list[dict]:
    """The elements to name: those that stand out, and on a failure the ones that hold most of the added time."""
    if not failed(found):
        return [row for row in found['elements'] if row['stands_out']]
    heavy = [row for row in found['elements'] if row['ratio'] > found['limit']]
    return [
        row for row in heavy if row['stands_out'] or (row['candidate_us'] - row['usual_us']) * 10 >= found['beyond_us']
    ]


def named_line(found: dict) -> Optional[str]:
    """The slower elements, by the time each added."""
    rows = _rows(found)
    if not rows:
        return None
    said = [
        f"`{row['element_uid']}` {_seconds(row['candidate_us'])}, usually {_seconds(row['usual_us'])} on this machine (x{row['ratio']:.2f})"
        for row in rows
    ]
    lead = (
        "Slower"
        if failed(found)
        else "Much slower than in each earlier build, though the elements together are within the limit"
    )
    return f"{lead}: {named_some(said, _NAMED)}"


def machine_line(found: dict) -> Optional[str]:
    """Said where every earlier build's median ratio was lower: a slower machine, or a change that reaches half the elements."""
    host, slowest = found['host_ratio'], found['slowest_host_ratio']
    if host is None or not slowest or host <= slowest * found['limit']:
        return None
    return (
        f"The median element took x{host:.2f} its usual time, more than in every earlier build. That was taken for the machine's speed "
        "and is not judged: a change that slows half of the elements or more looks the same"
    )
