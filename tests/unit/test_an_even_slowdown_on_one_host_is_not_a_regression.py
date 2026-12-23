"""UX-2850: on one host class a total that moved only with the elements that hold the time is not called a regression."""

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


def _pair(tmp_path, candidate, host=HOST_A, base=BASE):
    return _run(tmp_path, "base", base, HOST_A), _run(tmp_path, "cand", candidate, host)


def _bga(*args):
    return subprocess.run([sys.executable, "-m", "bga.cli", "compare", *args], capture_output=True, text=True)


def _doc(pair):
    out = _bga(*pair, "--format", "json")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


@pytest.fixture(autouse=True)
def _graph_holds_every_element(monkeypatch):
    monkeypatch.setattr("test_a_cross_host_verdict_reads_against_the_median_ratio.UIDS", list(BASE))


@pytest.mark.parametrize("factor", [1.05, 0.95])
def test_an_even_shift_is_named_and_not_judged(tmp_path, factor):
    pair = _pair(tmp_path, _scaled(factor))
    doc = _doc(pair)
    assert doc["verdict_kind"] == "host_speed", doc["verdict"]
    assert doc["element_deltas"]["even_shift_ratio"] == pytest.approx(factor)
    text = _bga(*pair).stdout
    assert f"every slow element moved alike: total x{factor:.3f}" in text and "a compiler flag" in text
    assert "the hosts differ" not in text


def test_one_element_twice_as_slow_among_even_ones_is_a_regression(tmp_path):
    pair = _pair(tmp_path, _scaled(1.05, e11=2.0))
    assert _doc(pair)["verdict_kind"] == "regressed"
    assert "+5.0% of the +18.7% is a shift the slowest elements share" in _bga(*pair).stdout


def test_elements_that_moved_both_ways_are_no_shift(tmp_path):
    """The median of these is x1.05 and the total moved with it; a third of the elements went the other way."""
    candidate = _scaled(1.05, e11=0.95, e10=0.95, e9=0.95, e8=1.2, e7=1.2, e6=1.25)
    doc = _doc(_pair(tmp_path, candidate))
    assert doc["element_deltas"]["even_shift_ratio"] is None and doc["verdict_kind"] == "regressed"


def test_fewer_than_ten_common_elements_keep_the_totals_verdict(tmp_path):
    base = dict(list(BASE.items())[:9])
    doc = _doc(_pair(tmp_path, {uid: round(dur * 1.05) for uid, dur in base.items()}, base=base))
    assert doc["verdict_kind"] == "regressed"


def test_two_hosts_keep_their_own_sentence(tmp_path):
    assert "the hosts differ; total x1.050" in _bga(*_pair(tmp_path, _scaled(1.05), HOST_B)).stdout


def test_the_gate_fails_as_before_and_names_its_rule(tmp_path):
    pair = _pair(tmp_path, _scaled(1.05))
    out = _bga(*pair, "--fail-on-regression")
    assert out.returncode == _bga(*_pair_again(tmp_path), "--fail-on-regression").returncode != 0
    assert "no change beyond host speed; the gate reads the total alone" in out.stderr


def _pair_again(tmp_path):
    (tmp_path / "again").mkdir()
    return _pair(tmp_path / "again", _scaled(1.05, e11=2.0))
