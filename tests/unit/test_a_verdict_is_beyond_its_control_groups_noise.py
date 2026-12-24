"""UX-3415: a direction is claimed only beyond what the same-key elements show the machine did, at both ends of its range."""

import functools
import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_a_cross_host_verdict_reads_against_the_median_ratio import HOST_A, HOST_B, _run
from test_a_shift_is_the_machines_where_same_key_elements_prove_it import BASE, KEPT
from test_a_shift_is_the_machines_where_same_key_elements_prove_it import _pair as _pair_of

from bga import compare, shift
from bga.cli import main

#: Half seconds, so no side is timed in whole ones; 90.15 s in all.
HALF = {f"e{i}.bst": (i + 2) * 1_000_000 + (-500_000 if i % 2 else 500_000) for i in range(12)} | {
    f"tiny{i}.bst": 50_000 for i in range(3)
}
_pair = functools.partial(_pair_of, base=HALF)


def _candidate(kept, rest=1.1, **overrides):
    """`kept` is what e0..e5 ran at; every other element ran at `rest`, or at its override."""
    out = {uid: round(dur * overrides.get(uid[:-4], rest)) for uid, dur in HALF.items()}
    return out | {f"e{i}.bst": round(HALF[f"e{i}.bst"] * factor) for i, factor in enumerate(kept)}


#: Both ways; median x1.1.
NOISY = (0.9, 0.9, 1.0, 1.2, 1.3, 1.33)
#: One way; median x1.125, x1.18 in total over the group.
ONE_WAY = (1.02, 1.05, 1.1, 1.15, 1.25, 1.3)
#: Median x1.000, both ways: stood still, and says nothing about a 7% total.
STILL_AND_NOISY = (0.8, 0.9, 1.0, 1.0, 1.1, 1.2)


@pytest.fixture(autouse=True)
def _graph_holds_every_element(monkeypatch):
    monkeypatch.setattr("test_a_cross_host_verdict_reads_against_the_median_ratio.UIDS", list(BASE))


def _compare(capsys, *args, code=0):
    got = main(["compare", *args])
    out, err = capsys.readouterr()
    assert got == code, err
    return out, err


def _doc(capsys, *args):
    return json.loads(_compare(capsys, *args, "--format", "json")[0])


def _band(tmp_path, factors=(0.97, 0.995, 1.005, 1.03)):
    runs = [
        _run(tmp_path, f"b{i}", {uid: round(dur * f) for uid, dur in HALF.items()}, HOST_A)
        for i, f in enumerate(factors)
    ]
    return [part for run in runs for part in ("--baseline-run", run)]


@pytest.mark.parametrize("banded", [True, False])
@pytest.mark.parametrize("switch", [(), ("--discount-shift=proven",)])
@pytest.mark.parametrize("kept", [NOISY, ONE_WAY, STILL_AND_NOISY], ids=["noisy", "one-way", "still-and-noisy"])
def test_a_total_inside_what_unchanged_work_did_claims_no_direction(tmp_path, capsys, kept, switch, banded):
    pair = _pair(tmp_path, _candidate(kept), kept=KEPT)
    flags = [*pair, *switch, *(_band(tmp_path) if banded else [])]
    doc = _doc(capsys, *flags)
    block = doc["shift_discount"]
    assert doc["verdict_kind"] == "host_speed", (doc["verdict"], block)
    assert block["ratio_low"] < block["ratio"] < block["ratio_high"]
    assert (block["same_key_min"], block["same_key_max"]) == (pytest.approx(min(kept)), pytest.approx(max(kept)))
    said = f"and they ran x{block['ratio']:.3f} ({shift.spread(block['ratio_low'], block['ratio_high'])} with their scatter)"
    text = _compare(capsys, *flags)[0]
    line = next(line for line in text.splitlines() if said in line)
    assert (
        line.endswith("so nothing here shows what the change did") and line.count(" x1.") + line.count(" x0.") == 1
    ), line
    comment = _compare(capsys, *flags, "--format", "ci-comment")[0]
    assert said in comment and doc["verdict_provenance"]["rule"]["sentence"] in comment
    rule = doc["verdict_provenance"]["rule"]
    assert (rule["name"], rule["threshold"], rule["comparison"]) == ("DEFAULT_BAND_K", compare.DEFAULT_BAND_K, "<=")
    paths = [row["path"] for row in doc["verdict_provenance"]["evidence"]]
    assert {"shift_discount.ratio_low", "shift_discount.ratio_high"} <= set(paths)


