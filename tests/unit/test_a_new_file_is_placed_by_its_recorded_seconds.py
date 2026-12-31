"""UX-4641: a file that no list names runs in the tier CI's record puts it in, and in the small one until CI has timed it.

The small tier passed half its hang bound three times in ten days, each time by new files nobody had placed.
"""

import json
import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO), str(REPO / "tests")]

import tiers

from tools import dev_small_tier, dev_tier_drift

NEW = "tests/unit/test_a_new_one.py"


@pytest.mark.parametrize(
    "seconds, tier", [(None, "small"), (4.99, "small"), (5.0, "medium"), (14.99, "medium"), (15.0, "large")]
)
def test_an_unlisted_file_goes_where_its_seconds_put_it(seconds, tier):
    assert tiers.tier_of(NEW, {} if seconds is None else {NEW: seconds}) == tier


def test_a_list_is_heard_before_the_record():
    assert tiers.tier_of(tiers.LARGE[0], {tiers.LARGE[0]: 0.1}) == "large"
    assert tiers.tier_of(tiers.MEDIUM[0], {tiers.MEDIUM[0]: 90.0}) == "medium"


class _Item:
    def __init__(self, path):
        self.fspath, self.marks = path, []

    def add_marker(self, mark):
        self.marks.append(mark.name)

    def iter_markers(self, _name):
        return ()


@pytest.mark.parametrize("record, tier", [({NEW: 40.0}, "large"), ({}, "small"), (None, "small")])
def test_the_suite_marks_it_so(tmp_path, monkeypatch, request, record, tier):
    path = tmp_path / "ci_reference.json"
    if record is not None:
        path.write_text(json.dumps({"files": record}))
    for each in (tiers, dev_tier_drift.tiers):  # one file, imported by two names
        monkeypatch.setattr(each, "RECORD", path)
    suite = request.config.pluginmanager.get_plugin(str(REPO / "tests" / "conftest.py"))
    item = _Item(REPO / NEW)
    suite.pytest_collection_modifyitems(request.config, [item])
    assert item.marks == [tier]
    assert dev_tier_drift.drift({NEW: 40.0}) == ([] if tier == "large" else [(NEW, 40.0, "small", "large")])


def test_the_daily_sum_leaves_out_what_the_record_moved():
    here = pathlib.Path(__file__).resolve().relative_to(REPO).as_posix()
    assert dev_small_tier.small_tier({here: 4.0}) == {here: 4.0}
    assert dev_small_tier.small_tier({here: 5.0}) == {}
