"""`UX-2696`: `bst-examples` is two runners, and each of its steps runs on exactly one of them.

A step without a group would run twice, one with a misspelt group never, and one that reads another step's capture
on the other runner would read nothing. The conditions are evaluated, as `test_a_run_red_for_another_reason` does.
"""

import pathlib
import re
import sys

import pytest

sys.path[:0] = [
    str(pathlib.Path(__file__).resolve().parent),
    str(pathlib.Path(__file__).resolve().parents[2] / "tools"),
]

import dev_bst_examples_spread
from test_a_run_red_for_another_reason_adopts_nothing import _holds, _jobs, _status

JOB = _jobs()["bst-examples"]
GROUPS = JOB["strategy"]["matrix"]["group"]
PUSH = {"event_name": "push", "ref": "refs/heads/main", "event": {}}
#: Staged by the setup on both runners, so naming it reads no other step.
STAGED = dev_bst_examples_spread.TOOLCHAIN
EXAMPLE = re.compile(r"\b\d\d-[a-z][a-z-]+[a-z]\b")


def _groups(step, result="success"):
    status = _status([result])
    return {g for g in GROUPS if _holds(step.get("if"), {"github": PUSH, "matrix": {"group": g}}, status)}


def _title(step):
    return step.get("name") or step["uses"]


FIRST = next(n for n, s in enumerate(JOB["steps"]) if "matrix.group" in str(s.get("if")))
SETUP, WORK = JOB["steps"][:FIRST], JOB["steps"][FIRST:]
UPLOAD = [s for s in WORK if "upload-artifact" in str(s.get("uses"))]
GROUPED = [s for s in WORK if s not in UPLOAD]


def test_the_setup_runs_on_both_runners_and_builds_no_example():
    assert len(GROUPS) == len(set(GROUPS)) == 2
    for step in SETUP:
        assert _groups(step) == set(GROUPS), _title(step)
        assert "bst build" not in str(step.get("run")) and "bga " not in str(step.get("run")), _title(step)


@pytest.mark.parametrize("step", GROUPED, ids=_title)
def test_a_step_runs_on_exactly_one_runner(step):
    assert len(_groups(step)) == 1, step.get("if")
    assert len(_groups(step, "failure")) <= 1, step.get("if")


def test_both_runners_keep_what_they_wrote_under_a_name_of_their_own():
    (upload,) = UPLOAD
    assert _groups(upload, "failure") == set(GROUPS)
    assert "${{ matrix.group }}" in upload["with"]["name"]


def test_the_steps_of_one_example_share_a_runner():
    homes = {}
    for step in GROUPED:
        for example in EXAMPLE.findall(str(step.get("run")).replace(STAGED, "")):
            homes.setdefault(example, set()).update(_groups(step))
    (notices,) = [s for s in GROUPED if "--notices" in str(s.get("run"))]
    for report in dev_bst_examples_spread.REPORTS:
        homes[report.split("/")[0]] |= _groups(notices)
    assert len(homes) >= 18, sorted(homes)
    assert {e: g for e, g in homes.items() if len(g) != 1} == {}
