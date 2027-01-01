"""UX-4468, UX-4561: what a build waited for is what the path runs through, a dependency's runtime needs among it.

Of round 360's five elements on a path longer than their build, two had run at the same time with one in the cache between.
"""

import json
import random

import pytest

from bga import edge_whatif
from bga.analyzer import BuildEfficiencyAnalyzer, analyze_run
from bga.correlate import find_restructuring_findings, project_without_edges
from bga.graph.edg import compute_critical_path
from bga.graph.waits import gating_dependencies, what_ran
from bga.ingest.models import DependencyEdge, Element, Graph, RunContext, TaskKey, TaskKind, TaskSpan, Trace
from bga.normalize.timestamps import clamp_task_starts
from bga.replay.scheduler import ReplayScheduler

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


CONTEXT = RunContext(max_jobs=4)


def _tasks(graph, ran):
    spans = [
        (TaskSpan(TaskKey(u, k, k.value), a * 10**6, (b - a) * 10**6), a * 10**6, b * 10**6)
        for u, (k, a, b) in ran.items()
    ]
    return clamp_task_starts(spans, {}, graph)[0]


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


def test_a_runtime_need_behind_pulls_in_turn_is_waited_for():
    edges = [("lib.bst", "tool.bst", "runtime", None), APP]
    ran = {"lib.bst": (PULL, 0, 60), "tool.bst": (PULL, 60, 61), "app.bst": (BUILD, 61, 91)}
    assert ("lib.bst", "app.bst") in _gates(edges, ran)


@pytest.mark.parametrize(
    "half", (("runtime", None), ("build", True), ("build", None)), ids=("runtime", "all", "unrecorded")
)
def test_an_edge_that_is_dropped_takes_the_waits_behind_it_along(half):
    """`bga whatif --drop-edge tool.bst app.bst`: `app` waited for `lib` through `tool` alone."""
    ran = {"lib.bst": (BUILD, 0, 60), "app.bst": (BUILD, 60, 90)}
    graph = _graph([("lib.bst", "tool.bst", *half), APP], ran)
    said = project_without_edges(_tasks(graph, ran), CONTEXT, [("tool.bst", "app.bst")], graph.dependencies)
    assert (said["replayed_baseline_us"], said["projected_us"]) == (90_000_000, 60_000_000)
    scheduler = ReplayScheduler(_tasks(graph, ran), CONTEXT)
    dropped = edge_whatif.project(graph, scheduler, [("tool.bst", "app.bst")])
    assert (dropped["baseline_makespan_us"], dropped["makespan_after_us"]) == (90_000_000, 30_000_000)


def test_a_wait_behind_an_edge_that_stays_is_kept():
    ran = {"lib.bst": (BUILD, 0, 60), "doc.bst": (BUILD, 0, 5), "app.bst": (BUILD, 60, 90)}
    graph = _graph([("lib.bst", "tool.bst", "build", True), APP, ("doc.bst", "app.bst", "build", False)], ran)
    said = project_without_edges(_tasks(graph, ran), CONTEXT, [("doc.bst", "app.bst")], graph.dependencies)
    assert (said["replayed_baseline_us"], said["projected_us"]) == (90_000_000, 90_000_000)


def test_a_wait_that_the_dropped_edge_covered_is_held():
    """`app` waits for `lib` through `mid`, and through its cached `tool` too: without `mid` it still starts after `lib`."""
    ran = {"lib.bst": (BUILD, 0, 60), "mid.bst": (BUILD, 60, 70), "app.bst": (BUILD, 70, 100)}
    edges = [("lib.bst", "tool.bst", "build", True), APP, ("lib.bst", "mid.bst", "build", False)]
    graph = _graph([*edges, ("mid.bst", "app.bst", "build", False)], ran)
    said = project_without_edges(_tasks(graph, ran), CONTEXT, [("mid.bst", "app.bst")], graph.dependencies)
    assert (said["replayed_baseline_us"], said["projected_us"]) == (100_000_000, 90_000_000)
    dropped = edge_whatif.project(graph, ReplayScheduler(_tasks(graph, ran), CONTEXT), [("mid.bst", "app.bst")])
    assert (dropped["baseline_makespan_us"], dropped["makespan_after_us"]) == (100_000_000, 90_000_000)


