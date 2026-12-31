"""`UX-4143`: a build judged by the time of each element it built, against that element's own earlier times.

A total follows how much was built, and a review builds only what its change re-keyed. The machine's speed is the median ratio of the
elements to their usual time, so builds of any machine count. That is also what this cannot see: half of them slower at once reads as a
slower machine. The limits were set on the history builds of `docs/audits/round-347.md`, not on the reviews they judge there.

`UX-4221`: CPU time decides where the build and enough earlier ones have it, for the clock also counts what was built beside an element.
The clock then only names one: a wait or a lost `-j` takes no more CPU, and one that only queued for a CPU is left out (`UX-4301`).
"""

import functools
import os
import statistics
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple, Optional

from . import plane2, reused, run_store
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
#: Shorter than this an element's time is mostly the log's whole seconds, so it is not judged, and a usual time counts as this much.
MIN_ELEMENT_US = 2 * US_PER_S
#: One element stands out at this ratio and this much time over its own usual one, where this many earlier builds built it.
STANDS_OUT_RATIO, STANDS_OUT_US, STANDS_OUT_SEEN = 1.75, 5 * US_PER_S, 3
#: The same two for CPU time: each the first 5% step over the worst history build, and element, of series 1 (`docs/audits/round-351.md`).
CPU_LIMIT_PCT, CPU_STANDS_OUT_RATIO = 10.0, 1.25
#: CPU time decides where its elements hold at least this share of the clock time of those with earlier times.
MIN_CPU_SHARE_PCT = 50
#: Two builds did one work where what only one of them built is at most this share of its time.
SAME_WORK_PCT = 1

FEW_BUILDS, FEW_ELEMENTS, UNREADABLE = 'few-builds', 'few-elements', 'unreadable'
CPU, CLOCK = 'cpu', 'clock'
NO_CPU, FEW_CPU_BUILDS, FEW_CPU_ELEMENTS, LITTLE_CPU = 'no-cpu', 'few-cpu-builds', 'few-cpu-elements', 'little-cpu'
_FITTED = 20
_NAMED = 3
_PROGRAMS = 3

Times = Mapping[str, int]
#: `{element: {program: (us of CPU, processes)}}`
Programs = Mapping[str, Mapping[str, tuple[int, int]]]


class Rule(NamedTuple):
    of: str
    limit_pct: float
    stands_out: float


BY_CLOCK, BY_CPU = Rule(CLOCK, LIMIT_PCT, STANDS_OUT_RATIO), Rule(CPU, CPU_LIMIT_PCT, CPU_STANDS_OUT_RATIO)


class Cpu(NamedTuple):
    """What a capture says of its elements' CPU time, and how it asked: a spine sees processes that the hook does not.

    `queued`: how long an element's processes stood ready to run without a CPU."""

    us: Times
    spine: str
    #: `UX-4321`: the same less what threaded processes said as they left, which no hook before it recorded; `None` where none did.
    without: Optional[Times] = None
    queued: Times = {}
    programs: Programs = {}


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


def cpu_of(run_dir: str, report: Optional[str] = None) -> Optional[Cpu]:
    """`{element: us of CPU}` off the Plane 2 report, by default the one beside the run; `None` where it measured none."""
    path = report or run_store.sibling_plane2(os.path.abspath(run_dir))
    if path is None:
        path, another = plane2.published_report(run_dir)
        if path is None or another:
            return None
    try:
        stat = os.stat(path)
    except OSError:
        return None
    return _cpu_in(path, stat.st_mtime_ns, stat.st_size)


def _forks(row: dict) -> int:
    """`UX-4463`: the part of `cpu_us` that no hook before it recorded. Off in every build, so a verdict reads one figure whichever hook took it."""
    return int(row.get('forks_cpu_us') or 0)


def _mostly_missed(row: dict, less: int = 0) -> bool:
    """The kernel charged the element over twice what its processes reported, `less` of it aside, as a Go build does; no reports before 0.11 say it."""
    missed, whole = row.get('missed_cpu_us'), row.get('kernel_cpu_us')
    if missed is None or not whole:
        return False
    if _forks(row):  # anew: `missed_cpu_us` stops at 0, so it may hold less than the part taken off
        missed = max(0, whole - row['cpu_us'] + _forks(row))
    return (missed + less) * 2 > whole


