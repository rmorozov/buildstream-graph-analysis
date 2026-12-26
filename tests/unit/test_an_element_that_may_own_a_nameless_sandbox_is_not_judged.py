"""UX-3430: under one build root, an element that may own a sandbox nothing names is uncovered, whatever the shim pid."""

import pytest

from tests.unit import test_an_element_left_out_for_a_shared_pid_is_listed as listed
from tests.unit import test_two_sandboxes_of_one_pid_are_two_everywhere as two
from tests.unit.test_two_sandboxes_of_one_pid_are_two_everywhere import ELEMENTS, ROOT
from tools import bst_native_build_tracer as tracer


def _second(**changes):
    return lambda n, row: {**row, **changes} if n == 1 else row


def _verdict(tmp_path, monkeypatch, change=lambda n, row: row, **kwargs):
    judged, uncovered = listed._verdict(tmp_path, monkeypatch, 3, shared=False, change=change, **kwargs)
    return judged, {element: reason for element, reason in uncovered.items() if element != ROOT}


def test_each_element_is_judged_when_every_sandbox_is_named(tmp_path, monkeypatch):
    assert _verdict(tmp_path, monkeypatch) == (set(ELEMENTS), {})


def test_no_element_building_beside_a_nameless_sandbox_is_judged(tmp_path, monkeypatch):
    judged, uncovered = _verdict(tmp_path, monkeypatch, _second(commands_digest=None))
    assert judged == set() and set(uncovered) == set(ELEMENTS)
    assert "a sandbox of this capture could not be named and may have been this element's" in uncovered["a.bst"]


@pytest.mark.parametrize("tag, named", (("expat", False), ("b.bst", True)))
def test_a_tag_names_a_sandbox_only_when_it_is_an_element(tmp_path, monkeypatch, tag, named):
    """Under one build root `dir_tag` is a source's directory now and then: freedesktop-sdk's `expat`."""
    judged, _uncovered = _verdict(tmp_path, monkeypatch, _second(commands_digest=None), tags={"b.bst": tag})
    assert judged & set(ELEMENTS) == (set(ELEMENTS) if named else set())


@pytest.mark.parametrize("own", (True, False), ids=("a root each", "one root"))
def test_with_no_plane_1_a_tag_that_looks_like_an_element_is_its_name(own):
    rows = [{"invocation_id": n, "dir_tag": el if own else ROOT} for n, el in enumerate(ELEMENTS)]
    assert tracer._nameless_sandboxes(rows, None, set(), set(), set()) == ([] if own else rows)


SPANS = [{"element": el, "start": 0.0, "end": 60.0} for el in ELEMENTS] + [
    {"element": "late.bst", "start": 500.0, "end": 560.0}
]
LOGS = tracer.ElementLogs(
    {"b" * 64: ["b.bst"], "1" * 64: ["late.bst"]}, set(), set(), set(), set(), set(ELEMENTS) | {"late.bst"}, set()
)


def _owners(spans=SPANS, elements=frozenset(), logs=LOGS, **row):
    row = {"started_at": 5.0, "dir_tag": ROOT, "commands_digest": "0" * 64, **row}
    listed = {span["element"] for span in spans} | set(elements)
    return tracer._owners_of(row, spans, logs, listed if spans else {"z.bst"})


def test_a_sandbox_whose_commands_no_log_holds_was_some_builders():
    """A plugin that runs a sandbox with no label leaves no block, so every whole log rules its own element out."""
    assert _owners() == set(ELEMENTS)
    assert _owners(spans=[]) == {"z.bst"}, "no Plane 1: any with opened paths"


def test_an_element_whose_whole_log_holds_other_commands_is_not_doubted_of_ones_a_log_holds():
    """a.bst's log is whole, c.bst's was cut and b.bst's holds these; UX-3581: ones no log holds may be a plugin's of any."""
    logs = LOGS._replace(settled=LOGS.settled - {"c.bst"})
    assert _owners(logs=logs, commands_digest="b" * 64) == {"b.bst", "c.bst"}
    assert _owners(logs=logs) == set(ELEMENTS)


@pytest.mark.parametrize("tag", ("a.bst", "a.bst/build"), ids=("a junction's", "a command-subdir"))
def test_a_tag_that_spells_an_element_doubts_that_one_alone(tag):
    spans = [{**span, "element": f"j.bst:{span['element']}"} for span in SPANS]
    assert _owners(spans, dir_tag=tag) == {"j.bst:a.bst"}
    assert _owners(spans, ("a.bst",), dir_tag=tag) == {"j.bst:a.bst", "a.bst"}
    assert _owners([], dir_tag=tag) == {"a.bst"}, "one the run does not list"


@pytest.mark.parametrize("tag", ("a.bst", "sub/a.bst"))
def test_the_tail_of_an_element_s_name_is_no_name_of_its_own(tag):
    """`build-root: /build/%{element-name}` leaves the shim the last segment alone."""
    spans, rows = [{**span, "element": f"top/sub/{span['element']}"} for span in SPANS], [{"dir_tag": tag}]
    listed = {span["element"] for span in spans}
    assert tracer._nameless_sandboxes(rows, None, listed, listed, set()) == rows
    assert _owners(spans, dir_tag=tag) == {"top/sub/a.bst"}
    assert not tracer._nameless_sandboxes([{"dir_tag": "ub/a.bst"}], None, listed, listed, set()), "not a segment"