@pytest.mark.parametrize("ran", ({}, {**TOGETHER, "tool.bst": (BUILD, 60, 70)}), ids=("no trace", "nothing cached"))
def test_with_nothing_cached_every_build_edge_gates(ran):
    edges = [OLD, APP, ("lib.bst", "app.bst", "runtime", None)]
    assert _gates(edges, ran) == [("old.bst", "tool.bst"), ("tool.bst", "app.bst")]


def test_a_cycle_is_left_to_the_path_that_reports_it():
    edges = [OLD, APP, ("tool.bst", "old.bst", "build", False)]
    assert len(_gates(edges, TOGETHER)) == 3


def test_what_a_built_element_behind_the_cached_one_needs_is_waited_for():
    edges = [("low.bst", "mid.bst", "runtime", None), ("mid.bst", "tool.bst", "runtime", None), APP]
    ran = {"mid.bst": (BUILD, 0, 10), "low.bst": (BUILD, 0, 60), "app.bst": (BUILD, 60, 90)}
    assert _gates(edges, ran) == [("low.bst", "app.bst"), ("mid.bst", "app.bst"), ("tool.bst", "app.bst")]


def _analyzer(tmp_path):
    """`app` was built beside `old`, that made its cached `tool`; `top` waited for `lib`, that its cached `kit` needs."""
    edges = [("old.bst", "tool.bst", "build"), ("tool.bst", "app.bst", "build")]
    edges += [("lib.bst", "kit.bst", "runtime"), ("kit.bst", "top.bst", "build")]
    ran = {"old.bst": (0, 60), "app.bst": (0, 90), "lib.bst": (0, 50), "top.bst": (49.9, 100)}
    graph = {
        "elements": [
            {"uid": uid, "cache_key": uid, "requested_target": uid in ("app.bst", "top.bst")}
            for uid in sorted({name for edge in edges for name in edge[:2]})
        ],
        "dependencies": [
            {"predecessor": a, "successor": b, "dependency_type": kind, "also_runtime": kind == "runtime"}
            for a, b, kind in edges
        ],
    }
    spans = [
        {
            "task_key": f"{uid}|BUILD|BUILD|0",
            "ts_us": int(a * 10**6),
            "dur_us": int((b - a) * 10**6),
            "resources": ["PROCESS"],
        }
        for uid, (a, b) in ran.items()
    ]
    context = {"wall_clock": {"start_us": 0, "end_us": 100 * 10**6}, "resource_capacities": {"PROCESS": 4}}
    for name, held in (("graph", graph), ("trace", {"spans": spans}), ("run-context", context)):
        (tmp_path / f"{name}.json").write_text(json.dumps(held))
    analyzer = BuildEfficiencyAnalyzer(tmp_path)
    analyzer.load()
    return analyzer


def test_every_chain_of_the_report_is_the_one_the_build_waited_on(tmp_path):
    analyzer = _analyzer(tmp_path)
    result = analyzer.analyze()
    ready = {task.task_key.element_uid: (task.ready_us, task.start_us) for task in analyzer.normalized_tasks}
    assert (ready["app.bst"], ready["top.bst"]) == ((0, 0), (50 * 10**6, 50 * 10**6))
    assert result.attribution["execution_on_chain_us"] == 100 * 10**6, "the walk back from `top` reaches `lib`"
    assert result.structural["sensitivity"]["critical_path_us"] == 100 * 10**6
    chains = result.structural["bottleneck"]["serial_chains"]
    assert max(chain["wall_share"] for chain in chains) == 1.0, "none is heavier than the longest path"
    odds = {uid: row["probability"] for uid, row in result.signals["criticality_probability"].items()}
    assert odds["old.bst"] == 0 and odds["lib.bst"] == odds["top.bst"] > 0.5


def test_a_second_analysis_of_one_graph_reads_its_own_trace(tmp_path):
    analyzer = _analyzer(tmp_path)
    analyzer.normalize()
    assert ("lib.bst", "top.bst") in {(dep.predecessor, dep.successor) for dep in gating_dependencies(analyzer.graph)}
    analyzer.trace.spans = [span for span in analyzer.trace.spans if span.task_key.element_uid != "lib.bst"]
    analyzer.normalize()
    assert not {dep.predecessor for dep in gating_dependencies(analyzer.graph)} & {"lib.bst"}


BUILT = {"rt.bst": (BUILD, 0, 60), "lib.bst": (BUILD, 0, 10), "app.bst": (BUILD, 60, 90)}