def _rows(*pairs):
    """Same-key rows from `(baseline_us, candidate_us)` and one re-keyed row, so not nothing was."""
    rows = [{"presence": "both", "baseline_us": b, "candidate_us": c, "same_key": True} for b, c in pairs]
    return [*rows, rows[0] | {"same_key": False}]


def _decide(*pairs):
    return shift.decide(None, _rows(*pairs), False, None, compare.DEFAULT_BAND_K)


def test_the_ratio_is_over_summed_time_and_its_range_three_errors_of_their_scatter():
    """Unequal sizes, no whole second: the slow element weighs what it takes, and the median does not."""
    pairs = [(2_500_000, 2_750_000), (4_500_000, 4_950_000), (8_500_000, 9_350_000), (16_500_000, 18_150_000)]
    pairs.append((64_500_000, 80_625_000))
    got = _decide(*pairs)
    before = 96_500_000
    ratio = 115_825_000 / before
    squares = sum((c - ratio * b) ** 2 for b, c in pairs)
    half = 3 * (5 / 4 * squares) ** 0.5 / before
    assert got["ratio"] == pytest.approx(ratio) and got["same_key_ratio"] == pytest.approx(1.1)
    assert (got["ratio_low"], got["ratio_high"]) == (pytest.approx(ratio - half), pytest.approx(ratio + half))


@pytest.mark.parametrize(
    ("base_us", "cand_us", "rounding"),
    [
        (6_006_000, 7_007_000, ((5 * (1 + (7_007 / 6_006) ** 2)) / 12) ** 0.5 / (5 * 6.006)),
        (6_000_000, 7_300_000, (5 * (7.3 / 6.0) ** 2 / 12) ** 0.5 / 30),
        (6_300_000, 7_000_000, (5 / 12) ** 0.5 / 31.5),
        (6_300_000, 7_060_000, 0.0),
        # Never more than the movement seen: whole seconds could make 9% of 2 s elements, and 2% was seen.
        (2_000_000, 2_040_000, 0.02),
        (600_000_000, 606_006_000, (5 * (1 + 1.01001**2) / 12) ** 0.5 / 3000),
    ],
    ids=["both", "baseline-only", "candidate-only", "neither", "capped", "long"],
)
def test_only_a_side_timed_in_whole_seconds_carries_rounding(base_us, cand_us, rounding):
    """Five tied elements scatter nothing, so the half-width is three times the rounding alone."""
    got = _decide(*[(base_us, cand_us)] * 5)
    ratio = cand_us / base_us
    assert got["ratio"] == pytest.approx(ratio)
    assert got["ratio_high"] - got["ratio"] == pytest.approx(3 * rounding, abs=1e-12)
    assert got["ratio"] - got["ratio_low"] == pytest.approx(3 * rounding, abs=1e-12)


def test_scatter_and_rounding_add_in_quadrature():
    pairs = [(10_000_000, 12_000_000)] * 3 + [(10_000_000, 11_000_000)] * 2
    got = _decide(*pairs)
    scatter = (5 / 4 * (3 * 0.4**2 + 2 * 0.6**2)) ** 0.5 / 50
    rounding = (5 * (1 + 1.16**2) / 12) ** 0.5 / 50
    assert got["ratio_high"] == pytest.approx(1.16 + 3 * (scatter**2 + rounding**2) ** 0.5)


