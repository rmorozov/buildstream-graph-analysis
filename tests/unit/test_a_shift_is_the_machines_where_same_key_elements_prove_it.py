"""UX-2850: a shift is taken out of a total where same-key elements prove it is the machine's, or where it was asked for."""

import json
import pathlib
import subprocess
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_a_cross_host_verdict_reads_against_the_median_ratio import HOST_A, HOST_B, _run

from bga import compare
from bga.cli import main

#: Twelve elements in both runs, 2 s to 13 s, and three too short to time.
BASE = {f"e{i}.bst": (i + 2) * 1_000_000 for i in range(12)} | {f"tiny{i}.bst": 50_000 for i in range(3)}


def _scaled(factor, **overrides):
    return {uid: round(dur * overrides.get(uid.split(".")[0], factor)) for uid, dur in BASE.items()}


def _pair(tmp_path, candidate, host=HOST_A, base=BASE, kept=(), settings=((2, 2), (4, 4))):
    """Two runs of one project; `kept` elements have the same cache key in both, the others were re-keyed.

    `settings` is each side's builders, then each side's max-jobs; `None` is not recorded."""
    runs = _run(tmp_path, "base", base, HOST_A), _run(tmp_path, "cand", candidate, host)
    for side, run in enumerate(runs):
        path = pathlib.Path(run) / "graph.json"
        graph = json.loads(path.read_text())
        for element in graph["elements"]:
            element["cache_key"] = element["uid"] if element["uid"] in kept else f"{element['uid']}-{side}"
        path.write_text(json.dumps(graph))
    for run, builders, jobs in zip(runs, *settings):
        path = pathlib.Path(run) / "run-context.json"
        context = json.loads(path.read_text()) | {"max_jobs": builders, "native_max_jobs": jobs}
        path.write_text(json.dumps(context | {"resource_capacities": {"PROCESS": builders} if builders else {}}))
    return runs


def _bga(*args):
    return subprocess.run([sys.executable, "-m", "bga.cli", "compare", *args], capture_output=True, text=True)


def _doc(pair, *flags):
    out = _bga(*pair, *flags, "--format", "json")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


@pytest.fixture(autouse=True)
def _graph_holds_every_element(monkeypatch):
    monkeypatch.setattr("test_a_cross_host_verdict_reads_against_the_median_ratio.UIDS", list(BASE))


KEPT = [f"e{i}.bst" for i in range(6)]
LOCAL = "--discount-shift=always"


@pytest.mark.parametrize("factor", [1.05, 0.95])
def test_what_the_same_key_elements_moved_is_the_machine(tmp_path, factor):
    pair = _pair(tmp_path, _scaled(factor), kept=KEPT)
    doc = _doc(pair)
    assert doc["verdict_kind"] == "host_speed", doc["verdict"]
    shift = doc["shift_discount"]
    assert (shift["basis"], shift["same_key_n"], shift["timed_n"]) == ("same-key", 6, 12)
    assert shift["ratio"] == pytest.approx(factor)
    assert (
        f"6 of the 12 timed elements kept their cache key, so the change did not reach them, and they ran x{factor:.3f}"
        in (_bga(*pair).stdout)
    )


def test_a_change_beyond_the_machines_shift_is_still_judged(tmp_path):
    """e11 doubled while the same-key elements ran x1.05: what is beyond x1.05 is the change."""
    doc = _doc(_pair(tmp_path, _scaled(1.05, e11=2.0), kept=KEPT))
    assert doc["verdict_kind"] == "regressed"
    rule = doc["verdict_provenance"]["rule"]["sentence"]
    assert "kept their cache key moved too" in rule and "e11.bst" in rule and "e10.bst" not in rule
    assert "shift_discount.ratio" in [row["path"] for row in doc["verdict_provenance"]["evidence"]]


