"""UX-3083: the note on the shape an OOM kill leaves is printed beside a process that signal 9 ended, and only then."""

import pytest

from tools import bst_native_build_tracer as tracer


@pytest.mark.parametrize(
    "signals, noted",
    [({"9": 1}, True), ({"15": 5}, False), ({"15": 5, "9": 1}, True), ({"19": 1, "90": 2}, False), ({}, False)],
    ids=["9", "15", "both", "others", "none"],
)
def test_the_note_follows_the_signal(signals, noted):
    outcomes = {
        "available": True,
        "exited_zero": 3,
        "exited_nonzero": 1,
        "unknown": 0,
        "killed": sum(signals.values()),
        "killed_by_signal": signals,
    }
    said = "\n".join(tracer._format_process_outcomes(outcomes))
    assert ("OOM kill" in said) == noted and "How Processes Ended" in said
