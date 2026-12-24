"""UX-2850: which part of a changed total the machine did, and `bga compare --discount-shift`.

An even slowdown is a slower machine or a change that reaches every element; durations alone cannot tell them apart.
An element with the same cache key in both runs had the same inputs, so what it moved the change did not do. Such
elements are the control group: `proven` discounts what they show, `always` the shift all elements share, `never` nothing.
What the group shows is a range, its median +/- k standard errors, the times' rounding counted (`UX-3415`).
"""

import math
import statistics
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
#: The standard error of a median is 1.2533 sigma / sqrt(n).
MEDIAN_SE = 1.2533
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


def _rounding(row: dict) -> float:
    """The standard deviation a ratio takes from whole-second times; a side that is not one adds none."""
    base, cand = row['baseline_us'], row['candidate_us']
    squares = (cand % US_PER_S <= WHOLE_SLACK_US) + (base % US_PER_S <= WHOLE_SLACK_US) * (cand / base) ** 2
    return US_PER_S * math.sqrt(squares / 12) / base


def _control(kept: list[dict], timed: list[dict], settings: Optional[str], k: float) -> tuple:
    """`(ratio, (low, high), None)` where same-key elements measured the machine, else `(None, None, why not)`."""
    if settings:
        return None, None, settings
    if timed and len(kept) == len(timed):
        return None, None, 'nothing-rekeyed'
    if len(kept) < MIN_N:
        return None, None, 'few-same-key'
    ratios = [r['candidate_us'] / r['baseline_us'] for r in kept]
    ratio = statistics.median(ratios)
    mad = statistics.median(abs(x - ratio) for x in ratios)
    # Tied ratios make the MAD tiny, so the rounding each one carries is added to it.
    sigma = math.hypot(1.4826 * mad, statistics.median(map(_rounding, kept)))
    half = k * MEDIAN_SE * sigma / math.sqrt(len(ratios))
    # A ratio of 0 or less would read as "nothing to take out".
    span = (max(ratio - half, 1e-6), ratio + half)
    if all(abs(end - 1) * 100 < STILL_PCT for end in span):
        return None, None, 'machine-still'
    return ratio, span, None


def _gate_ratio(kept: list[dict], ratio: Optional[float]) -> Optional[float]:
    """What a gate takes out of the total over same-key elements (`UX-2850`): their median, where all moved one way."""
    return ratio if ratio is not None and abs(ratio - 1) * 100 >= STILL_PCT and _one_way(kept) else None


def decide(mode: Optional[str], rows: list[dict], hosts_differ: bool, settings: Optional[str], k: float) -> dict:
    """What the verdict reads the total against. `mode` is the switch, `None` when it was not passed."""
    timed = _timed(rows)
    kept = [r for r in timed if r.get('same_key')]
    basis, ratio, span, withheld = None, None, None, None
    if mode == 'never':
        withheld = 'asked-never'
    elif hosts_differ:
        basis, ratio = 'other-host', median_ratio(rows)[0]
        withheld = None if ratio is not None else 'few-timed'
    elif mode == 'always':
        basis, ratio = 'all-elements', even_shift(rows)[0]
        withheld = None if ratio is not None else 'no-shared-shift'
    else:
        basis = 'same-key'
        ratio, span, withheld = _control(kept, timed, settings, k)
    measured = [r['candidate_us'] / r['baseline_us'] for r in kept] if len(kept) >= MIN_N else []
    return {
        'mode': mode or 'proven',
        'judges_gate': mode is not None,
        'basis': basis if ratio is not None else None,
        'ratio': ratio,
        'ratio_low': span[0] if span else None,
        'ratio_high': span[1] if span else None,
        'gate_ratio': _gate_ratio(kept, ratio) if basis == 'same-key' else ratio,
        'withheld': withheld,
        'same_key_ratio': statistics.median(measured) if measured else None,
        'same_key_min': min(measured, default=None),
        'same_key_max': max(measured, default=None),
        'same_key_n': len(kept),
        'timed_n': len(timed),
    }


def uncertain(shift: dict) -> Optional[str]:
    """`x0.895 to x1.333`, the range a control group leaves its own ratio; `None` where that is one value."""
    low, high = shift.get('ratio_low'), shift.get('ratio_high')
    if low is None or f"{low:.3f}" == f"{high:.3f}":
        return None
    return f"x{low:.3f} to x{high:.3f}"


def lead(shift: dict, total: str) -> str:
    """The total beside the ratio that it is read against, and where that ratio comes from."""
    ratio = shift['ratio']
    if shift['basis'] == 'same-key':
        ran = f"x{ratio:.3f}"
        if span := uncertain(shift):
            ran = (
                f"x{shift['same_key_min']:.3f} to x{shift['same_key_max']:.3f}, median x{ratio:.3f}, "
                f"which is uncertain from {span}"
            )
        return (
            f"{shift['same_key_n']} of the {shift['timed_n']} timed elements kept their cache key, so the change did not "
            f"reach them, and they ran {ran}; {total}"
        )
    if shift['basis'] == 'all-elements':
        return f"--discount-shift=always; {total}, the shift the slowest elements share x{ratio:.3f}"
    return f"the hosts differ; {total}, median element x{ratio:.3f}"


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
        return f"the {kept} timed elements that kept their cache key ran x{shift['same_key_ratio']:.3f}, so it was not the machine"
    if shift['withheld'] == 'nothing-rekeyed':
        return "every timed element kept its cache key, so it is the machine or a setting, not the project"
    if shift['withheld'] == 'settings-moved':
        return f"the runs' builders or max-jobs differ, so the machine cannot be told apart; {switch}"
    if shift['withheld'] == 'settings-unknown':
        return f"a run does not record its builders and max-jobs, so a setting may be the cause; {switch}"
    return f"{kept} of the {timed} timed elements kept their cache key, too few to tell which; {switch}"