@pytest.mark.parametrize("ran", (BUILT, {}), ids=("a trace", "no trace"))
def test_what_a_built_dependency_runs_with_is_waited_for(ran):
    """UX-4561: `app` builds on `lib`, and `lib` runs with `rt`, which ended last."""
    graph = _graph([("rt.bst", "lib.bst", "runtime", None), ("lib.bst", "app.bst", "build", False)], ran)
    length, path = compute_critical_path(graph, {"rt.bst": 60_000_000, "lib.bst": 10_000_000, "app.bst": 30_000_000})
    assert (length, path) == (90_000_000, ["rt.bst", "app.bst"])
    assert sorted((dep.predecessor, dep.successor) for dep in gating_dependencies(graph)) == [
        ("lib.bst", "app.bst"),
        ("rt.bst", "app.bst"),
    ]


def test_a_chain_of_runtime_needs_is_waited_for_to_its_end():
    edges = [
        ("low.bst", "rt.bst", "runtime", None),
        ("rt.bst", "lib.bst", "runtime", None),
        ("lib.bst", "app.bst", "build", False),
    ]
    gates = _gates(edges, {**BUILT, "low.bst": (BUILD, 0, 50)})
    assert ("low.bst", "app.bst") in gates and ("low.bst", "rt.bst") not in gates


def test_a_built_dependencys_need_that_is_not_recorded_goes_by_the_clock():
    """A capture from before `also_runtime`: `app` waited for `old` where it started after it, not where they ran together."""
    edges = [("old.bst", "lib.bst", "build", None), ("lib.bst", "app.bst", "build", False)]
    ran = {"old.bst": (BUILD, 0, 60), "lib.bst": (BUILD, 60, 70), "app.bst": (BUILD, 70, 90)}
    assert _gates(edges, ran) == [("lib.bst", "app.bst"), ("old.bst", "lib.bst")], "`lib` holds `app` already"


ANALYSIS = {
    "critical_path_detail": [{"element_uid": "rt.bst"}, {"element_uid": "app.bst"}],
    "elements": {"slack": {"rt.bst": 0, "lib.bst": 50_000_000, "app.bst": 0}},
}
UNREAD = {"declared_vs_used": {"unused_candidates": [{"element": "app.bst", "dependency": "lib.bst"}]}}


def test_an_unread_edge_that_holds_the_path_back_through_a_runtime_need_is_named():
    """`lib` is off the path and `rt` is on it: `app` read neither, so without `lib` it starts at once."""
    graph = _graph([("rt.bst", "lib.bst", "runtime", None), ("lib.bst", "app.bst", "build", False)], BUILT)
    (found,) = find_restructuring_findings(ANALYSIS, UNREAD, _tasks(graph, BUILT), CONTEXT, graph.dependencies)
    assert found["edges"] == [["lib.bst", "app.bst"]] and found["projection"]["saving_us"] == 30_000_000


def test_an_edge_off_the_path_that_saves_nothing_is_not_named():
    edges = [
        ("rt.bst", "lib.bst", "runtime", None),
        ("lib.bst", "app.bst", "build", False),
        ("rt.bst", "app.bst", "build", False),
    ]
    graph = _graph(edges, BUILT)
    assert find_restructuring_findings(ANALYSIS, UNREAD, _tasks(graph, BUILT), CONTEXT, graph.dependencies) == []


def test_a_wait_that_another_one_implies_has_no_edge_of_its_own():
    """UX-4671: `lib` runs with a chain of thirty; `app` waits for its last, which waited for the others."""
    chain = [f"r{n}.bst" for n in range(30)]
    edges = [(a, b, "build", False) for a, b in zip(chain, chain[1:])]
    edges += [(uid, "lib.bst", "runtime", None) for uid in chain] + [("lib.bst", "app.bst", "build", False)]
    assert [gate for gate in _gates(edges, {}) if gate[1] == "app.bst"] == [
        ("lib.bst", "app.bst"),
        ("r29.bst", "app.bst"),
    ]


def _closure(pairs):
    before = {}
    for a, b in pairs:
        before.setdefault(b, set()).add(a)

    def reach(uid, seen):
        for one in before.get(uid, ()):
            if one not in seen:
                seen.add(one)
                reach(one, seen)
        return seen

    return {(a, b) for b in before for a in reach(b, set())}


