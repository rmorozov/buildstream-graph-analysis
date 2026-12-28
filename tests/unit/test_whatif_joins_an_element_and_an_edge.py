"""UX-3229: an element and an edge together are priced as one change, on the run's own walls."""

import json
import pathlib
import shutil

import pytest

from bga import cli
from tests.unit.test_a_zero_edge_drop_names_what_unlocks_it import _two_builders

FIXTURE = pathlib.Path(__file__).resolve().parents[1] / "fixtures/macro_micro"
S = 1_000_000


def _capture(tmp_path, **cpu_us):
    """The fixture as a store keeps it, `plane2.json` beside `run`; `cpu_us` replaces an element's."""
    shutil.copytree(FIXTURE / "run", tmp_path / "run")
    report = json.loads((FIXTURE / "plane2.json").read_text(encoding="utf-8"))
    for element, value in cpu_us.items():
        report["cpu_time"]["per_element"][f"{element.replace('_', '-')}.bst"]["cpu_us"] = value
    (tmp_path / "plane2.json").write_text(json.dumps(report), encoding="utf-8")
    return str(tmp_path / "run")


def _say(capsys, *argv):
    assert cli.main(["whatif", *argv]) == 0
    return capsys.readouterr().out


def _projected(capsys, *argv):
    return json.loads(_say(capsys, *argv, "--format", "json"))["edges"]["projected"]


DROP = ("--drop-edge", "lib-a.bst", "lib-b.bst")


def test_both_are_one_change_with_one_saving(tmp_path, capsys):
    run = _capture(tmp_path)
    argv = (run, "--element", "core.bst", *DROP)
    projected = _projected(capsys, *argv)
    assert "moved_bound_refusal" not in projected and projected["moved_bound_us"] is not None
    assert (projected["unfixed_makespan_us"], projected["makespan_after_us"]) == (43_200_000, 28_150_000)
    said = _say(capsys, *argv)
    assert "  Together: 43.2 s -> 28.1 s (-34.8%), 15.1 s saved.\n" in said
    assert "Plane 2 gives" not in said


def test_an_edge_alone_prints_no_joint_line(tmp_path, capsys):
    run = _capture(tmp_path)
    assert "unfixed_makespan_us" not in _projected(capsys, run, *DROP)
    assert "Together:" not in _say(capsys, run, *DROP)


def test_an_element_alone_has_no_edge_answer(tmp_path, capsys):
    said = _say(capsys, _capture(tmp_path), "--element", "core.bst")
    assert "Together:" not in said and "Refused" not in said


def test_a_fixed_element_is_no_moved_head_and_its_successor_is(tmp_path, capsys):
    """`lib-b.bst` instant: it takes no CPU, so `lib-c.bst` is what moves beside the others."""
    run = _capture(tmp_path)
    projected = _projected(capsys, run, "--element", "lib-b.bst", *DROP)
    assert projected["moved_bound_unmeasured"] == []
    assert (projected["moved_bound_head"], projected["moved_bound_us"]) == ("lib-c.bst", 3 * S)


@pytest.mark.parametrize("fixed", [(), ("--element", "core.bst")], ids=["edge-alone", "beside-an-element"])
def test_a_cpu_no_host_could_hold_is_still_refused_in_words(tmp_path, capsys, fixed):
    run = _capture(tmp_path, core=999 * S)
    projected = _projected(capsys, run, *fixed, *DROP)
    refusal = "Plane 2 gives core.bst 16.6 min of CPU, more than its 19.1 s wall on 4 cores can hold"
    assert projected["moved_bound_refusal"] == refusal and projected["moved_bound_us"] is None
    assert refusal in _say(capsys, run, *fixed, *DROP)


@pytest.mark.parametrize(
    ("fixed", "line"),
    [
        (
            "e2",
            "  Together: 21.0 s -> 23.0 s (+9.5%), 2.0 s longer; as runtime edges, every element still built.\n  Deleted instead: 21.0 s -> 23.0 s (+9.5%), 2.0 s longer; e2.bst is not built.\n",
        ),
        (
            "e1",
            "  Together: 21.0 s -> 16.0 s (-23.8%), 5.0 s saved; as runtime edges, every element still built.\n  Deleted instead: 21.0 s -> 16.0 s (-23.8%), 5.0 s saved; e2.bst is not built.\n",
        ),
    ],
    ids=["longer", "shorter"],
)
def test_the_joint_line_is_signed_and_names_what_is_not_built(tmp_path, capsys, fixed, line):
    said = _say(capsys, _two_builders(tmp_path), "--element", f"{fixed}.bst", "--drop-edge", "e2.bst", "e3.bst")
    assert line in said
