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


def _candidate(kept, rest=1.1, **overrides):
    """`kept` is what e0..e5 ran at; every other element ran at `rest`, or at its override."""
    out = {uid: round(dur * overrides.get(uid[:-4], rest)) for uid, dur in BASE.items()}
    return out | {f"e{i}.bst": round(BASE[f"e{i}.bst"] * factor) for i, factor in enumerate(kept)}


#: Both ways; median x1.1, MAD 0.2, so the range is x0.645 to x1.555.
NOISY = (0.9, 0.9, 1.0, 1.2, 1.3, 1.33)
#: One way; median x1.125, range x0.920 to x1.330. The total is x1.111.
ONE_WAY = (1.02, 1.05, 1.1, 1.15, 1.25, 1.3)
#: Median x1.000, range x0.690 to x1.310: stood still, and says nothing about a 7% total.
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


def test_the_range_is_three_standard_errors_of_a_median():
    rows = [
        {"presence": "both", "baseline_us": 10_000_000, "candidate_us": round(10_000_000 * f), "same_key": True}
        for f in NOISY
    ] + [{"presence": "both", "baseline_us": 10_000_000, "candidate_us": 11_000_000, "same_key": False}]
    got = shift.decide(None, rows, False, None, compare.DEFAULT_BAND_K)
    half = 3 * 1.2533 * 1.4826 * 0.2 / 6**0.5
    assert (got["ratio_low"], got["ratio_high"]) == (pytest.approx(1.1 - half), pytest.approx(1.1 + half))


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
    pair = _pair(tmp_path, _candidate((0.99, 1.0, 1.0, 1.0, 1.0, 1.01), rest=1.0, e11=(13 + 5) / 13), kept=KEPT)
    doc = _doc(capsys, *pair)
    assert doc["deltas"]["total_duration_us"] == pytest.approx(5_000_000, abs=50_000)
    assert doc["verdict_kind"] == "regressed", (doc["verdict"], doc["shift_discount"])
    _compare(capsys, *pair, "--fail-on-regression", "--discount-shift=proven", code=4)


def test_a_total_beyond_both_ends_keeps_its_direction_and_says_the_range(tmp_path, capsys):
    pair = _pair(tmp_path, _candidate(ONE_WAY, rest=2.0), kept=KEPT)
    doc = _doc(capsys, *pair)
    assert doc["verdict_kind"] == "regressed"
    why = doc["verdict_provenance"]["rule"]["sentence"]
    assert "uncertain from x0.920 to x1.330, and both ends give regressed" in why


@pytest.mark.parametrize(
    ("kept", "switch", "failed", "code", "said"),
    [
        (KEPT, "--discount-shift=proven", False, 0, ""),
        (KEPT, "--discount-shift=never", True, 4, ""),
        (KEPT, None, True, 4, "the gate reads the total alone unless --discount-shift is passed"),
        (KEPT[:4], "--discount-shift=proven", True, 4, ""),
    ],
)
def test_the_gate_reads_the_range_only_when_the_switch_is_passed(tmp_path, capsys, kept, switch, failed, code, said):
    pair = _pair(tmp_path, _candidate(NOISY), kept=kept)
    err = _compare(capsys, *pair, "--fail-on-regression", *([switch] if switch else []), code=code)[1]
    assert ("Regression gate FAILED" in err) is failed and said in err


def test_the_gate_that_follows_the_switch_says_which_end_it_read(tmp_path, capsys):
    """x2.0 elsewhere: beyond x1.330, the slow end."""
    pair = _pair(tmp_path, _candidate(ONE_WAY, rest=2.0), kept=KEPT)
    err = _compare(capsys, *pair, "--fail-on-regression", "--discount-shift=proven", code=4)[1]
    assert "beyond x1.330, the slow end of x0.920 to x1.330, as --discount-shift=proven asks" in err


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
