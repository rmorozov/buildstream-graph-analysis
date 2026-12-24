"""UX-3415: on whole-second times the range keeps false directions rare and a planted +25% visible."""

import random

import pytest

from bga import compare, shift

TRIALS = 400
#: Durations drawn from, and how far above one each may sit.
POOLS = {
    "5-15 s": ([5, 7.5], 1.99),
    "60-180 s": ([60, 90], 1.99),
    "mixed": ([1, 2, 5, 20, 60, 200], 1.99),
    # One size each: ratios tie, and only the rounding term is left of the range.
    "11 s tied": ([11], 1.0),
}


def _read(secs):
    """A capture's time: whole seconds, each 1.001 s."""
    return max(1, round(secs)) * 1_001_000


def _path(durations):
    """The longer of two chains, so the total is not the sum."""
    return max(sum(durations[0::2]), sum(durations[1::2]))


def _verdict(rng, pool, n, total_of, planted):
    """`n` same-key elements and one re-keyed, 40% of their work; the machine moves up to 15% and 2% per element."""
    machine = rng.uniform(0.85, 1.15)
    durations, spread = pool
    true = [rng.choice(durations) * rng.uniform(1.0, spread) for _ in range(n)]
    changed = sum(true) * 0.4
    before = [_read(t * rng.gauss(1, 0.02)) for t in [*true, changed]]
    after = [_read(t * machine * rng.gauss(1, 0.02)) for t in [*true, changed]]
    total_before = total_of(before)
    if planted:
        after[-1] = _read((changed * rng.gauss(1, 0.02) + planted * total_before / 1e6) * machine)
    rows = [
        {"presence": "both", "baseline_us": b, "candidate_us": c, "same_key": i < n}
        for i, (b, c) in enumerate(zip(before, after))
    ]
    block = shift.decide(None, rows, False, None, compare.DEFAULT_BAND_K)
    total = total_of(after)
    if compare._straddles(total_before, total, block, None):
        return "no_significant_change"
    return compare._total_kind(total_before, total, block["ratio"], None)


def _shares(label, n, total_of):
    """`(share of unchanged builds given a direction, share of +25% builds not called regressed)`."""
    out = []
    for planted in (0.0, 0.25):
        rng = random.Random(f"{label} {n} {total_of.__name__} {planted}")
        kinds = [_verdict(rng, POOLS[label], n, total_of, planted) for _ in range(TRIALS)]
        wrong = sum(k != "regressed" for k in kinds) if planted else sum(k in ("regressed", "improved") for k in kinds)
        out.append(wrong / TRIALS)
    return out


@pytest.mark.parametrize(
    ("label", "n", "total_of", "false", "missed"),
    [
        ("5-15 s", 8, sum, 0.04, 0.01),
        ("5-15 s", 20, _path, 0.02, 0.01),
        ("60-180 s", 8, _path, 0.04, 0.01),
        ("mixed", 8, sum, 0.02, 0.01),
        ("mixed", 20, _path, 0.05, 0.12),
        ("11 s tied", 8, _path, 0.08, 0.01),
    ],
    ids=["short-sum", "short-path", "long-path", "mixed-sum", "mixed-path", "tied"],
)
def test_the_range_keeps_false_directions_rare_and_planted_changes_seen(label, n, total_of, false, missed):
    got = _shares(label, n, total_of)
    assert got[0] <= false and got[1] <= missed, got