@pytest.mark.parametrize("frac", [0, 5_000, 500_000], ids=["whole", "as-captured", "half"])
@pytest.mark.parametrize("short", [1, 2, 5])
def test_a_planted_change_shows_beside_short_elements_that_did_not_move(tmp_path, capsys, short, frac):
    """+25% in one re-keyed element of 600 s: whole-second elements that stood still must not hide it."""
    base = {uid: (short * 1_000_000 + frac if i < 8 else 600_000_000 + frac) for i, uid in enumerate(list(HALF)[:9])}
    base |= dict.fromkeys(list(HALF)[9:], 50_000)
    candidate = base | {"e8.bst": 750_000_000 + frac}
    doc = _doc(capsys, *_pair_of(tmp_path, candidate, base=base, kept=list(HALF)[:8]))
    assert doc["verdict_kind"] == "regressed", (doc["verdict"], doc["shift_discount"])


def test_the_gate_reads_the_median_where_the_summed_time_stood_still():
    """One long element unmoved and five short ones 5% slower: still in total, x1.05 by median."""
    got = _decide((10_000_500_000, 10_000_500_000), *[(1_500_000, 1_575_000)] * 10)
    assert (got["withheld"], got["ratio"]) == ("machine-still", None)
    assert got["gate_ratio"] == pytest.approx(1.05)
    said = shift.undecided(got)
    assert "took the same time in all, within 1%, so it was not the machine" in said and "x1.050" not in said


@pytest.mark.parametrize(
    ("low", "high", "said"),
    [
        (1.07, 1.24, "7% to 24% longer"),
        (0.76, 0.93, "7% to 24% shorter"),
        (0.95, 1.36, "5% shorter to 36% longer"),
        (1.0, 1.2, "the same time to 20% longer"),
        (0.8, 1.001, "20% shorter to the same time"),
    ],
)
def test_the_range_is_said_in_percent_of_their_time(low, high, said):
    assert shift.spread(low, high) == said


def test_a_range_wider_than_its_median_takes_the_total_at_both_extremes():
    """A low end at or under 0 is no ratio: clamped, so that end still reads the total as far over."""
    rows = [
        {"presence": "both", "baseline_us": 10_000_000, "candidate_us": round(10_000_000 * f), "same_key": True}
        for f in (0.1, 0.1, 1.0, 3.0, 3.0)
    ]
    low = shift.decide(None, [*rows, rows[0] | {"same_key": False}], False, None, compare.DEFAULT_BAND_K)["ratio_low"]
    assert 0 < low < 0.001
    assert compare._total_kind(10, 12, low, None) == "regressed"


def test_a_planted_change_on_a_quiet_machine_still_reads_as_regressed(tmp_path, capsys):
    pair = _pair(tmp_path, _candidate((0.99, 1.0, 1.0, 1.0, 1.0, 1.01), rest=1.0, e11=(12.5 + 5) / 12.5), kept=KEPT)
    doc = _doc(capsys, *pair)
    assert doc["deltas"]["total_duration_us"] == pytest.approx(5_000_000, abs=50_000)
    assert doc["verdict_kind"] == "regressed", (doc["verdict"], doc["shift_discount"])
    _compare(capsys, *pair, "--fail-on-regression", "--discount-shift=proven", code=4)


def test_a_total_beyond_both_ends_keeps_its_direction_and_says_the_range(tmp_path, capsys):
    pair = _pair(tmp_path, _candidate(ONE_WAY, rest=2.0), kept=KEPT)
    doc = _doc(capsys, *pair)
    assert doc["verdict_kind"] == "regressed"
    block = doc["shift_discount"]
    span = f"x{block['ratio_low']:.3f} to x{block['ratio_high']:.3f}"
    why = doc["verdict_provenance"]["rule"]["sentence"]
    assert f"uncertain from {span}, and both ends give regressed" in why
    assert "would not show" not in _compare(capsys, *pair)[0]


ALONE = "the gate reads the total alone"


