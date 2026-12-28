"""UX-2850: which part of a changed total the machine did, and `bga compare --discount-shift`.

An even slowdown is a slower machine or a change that reaches every element; durations alone cannot tell them apart.
An element with the same cache key in both runs had the same inputs, so what it moved the change did not do. Such
elements are the control group: `proven` discounts what they show, `always` the shift all elements share, `never` nothing.
What the group shows is a range, its time-weighted ratio +/- k standard errors, rounding counted (`UX-3415`). The re-keyed
elements are then judged by themselves against that ratio (`UX-3425`).
"""

import math
import statistics
from collections.abc import Callable
from typing import Optional

from .units import US_PER_S

MODES = ('proven', 'always', 'never')

# `UX-1400`: a baseline under 1 s is quantization, not drift; under 5 elements a median is one element or a mean.
MIN_BASELINE_US = 1_000_000
MIN_N = 5
# On one host a shift is even over the slowest elements that hold this share of the time, when this share of them moved
# one way; fewer common ones than `EVEN_MIN_N` are no population.
EVEN_SHARE = 0.9
EVEN_MIN_N = 10
#: A control group within this of x1.0 says that the machine did not move.
STILL_PCT = 1.0
#: A time this far or less above a whole second was timed in whole seconds: captures read 6.006 s and 14.018 s.
WHOLE_SLACK_US = 50_000


def _timed(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r['presence'] == 'both' and r['baseline_us'] >= MIN_BASELINE_US]


def _ratio(rows: list[dict]) -> float:
    return statistics.median(r['candidate_us'] / r['baseline_us'] for r in rows)


def _one_way(rows: list[dict]) -> bool:
    grew = sum(r['candidate_us'] > r['baseline_us'] for r in rows)
    shrank = sum(r['candidate_us'] < r['baseline_us'] for r in rows)
    return max(grew, shrank) >= EVEN_SHARE * len(rows)


def median_ratio(rows: list[dict]) -> tuple[Optional[float], int]:
    """Median candidate/baseline over elements in both runs with a baseline of 1 s or more: the host's uniform drift.

    `(None, n)` below `MIN_N` such elements."""
    timed = _timed(rows)
    return (_ratio(timed) if len(timed) >= MIN_N else None), len(timed)


def even_shift(rows: list[dict]) -> tuple[Optional[float], int]:
    """`(median ratio, n)` over the elements that hold the time, when nearly all moved one way; else `(None, n)`."""
    timed = sorted(_timed(rows), key=lambda r: -r['baseline_us'])
    left = EVEN_SHARE * sum(r['baseline_us'] for r in timed)
    slowest = []
    for row in timed:
        if left <= 0:
            break
        slowest.append(row)
        left -= row['baseline_us']
    if len(timed) < EVEN_MIN_N or len(slowest) < MIN_N or not _one_way(slowest):
        return None, len(slowest)
    return _ratio(slowest), len(slowest)


def _whole(us: int) -> bool:
    """A time a capture reported in whole seconds: up to `WHOLE_SLACK_US` above one."""
    return us % US_PER_S <= WHOLE_SLACK_US


def _spread(kept: list[dict]) -> tuple[float, float]:
    """`(ratio, sigma)`: the group's summed time over its summed baseline, and that ratio's standard error.

    Time-weighted, as the total is. Sigma is the scatter of each element from that ratio and, in quadrature, the
    rounding of whole-second sides, which can only explain a movement that was seen."""
    pairs = [(r['baseline_us'], r['candidate_us']) for r in kept]
    before = sum(base for base, _ in pairs)
    ratio = sum(cand for _, cand in pairs) / before
    squares = sum((cand - ratio * base) ** 2 for base, cand in pairs)
    scatter = math.sqrt(len(pairs) / (len(pairs) - 1) * squares) / before
    sides = sum(_whole(cand) + _whole(base) * ratio**2 for base, cand in pairs)
    return ratio, math.hypot(scatter, min(US_PER_S * math.sqrt(sides / 12) / before, abs(ratio - 1)))