@pytest.mark.parametrize("seed", range(40))
def test_what_is_waited_for_is_the_rule_followed_by_hand(seed):
    """On a graph at random the edges say what `_buildable` does, with one dropped too, and none that is added is implied."""
    rng = random.Random(seed)
    names = [f"e{n:02}.bst" for n in range(14)]
    kinds = (("build", False), ("build", True), ("runtime", None))
    edges = [(a, b, *rng.choice(kinds)) for i, b in enumerate(names) for a in names[:i] if rng.random() < 0.3]
    gone = rng.choice(edges)
    for held in (edges, [edge for edge in edges if edge is not gone]):
        runs_with = _closure([(a, b) for a, b, kind, also in held if kind == "runtime" or also])
        build = {(a, b) for a, b, kind, _also in held if kind == "build"}
        rule = build | {(a, c) for a, b in runs_with for d, c in build if b == d}
        gates = set(_gates(held, {}))
        assert _closure(gates) == _closure(rule)
        for a, b in gates - build:
            assert (a, b) not in _closure(gates - {(a, b)}), "an added edge that another path implies"


def _attributed(tmp_path, spans):
    """A chain of two and one beside it, then the target; `spans` are `(uid, kind, start, finish, status)` in seconds."""
    edges = [("tool.bst", "lib.bst"), ("side.bst", "app.bst"), ("lib.bst", "app.bst"), ("app.bst", "all.bst")]
    needs = [{"predecessor": a, "successor": b, "dependency_type": "build"} for a, b in edges]
    needs.append({"predecessor": "doc.bst", "successor": "all.bst", "dependency_type": "runtime"})
    names = ["tool.bst", "side.bst", "lib.bst", "app.bst", "doc.bst", "all.bst"]
    graph = {"elements": [{"uid": u, "requested_target": u == "all.bst"} for u in names], "dependencies": needs}
    spans = [("all.bst", "FETCH", 0, 0, "SUCCESS"), *spans]
    trace = {
        "phases": [],
        "spans": [
            {"task_key": f"{u}|{k}|{k}|0", "ts_us": a * 10**6, "dur_us": (b - a) * 10**6, "status": s}
            for u, k, a, b, s in spans
        ],
    }
    broke = [uid for uid, _kind, _start, _finish, status in spans if status == "FAILURE"]
    context = {"max_jobs": 4, "build_outcome": {"failed_elements": broke, "failed_count": len(broke)}}
    for name, doc in (("graph", graph), ("trace", trace), ("run-context", context)):
        (tmp_path / f"{name}.json").write_text(json.dumps(doc))
    return analyze_run(tmp_path).attribution


@pytest.mark.parametrize("last", (("app.bst", 30, 31, "FAILURE"), None), ids=("app.bst failed", "stopped before it"))
def test_the_path_of_a_build_that_never_reached_its_target_is_not_idle(tmp_path, last):
    """`UX-4682`: all 21.3 s of a failed build were called idle, because its target had no build to walk back from."""
    spans = [
        ("tool.bst", "BUILD", 0, 10, "SUCCESS"),
        ("side.bst", "BUILD", 0, 5, "SUCCESS"),
        ("lib.bst", "BUILD", 10, 30, "SUCCESS"),
    ]
    spans += [(last[0], "BUILD", *last[1:])] if last else []
    told = _attributed(tmp_path, spans)
    assert (told["execution_on_chain_us"], told["idle_us"]) == ((31 if last else 30) * 10**6, 0)


@pytest.mark.parametrize("kind", ("BUILD", "PULL"))
def test_a_finished_build_is_walked_from_its_target_alone(tmp_path, kind):
    """`doc.bst` ran longest and nothing waited for it."""
    spans = [("tool.bst", "BUILD", 0, 10, "SUCCESS"), ("lib.bst", "BUILD", 10, 30, "SUCCESS")]
    spans += [("app.bst", "BUILD", 30, 31, "SUCCESS"), ("all.bst", kind, 31, 32, "SUCCESS")]
    alone = _attributed(tmp_path, spans)["execution_on_chain_us"]
    assert _attributed(tmp_path, [*spans, ("doc.bst", "BUILD", 0, 60, "SUCCESS")])["execution_on_chain_us"] == alone


def test_a_step_that_the_path_did_not_wait_for_does_not_fill_its_wait(tmp_path):
    """`lib.bst` started 2 s after its need; `side.bst` ran then, and the element that needs it ran later."""
    spans = [("tool.bst", 0, 10), ("side.bst", 0, 12), ("lib.bst", 12, 30)]
    told = _attributed(
        tmp_path, [*((u, "BUILD", a, b, "SUCCESS") for u, a, b in spans), ("app.bst", "BUILD", 30, 31, "FAILURE")]
    )
    assert told["execution_on_chain_us"] == 29 * 10**6
