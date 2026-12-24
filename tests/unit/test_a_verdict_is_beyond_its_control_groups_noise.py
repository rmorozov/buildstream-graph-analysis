"""UX-3415: a direction is claimed only beyond what the same-key elements show the machine did, at both ends of its range."""

import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_a_cross_host_verdict_reads_against_the_median_ratio import HOST_A, HOST_B, _run
from test_a_shift_is_the_machines_where_same_key_elements_prove_it import BASE, KEPT, _pair

from bga import compare, shift
from bga.cli import main

#: Whole seconds, as a capture's elements read.
WHOLE = {f"e{i}.bst": (i + 2) * 1_000_000 for i in range(12)} | {f"tiny{i}.bst": 50_000 for i in range(3)}


def _candidate(kept, rest=1.1, **overrides):
    """`kept` is what e0..e5 ran at; every other element ran at `rest`, or at its override."""
    out = {uid: round(dur * overrides.get(uid[:-4], rest)) for uid, dur in BASE.items()}
    return out | {f"e{i}.bst": round(BASE[f"e{i}.bst"] * factor) for i, factor in enumerate(kept)}


#: Both ways; median x1.1, MAD 0.2.
NOISY = (0.9, 0.9, 1.0, 1.2, 1.3, 1.33)
#: One way; median x1.125. The total is x1.111.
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


def _band(tmp_path):
    runs = [
        _run(tmp_path, f"b{i}", {uid: round(dur * f) for uid, dur in BASE.items()}, HOST_A)
        for i, f in enumerate((0.97, 0.995, 1.005, 1.03))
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
    spread = f"x{min(kept):.3f} to x{max(kept):.3f}, median"
    span = f"x{block['ratio_low']:.3f} to x{block['ratio_high']:.3f}"
    text = _compare(capsys, *flags)[0]
    assert spread in text and span in text and "no direction is claimed" in text
    comment = _compare(capsys, *flags, "--format", "ci-comment")[0]
    assert spread in comment and doc["verdict_provenance"]["rule"]["sentence"] in comment
    rule = doc["verdict_provenance"]["rule"]
    assert (rule["name"], rule["threshold"], rule["comparison"]) == ("DEFAULT_BAND_K", compare.DEFAULT_BAND_K, "<=")
    paths = [row["path"] for row in doc["verdict_provenance"]["evidence"]]
    assert {"shift_discount.ratio_low", "shift_discount.ratio_high"} <= set(paths)


@pytest.mark.parametrize("base_us", [10_500_000, 10_000_000], ids=["half-seconds", "whole-seconds"])
def test_the_range_is_three_standard_errors_of_a_median(base_us):
    rows = [
        {"presence": "both", "baseline_us": base_us, "candidate_us": round(base_us * f) + 100_000, "same_key": True}
        for f in NOISY
    ] + [{"presence": "both", "baseline_us": base_us, "candidate_us": base_us, "same_key": False}]
    got = shift.decide(None, rows, False, None, compare.DEFAULT_BAND_K)
    mid = 1.1 + 100_000 / base_us
    # Whole baseline only: the candidates are 100 ms past any second.
    rounding = 12**-0.5 / 10 * mid if base_us == 10_000_000 else 0.0
    half = 3 * 1.2533 * ((1.4826 * 0.2) ** 2 + rounding**2) ** 0.5 / 6**0.5
    assert (got["ratio_low"], got["ratio_high"]) == (pytest.approx(mid - half), pytest.approx(mid + half))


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


ALONE = "the gate reads the total alone, since the same-key elements did not move one way"


@pytest.mark.parametrize(
    ("kept", "switch", "code", "said"),
    [
        (NOISY, "--discount-shift=proven", 4, ALONE),
        (NOISY, "--discount-shift=never", 4, ""),
        (NOISY, None, 4, ALONE),
        (ONE_WAY, "--discount-shift=proven", 0, ""),
        (ONE_WAY, None, 4, "the gate reads the total alone unless --discount-shift is passed"),
    ],
    ids=["noisy-proven", "noisy-never", "noisy-absent", "one-way-proven", "one-way-absent"],
)
def test_the_gate_takes_out_the_shift_and_never_the_range(tmp_path, capsys, kept, switch, code, said):
    """The total is x1.121 over a noisy group and x1.111 over a one-way one, whose median is x1.125."""
    pair = _pair(tmp_path, _candidate(kept), kept=KEPT)
    flags = [*pair, "--fail-on-regression", *([switch] if switch else [])]
    err = _compare(capsys, *flags, code=code)[1]
    assert ("Regression gate FAILED" in err) is (code == 4) and said in err, err
    block = _doc(capsys, *pair, *([switch] if switch else []))["shift_discount"]
    want = {NOISY: None, ONE_WAY: pytest.approx(1.125)}[kept]
    assert block["gate_ratio"] == (None if switch == "--discount-shift=never" else want)
    comment = _compare(capsys, *flags, "--format", "ci-comment", code=code)[0]
    assert said in comment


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
    assert f"a change under about {size * 100:.0f}% would not show" in line
    assert ("against that band alone" in line) is banded and ("three or more --baseline-run" in line) is not banded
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


def test_whole_seconds_widen_the_range_and_half_seconds_do_not(tmp_path, capsys, monkeypatch):
    """Every ratio tied at x1.000: the MAD is 0 and only the rounding is left."""
    half = _pair(tmp_path, _candidate((1.0,) * 6, rest=1.15), kept=KEPT)
    block = _doc(capsys, *half)["shift_discount"]
    assert (block["ratio"], block["withheld"]) == (None, "machine-still")
    (tmp_path / "whole").mkdir()
    monkeypatch.setattr("test_a_shift_is_the_machines_where_same_key_elements_prove_it.BASE", WHOLE)
    candidate = {uid: WHOLE[uid] if uid in KEPT else round(dur * 1.05) for uid, dur in WHOLE.items()}
    doc = _doc(capsys, *_pair(tmp_path / "whole", candidate, base=WHOLE, kept=KEPT))
    block = doc["shift_discount"]
    assert block["ratio"] == 1.0 and block["ratio_low"] < 0.9 < 1.1 < block["ratio_high"]
    assert doc["verdict_kind"] == "host_speed"


@pytest.mark.parametrize(
    ("base_us", "cand_us", "expected"),
    [
        (6_006_000, 7_007_000, 12**-0.5 / 6.006 * (1 + (7_007 / 6_006) ** 2) ** 0.5),
        (6_000_000, 7_300_000, 12**-0.5 / 6.0 * (7.3 / 6.0)),
        (6_300_000, 7_000_000, 12**-0.5 / 6.3),
        (6_300_000, 7_060_000, 0.0),
        (600_000_000, 600_000_000, 12**-0.5 / 600 * 2**0.5),
    ],
    ids=["both", "baseline-only", "candidate-only", "neither", "long"],
)
def test_only_a_side_timed_in_whole_seconds_carries_rounding(base_us, cand_us, expected):
    assert shift._rounding({"baseline_us": base_us, "candidate_us": cand_us}) == pytest.approx(expected)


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
