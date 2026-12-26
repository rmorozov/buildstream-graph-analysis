"""UX-3580: an element that may own a sandbox whose row, or whose trace, is missing is offered no dependency as never read.

a.bst runs two of the three sandboxes, all under one build root; one record of one is taken away.
"""

import json
import re

import pytest

from tests.unit import test_an_element_left_out_for_a_shared_pid_is_listed as listed
from tests.unit import test_overlapping_sandboxes_resolve_by_their_commands as overlap
from tests.unit.test_two_sandboxes_of_one_pid_are_two_everywhere import ROOT, _capture, _commands
from tools.native_trace.bwrap_shim import commands_digest

OF_A = commands_digest(overlap._argv(_commands("a.bst")))


def _twice(n, row):
    return {**row, "commands_digest": OF_A} if n == 1 else row


def _without(trace, named, row=None, records=None):
    """The capture less the row of shim pid `row` and less every line of shim pid `records`."""
    with open(named["invocation_log_path"]) as handle:
        rows = [line for line in handle if json.loads(line)["invocation_id"] != row]
    with open(named["invocation_log_path"], "w") as out:
        out.writelines(rows)
    with open(trace) as handle:
        blocks = re.split(r"(?m)^(?=START|END|OPENS)", handle.read())
    with open(trace, "w") as out:
        out.writelines(block for block in blocks if f" inv={records} " not in block)
    return trace, named


def _judged(tmp_path, monkeypatch, change=_twice, tags=None, shared=False, **missing):
    made = _without(*_capture(tmp_path / "x", 3, shared, change=change, tags=tags), **missing)
    judged, uncovered = listed._verdict_of(tmp_path, monkeypatch, *made)
    uncovered.pop(ROOT, None)
    return judged, uncovered


def test_with_every_record_there_each_is_judged(tmp_path, monkeypatch):
    assert _judged(tmp_path, monkeypatch) == ({"a.bst", "c.bst"}, {})


@pytest.mark.parametrize("pid, owner", ((7, "a.bst"), (8, "a.bst")))
@pytest.mark.parametrize("which", ("row", "records"))
def test_the_owner_of_one_with_a_record_missing_is_not_judged(tmp_path, monkeypatch, which, pid, owner):
    judged, uncovered = _judged(tmp_path, monkeypatch, **{which: pid})
    assert owner not in judged
    if which == "records":
        assert judged == {"c.bst"} and "left no record of what it ran" in uncovered["a.bst"]


def test_a_silent_one_that_nothing_names_withholds_each_that_was_building(tmp_path, monkeypatch):
    nameless = lambda n, row: {**row, "commands_digest": None} if n == 1 else row
    judged, uncovered = _judged(tmp_path, monkeypatch, nameless, records=8)
    assert judged == set() and {"a.bst", "c.bst"} <= set(uncovered)


def test_one_whose_tag_is_its_elements_name_needs_no_row(tmp_path, monkeypatch):
    own = {"a.bst": "a.bst", "b.bst": "a.bst", "c.bst": "c.bst"}
    assert _judged(tmp_path, monkeypatch, tags=own, row=8) == ({"a.bst", "c.bst"}, {})


def test_a_whole_one_without_a_label_or_a_row_withholds_nobody(tmp_path, monkeypatch):
    """What it opened stands under `unknown`, and is counted as read by any of them."""
    trace, named = _capture(tmp_path / "x", 3, False, change=_twice)
    with open(trace) as log:
        now = re.search(r"ts=(\S+)", log.read())[1]
    with open(trace, "a") as log:
        log.write(f"START pid=5 ppid=1 ts={now} element=unknown inv=77 cmd=/bin/x\n")
        log.write("OPENS pid=5 element=unknown inv=77 unique=1 dropped=0 part=0\n/usr/x\n")
        log.write(f"END pid=5 ppid=1 ts={now} element=unknown inv=77 exit=0 cmd=/bin/x\n")
    judged, _uncovered = listed._verdict_of(tmp_path, monkeypatch, trace, named)
    assert {"a.bst", "c.bst"} <= judged


def _one_row(kept):
    """Three sandboxes of one shim pid, of which only the `kept`-th wrote its row."""
    return lambda n, row: _twice(n, row) if n == kept else {**row, "invocation_id": 70 + n}


def test_records_older_than_their_pids_one_row_are_another_sandboxs(tmp_path, monkeypatch):
    made = _capture(tmp_path / "x", 3, True, change=_one_row(2))
    for lost in (70, 71):
        _without(*made, row=lost)
    judged, uncovered = listed._verdict_of(tmp_path, monkeypatch, *made)
    assert judged == set() and "could not be named" in uncovered["c.bst"]


def test_records_of_another_tag_than_their_pids_one_row_are_another_sandboxs(tmp_path, monkeypatch):
    tags = {"a.bst": "a.bst", "b.bst": "expat", "c.bst": "c.bst"}
    made = _capture(tmp_path / "x", 3, True, change=_one_row(0), tags=tags)
    for lost in (71, 72):
        _without(*made, row=lost)
    judged, uncovered = listed._verdict_of(tmp_path, monkeypatch, *made)
    assert judged == set() and "could not be named" in uncovered["a.bst"]