def _alike(own: Cpu, past: Sequence[Cpu]) -> tuple[Times, list[Times]]:
    """`UX-4321`: each build's CPU times. Where one that built an element recorded no threaded leaver, all are read without them."""
    every = (own, *past)
    old = {uid for at in every if at.without is None for uid in at.us}
    bare = {
        uid for at in every if at.without is not None for uid in old & at.us.keys() if at.without.get(uid) != at.us[uid]
    }

    def times(at: Cpu) -> Times:
        if at.without is None or not bare:
            return at.us
        kept = {uid: us for uid, us in at.us.items() if uid not in bare}
        return {**kept, **{uid: us for uid, us in at.without.items() if uid in bare}}

    return times(own), [times(at) for at in past]


def _read_as(at: Cpu, us: Times) -> Cpu:
    """`at` with the CPU times `us`. The queue and the programs of an element read without its linker hold the linker's, so they are left out."""
    whole = {uid for uid, took in us.items() if at.us.get(uid) == took}
    return at._replace(
        us=us,
        queued={uid: waited for uid, waited in at.queued.items() if uid in whole},
        programs={uid: ran for uid, ran in at.programs.items() if uid in whole},
    )


def _programs_in(report: dict) -> Programs:
    try:
        return {
            uid: {row['binary']: (int(row['cpu_us']) - _forks(row), int(row['count'])) for row in cost['binaries']}
            for uid, cost in (report.get('binary_cost') or {}).items()
            if cost.get('available') and cost.get('binaries')
        }
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return {}


@functools.lru_cache(maxsize=128)
def _cpu_in(path: str, _written_ns: int, _size: int) -> Optional[Cpu]:
    try:
        report = plane2.read_report(path)
        if (report.get('element_attribution') or {}).get('reliable') is False:
            return None
        rows = (report.get('cpu_time') or {}).get('per_element') or {}
        rows = {uid: row for uid, row in rows.items() if row.get('measured') and not _mostly_missed(row)}
        took = {uid: int(row['cpu_us']) - _forks(row) for uid, row in rows.items()}
        left = {uid: int(row['left_cpu_us']) for uid, row in rows.items() if row.get('left_cpu_us') is not None}
        # An older hook's report leaves out what was mostly its linker, but where the kernel's count needed the linker's own.
        without = {
            uid: took[uid] - left.get(uid, 0)
            for uid, row in rows.items()
            if row.get('kernel_by_reading') or not _mostly_missed(row, left.get(uid, 0))
        }
        queued = {uid: int(row['runq_us']) for uid, row in rows.items() if plane2.queue_is_known(row)}
        spine = (report.get('spine_policy') or {}).get('policy') or 'off'
        return Cpu(took, spine, without if left else None, queued, _programs_in(report)) if took else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        return None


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


def _far_over(us: float, expected: float, before: Sequence[float], ratio: float) -> bool:
    """One element stands out: `before` holds its earlier times on this machine."""
    return (
        len(before) >= STANDS_OUT_SEEN
        and us >= ratio * expected
        and us - expected >= STANDS_OUT_US
        and us > max(before)
    )


