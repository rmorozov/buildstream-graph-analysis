"""UX-3581: commands that no build log holds name no element by elimination: a plugin's sandbox leaves no block."""

import pytest

from tests.unit import test_an_element_left_out_for_a_shared_pid_is_listed as listed
from tests.unit.test_two_sandboxes_of_one_pid_are_two_everywhere import ELEMENTS, ROOT, _capture
from tools import bst_native_build_tracer as tracer


def _a_plugins(n, row):
    """The second sandbox ran what no log describes."""
    return {**row, "commands_digest": "0" * 64} if n == 1 else row


@pytest.mark.parametrize(
    "cut", (("c.bst",), ("b.bst", "c.bst"), ()), ids=("beside one cut log", "beside two", "none cut")
)
def test_it_is_named_after_nobody_and_each_that_was_building_is_doubted(tmp_path, monkeypatch, cut):
    listed._cut_the_log_of(monkeypatch, cut)
    trace, named = _capture(tmp_path / "x", 3, False, change=_a_plugins)
    judged, uncovered = listed._verdict_of(tmp_path, monkeypatch, trace, named)
    report = tracer.load_and_summarize(trace, **{**named, "project_dir": None})
    assert "8" not in report["invocation_correlation"]["resolved"]
    assert report["by_element"].get("c.bst") in (None, 5), "the third sandbox ran five processes, the second four"
    assert judged == set() and {"a.bst"} <= set(uncovered) - {ROOT} <= set(ELEMENTS)


@pytest.mark.parametrize(
    "building, settled, said",
    (
        (("a.bst", "c.bst"), ("a.bst",), "ambiguous"),
        (("a.bst", "c.bst"), (), "ambiguous"),
        (("c.bst",), (), "resolved"),
        (("a.bst",), ("a.bst",), "unmatched"),
        (("a.bst", "b.bst"), ("a.bst", "b.bst"), "unmatched"),
    ),
)
def test_it_is_named_only_where_one_element_alone_was_building(building, settled, said):
    spans = [{"element": name, "start": 0.0, "end": 100.0} for name in building]
    row = {"invocation_id": 1, "started_at": 10.0, "commands_digest": "f" * 64}
    result = tracer.correlate_invocations([row], spans, {"1": 5.0}, command_digests={}, settled=set(settled))
    assert [key for key in ("resolved", "ambiguous", "unmatched") if result[key]] == [said]


def test_an_element_whose_log_is_whole_is_doubted_beside_one_whose_log_was_cut():
    spans = [{"element": name, "start": 0.0, "end": 100.0} for name in ("a.bst", "c.bst")]
    logs = tracer.ElementLogs({"a" * 64: ["a.bst"]}, set(), set(), set(), set(), {"a.bst"}, set())
    row = {"invocation_id": 1, "started_at": 10.0, "dir_tag": ROOT, "commands_digest": "f" * 64}
    assert tracer._owners_of(row, spans, logs, {"a.bst", "c.bst"}) == {"a.bst", "c.bst"}