@pytest.mark.parametrize(
    ("kept", "switch", "code", "said"),
    [
        (NOISY, "--discount-shift=proven", 4, ALONE),
        (NOISY, "--discount-shift=never", 4, ""),
        (NOISY, None, 4, ALONE),
        (STILL_AND_NOISY, "--discount-shift=proven", 4, ALONE),
        (ONE_WAY, "--discount-shift=proven", 0, ""),
        (ONE_WAY, None, 4, "the gate reads the total alone unless --discount-shift is passed"),
    ],
    ids=["noisy-proven", "noisy-never", "noisy-absent", "still-proven", "one-way-proven", "one-way-absent"],
)
def test_the_gate_takes_out_the_shift_and_never_the_range(tmp_path, capsys, kept, switch, code, said):
    """The gate takes out the one-way group's median x1.125; a group that moved both ways, or not at all, gives none."""
    pair = _pair(tmp_path, _candidate(kept), kept=KEPT)
    flags = [*pair, "--fail-on-regression", *([switch] if switch else [])]
    err = _compare(capsys, *flags, code=code)[1]
    assert ("Regression gate FAILED" in err) is (code == 4) and said in err, err
    # No reason is given that may not be the one: "did not move one way" is false of a group that did not move.
    assert "did not move" not in err and (said != ALONE or f"{ALONE})." in err), err
    block = _doc(capsys, *pair, *([switch] if switch else []))["shift_discount"]
    want = {ONE_WAY: pytest.approx(1.125)}.get(kept)
    assert block["gate_ratio"] == (None if switch == "--discount-shift=never" else want)
    comment = _compare(capsys, *flags, "--format", "ci-comment", code=code)[0]
    assert said in comment and (said != ALONE or f"{ALONE} |" in comment)


def test_a_gate_that_disagrees_with_a_ranged_verdict_says_it_read_the_shift(tmp_path, capsys):
    """x1.2 elsewhere: over the median x1.125 by 6%, inside its range."""
    pair = _pair(tmp_path, _candidate(ONE_WAY, rest=1.2), kept=KEPT)
    assert _doc(capsys, *pair)["verdict_kind"] == "host_speed"
    err = _compare(capsys, *pair, "--fail-on-regression", "--discount-shift=proven", code=4)[1]
    assert "beyond the x1.125 shift, as --discount-shift=proven asks, not the range round it" in err


@pytest.mark.parametrize("banded", [True, False])
def test_a_withheld_verdict_says_how_large_a_change_could_hide(tmp_path, capsys, banded):
    pair = _pair(tmp_path, _candidate(ONE_WAY), kept=KEPT)
    flags = [*pair, *(_band(tmp_path) if banded else [])]
    text = _compare(capsys, *flags)[0]
    line = next(line for line in text.splitlines() if "would not show in these two runs" in line)
    block = _doc(capsys, *flags)["shift_discount"]
    top = _doc(capsys, *flags).get("baseline_band")
    edge = (top["high_us"] if top else 90_150_000 * 1.01) / 90_150_000
    size = edge * block["ratio_high"] / block["ratio"] - 1
    assert line.strip() == f"a change under about {size * 100:.0f}% would not show in these two runs"
    assert line.strip() in _compare(capsys, *flags, "--format", "ci-comment")[0]


@pytest.mark.parametrize("over, kind", [(-0.02, "host_speed"), (0.02, "regressed")])
def test_the_size_named_is_the_size_that_shows(tmp_path, capsys, over, kind):
    pair = _pair(tmp_path, _candidate(ONE_WAY), kept=KEPT)
    block = _doc(capsys, *pair)["shift_discount"]
    size = 1.01 * block["ratio_high"] / block["ratio"] - 1
    factor = block["ratio"] * (1 + size + over)
    total = sum(_candidate(ONE_WAY, rest=1.0).values())
    others = sum(dur for uid, dur in BASE.items() if uid not in KEPT)
    kept = total - others
    (tmp_path / "planted").mkdir()
    rest = (factor * sum(BASE.values()) - kept) / others
    planted = _pair(tmp_path / "planted", _candidate(ONE_WAY, rest=rest), kept=KEPT)
    assert _doc(capsys, *planted)["verdict_kind"] == kind