def judge(
    own: Optional[Times], history: Sequence[Times], limit_pct: Optional[float] = None, rule: Rule = BY_CLOCK
) -> dict:
    """The published reading of one build: `withheld` says why it was not judged, `verdict_kind` is then `None`."""
    limit = 1 + (rule.limit_pct if limit_pct is None else limit_pct) / 100
    built = _long(own or {})
    # The machine's speed is read off the long times alone; an element is judged by its short ones too (`UX-4280`).
    speed = usual([_long(times) for times in history])[1]
    before = {uid: [times[uid] / speed[at] for at, times in enumerate(history) if uid in times] for uid in built}
    middle = {uid: statistics.median(took) for uid, took in before.items() if took}
    known = {uid: us for uid, us in built.items() if uid in middle}
    steady = [us / middle[uid] for uid, us in known.items() if middle[uid] >= MIN_ELEMENT_US]
    found = {
        'verdict_kind': None,
        'withheld': None,
        'judged_by': None,
        'cpu_withheld': None,
        'cpu_builds_n': None,
        'by_clock': None,
        'builds_n': len(history),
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
    if len(history) < MIN_BUILDS:
        return {**found, 'withheld': FEW_BUILDS}
    if len(steady) < MIN_ELEMENTS:
        return {**found, 'withheld': FEW_ELEMENTS, 'judged_n': len(steady)}
    host = statistics.median(steady)
    usually = {uid: max(host * middle[uid], MIN_ELEMENT_US) for uid in known}
    predicted = sum(usually.values())
    ratio = sum(known.values()) / predicted
    rows = []
    for uid, us in known.items():
        expected = usually[uid]
        rows.append(
            {
                'element_uid': uid,
                'candidate_us': us,
                'usual_us': round(expected),
                'ratio': us / expected,
                'builds_n': len(before[uid]),
                'stands_out': _far_over(us, expected, [host * at for at in before[uid]], rule.stands_out),
            }
        )
    rows.sort(key=lambda row: (row['usual_us'] - row['candidate_us'], row['element_uid']))
    return {
        **found,
        'verdict_kind': 'regressed' if ratio > limit else 'no_significant_change',
        'judged_by': rule.of,
        'host_ratio': host,
        'ratio': ratio,
        'beyond_us': round(sum(known.values()) - predicted),
        'elements': rows,
    }


def _queue_us(row: dict, own: Cpu, before: Sequence[tuple[int, Cpu, float]], host: float) -> Optional[int]:
    """`UX-4301`: how much of an element's time its queue for a CPU added over its usual one; `None` where a capture does not say.

    `before`: its time, its build's CPU reading and that build's speed. The queue is summed over the processes, so it is shared among as many as
    are usually at work or ready at once: one that waits or lost its `-j` has fewer now for that reason."""
    uid = row['element_uid']
    said = [(us / speed, at.us[uid] / speed, at.queued[uid] / speed) for us, at, speed in before if uid in at.queued]
    if uid not in own.queued or len(said) < STANDS_OUT_SEEN:
        return None
    took, cpu, queued = (host * statistics.median(column) for column in zip(*said))
    ready = (cpu + queued) / took
    return round(max(0, own.queued[uid] - queued) / ready) if ready else 0


def _by_the_clock_alone(clock: dict, history: Sequence[Times], own: Cpu, cpu: Sequence[Optional[Cpu]]) -> list[dict]:
    """The clock's slower elements that stay so without what their queue for a CPU added."""
    speed, host, kept = usual([_long(times) for times in history])[1], clock['host_ratio'], []
    for row in clock['elements']:
        if not row['stands_out']:
            continue
        uid = row['element_uid']
        built = [(times[uid], at, one) for times, at, one in zip(history, cpu, speed) if uid in times]
        queue = _queue_us(row, own, [(us, at, one) for us, at, one in built if us and at and uid in at.us], host)
        before = [host * us / one for us, _, one in built]
        if _far_over(row['candidate_us'] - (queue or 0), row['usual_us'], before, STANDS_OUT_RATIO):
            kept.append({**row, 'queue_us': queue})
    return kept


def _grew(row: dict, own: Cpu, before: Sequence[tuple[Cpu, float]], host: float) -> Optional[list[dict]]:
    """The programs that hold half of the CPU time an element added, or the first few; `None` where the captures do not say."""
    uid = row['element_uid']
    past = [(at.programs[uid], speed) for at, speed in before if uid in at.programs]
    if uid not in own.programs or len(past) < STANDS_OUT_SEEN:
        return None
    grew = []
    for name, (us, runs) in own.programs[uid].items():
        usually = host * statistics.median(at.get(name, (0, 0))[0] / speed for at, speed in past)
        ran = statistics.median(at.get(name, (0, 0))[1] for at, _ in past)
        if us > usually:
            grew.append(
                {
                    'binary': name,
                    'candidate_us': us,
                    'usual_us': round(usually),
                    'runs_n': runs,
                    'usual_runs_n': round(ran),
                }
            )
    grew.sort(key=lambda one: (one['usual_us'] - one['candidate_us'], one['binary']))
    said = next((n for n in range(1, _PROGRAMS) if _holds_half(row, grew[:n])), _PROGRAMS)
    return grew[:said]


def _holds_half(row: dict, programs: Iterable[dict]) -> bool:
    return 2 * sum(one['candidate_us'] - one['usual_us'] for one in programs) >= row['candidate_us'] - row['usual_us']


def judge_both(
    own: Optional[Times],
    history: Sequence[Times],
    own_cpu: Optional[Cpu],
    cpu: Sequence[Optional[Cpu]],
    limit_pct: Optional[float] = None,
) -> dict:
    """`UX-4221`: `judge` by CPU time with the clock's reading beside it, or by the clock with why. `cpu` is in `history`'s order."""
    clock = judge(own, history, limit_pct)
    if clock['withheld']:
        return clock
    if own_cpu is None:
        return {**clock, 'cpu_withheld': NO_CPU}
    # Only of elements that the clock judges too: what a sandbox used outside a build task is no element's build.
    alike = [at if at is not None and at.spine == own_cpu.spine else None for at in cpu]
    own_us, each = _alike(own_cpu, [at for at in alike if at is not None])
    own_cpu, read = _read_as(own_cpu, own_us), iter(each)
    alike = [at if at is None else _read_as(at, next(read)) for at in alike]
    past = [{uid: at.us[uid] for uid in times if uid in at.us} for times, at in zip(history, alike) if at is not None]
    found = {**clock, 'cpu_builds_n': len(past)}
    if len(past) < MIN_BUILDS:
        return {**found, 'cpu_withheld': FEW_CPU_BUILDS}
    took = {row['element_uid']: row['candidate_us'] for row in clock['elements']}
    measured = {uid: own_us[uid] for uid in took if uid in own_us}
    by_cpu = judge(measured, past, limit_pct, BY_CPU)
    if by_cpu['withheld']:
        return {**found, 'cpu_withheld': FEW_CPU_ELEMENTS}
    seen = sum(us for uid, us in took.items() if uid in measured and any(uid in times for times in past))
    if seen * 100 < sum(took.values()) * MIN_CPU_SHARE_PCT:
        return {**found, 'cpu_withheld': LITTLE_CPU}
    speed = usual([_long(times) for times in past])[1]
    before = list(zip((at for at in alike if at is not None), speed))
    for row in _rows(by_cpu):
        row['programs'] = _grew(row, own_cpu, before, by_cpu['host_ratio'])
    judged = sum(took[row['element_uid']] for row in by_cpu['elements'])
    beside = {key: clock[key] for key in ('ratio', 'limit', 'host_ratio', 'slowest_host_ratio')}
    return {
        **by_cpu,
        'cpu_builds_n': len(past),
        'built_n': clock['built_n'],
        'judged_share': judged / sum(_long(own or {}).values()),
        'by_clock': {**beside, 'elements': _by_the_clock_alone(clock, history, own_cpu, alike)},
    }


def read(candidate: str, runs: Iterable[str], limit_pct: Optional[float] = None, report: Optional[str] = None) -> dict:
    """`judge_both` over stored runs, less those whose times are not of the same work: other settings, or other stored output."""
    from .compare import _band_source, _settings
    from .counted import _context

    def what(run: str) -> dict:
        return reused.recorded(_context(run))

    own_settings, own_reuse = _settings(Path(candidate)), what(candidate)
    kept, history, cpu, left_out = [], [], [], 0
    for run in runs:
        moved = any(None not in pair and pair[0] != pair[1] for pair in zip(own_settings, _settings(Path(run))))
        times = times_of(run)
        if moved or times is None or not reused.alike(what(run), own_reuse):
            left_out += 1
            continue
        history.append(times)
        cpu.append(cpu_of(run))
        kept.append(_band_source(Path(run))['run'])
    found = judge_both(times_of(candidate), history, cpu_of(candidate, report), cpu, limit_pct)
    return {**found, 'builds': kept, 'builds_left_out': left_out}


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
        f"{found['judged_n']} of its {plural(found['built_n'], 'element')} of 2 s or more took that long before, "
        f"{found['judged_required']} are needed"
    )


