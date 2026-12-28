"""UX-3560: a flag that accepts two hosts accepts what follows from them, and the comment's row says what the exit code does."""

import json
import pathlib
import re
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_a_cross_host_verdict_reads_against_the_median_ratio import HOST_A, HOST_B
from test_a_shift_is_the_machines_where_same_key_elements_prove_it import BASE, KEPT, _pair, _scaled
from test_a_shift_is_the_machines_where_same_key_elements_prove_it import (
    _graph_holds_every_element as _graph_holds_every_element,
)

from bga.cli import main

GATE = "--fail-on-regression"
HOSTS = "--allow-cross-host"


def _run(capsys, pair, *flags):
    """`(exit code, stderr, {gate: status} of the comment)`; the two are one invocation's."""
    code = main(["compare", *pair, *flags, "--format", "ci-comment"])
    out, err = capsys.readouterr()
    return code, err, dict(re.findall(r"^\| (?!Gate|Element|---)([A-Z][^|]+) \| ([^|]+) \| ", out, re.M)), out


def _declare(pair, **classes):
    for run, name in zip(pair, classes.values()):
        path = pathlib.Path(run) / "run-context.json"
        context = json.loads(path.read_text()) | {"build_class": {"type": name, "variant": {}}}
        path.write_text(json.dumps(context))
    return pair


def _wall(rows):
    return rows["Wall-clock regression"]


def test_the_flag_lets_the_gate_run_and_without_it_the_pair_is_refused(tmp_path, capsys):
    pair = _pair(tmp_path, _scaled(1.05), HOST_B)
    code, err, rows, out = _run(capsys, pair, GATE, HOSTS)
    assert (code, _wall(rows)) == (4, "FAIL"), err
    assert "Regression gate FAILED" in err and "failing open" not in err
    assert "the two runs were measured on different hosts, which the flags passed accept, so the gates apply" in out
    code, err, rows, out = _run(capsys, pair, GATE)
    assert (code, _wall(rows)) == (6, "refused"), err
    assert "`--allow-cross-host` was not passed — exit 6" in out
    assert "so no gate reads this pair." in out and "fail open" not in out


def test_blend_does_the_same_for_two_build_classes(tmp_path, capsys):
    pair = _declare(_pair(tmp_path, _scaled(1.05)), base="review", cand="night")
    for flags, code, status in (((), 6, "refused"), (("--blend",), 4, "FAIL"), ((HOSTS,), 6, "refused")):
        got, err, rows, _ = _run(capsys, pair, GATE, *flags)
        assert (got, _wall(rows)) == (code, status), err


def test_each_flag_accepts_only_its_own_reason(tmp_path, capsys):
    pair = _declare(_pair(tmp_path, _scaled(1.05), HOST_B), base="review", cand="night")
    for flags, code in (((HOSTS,), 6), (("--blend",), 6), ((HOSTS, "--blend"), 4)):
        assert _run(capsys, pair, GATE, *flags)[0] == code, flags


def test_a_second_reason_still_fails_open_or_closed_and_the_row_says_which(tmp_path, capsys, monkeypatch):
    from bga import compare

    real = compare._compare_results

    def doubted(*args, **kwargs):
        got = real(*args, **kwargs)
        got.low_confidence_reasons.append("baseline_confidence")
        return got

    monkeypatch.setattr(compare, "_compare_results", doubted)
    pair = _pair(tmp_path, _scaled(1.05), HOST_B)
    code, err, rows, out = _run(capsys, pair, GATE, HOSTS)
    assert (code, _wall(rows)) == (0, "not applied") and "failing open" in err
    assert "so the gates fail open unless" in out
    code, err, rows, _ = _run(capsys, pair, GATE, HOSTS, "--fail-on-low-confidence")
    assert (code, _wall(rows)) == (4, "FAIL") and "Confidence gate FAILED" in err


def test_the_accepted_hosts_are_no_low_confidence_to_fail_on(tmp_path, capsys):
    pair = _pair(tmp_path, _scaled(1.0), HOST_B)
    assert _run(capsys, pair, GATE, HOSTS, "--fail-on-low-confidence")[0] == 0


def test_a_gate_nobody_asked_for_stays_not_requested(tmp_path, capsys):
    rows = _run(capsys, _pair(tmp_path, _scaled(1.05), HOST_B), GATE)[2]
    assert rows["Marginal efficiency"] == rows["Whole-build efficiency"] == "not requested"


@pytest.mark.parametrize("host", [HOST_A, HOST_B], ids=["one-host", "two-hosts"])
@pytest.mark.parametrize(
    ("kept", "candidate", "code"),
    [
        (KEPT, _scaled(1.15), 0),
        (list(BASE), _scaled(1.15), 0),
        (KEPT, _scaled(1.15, e11=2.0), 4),
        (KEPT[:4], _scaled(1.15), 4),
    ],
    ids=["slower-host", "nothing-rekeyed", "a-change-beyond-it", "too-few-unchanged"],
)
def test_a_slower_second_host_is_taken_out_as_it_is_on_one(tmp_path, capsys, kept, candidate, code, host):
    """Else the flag would bring back what `UX-3424` took away: every build on the slower runner failing."""
    got, err, rows, _ = _run(capsys, _pair(tmp_path, candidate, host, kept=kept), GATE, HOSTS)
    assert got == code and (_wall(rows) == "FAIL") is (code == 4), err


def test_two_hosts_of_one_speed_and_an_unchanged_project_pass(tmp_path, capsys):
    """Every element x1.0 but the wall 2% longer: scheduling, for no key moved."""
    pair = _pair(tmp_path, _scaled(1.0), HOST_B, kept=list(BASE))
    path = pathlib.Path(pair[1]) / "run-context.json"
    context = json.loads(path.read_text())
    context["wall_clock"]["end_us"] = round(context["wall_clock"]["end_us"] * 1.02)
    path.write_text(json.dumps(context))
    code, err, _, _ = _run(capsys, pair, GATE, HOSTS)
    assert code == 0 and "every element kept its cache key" in err, err
