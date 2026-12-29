"""`UX-995`: a pull request queues behind another's matrix, so it runs
one cell, the primary (the timing reference); `UX-1379`: the
`requires-python` floor runs on push, which runs every classifier.

Reuses `test_a_run_red_for_another_reason_adopts_nothing`'s replay
engine (`_jobs`, `_Expr`, `_holds`, `_status`, `_matrix_cells`) rather
than a second parser for the same expression language.
"""

import pathlib
import re
import sys

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from test_a_run_red_for_another_reason_adopts_nothing import (
    _holds,
    _jobs,
    _matrix_cells,
    _status,
)

REPO = pathlib.Path(__file__).resolve().parents[2]
PYPROJECT = REPO / "pyproject.toml"
CI = REPO / ".github" / "workflows" / "ci.yml"
MAKE_TEST = re.compile(r"\bmake test(?!-)")


def _version_key(version):
    return tuple(int(part) for part in version.split("."))


def _classifiers():
    """pyproject.toml's own `Programming Language :: Python :: X.Y` rows."""
    text = PYPROJECT.read_text(encoding="utf-8")
    found = re.findall(r'Programming Language :: Python :: (\d+\.\d+)"', text)
    assert found, "pyproject.toml declares no Python version classifiers"
    return sorted(found, key=_version_key)


def _floor():
    """`requires-python`'s `X.Y`, as `pyproject.toml` writes it."""
    found = re.search(r'requires-python\s*=\s*"[>=~^]*\s*(\d+\.\d+)', PYPROJECT.read_text(encoding="utf-8"))
    assert found, "pyproject.toml declares no requires-python"
    return found.group(1)


def _primary(jobs):
    """The push cells the timing-report suite run holds on."""
    (step,) = [s for s in jobs["test"]["steps"] if s.get("name") == "Test (with a timing report)"]
    cells = _matrix_cells(jobs, {"event_name": "push"})
    return [v for v in cells if _holds(step.get("if"), _push_context(v), _status(["success"]))]


def _is_make_test_variant(step):
    return bool(MAKE_TEST.search(step.get("run") or ""))


def _pr_context(version):
    return {
        "matrix": {"python-version": version},
        "github": {
            "event_name": "pull_request",
            "ref": "refs/pull/1/merge",
            "event": {"repository": {"default_branch": "main"}},
        },
    }


def _push_context(version):
    return {
        "matrix": {"python-version": version},
        "github": {"event_name": "push", "ref": "refs/heads/main", "event": {"repository": {"default_branch": "main"}}},
    }


#: `UX-995`: deliberately push-only. Named, not matched by a substring
#: on `github.event_name == 'push'` - a mutation could paste that same
#: substring onto any other step and a substring check would exempt it
#: too, silently dropping it from every pull request (round 139
#: verifier hold).
PUSH_ONLY_STEPS = (
    "Test (with a coverage-derived touching map)",
    "This run's touching map, for adopting",
    "Upload it, so the adopt job can merge it",
)


def test_the_push_matrix_equals_pyprojects_classifiers():
    jobs = _jobs()
    push = sorted(_matrix_cells(jobs, {"event_name": "push"}), key=_version_key)
    assert push == _classifiers(), (
        f"push runs {push}, pyproject.toml declares {_classifiers()} - a "
        f"pull request's own cell must stay one of the classifiers"
    )


def test_the_pull_request_matrix_is_the_primary_cell_alone():
    jobs = _jobs()
    pr = _matrix_cells(jobs, {"event_name": "pull_request"})
    assert pr == _primary(jobs), f"pull_request runs {pr}, the timing reference is {_primary(jobs)}"


def test_the_push_matrix_starts_at_the_floor():
    """`UX-1379`: the 3.11 floor runs on push alone (Ruslan, 2026-11-05)."""
    push = _matrix_cells(_jobs(), {"event_name": "push"})
    assert min(push, key=_version_key) == _floor(), f"the floor is {_floor()} and push runs {push}"


def test_one_make_test_step_holds_per_push_cell_and_none_on_a_pull_request():
    """A push cell with no suite run, or two, breaks `UX-420`'s one-reference rule; a pull request's
    suite is the `suite` job's shards (`UX-2690`), and a run here would be a second."""
    jobs = _jobs()
    variants = [s for s in jobs["test"]["steps"] if _is_make_test_variant(s)]
    for event in ("push", "pull_request"):
        for version in _matrix_cells(jobs, {"event_name": event}):
            context = {"matrix": {"python-version": version}, "github": {"event_name": event}}
            holding = [s["name"] for s in variants if _holds(s.get("if"), context, _status(["success"]))]
            assert len(holding) == (1 if event == "push" else 0), (event, version, holding)


def _events():
    """The workflow's own triggers, a pull request apart."""
    triggers = yaml.safe_load(CI.read_text(encoding="utf-8"))[True]
    return [event for event in triggers if event != "pull_request"]


def test_every_event_but_a_pull_request_runs_the_suite_once_on_each_python():
    """`UX-4182`: a dispatched run's 3.13 cell had no suite step, and was green."""
    jobs = _jobs()
    variants = [s for s in jobs["test"]["steps"] if _is_make_test_variant(s)]
    assert "workflow_dispatch" in _events(), _events()
    for event in _events():
        cells = _matrix_cells(jobs, {"event_name": event})
        assert sorted(cells, key=_version_key) == _classifiers(), (event, cells)
        for version in cells:
            context = {"matrix": {"python-version": version}, "github": {"event_name": event}}
            holding = [s["name"] for s in variants if _holds(s.get("if"), context, _status(["success"]))]
            assert len(holding) == 1, (event, version, holding)
            coverage = [n for n in holding if n in PUSH_ONLY_STEPS]
            assert not coverage or event == "push", (event, version, holding)


def test_every_pull_request_step_moves_to_the_cell_it_keeps():
    """The Required Fix's own words: a step a pull request needed from a
    cell it no longer gets moves to the cell it keeps. "Needed" is read
    off the real push matrix - the closest thing left to the uniform
    matrix a pull request once shared - so a step rebound to a retired
    cell (the drift gate's old '3.11') reds here even though no live PR
    ever reaches that `if:`.

    Exemption is `PUSH_ONLY_STEPS`, by name - not a substring on the
    step's own `if:`, which a mutation could copy onto any other step
    and exempt it too (round 139 verifier hold: `&& github.event_name
    == 'push'` pasted onto the 3.12 perf-carry restore stayed green
    under the substring version).

    `make test` steps are `test_exactly_one_..._per_event_and_cell`'s
    job, not this one's - three steps deliberately share one cell.
    """
    jobs = _jobs()
    push = _matrix_cells(jobs, {"event_name": "push"})
    (kept,) = _matrix_cells(jobs, {"event_name": "pull_request"})
    for step in jobs["test"]["steps"]:
        if _is_make_test_variant(step) or step.get("name") in PUSH_ONLY_STEPS:
            continue
        condition = step.get("if")
        held_on_push = any(_holds(condition, _push_context(v), _status(["success"])) for v in push)
        if not held_on_push:
            continue
        assert _holds(condition, _pr_context(kept), _status(["success"])), (
            f"{step.get('name')!r} holds on some push cell but not on "
            f"(pull_request, {kept!r}), and it is not in PUSH_ONLY_STEPS"
        )