def test_a_band_the_baseline_sits_high_in_asks_more_of_a_faster_change(tmp_path, capsys):
    """Four earlier runs at x0.93: a change for the better has further to go than one for the worse."""
    flags = [*_pair(tmp_path, _candidate(ONE_WAY), kept=KEPT), *_band(tmp_path, (0.93,) * 4)]
    doc = _doc(capsys, *flags)
    block, band = doc["shift_discount"], doc["baseline_band"]
    slower = band["high_us"] * block["ratio_high"] / block["ratio"] / 90_150_000 - 1
    faster = 1 - band["low_us"] * block["ratio_low"] / block["ratio"] / 90_150_000
    assert faster > slower + 0.05
    assert f"a change under about {faster * 100:.0f}% would not show" in _compare(capsys, *flags)[0]


def test_the_size_named_covers_the_baseline_runs_own_range(tmp_path, capsys):
    """One earlier run far past the band: a total inside that run's reach gets no direction, so the size says so."""
    flags = [*_pair(tmp_path, _candidate(ONE_WAY), kept=KEPT), *_band(tmp_path, (1.0, 1.0, 1.0, 1.0, 1.3))]
    doc = _doc(capsys, *flags)
    block, band = doc["shift_discount"], doc["baseline_band"]
    assert band["observed_high_us"] > band["high_us"] * 1.1
    size = band["observed_high_us"] * block["ratio_high"] / block["ratio"] / 90_150_000 - 1
    assert f"a change under about {size * 100:.0f}% would not show" in _compare(capsys, *flags)[0]


@pytest.mark.parametrize("still", [0, 5])
def test_an_element_that_took_no_time_in_the_candidate_is_no_control(tmp_path, capsys, still):
    """It did not run there. With none left there is no group, and with five left those five are it."""
    kept = KEPT[:still]
    times = {uid: dur if uid in kept or uid not in KEPT else 0 for uid, dur in _candidate(ONE_WAY).items()}
    pair = _pair(tmp_path, times, kept=KEPT)
    block = _doc(capsys, *pair)["shift_discount"]
    assert block["same_key_n"] == still and (block["ratio"] is None or block["same_key_min"] > 0), block
    assert "Verdict: " in _compare(capsys, *pair)[0]


def test_the_why_of_a_withheld_verdict_is_short(tmp_path, capsys):
    doc = _doc(capsys, *_pair(tmp_path, _candidate(NOISY), kept=KEPT))
    why = doc["verdict_provenance"]["rule"]["sentence"]
    # A run's identity is 64 characters; this fixture's is shorter.
    assert len(why.replace(doc["baseline_run_id"], "x" * 64)) < 300, why
    assert why.endswith("the two ends give different verdicts, so none is claimed: host_speed."), why


@pytest.mark.parametrize(
    ("options", "host", "switch"),
    [
        ({"kept": KEPT}, HOST_A, "--discount-shift=never"),
        ({"kept": KEPT}, HOST_A, "--discount-shift=always"),
        ({"kept": KEPT}, HOST_B, "--discount-shift=proven"),
        ({"kept": KEPT[:4]}, HOST_A, None),
        ({"kept": list(BASE)}, HOST_A, None),
        ({"kept": KEPT, "settings": ((2, 3), (4, 4))}, HOST_A, None),
        ({"kept": KEPT, "settings": ((None, None), (4, 4))}, HOST_A, None),
    ],
    ids=["never", "always", "other-host", "under-five", "nothing-rekeyed", "settings-moved", "settings-unknown"],
)
def test_no_other_basis_has_a_range(tmp_path, capsys, options, host, switch):
    pair = _pair(tmp_path, _candidate(NOISY), host=host, **options)
    block = _doc(capsys, *pair, *([switch] if switch else []))["shift_discount"]
    assert (block["ratio_low"], block["ratio_high"]) == (None, None)
