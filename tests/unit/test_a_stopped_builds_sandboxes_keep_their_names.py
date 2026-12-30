"""UX-4467: a build that is stopped or fails under one shared build root still names its last sandboxes.

BuildStream 2.8.2 ends a job's log with `: Build` where it succeeded, else with the text of the error.
"""

import pathlib

import pytest

from tests.unit import test_overlapping_sandboxes_resolve_by_their_commands as overlap
from tests.unit import test_two_sandboxes_of_one_pid_are_two_everywhere as two
from tools import bst_native_build_tracer as tracer

CUT = "[00:00:06] FAILURE [0000abcd] {0}: buildbox-run failed with returncode 130\n"
FAILED = "[00:00:06] FAILURE [0000abcd] {0}: Command failed\n"


def _ends(element, last):
    """The element's log with `last` for its last lines, after the step's own FAILURE."""
    step = f"[00:00:06] FAILURE {element}: Running commands\n"
    return lambda text: text[: text.index("[00:00:05] SUCCESS")] + step + last.format(element)


@pytest.mark.parametrize("last", (CUT, FAILED), ids=("cut", "failed"))
def test_two_that_did_not_succeed_are_named_by_what_they_ran(tmp_path, last):
    cut = {element: _ends(element, last) for element in overlap.COMMANDS}
    log, logs, spans, invocations = overlap._capture(tmp_path, cut=cut)
    read = tracer.element_command_digests(log, logs)
    assert (read.settled, read.unended) == ({"a.bst", "b.bst"}, set())
    result = overlap._correlate(invocations, spans, {"1": 5.0, "2": 5.0}, read)
    assert result["resolved"] == {"1": "a.bst", "2": "b.bst"}


def test_a_log_whose_job_has_not_ended_is_not_whole(tmp_path):
    """`kill -9` of `bst` leaves the step's end at most: what the element ran after it is not known."""
    log, logs, _spans, _rows = overlap._capture(tmp_path, cut={"a.bst": _ends("a.bst", "")})
    read = tracer.element_command_digests(log, logs)
    assert (read.settled, read.unended) == ({"b.bst"}, {"a.bst"})


def test_a_sandbox_that_nothing_names_is_not_called_by_its_folder(tmp_path):
    def nameless(n, row):
        return {**row, "commands_digest": None} if n == 1 else row

    trace, named = two._capture(tmp_path / "x", 3, False, change=nameless)
    log = pathlib.Path(named["plane1_log_path"])
    log.write_text("".join(line for line in log.read_text().splitlines(True) if "SUCCESS" not in line))
    by_element = tracer.load_and_summarize(trace, **named)["by_element"]
    assert two.ROOT not in by_element and by_element["unknown"] == 4, by_element


def test_with_no_element_known_the_folder_is_all_there_is():
    rows = [{"invocation_id": 1, "dir_tag": two.ROOT}, {"invocation_id": 2, "dir_tag": "a.bst"}]
    assert tracer._not_a_name(rows, set()) == {}
    assert tracer._not_a_name(rows, {"a.bst", "b.bst"}) == {"1": "unknown"}
