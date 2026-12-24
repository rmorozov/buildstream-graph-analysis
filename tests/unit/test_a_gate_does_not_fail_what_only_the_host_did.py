"""UX-3424: a gate fails what the change did beyond the host, not a build that changed nothing on a slower one."""

import random
from types import SimpleNamespace

import pytest

from bga import cli, compare, shift

TRIALS = 100


def _comparison(before, after, same_key, mode=None):
    """What a gate reads, from per-element times on four builders."""
    rows = [
        {"presence": "both", "baseline_us": b, "candidate_us": c, "same_key": k}
        for b, c, k in zip(before, after, same_key)
    ]
    totals = [_wall(before), _wall(after)]
    return SimpleNamespace(
        baseline_metrics={"total_duration_us": totals[0]},
        candidate_metrics={"total_duration_us": totals[1]},
        deltas={"total_duration_us": totals[1] - totals[0]},
        baseline_band=None,
        shift_discount=shift.decide(mode, rows, False, None, compare.DEFAULT_BAND_K),
    )


def _wall(times):
    free = [0] * 4
    for took in times:
        free[free.index(min(free))] += took
    return max(free)


def _read(us, rng):
    """A capture's time: whole seconds and a few milliseconds."""
    return int(us / 1e6 + rng.random()) * 1_000_000 + rng.randrange(20) * 1000


def _pairs(host, planted=0.0, kept=30, changed=5, middle=2.7, noise=0.02, mode=None):
    for seed in range(TRIALS):
        rng = random.Random(seed)
        true = [max(0.3, rng.lognormvariate(middle, 1.0)) * 1e6 for _ in range(kept + changed)]
        same = [i < kept for i in range(kept + changed)]
        before = [_read(us * rng.gauss(1, noise), rng) for us in true]
        after = [_read(us * host * rng.gauss(1, noise) * (1 + planted * (not k)), rng) for us, k in zip(true, same)]
        yield _comparison(before, after, same, mode)


def _failed(pairs, threshold):
    return sum(compare.regression_gate_failed(pair, threshold) for pair in pairs)


@pytest.mark.parametrize("mode", [None, "proven"])
@pytest.mark.parametrize("threshold", [None, 5.0])
@pytest.mark.parametrize("host", [1.0, 1.15])
@pytest.mark.parametrize(
    "mix",
    [{}, {"kept": 60, "middle": 1.0}, {"kept": 6}, {"noise": 0.05}],
    ids=["long", "many-short", "six-unchanged", "noisy"],
)
def test_a_build_that_changed_nothing_passes_on_any_host(mix, host, threshold, mode):
    assert _failed(_pairs(host, mode=mode, **mix), threshold) <= 5


def test_the_total_alone_fails_them_so_the_host_is_what_was_taken_out():
    assert _failed(_pairs(1.15, mode="never"), 5.0) == TRIALS


@pytest.mark.parametrize("host", [0.85, 1.0, 1.15])
def test_a_change_the_verdict_calls_regressed_still_fails(host):
    """+25% on the re-keyed half, and at the default threshold no pair where the gate and the verdict part."""
    pairs = list(_pairs(host, planted=0.25, changed=30))
    assert _failed(pairs, 5.0) >= 90
    for pair in [*pairs, *_pairs(host, planted=0.25)]:
        high = pair.shift_discount["ratio_high"]
        totals = pair.baseline_metrics["total_duration_us"], pair.candidate_metrics["total_duration_us"]
        assert compare.regression_gate_failed(pair) is (compare._total_kind(*totals, high, None) == "regressed")


@pytest.mark.parametrize(
    ("total", "threshold", "fails"),
    [
        (118_000_000, 5.0, True),  # +7.3% at the ratio, +1.7% at the high end
        (118_000_000, 8.0, False),  # under the threshold at the ratio
        (117_000_000, 5.0, False),  # +6.4% at the ratio, +0.9% at the high end
        (116_500_000, 0.4, True),  # a threshold under 1% is asked of the high end too: +0.43%
        (116_500_000, None, False),
    ],
)
def test_the_threshold_is_read_at_the_ratio_and_a_direction_at_the_high_end(total, threshold, fails):
    pair = SimpleNamespace(
        baseline_metrics={"total_duration_us": 100_000_000},
        deltas={"total_duration_us": total - 100_000_000},
        shift_discount={"ratio": 1.1, "ratio_low": 1.04, "ratio_high": 1.16, "judges_gate": True, "basis": "same-key"},
    )
    assert compare.regression_exceeds_threshold(pair, threshold) is fails


def test_no_slowdown_is_over_a_threshold_of_nothing():
    pair = SimpleNamespace(
        baseline_metrics={"total_duration_us": 100_000_000}, deltas={"total_duration_us": 0}, shift_discount=None
    )
    assert compare.regression_exceeds_threshold(pair, 0) is False


def test_a_gate_on_the_band_reads_its_high_end(capsys):
    """x1.10 with a range to x1.16: 122 s is 110.9 s at the ratio, outside the band, and 105.2 s at the high end."""
    band = {
        "n": 5,
        "low_us": 94_000_000,
        "high_us": 106_000_000,
        "observed_low_us": 95_000_000,
        "observed_high_us": 105_000_000,
    }
    for total, fails in ((122_000_000, False), (126_000_000, True)):
        pair = compare.ComparisonResult(
            baseline_run_id="a",
            candidate_run_id="b",
            baseline_confidence=1.0,
            candidate_confidence=1.0,
            attribution_deltas={},
            verdict="regressed",
            low_confidence=False,
            baseline_metrics={"total_duration_us": 100_000_000},
            candidate_metrics={"total_duration_us": total},
            deltas={"total_duration_us": total - 100_000_000},
            baseline_band=band,
            verdict_kind="regressed",
            shift_discount={"ratio": 1.1, "ratio_high": 1.16, "judges_gate": True, "basis": "same-key"},
        )
        assert compare.regression_gate_failed(pair, against_band=True) is fails
        # The band alone fails both, and the threshold does not enter.
        assert compare.gate_passed_by_shift(pair, 50.0, against_band=True) is not fails
        assert compare.gate_passed_by_shift(pair, 50.0) is False
        args = SimpleNamespace(band_from_class=5, regression_threshold=50.0)
        assert cli._regression_exit_code(args, pair) == (cli.EXIT_CODE_REGRESSION if fails else 0)
        assert ("passed, though the total alone is over its limit" in capsys.readouterr().err) is not fails