@pytest.mark.parametrize(
    ("options", "withheld", "said"),
    [
        ({"kept": KEPT[:4]}, "few-same-key", "4 of the 12 timed elements kept their cache key, too few to tell which"),
        ({"kept": list(BASE)}, "nothing-rekeyed", "it is the machine or a setting, not the project"),
        ({"kept": KEPT, "settings": ((2, 3), (4, 4))}, "settings-moved", "builders or max-jobs differ"),
        ({"kept": KEPT, "settings": ((2, 2), (4, 8))}, "settings-moved", "builders or max-jobs differ"),
        ({"kept": KEPT, "settings": ((None, None), (4, 4))}, "settings-unknown", "does not record its builders"),
        ({"kept": KEPT, "settings": ((2, 2), (None, None))}, "settings-unknown", "does not record its builders"),
        ({"kept": KEPT, "settings": ((2, 2), (4, None))}, "settings-unknown", "does not record its builders"),
        ({"kept": KEPT, "settings": ((2, 3), (4, None))}, "settings-moved", "builders or max-jobs differ"),
    ],
)
def test_an_even_shift_nothing_explains_keeps_the_totals_verdict(tmp_path, options, withheld, said):
    pair = _pair(tmp_path, _scaled(1.05), **options)
    doc = _doc(pair)
    assert doc["verdict_kind"] == "regressed" and doc["shift_discount"]["withheld"] == withheld
    text = _bga(*pair).stdout
    assert "the slowest elements share a +5.0% shift of the total's +5.0%" in text and said in text


def test_same_key_elements_that_stood_still_clear_the_machine(tmp_path):
    pair = _pair(tmp_path, _scaled(1.06, **dict.fromkeys([k[:-4] for k in KEPT[:5]], 1.0)), kept=KEPT[:5])
    assert _doc(pair)["shift_discount"]["withheld"] == "machine-still"
    assert "ran x1.000, so it was not the machine" in _bga(*pair).stdout


def test_always_takes_out_the_shift_that_every_element_shares(tmp_path):
    assert _doc(_pair(tmp_path, _scaled(1.05)), LOCAL)["verdict_kind"] == "host_speed"
    (tmp_path / "local").mkdir()
    pair = _pair(tmp_path / "local", _scaled(1.05, e11=2.0))
    assert _doc(pair, LOCAL)["verdict_kind"] == "regressed"
    assert "the shift the slowest elements share x1.050 - 12.35s slower than that predicts" in _bga(*pair, LOCAL).stdout


def test_never_judges_the_total_whatever_explains_it(tmp_path):
    never = "--discount-shift=never"
    assert _doc(_pair(tmp_path, _scaled(1.05), kept=KEPT), never)["verdict_kind"] == "regressed"
    (tmp_path / "far").mkdir()
    assert _doc(_pair(tmp_path / "far", _scaled(1.05), HOST_B), never)["verdict_kind"] == "regressed"


def test_elements_that_moved_both_ways_are_no_shift(tmp_path):
    """The median of these is x1.05 and the total moved with it; a third of the elements went the other way."""
    candidate = _scaled(1.05, e11=0.95, e10=0.95, e9=0.95, e8=1.2, e7=1.2, e6=1.25)
    pair = _pair(tmp_path, candidate)
    doc = _doc(pair, LOCAL)
    assert doc["element_deltas"]["even_shift_ratio"] is None and doc["verdict_kind"] == "regressed"
    assert "did not move one way, so there is no shared shift" in _bga(*pair, LOCAL).stdout


def test_two_hosts_keep_their_own_sentence(tmp_path):
    assert "the hosts differ; total x1.050" in _bga(*_pair(tmp_path, _scaled(1.05), HOST_B)).stdout


def test_the_gate_takes_out_a_measured_shift_unasked_and_any_other_when_asked(tmp_path):
    """`UX-3424`: same-key elements measured this machine; an even shift alone is no measurement."""
    pair = _pair(tmp_path, _scaled(1.05), kept=KEPT)
    for flags, code in (((), 0), (("proven",), 0), (("always",), 0), (("never",), 4)):
        switch = [f"--discount-shift={mode}" for mode in flags]
        assert _bga(*pair, "--fail-on-regression", *switch).returncode == code, flags
    (tmp_path / "far").mkdir()
    far = _pair(tmp_path / "far", _scaled(1.05), HOST_B)
    comment = _bga(*far, "--fail-on-regression", "--allow-cross-host", "--format", "ci-comment").stdout
    assert "FAIL" in comment and "the gate reads the total alone unless --discount-shift is passed" in comment, comment


