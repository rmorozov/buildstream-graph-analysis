"""UX-2850: a shift is taken out of a total where same-key elements prove it is the machine's, or where it was asked for."""

import json
import pathlib
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_a_cross_host_verdict_reads_against_the_median_ratio import HOST_A, HOST_B, _run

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


def test_the_gate_follows_the_switch_only_when_it_is_passed(tmp_path):
    pair = _pair(tmp_path, _scaled(1.05), kept=KEPT)
    plain = _bga(*pair, "--fail-on-regression")
    assert plain.returncode == 4 and "the gate reads the total alone unless --discount-shift is passed" in plain.stderr
    for mode, code in (("proven", 0), ("always", 0), ("never", 4)):
        assert _bga(*pair, "--fail-on-regression", f"--discount-shift={mode}").returncode == code, mode


def test_a_gate_that_follows_the_switch_still_fails_what_is_beyond_the_shift(tmp_path):
    out = _bga(*_pair(tmp_path, _scaled(1.05, e11=2.0)), "--fail-on-regression", LOCAL)
    assert out.returncode == 4 and "beyond the x1.050 shift, as --discount-shift=always asks" in out.stderr


def test_the_comment_says_why_a_slower_total_passed(tmp_path):
    pair = _pair(tmp_path, _scaled(1.05))
    out = _bga(*pair, "--fail-on-regression", LOCAL, "--format", "ci-comment")
    assert out.returncode == 0 and "the gate reads what is beyond the x1.050 shift" in out.stdout