def rekeyed(kept: list[dict], changed: list[dict], k: float, settles: bool = True) -> Optional[dict]:
    """`UX-3425`: the re-keyed elements' summed time over what the unchanged elements' ratio predicts for it.

    Their own noise is priced from the unchanged elements' scatter, the wider of two ways to carry it to other lengths: growing
    with an element's time, or with its root, and never under what whole-second times round off. n/(n-1) widens the range where
    few elements measured the scatter. `settles`: whether a named movement may decide a verdict."""
    if len(kept) < MIN_N or not changed:
        return None
    ratio, sigma = _spread(kept)
    n, before = len(kept), sum(r['baseline_us'] for r in changed)
    squares = sum((r['candidate_us'] - ratio * r['baseline_us']) ** 2 for r in kept) * n / (n - 1)
    by_time = sum(r['baseline_us'] ** 2 for r in changed) / sum(r['baseline_us'] ** 2 for r in kept)
    by_root = before / sum(r['baseline_us'] for r in kept)
    # Start and end are each read in whole seconds, so p(1 - p) of a second squared by where it falls: 1/6 on average.
    rounded = US_PER_S**2 / 6 * sum(_whole(r['candidate_us']) + _whole(r['baseline_us']) * ratio**2 for r in changed)
    own = max(squares * max(by_time, by_root), rounded)
    predicted = ratio * before
    noise = k * n / (n - 1) * math.hypot(math.sqrt(own), sigma * before) / predicted
    beyond = sum(r['candidate_us'] for r in changed) / predicted
    clear = abs(beyond - 1) > noise and abs(beyond - 1) * 100 >= STILL_PCT
    return {
        'n': len(changed),
        'ratio': beyond,
        'ratio_low': max(beyond - noise, 0.0),
        'ratio_high': beyond + noise,
        'beyond_us': round((beyond - 1) * predicted),
        'moved': ('slower' if beyond > 1 else 'faster') if clear else None,
        'wall_us': None,
        'settles': clear and settles,
    }


def _unfit(kept: list[dict], timed: list[dict], settings: Optional[str], hosts_differ: bool) -> Optional[str]:
    """Why the same-key elements cannot speak for the machine, before any of them is read."""
    if settings:
        return settings
    # Two hosts are two machines, so there every element may measure them.
    if timed and len(kept) == len(timed) and not hosts_differ:
        return 'nothing-rekeyed'
    return 'few-same-key' if len(kept) < MIN_N else None


def _control(kept: list[dict], unfit: Optional[str], k: float) -> tuple:
    """`(ratio, (low, high), None)` where same-key elements measured the machine, else `(None, None, why not)`."""
    if unfit:
        return None, None, unfit
    ratio, sigma = _spread(kept)
    # A ratio of 0 or less would read as "nothing to take out".
    span = (max(ratio - k * sigma, 1e-6), ratio + k * sigma)
    if all(abs(end - 1) * 100 < STILL_PCT for end in span):
        return None, None, 'machine-still'
    return ratio, span, None


def decide(mode: Optional[str], rows: list[dict], hosts_differ: bool, settings: Optional[str], k: float) -> dict:
    """What the verdict reads the total against. `mode` is the switch, `None` when it was not passed."""
    # One that took no time in the candidate did not run there, so it says nothing of that machine.
    timed = [r for r in _timed(rows) if r['candidate_us'] > 0]
    kept = [r for r in timed if r.get('same_key')]
    basis, ratio, span, withheld, changed = None, None, None, None, None
    unfit = _unfit(kept, timed, settings, hosts_differ)
    if mode == 'never':
        withheld = 'asked-never'
    elif hosts_differ and (unfit or mode == 'always'):
        basis, ratio = 'other-host', median_ratio(rows)[0]
        withheld = None if ratio is not None else 'few-timed'
    elif mode == 'always':
        basis, ratio = 'all-elements', even_shift(rows)[0]
        withheld = None if ratio is not None else 'no-shared-shift'
    else:
        basis = 'same-key'
        ratio, span, withheld = _control(kept, unfit, k)
        # Two unlike machines slow one kind of element more than another, so there the line is said and decides nothing.
        changed = None if unfit else rekeyed(kept, [r for r in timed if r.get('new_key')], k, not hosts_differ)
    measured = [r['candidate_us'] / r['baseline_us'] for r in kept] if len(kept) >= MIN_N else []
    return {
        'mode': mode or 'proven',
        # `UX-3424`: same-key elements are a measurement of the machine, so a gate reads it unasked.
        'judges_gate': mode is not None or (basis == 'same-key' and ratio is not None),
        'basis': basis if ratio is not None else None,
        'ratio': ratio,
        'ratio_low': span[0] if span else None,
        'ratio_high': span[1] if span else None,
        'withheld': withheld,
        'rekeyed': changed,
        'same_key_ratio': statistics.median(measured) if measured else None,
        'same_key_min': min(measured, default=None),
        'same_key_max': max(measured, default=None),
        'same_key_n': len(kept),
        'timed_n': len(timed),
    }


def on_the_wall(decided: dict, rows: list[dict], wall_of: Optional[Callable]) -> dict:
    """`UX-3601`: `decided` with what a named movement of the re-keyed elements added to the build's length.

    `wall_of` takes their uids, the machine's ratio and whether they are slower, and says how much longer the build was than with their baseline times at it."""
    group = decided['rekeyed']
    if not group or not group['moved'] or wall_of is None:
        return decided
    changed = [r for r in _timed(rows) if r['candidate_us'] > 0 and r.get('new_key')]
    predicted = sum(r['candidate_us'] for r in changed) - group['beyond_us']
    ratio = predicted / sum(r['baseline_us'] for r in changed)
    wall_us = wall_of({r['uid'] for r in changed}, ratio, group['moved'] == 'slower')
    return {**decided, 'rekeyed': {**group, 'wall_us': wall_us}}


