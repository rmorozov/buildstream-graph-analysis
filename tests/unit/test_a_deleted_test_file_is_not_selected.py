"""`UX-2120`: a test file the diff deletes is not handed to pytest, which would collect nothing at all."""

import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))

import dev_touching as touching

GONE = "tests/unit/test_a_file_this_diff_deleted.py"


def test_a_deleted_test_file_is_left_out():
    selected, why = touching.select([GONE], census=False)
    assert GONE not in selected and GONE not in why


def test_a_changed_test_file_still_runs_itself():
    here = "tests/unit/test_a_deleted_test_file_is_not_selected.py"
    selected, why = touching.select([here], census=False)
    assert here in selected and "changed" in why[here]