@pytest.mark.parametrize(
    ("kept", "flags", "code"),
    [
        (list(BASE), (), 0),
        (list(BASE), ("--discount-shift=never",), 4),
        ([uid for uid in BASE if uid != "tiny0.bst"], (), 4),
        (list(BASE), ("--settings",), 4),
        (list(BASE), ("--appeared",), 4),
    ],
    ids=["unchanged", "never", "a-short-one-rekeyed", "settings-moved", "built-more"],
)
def test_a_project_that_did_not_change_passes_on_a_slower_machine(tmp_path, kept, flags, code):
    """`UX-3424`: no element is left whose slowdown a change could have made; one more built is lost cache, and fails."""
    base = {uid: dur for uid, dur in BASE.items() if uid != "e0.bst"} if "--appeared" in flags else BASE
    settings = ((2, 3), (4, 4)) if "--settings" in flags else ((2, 2), (4, 4))
    pair = _pair(tmp_path, _scaled(1.05), base=base, kept=kept, settings=settings)
    out = _bga(*pair, "--fail-on-regression", *[flag for flag in flags if "shift" in flag])
    assert out.returncode == code, out.stderr
    assert ("every element kept its cache key, so no change made the build slower" in out.stderr) is (code == 0)


def test_a_faster_host_does_not_hide_a_regression_and_the_line_says_how(tmp_path):
    """x0.8 all over and e11 doubled: a total 6% faster, and 18% slower than that machine explains."""
    pair = _pair(tmp_path, _sized(_scaled(0.8, e11=1.8), 10), base=_sized(BASE, 10), kept=KEPT)
    out = _bga(*pair, "--fail-on-regression")
    assert out.returncode == 4 and "regressed, once the machine's part is taken out, beyond" in out.stderr, out.stderr
    assert "gate reads what is beyond that)" in out.stderr and "never" not in out.stderr


def test_a_gate_that_follows_the_switch_still_fails_what_is_beyond_the_shift(tmp_path):
    out = _bga(*_pair(tmp_path, _scaled(1.05, e11=2.0)), "--fail-on-regression", LOCAL)
    assert out.returncode == 4 and "beyond the x1.050 shift, as --discount-shift=always asks" in out.stderr


def test_the_comment_says_why_a_slower_total_passed(tmp_path):
    pair = _pair(tmp_path, _scaled(1.05))
    out = _bga(*pair, "--fail-on-regression", LOCAL, "--format", "ci-comment")
    assert out.returncode == 0 and "the gate reads what is beyond the x1.050 shift" in out.stdout


#: Median 90 s, a band of 85.0..95.3 s, and two runs of the set as far out as 76.6 and 103.7 s: seconds, ratio, what is
#: shown, whether a gate told to discount fails, and whether one that was not told does (the plain band reading).
SPREAD = [76_627_500, 89_000_000, 90_150_000, 91_000_000, 103_672_500]
DISPUTED = [
    (93.735, 0.9, "regressed", True, False),
    (97.0, 0.9, "regressed", True, False),
    (85.0, 0.9, "host_speed", False, False),
    (90.15, 0.9, "within_observed_range", False, False),
    (97.0, 1.1, "host_speed", False, False),
    (110.0, 1.1, "within_observed_range", False, True),
    (120.0, 1.1, "regressed", True, True),
    (85.0, 1.1, "within_observed_range", False, False),
    (80.0, 1.1, "improved", False, False),
]
#: The rows that a build inside the band which did the same work decides otherwise (UX-4160): what they are then.
SAME_WORK = {
    (97.0, 0.9): (True, True),
    (90.15, 0.9): (True, False),
    (97.0, 1.1): (False, True),
    (110.0, 1.1): (True, True),
}


@pytest.mark.parametrize("same_work", [False, True])
@pytest.mark.parametrize("seconds, ratio, shown, told, untold", DISPUTED)
def test_the_whole_band_is_read_at_the_baselines_speed(seconds, ratio, shown, told, untold, same_work):
    """The disputed region too: a slowdown a faster machine hides leaves the range the baselines reached."""
    base, total = 90_150_000, round(seconds * 1e6)
    band = compare.widen_band(compare.compute_band(SPREAD), base)
    kind = compare._total_kind(base, total, ratio, band)
    assert compare._beyond_shift(kind, compare._total_kind(base, total, None, band)) == shown
    if same_work:
        told, untold = SAME_WORK.get((seconds, ratio), (told, untold))
    for asked, fails in ((True, told), (False, untold)):
        comparison = SimpleNamespace(
            baseline_metrics={"total_duration_us": base},
            candidate_metrics={"total_duration_us": total},
            deltas={"total_duration_us": total - base},
            baseline_band=band,
            band_did_this_work=same_work,
            verdict_kind=shown,
            shift_discount={"ratio": ratio, "judges_gate": asked, "mode": "proven"},
        )
        assert compare.regression_gate_failed(comparison, against_band=True) is fails, asked
        rule = compare.gate_rule_line(comparison, fails)
        assert bool(rule) == (asked or (shown == "regressed") != fails), "a gate against the verdict says why"


