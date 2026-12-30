"""UX-4381: beside an element that used more CPU time than usual, the comment says which program used it."""

import json

import pytest

from bga.exceptions import EXIT_REGRESSION
from tests.unit.test_a_review_is_judged_by_its_elements import COMMENT, GATE, SPEEDS, USUAL, _at, _run
from tests.unit.test_cpu_time_judges_a_review import _cpu, _document, _plane2, home
from tests.unit.test_the_band_comes_from_the_class import SECOND, _compare

__all__ = ["home"]

#: `b.bst` uses 150 s: two programs, and what is left to the others.
USUALLY = {"cc1": (100, 40), "ld": (30, 2), "sh": (20, 900)}


def _with(run, programs, uid="b.bst"):
    path = run.parent / "plane2.json"
    rows = [{"binary": name, "cpu_us": int(us * SECOND), "count": n} for name, (us, n) in programs.items()]
    report = {**json.loads(path.read_text()), "binary_cost": {uid: {"available": True, "binaries": rows}}}
    path.write_text(json.dumps(report))
    return run


def _history(home, known=10, programs=USUALLY):
    for day, speed in enumerate(SPEEDS, 1):
        run = _plane2(_run(home, day, _at(speed)), _cpu(speed))
        if day <= known:
            _with(run, {name: (us * speed, n) for name, (us, n) in programs.items()})


def _slower(home, programs, speed=1):
    return _with(_plane2(_run(home, 20, _at(speed)), _cpu(speed, b=2)), programs)


def _says(candidate):
    code, output = _compare("@class", candidate, *GATE, *COMMENT)
    assert code == EXIT_REGRESSION and "Slower, in CPU time: `b.bst` " in output, output
    return next((line for line in output.splitlines() if line.startswith("What used the added CPU time: ")), "")[30:]


def test_the_program_that_grew_is_named_and_how_often_it_ran(home):
    _history(home)
    said = _says(_slower(home, {**USUALLY, "cc1": (250, 40)}))
    assert said == "in `b.bst` `cc1` +150.0s (40 runs, usually 40)."


def test_a_program_that_never_ran_there_is_named(home):
    _history(home)
    said = _says(_slower(home, {**USUALLY, "sha256sum": (150, 1200)}))
    assert said == "in `b.bst` `sha256sum` +150.0s (1,200 runs, usually 0)."


def test_the_machine_is_taken_out(home):
    """On a machine twice as slow each program takes twice as long, and only one of them more than that."""
    _history(home)
    said = _says(_slower(home, {"cc1": (500, 40), "ld": (60, 2), "sh": (40, 900)}, speed=2))
    assert said == "in `b.bst` `cc1` +300.0s (40 runs, usually 40)."


def test_what_grew_is_named_and_not_what_is_large(home):
    _history(home)
    said = _says(_slower(home, {"cc1": (160, 40), "ld": (120, 2), "sh": (20, 900)}))
    assert said == "in `b.bst` `ld` +90.0s (2 runs, usually 2)."


def test_the_machine_of_each_earlier_build_is_taken_out(home):
    """`b.bst` was built on the three slowest machines alone."""
    for day, speed in enumerate(SPEEDS, 1):
        only = [uid for uid in USUAL if uid != "b.bst" or speed >= 1.2]
        run = _plane2(_run(home, day, _at(speed, only)), _cpu(speed, only))
        if speed >= 1.2:
            _with(run, {name: (us * speed, n) for name, (us, n) in USUALLY.items()})
    said = _says(_slower(home, {**USUALLY, "cc1": (250, 40)}))
    assert said == "in `b.bst` `cc1` +150.0s (40 runs, usually 40)."


def test_two_are_named_where_it_takes_two_to_hold_half(home):
    _history(home)
    said = _says(_slower(home, {"cc1": (160, 60), "ld": (80, 2), "sh": (60, 900)}))
    assert said == "in `b.bst` `cc1` +60.0s (60 runs, usually 40), `ld` +50.0s (2 runs, usually 2)."


def test_time_spread_over_many_programs_is_called_so(home):
    _history(home)
    spread = {f"p{n:02}": (10, 1) for n in range(15)}
    said = _says(_slower(home, {**USUALLY, **spread}))
    assert said.startswith("in `b.bst` spread over its programs, most of it `p00` +10.0s (1 run, usually 0), `p01`")
    assert said.count("+10.0s") == 3


@pytest.mark.parametrize("known, said", [(2, False), (3, True)])
def test_too_few_earlier_builds_say_nothing_of_programs(home, known, said):
    _history(home, known)
    assert bool(_says(_slower(home, {**USUALLY, "cc1": (250, 40)}))) is said


@pytest.mark.parametrize("broken", [{"b.bst": 3}, {"b.bst": {"available": True, "binaries": [{"binary": "cc1"}]}}])
def test_a_report_without_readable_programs_is_judged_all_the_same(home, broken):
    _history(home)
    run = _slower(home, USUALLY)
    path = run.parent / "plane2.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "binary_cost": broken}))
    assert _says(run) == ""


def test_the_document_holds_them_for_the_named_elements_alone(home):
    _history(home)
    rows = {row["element_uid"]: row for row in _document(_slower(home, {**USUALLY, "cc1": (250, 40)}))["elements"]}
    assert rows["b.bst"]["programs"] == [
        {"binary": "cc1", "candidate_us": 250 * SECOND, "usual_us": 100 * SECOND, "runs_n": 40, "usual_runs_n": 40}
    ]
    assert "programs" not in rows["a.bst"]


def test_the_text_report_says_it_too(home):
    _history(home)
    text = _compare("@class", _slower(home, {**USUALLY, "cc1": (250, 40)}), *GATE)[1]
    assert "By element: What used the added CPU time: in `b.bst` `cc1` +150.0s" in text
