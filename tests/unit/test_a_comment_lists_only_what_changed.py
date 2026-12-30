"""UX-4380: the comment says nothing of the change, or of the capture, that the pair does not show."""

import pytest

from bga.report.ci_comment import render_ci_comment
from tests.unit.test_a_review_is_judged_by_its_elements import COMMENT, GATE, SPEEDS, USUAL, _at, _run
from tests.unit.test_ci_comment import _args, _base, _grown
from tests.unit.test_ci_comment import _compare as _pair
from tests.unit.test_cpu_time_judges_a_review import _cpu, _plane2, home
from tests.unit.test_the_band_comes_from_the_class import _compare
from tests.unit.test_the_band_is_drawn_on_the_candidates_host import HOST_A

__all__ = ["home"]

APART = "The two runs did not build the same elements, so the critical paths are not compared."
CHAIN = [("a.bst", "b.bst")]


def _elements(output):
    lines = output.splitlines()
    at = next(n for n, line in enumerate(lines) if line.startswith("**Elements"))
    end = next(n for n, line in enumerate(lines) if n > at and line.startswith(("<", "**", "The elements'")))
    return "\n".join(lines[at:end]).strip()


def test_what_the_baseline_did_not_build_did_not_move(home):
    baseline = _run(home, 1, _at(1, ("d.bst", "e.bst")), HOST_A)
    output = _compare(baseline, _run(home, 2, _at(1), HOST_A), *COMMENT)[1]

    assert _elements(output) == f"**Elements** — none was added to the project since the baseline. {APART}"


def test_nor_where_the_candidate_built_less(home):
    baseline = _run(home, 1, _at(1), HOST_A)
    output = _compare(baseline, _run(home, 2, _at(1, ("d.bst", "e.bst")), HOST_A), *COMMENT)[1]
    assert APART in _elements(output) and "moved onto the path" not in output


def test_an_element_new_in_the_project_is_listed_beside_them(home):
    baseline = _run(home, 1, _at(1, ("d.bst", "e.bst")), HOST_A)
    listed = _elements(_compare(baseline, _run(home, 2, {**_at(1), "new.bst": 300}, HOST_A), *COMMENT)[1])
    assert listed.startswith("**Elements added since the baseline**")
    assert "`new.bst`" in listed and "moved" not in listed and "`a.bst`" not in listed


def test_what_moved_between_two_builds_of_the_same_elements_is_listed(home):
    baseline = _run(home, 1, _at(1), HOST_A, together=True)
    candidate = _run(home, 2, _at(1), HOST_A, reached=CHAIN)
    listed = _elements(_compare(baseline, candidate, *COMMENT)[1])
    assert listed.startswith("**Elements added or moved since the baseline**") and "yes — moved onto the path" in listed


def test_the_same_build_again_says_that_nothing_moved(home):
    runs = [_run(home, day, _at(1), HOST_A) for day in (1, 2)]
    listed = _elements(_compare(*runs, *COMMENT)[1])
    assert listed.endswith("since the baseline. None moved onto the critical path.")


def test_a_build_judged_by_its_plane_2_report_is_not_told_that_it_has_none(home):
    """The kit passes `--native-report` only where opens were traced, and the CPU times come from beside the run."""
    for day, speed in enumerate(SPEEDS, 1):
        _plane2(_run(home, day, _at(speed), HOST_A), _cpu(speed))
    candidate = _plane2(_run(home, 20, {**_at(1), "new.bst": 30}, HOST_A), _cpu(1))
    output = _compare("@class", candidate, *GATE, *COMMENT)[1]

    assert "the CPU time that those predict" in output and "`new.bst`" in _elements(output)
    assert "No Plane 2" not in output and "given no record of the files that the candidate opened" in output
    assert set(USUAL).isdisjoint(_elements(output).split("`"))


@pytest.mark.parametrize("native, said", [
    (None, True),
    ({"cpu_time": {}}, True),
    ({"declared_vs_used": {"available": True, "unused_candidates": []}}, False),
])  # fmt: skip
def test_the_missing_column_is_explained_where_no_opens_were_read(tmp_path, native, said):
    comment = render_ci_comment(_pair(_base(tmp_path), _grown(tmp_path, "bad", True)), _args(), native_report=native)
    assert ("given no record of the files" in comment) is said and ("| Declared, never read |" in comment) is not said