def _entry(*paths, **over):
    return {"paths": set(paths), "linked": set(), "ran": set(), "dropped": 0, "cut": 0, "unended": 0, **over}


def _judged(loose, reused=(), coverage=None):
    """a.bst, which read `/own`, beside a sandbox with no `--dir`: what is said of dep.bst and other.bst."""
    opens = {"a.bst": _entry("/own"), **({"unknown": loose} if loose else {})}
    row = {"invocation_id": 8, "dir_tag": None}
    tracer._doubt_the_opens(opens, [row], lambda _row: {"a.bst"}, set(reused), coverage or {})
    contents = {"dep.bst": {"/usr/include/dep.h", "/x"}, "other.bst": {"/usr/include/other.h", "/y"}}
    verdict = tracer.compute_declared_vs_used(opens, {"a.bst": sorted(contents)}, contents)
    return [
        {row.get("dependency", row["element"]) for row in verdict[key]}
        for key in ("unused_candidates", "skipped", "uncovered_elements")
    ]


def test_an_integration_sandbox_withholds_only_what_it_opened():
    """Elements that start together over one base run one `ldconfig` each, which nothing tells apart."""
    assert _judged(_entry("/usr/include/dep.h")) == [{"other.bst"}, {"dep.bst"}, set()]
    assert _judged(None) == [{"dep.bst", "other.bst"}, set(), set()]


@pytest.mark.parametrize("lost", ("dropped", "cut", "unended"))
def test_one_whose_opens_are_not_whole_withholds_the_element(lost):
    assert _judged(_entry(**{lost: 1})) == [set(), set(), {"a.bst"}]


def test_one_the_hook_saw_in_part_withholds_the_element():
    """Its compilers were static: the spine counted them, and nobody saw what they opened."""
    covered = [{"unknown": {"processes": 4, "opens_covered": seen}} for seen in (3, 4)]
    assert _judged(_entry(), coverage=covered[0]) == [set(), set(), {"a.bst"}]
    assert _judged(_entry(), coverage=covered[1])[0] == {"dep.bst", "other.bst"}


def test_one_of_a_reused_pid_withholds_the_element():
    assert _judged(_entry(), reused=("8",)) == [set(), set(), {"a.bst"}]


@pytest.mark.parametrize("plane1", (True, False), ids=("wrapped", "none"))
def test_a_command_subdir_costs_no_other_element_its_verdict(tmp_path, monkeypatch, plane1):
    tags = {"a.bst": "a.bst", "b.bst": "b.bst/build", "c.bst": "c.bst"}
    trace, named = two._capture(tmp_path / "x", 3, False, tags=tags, change=_second(commands_digest=None))
    if not plane1:
        named |= {"plane1_log_path": None, "element_logs_dir": None}
    judged, _uncovered = listed._verdict_of(tmp_path, monkeypatch, trace, named)
    assert {"a.bst", "c.bst"} <= judged


def test_an_element_whose_start_was_never_printed_costs_no_other_its_verdict(tmp_path, monkeypatch):
    trace, named = two._capture(
        tmp_path / "x", 3, False, tags=listed.OWN, change=lambda n, row: {**row, "commands_digest": None}
    )
    with open(named["plane1_log_path"]) as handle:
        lines = [line for line in handle if "b.bst" not in line]
    with open(named["plane1_log_path"], "w") as out:
        out.writelines(lines)
    assert listed._verdict_of(tmp_path, monkeypatch, trace, named)[0] == set(ELEMENTS)


def test_an_untagged_sandbox_is_asked_what_it_opened(tmp_path, monkeypatch):
    """Through the whole report: sandbox 8 has no `--dir`, and what it opened stands under `unknown`."""
    change = _second(commands_digest=None, dir_tag=None)
    judged, uncovered = _verdict(tmp_path, monkeypatch, change, tags={"b.bst": "unknown"})
    assert judged & set(ELEMENTS) == {"a.bst", "c.bst"} and "a.bst" not in uncovered


def test_that_sandbox_seen_in_part_withholds_them_in_the_report_too(tmp_path, monkeypatch):
    seen = {"unknown": {"processes": 4, "opens_covered": 3, "spine_only": 1, "opens_coverage": 0.75}}
    monkeypatch.setattr(tracer._ElementOpensCoverage, "finish", lambda _self: seen)
    change = _second(commands_digest=None, dir_tag=None)
    judged, uncovered = _verdict(tmp_path, monkeypatch, change, tags={"b.bst": "unknown"})
    assert not judged & set(ELEMENTS) and {"a.bst", "c.bst"} <= set(uncovered)


def test_a_reused_pid_is_the_reason_only_when_each_sandbox_has_one():
    rows = [{"invocation_id": "7.1"}, {"invocation_id": "8"}]
    assert "same process id" in tracer._why_nameless(rows[:1], {"7"})
    assert "same process id" not in tracer._why_nameless(rows, {"7"})