def why_the_clock(found: dict) -> str:
    """Why the clock judged, where CPU time could not; empty where it did."""
    reason = found['cpu_withheld']
    if reason == FEW_CPU_BUILDS:
        have = found['cpu_builds_n']
        return f"{plural(have, 'earlier build')} {'has' if have == 1 else 'have'} CPU times read as this one's were, with the ptrace spine or without it, {found['builds_required']} are needed"
    return {
        NO_CPU: "this build has no CPU times",
        FEW_CPU_ELEMENTS: f"fewer than {MIN_ELEMENTS} of its elements have earlier CPU times",
        LITTLE_CPU: "its elements with earlier CPU times took under half of the time",
    }.get(reason or '', "")


def line(found: dict) -> str:
    """What the elements took, against what their history predicts, and by which of the two times."""
    if found['withheld']:
        return f"not judged by its elements: {why_not(found)}"
    over = found['beyond_us']
    by_cpu, why = found['judged_by'] == CPU, why_the_clock(found)
    return (
        f"{found['judged_n']} of {plural(found['built_n'], 'built element')} have earlier times, and took x{found['ratio']:.2f} "
        f"{'the CPU time that' if by_cpu else 'what'} those predict ({'+' if over >= 0 else '-'}{_seconds(abs(over))}); "
        f"the limit is x{found['limit']:.2f}{f'; judged by the clock, for {why}' if why else ''}"
    )


