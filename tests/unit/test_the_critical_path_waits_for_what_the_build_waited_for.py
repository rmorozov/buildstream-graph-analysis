"""UX-4468: a cached element does not join what it was made from to what was built on top of it.

Of round 360's five elements on a path longer than their build, two had run at the same time with one in the cache between.
"""

import pytest

from bga.graph.edg import compute_critical_path
from bga.graph.waits import gating_dependencies, what_ran
from bga.ingest.models import DependencyEdge, Element, Graph, TaskKey, TaskKind, TaskSpan, Trace

BUILD, PULL = TaskKind.BUILD, TaskKind.PULL


def _graph(edges, ran):
    """`edges` are `(from, to, type, also_runtime)`; `ran` is `{uid: (kind, start, finish)}` in seconds."""
    spans = [
        TaskSpan(TaskKey(uid, kind, kind.value), start * 1_000_000, (finish - start) * 1_000_000)
        for uid, (kind, start, finish) in ran.items()
    ]
    names = sorted({uid for edge in edges for uid in edge[:2]})
    return Graph(
        elements=[Element(uid=uid) for uid in names],
        dependencies=[DependencyEdge(a, b, kind, also_runtime=also) for a, b, kind, also in edges],
        ran=what_ran(Trace(spans=spans)),
    )


def _gates(edges, ran):
    return sorted((dep.predecessor, dep.successor) for dep in gating_dependencies(_graph(edges, ran)))


OLD = ("old.bst", "tool.bst", "build", False)
APP = ("tool.bst", "app.bst", "build", False)
TOGETHER = {"old.bst": (BUILD, 0, 60), "app.bst": (BUILD, 0, 90)}


def test_two_that_ran_together_are_not_a_chain():
    graph = _graph([OLD, APP], TOGETHER)
    length, path = compute_critical_path(graph, {"old.bst": 60_000_000, "app.bst": 90_000_000})
    assert length == 90_000_000 and path[-1] == "app.bst" and "old.bst" not in path


@pytest.mark.parametrize("kind", ("runtime", "all"))
@pytest.mark.parametrize("deep", (1, 3))
def test_what_the_cached_element_runs_with_is_waited_for(kind, deep):
    """`_buildable`: each build dependency is cached, and what it needs at run time is too, all the way down."""
    names = ["lib.bst", *(f"t{n}.bst" for n in range(deep)), "app.bst"]
    half = ("runtime", None) if kind == "runtime" else ("build", True)
    edges = [(a, b, *half) for a, b in zip(names, names[1:-1])] + [(names[-2], "app.bst", "build", False)]
    assert ("lib.bst", "app.bst") in _gates(edges, {"lib.bst": (BUILD, 0, 60), "app.bst": (BUILD, 60, 90)})


def test_an_edge_whose_runtime_half_is_not_recorded_goes_by_the_clock():
    edges = [("old.bst", "tool.bst", "build", None), APP]
    assert ("old.bst", "app.bst") not in _gates(edges, TOGETHER)
    assert ("old.bst", "app.bst") in _gates(edges, {**TOGETHER, "app.bst": (BUILD, 60, 90)})


def test_a_pull_waits_for_no_element_and_pulls_in_turn_stay_a_chain():
    at_once = {"old.bst": (PULL, 0, 60), "tool.bst": (PULL, 1, 2), "app.bst": (BUILD, 60, 90)}
    assert _gates([OLD, APP], at_once) == [("tool.bst", "app.bst")]
    in_turn = {**at_once, "tool.bst": (PULL, 60, 61)}
    assert _gates([OLD, APP], in_turn) == [("old.bst", "tool.bst"), ("tool.bst", "app.bst")]
    assert _gates([OLD, APP], {**TOGETHER, "tool.bst": (PULL, 0, 1)}) == [("tool.bst", "app.bst")]


@pytest.mark.parametrize("ran", ({}, {**TOGETHER, "tool.bst": (BUILD, 60, 70)}), ids=("no trace", "nothing cached"))
def test_with_nothing_cached_every_build_edge_gates(ran):
    edges = [OLD, APP, ("lib.bst", "app.bst", "runtime", None)]
    assert _gates(edges, ran) == [("old.bst", "tool.bst"), ("tool.bst", "app.bst")]


def test_a_cycle_is_left_to_the_path_that_reports_it():
    edges = [OLD, APP, ("tool.bst", "old.bst", "build", False)]
    assert len(_gates(edges, TOGETHER)) == 3
