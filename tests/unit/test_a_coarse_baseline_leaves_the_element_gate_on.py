"""UX-4341: the elements are judged by the class's builds, so the confidence of the one baseline does not stop their gate."""

import json

import pytest

from bga.exceptions import EXIT_OK, EXIT_REGRESSION
from tests.unit.test_a_review_is_judged_by_its_elements import COMMENT, GATE, SPEEDS, _at, _history, _row, _run, home

__all__ = ["home"]

LATER = ("c.bst", "d.bst", "e.bst")


def _coarse(run):
    """Half of the run's wall clock is in no task, as in a build of seconds: confidence 0.5."""
    path = run / "run-context.json"
    context = json.loads(path.read_text())
    context["wall_clock"]["end_us"] *= 2
    path.write_text(json.dumps(context))
    return run


@pytest.fixture
def candidate(home):
    """A build of three elements, after ten earlier ones of six, the newest coarse."""
    _history(home, SPEEDS[:9])
    _coarse(_run(home, 10, _at(1)))
    return lambda **slowed: _run(home, 20, _at(1, LATER, **slowed))


def _judge(candidate, *more):
    from tests.unit.test_the_band_comes_from_the_class import _compare

    return _compare("@class", candidate, *GATE, *COMMENT, *more)


def test_a_slow_element_fails_it(candidate):
    code, output = _judge(candidate(c=2))

    assert code == EXIT_REGRESSION and "Regression gate FAILED: 3 of 3 built elements" in output, output
    assert _row(output, "Element times")[0] == "FAIL"
    assert _row(output, "Wall-clock regression")[0] == "not applied"
    assert "so only the elements are judged, by their own history" in output


def test_a_build_as_usual_passes_and_says_what_was_read(candidate):
    code, output = _judge(candidate())

    assert code == EXIT_OK and _row(output, "Element times")[0] == "pass", output
    assert "Warning: --fail-on-regression's reading of the total not applied" in output
    assert "The elements passed against their own history." in output


def test_the_gates_on_the_pair_stay_open(candidate):
    code, output = _judge(candidate(), "--min-efficiency", "1.0")

    assert code == EXIT_OK and _row(output, "Whole-build efficiency")[0] == "not applied", output


def test_a_pipeline_that_asked_to_fail_on_it_still_does(candidate):
    code, output = _judge(candidate(), "--fail-on-low-confidence")

    assert code == EXIT_REGRESSION and "Confidence gate FAILED" in output, output


def test_a_coarse_candidate_is_not_judged(candidate):
    code, output = _judge(_coarse(candidate(c=2)))

    assert code == EXIT_OK and _row(output, "Element times")[0] == "not applied", output


def test_without_a_history_no_gate_reads_the_pair(home):
    _history(home, SPEEDS[:5])
    _coarse(_run(home, 10, _at(1)))
    code, output = _judge(_run(home, 20, _at(1, LATER, c=2)))

    assert code == EXIT_OK and "Warning: --fail-on-regression not applied" in output, output
    assert _row(output, "Element times")[0] == "not applied" and "passed against" not in output
