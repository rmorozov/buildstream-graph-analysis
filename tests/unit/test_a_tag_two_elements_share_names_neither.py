"""UX-3582: a sandbox's tag that two listed elements' names end in is the name of neither, whichever root it came from."""

import itertools

import pytest

from tests.unit import test_an_element_left_out_for_a_shared_pid_is_listed as listed
from tests.unit import test_two_sandboxes_of_one_pid_are_two_everywhere as two
from tools import bst_native_build_tracer as tracer
from tools.native_trace.bwrap_shim import element_from_build_root, project_from_build_root

ROOTS = {"BuildStream's": "/buildstream/proj/{}", "a project's own": "/build/{}", "one like it": "/buildstream/{}"}


def _row(root, element, **more):
    path = ROOTS[root].format(element)
    row = {"dir_tag": element_from_build_root(path), "project": project_from_build_root(path), **more}
    return {key: value for key, value in row.items() if value is not None}


def _capture_of(tmp_path, monkeypatch, root, nameless, shared=False):
    """`a.bst`, `sub/a.bst` and `c.bst`, a sandbox each; what the `nameless`-th ran is not known."""
    names = ("a.bst", "sub/a.bst", "c.bst")
    for module in (two, listed):
        monkeypatch.setattr(module, "ELEMENTS", names)

    def change(n, row):
        row = {**row, **_row(root, names[n])}
        return {**row, "commands_digest": None} if n == nameless else row

    tags = {name: _row(root, name)["dir_tag"] for name in names}
    return two._capture(tmp_path / "x", 3, shared, change=change, tags=tags)


@pytest.mark.parametrize("nameless", (0, 1))
@pytest.mark.parametrize("root", ("a project's own", "one like it"))
def test_one_that_nothing_else_names_is_neithers_and_both_are_withheld(tmp_path, monkeypatch, root, nameless):
    trace, named = _capture_of(tmp_path, monkeypatch, root, nameless)
    judged, uncovered = listed._verdict_of(tmp_path, monkeypatch, trace, named)
    assert judged - {"unknown"} == {"c.bst"} and {"a.bst", "sub/a.bst"} <= set(uncovered)
    report = tracer.load_and_summarize(trace, **{**named, "project_dir": None})
    counts = {("a.bst", "sub/a.bst")[1 - nameless]: 4 - nameless, "unknown": 3 + nameless, "c.bst": 5}
    assert report["by_element"] == counts, "the n-th sandbox ran n + 3 processes"


def test_on_a_pid_they_shared_it_names_neither_too(tmp_path, monkeypatch):
    trace, named = _capture_of(tmp_path, monkeypatch, "a project's own", 1, shared=True)
    judged, uncovered = listed._verdict_of(tmp_path, monkeypatch, trace, named)
    assert not {"a.bst", "sub/a.bst"} & judged and {"a.bst", "sub/a.bst"} <= set(uncovered)


def test_with_no_log_of_the_rows_nothing_is_said_missing(tmp_path, monkeypatch):
    trace, named = _capture_of(tmp_path, monkeypatch, "a project's own", 1)
    judged, _uncovered = listed._verdict_of(
        tmp_path, monkeypatch, trace, {**named, "invocation_log_path": None}, dict.fromkeys(two.ELEMENTS, "p")
    )
    assert "a.bst" in judged


def test_where_every_row_was_lost_both_are_withheld(tmp_path, monkeypatch):
    """UX-3580: a full disk leaves an empty file."""
    trace, named = _capture_of(tmp_path, monkeypatch, "a project's own", 1)
    with open(named["invocation_log_path"], "w"):
        pass
    judged, uncovered = listed._verdict_of(tmp_path, monkeypatch, trace, named)
    assert judged == {"c.bst"} and "a.bst" in uncovered


def test_under_buildstreams_own_root_each_has_its_name(tmp_path, monkeypatch):
    trace, named = _capture_of(tmp_path, monkeypatch, "BuildStream's", 1)
    judged, _uncovered = listed._verdict_of(tmp_path, monkeypatch, trace, named)
    assert judged == {"a.bst", "sub/a.bst", "c.bst"}


NAMES = ["/".join(parts) for n in (1, 2, 3) for parts in itertools.product(("x", "y"), repeat=n - 1)]
NAMES = [f"{folder}/{leaf}".strip("/") for folder in ("", "x", "y", "x/y", "y/x", "x/x") for leaf in ("a.bst", "b.bst")]


@pytest.mark.parametrize("root", ROOTS)
def test_of_every_two_names_a_tag_is_taken_for_no_other_ones(root):
    named = 0
    for mine, other in itertools.permutations(NAMES, 2):
        listed_names, row = {mine, other}, _row(root, mine, invocation_id=1)
        if tracer._tag_is_a_name(row, listed_names, listed_names):
            assert row["dir_tag"] == mine, (mine, other)
            named += 1
        else:
            [nameless] = tracer._nameless_sandboxes([row], None, listed_names, listed_names, set())
            assert mine in tracer._owners_of(nameless, [], None, listed_names), (mine, other)
        spoken = {**{"1": row["dir_tag"]}, **tracer._shared_tags([row], listed_names)}["1"]
        assert spoken != other, (mine, other)
    assert named, "no tag names anything"


def test_an_unlisted_elements_whole_name_costs_the_listed_one_nothing():
    row = _row("BuildStream's", "b.bst", invocation_id=1)
    assert tracer._nameless_sandboxes([row], None, {"sub/b.bst"}, {"sub/b.bst"}, set()) == []
    assert tracer._nameless_sandboxes([_row("a project's own", "b.bst")], None, {"sub/b.bst"}, {"sub/b.bst"}, set())