def gate_line(found: dict) -> str:
    """The gate's row: the ratio, its limit, and which time it is of."""
    by_cpu, why = found['judged_by'] == CPU, why_the_clock(found)
    return (
        f"x{found['ratio']:.2f} of the expected {'CPU time' if by_cpu else 'time'}, limit x{found['limit']:.2f}"
        f"{f'; by the clock, for {why}' if why else ''}"
    )


def _rows(found: dict) -> list[dict]:
    """The elements to name: those that stand out, and on a failure the ones that hold most of the added time."""
    if not failed(found):
        return [row for row in found['elements'] if row['stands_out']]
    heavy = [row for row in found['elements'] if row['ratio'] > found['limit']]
    return [
        row for row in heavy if row['stands_out'] or (row['candidate_us'] - row['usual_us']) * 10 >= found['beyond_us']
    ]


def _named(rows: Iterable[dict]) -> str:
    said = [f"`{row['element_uid']}` {_seconds(row['candidate_us'])}, usually {_usually(row)}" for row in rows]
    return named_some(said, _NAMED)


def _usually(row: dict) -> str:
    if row['usual_us'] <= MIN_ELEMENT_US:
        return f"{MIN_ELEMENT_US // US_PER_S} s or less"
    return f"{_seconds(row['usual_us'])} on this machine (x{row['ratio']:.2f})"


def named_line(found: dict) -> Optional[str]:
    """The slower elements, by the time each added."""
    rows = _rows(found)
    if not rows:
        return None
    by_cpu = found['judged_by'] == CPU
    if failed(found):
        lead = "Slower, in CPU time" if by_cpu else "Slower"
    else:
        lead = f"{'Much more CPU time' if by_cpu else 'Much slower'} than in each earlier build, though the elements together are within the limit"
    return f"{lead}: {_named(rows)}"


def _programs(row: dict) -> str:
    grew = row['programs']
    said = [
        f"`{one['binary']}` +{_seconds(one['candidate_us'] - one['usual_us'])} ({plural(one['runs_n'], 'run')}, usually {one['usual_runs_n']:,})"
        for one in grew
    ]
    spread = "" if _holds_half(row, grew) else "spread over its programs, most of it "
    return f"in `{row['element_uid']}` {spread}{', '.join(said)}"


def programs_line(found: dict) -> Optional[str]:
    """`UX-4381`: which programs used the CPU time that the named elements added."""
    said = [_programs(row) for row in _rows(found)[:_NAMED] if row.get('programs')]
    return f"What used the added CPU time: {'; '.join(said)}" if said else None


def clock_line(found: dict) -> Optional[str]:
    """`UX-4221`: what the clock says beside a verdict by CPU time, of the elements that CPU time did not name."""
    clock = found['by_clock']
    if not clock:
        return None
    said = {row['element_uid'] for row in _rows(found)}
    rows = [row for row in clock['elements'] if row['element_uid'] not in said]
    if not rows:
        return None
    took = {row['element_uid']: row['ratio'] for row in found['elements']}
    grew = any(took.get(row['element_uid'], 0) >= CPU_STANDS_OUT_RATIO for row in rows)
    unknown = any(row['queue_us'] is None for row in rows)
    if grew or unknown:
        causes = [
            *(['done more work'] if grew else []),
            'waited',
            'run on fewer cores',
            *(['been built beside more others'] if unknown else []),
        ]
        why = f"it may have {', '.join(causes[:-1])} or {causes[-1]}" + (
            ", or its CPU time could not be measured" if unknown else ""
        )
    else:
        why = "it used no more CPU time to match and did not queue for a CPU that long, so it waited or ran fewer processes at once"
    return f"By the clock alone, much slower than in each earlier build: {_named(rows)}: {why}. No gate fails for that alone, though one on the total or the efficiency can"


def machine_line(found: dict) -> Optional[str]:
    """Said where every earlier build's median ratio was lower: a slower machine, or a change that reaches half the elements."""
    for read_by, of in ((found, found['judged_by']), (found['by_clock'] or {}, CLOCK)):
        host, slowest = read_by.get('host_ratio'), read_by.get('slowest_host_ratio')
        if host is not None and slowest and host > slowest * read_by['limit']:
            return (
                f"The median element took x{host:.2f} its usual {'CPU time' if of == CPU else 'time'}, more than in every earlier build. "
                "That was taken for the machine's speed and is not judged: a change that slows half of the elements or more looks the same"
            )
    return None


def lines(found: dict) -> list[str]:
    """What is said below the verdict, in this order."""
    return [said for said in (named_line(found), programs_line(found), clock_line(found), machine_line(found)) if said]