#: What `e11.bst` (13 s of the 90 s) is multiplied by, and what the total is then: 90, 99, 107 or 84 s.
CHANGES = {
    "inside": (1.0, "no_significant_change", "no_significant_change"),
    "disputed": (1.7, "within_observed_range", "regressed"),
    "slower": (2.3, "regressed", "regressed"),
    "faster": (0.5, "within_observed_range", "improved"),
    "much faster": (0.0, "improved", "improved"),
}


#: Every time ten-fold: 20 to 130 s, still whole seconds.
SIZES = (1, 10)


def _sized(times, size):
    return {uid: dur * size for uid, dur in times.items()}


@pytest.fixture(scope="module")
def spreads(tmp_path_factory):
    """Six more baselines at each size, two of them far out, as the flags that hand them to the command."""
    factors = (0.87, 0.99, 0.995, 1.005, 1.01, 1.13)
    out = {}
    for size in SIZES:
        root = tmp_path_factory.mktemp(f"spread{size}")
        runs = [_run(root, f"b{i}", _sized(_scaled(factor), size), HOST_A) for i, factor in enumerate(factors)]
        out[size] = [part for run in runs for part in ("--baseline-run", run)]
    return out


#: `UX-3415`: at 2 to 7 whole seconds the same-key elements cannot settle these on a shifted machine, nor (`UX-3425`) can e11 by itself.
WITHHELD = {
    ("disputed", 0.9, True): "no_significant_change",
    ("disputed", 1.1, True): "host_speed",
    ("faster", 0.9, True): "host_speed",
    ("faster", 0.9, False): "host_speed",
    ("faster", 1.1, True): "no_significant_change",
    ("faster", 1.1, False): "host_speed",
    ("much faster", 0.9, True): "host_speed",
    ("much faster", 1.1, True): "host_speed",
}


@pytest.mark.parametrize("banded", [True, False])
@pytest.mark.parametrize("machine", [0.9, 1.0, 1.1])
@pytest.mark.parametrize("change", sorted(CHANGES))
@pytest.mark.parametrize("size", SIZES)
def test_a_proven_shift_leaves_the_verdict_of_the_adjusted_total(
    tmp_path, spreads, size, change, machine, banded, capsys
):
    """The same change on a faster or slower machine gets the verdict it gets on the baseline's own."""
    factor, in_band, alone = CHANGES[change]
    candidate = _sized(_scaled(machine, e11=machine * factor), size)
    # The fixture runs one element at a time, so it had one builder.
    pair = _pair(tmp_path, candidate, base=_sized(BASE, size), kept=KEPT, settings=((1, 1), (4, 4)))
    flags = [*pair, *(spreads[size] if banded else []), "--format", "json"]

    def kind(*more):
        assert main(["compare", *flags, *more]) == 0
        return json.loads(capsys.readouterr().out)["verdict_kind"]

    want = in_band if banded else alone
    still = kind("--discount-shift=never")
    moved = want == "no_significant_change" and still != want
    shown = "host_speed" if moved else want
    if size == 1:
        shown = WITHHELD.get((change, machine, banded), shown)
    assert kind() == shown
    if machine == 1.0:
        assert still == want


@pytest.mark.parametrize("machine", [0.9, 1.0, 1.1])
def test_an_element_only_one_run_built_is_different_work_on_any_machine(tmp_path, machine, capsys):
    cand = {uid: dur for uid, dur in _scaled(machine).items() if uid != "e11.bst"}
    assert main(["compare", *_pair(tmp_path, cand, kept=KEPT), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["verdict_kind"] == "different_work"