def uncertain(shift: dict) -> Optional[str]:
    """`x0.895 to x1.333`, the range a control group leaves its own ratio; `None` where that is one value."""
    low, high = shift.get('ratio_low'), shift.get('ratio_high')
    if low is None or f"{low:.3f}" == f"{high:.3f}":
        return None
    return f"x{low:.3f} to x{high:.3f}"


def moved(ratio: float) -> str:
    """`13% longer`, `4% shorter`, or `the same time`."""
    pct = round((ratio - 1) * 100)
    return f"{abs(pct)}% {'longer' if pct > 0 else 'shorter'}" if pct else "the same time"


def spread(low: float, high: float) -> str:
    """`7% to 24% longer`; where the ends differ in direction, each is said in full."""
    ends = [round((end - 1) * 100) for end in (low, high)]
    if ends[0] > 0:
        return f"{ends[0]}% to {ends[1]}% longer"
    if ends[1] < 0:
        return f"{-ends[1]}% to {-ends[0]}% shorter"
    return f"{moved(low)} to {moved(high)}"


def lead(shift: dict, total: str) -> str:
    """The total beside the ratio that it is read against, and where that ratio comes from."""
    ratio = shift['ratio']
    if shift['basis'] == 'same-key':
        ran = f"x{ratio:.3f}"
        if uncertain(shift):
            ran += f" ({spread(shift['ratio_low'], shift['ratio_high'])} with their scatter)"
        return (
            f"{shift['same_key_n']} of the {shift['timed_n']} timed elements kept their cache key, so the change did not "
            f"reach them, and they ran {ran}; {total}"
        )
    if shift['basis'] == 'all-elements':
        return f"--discount-shift=always; {total}, the shift the slowest elements share x{ratio:.3f}"
    return f"the hosts differ; {total}, median element x{ratio:.3f}"


def rekeyed_line(shift: dict) -> Optional[str]:
    """`UX-3425`: what the elements with a new cache key did beyond the unchanged ones, or how much could not be told."""
    group = shift.get('rekeyed')
    if not group:
        return None
    one = group['n'] == 1
    who = f"the {'one timed element' if one else str(group['n']) + ' timed elements'} with a new cache key took"
    against = "than the unchanged ones predict"
    if group['moved']:
        size = spread(group['ratio_low'], group['ratio_high'])
        return f"{who} {moved(group['ratio'])} {against} ({size} with noise), {abs(group['beyond_us']) / US_PER_S:.1f}s in all"
    noise = max(round((group['ratio_high'] - group['ratio']) * 100), 1)
    took = (
        f"{moved(group['ratio'])} {against}" if round((group['ratio'] - 1) * 100) else "what the unchanged ones predict"
    )
    return f"{who} {took}, inside {'its' if one else 'their'} noise: a change under about {noise}% would not show in {'it' if one else 'them'}"


def undecided(shift: dict) -> str:
    """Why an even shift was not taken out of the total, and the switch that settles it."""
    kept, timed = shift['same_key_n'], shift['timed_n']
    switch = "--discount-shift=always takes it out, for a change that you know is local"
    if shift['withheld'] == 'asked-never':
        return "--discount-shift=never judges the total alone"
    if shift['withheld'] == 'few-timed':
        return f"the hosts differ, and {timed} timed elements are too few to say by how much"
    if shift['withheld'] == 'no-shared-shift':
        return "the slowest elements did not move one way, so there is no shared shift to take out"
    if shift['withheld'] == 'machine-still':
        # The median can be off where the summed time, which the range is read on, is not.
        ran = f"ran x{shift['same_key_ratio']:.3f}"
        if abs(shift['same_key_ratio'] - 1) * 100 >= STILL_PCT:
            ran = "took the same time in all, within 1%"
        return f"the {kept} timed elements that kept their cache key {ran}, so it was not the machine"
    if shift['withheld'] == 'nothing-rekeyed':
        return "every timed element kept its cache key, so it is the machine or a setting, not the project"
    if shift['withheld'] == 'settings-moved':
        return f"the runs' builders or max-jobs differ, so the machine cannot be told apart; {switch}"
    if shift['withheld'] == 'settings-unknown':
        return f"a run does not record its builders and max-jobs, so a setting may be the cause; {switch}"
    return f"{kept} of the {timed} timed elements kept their cache key, too few to tell which; {switch}"
