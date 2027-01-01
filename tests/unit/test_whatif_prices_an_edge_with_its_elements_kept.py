"""UX-3222: where a drop prunes, `whatif` also prints `correlate`'s figure for the same edges."""

import json
import pathlib
import re
import shutil

import pytest

from bga import cli
from bga.correlate import format_correlation
from bga.edge_whatif import figure_line

FIXTURE = pathlib.Path(__file__).resolve().parents[1] / "fixtures/macro_micro"
RUN, PLANE2 = str(FIXTURE / "run"), str(FIXTURE / "plane2.json")
S = 1_000_000
INTO_THE_TARGET = [("core.bst", "app.bst")]
AMONG_LIBRARIES = [("lib-a.bst", "lib-b.bst")]


def _say(capsys, *argv):
    assert cli.main(list(argv)) == 0
    return capsys.readouterr().out


def _restructuring(capsys, run=RUN):
    (found,) = json.loads(_say(capsys, "correlate", run, PLANE2, "--format", "json"))["restructuring"]
    return [tuple(edge) for edge in found["edges"]], found["projection"]["projected_us"]


def _drops(edges):
    return [word for edge in edges for word in ("--drop-edge", *edge)]


def _whatif(capsys, edges, *also, run=RUN):
    argv = ("whatif", run, *also, *_drops(edges))
    projected = json.loads(_say(capsys, *argv, "--format", "json"))["edges"]["projected"]
    return projected, _say(capsys, *argv)


def test_the_two_commands_give_one_figure_for_correlates_edges(capsys):
    edges, correlates = _restructuring(capsys)
    projected, said = _whatif(capsys, edges)
    assert len(projected["pruned"]) == 8 and projected["kept_elements_us"] == correlates == 19_050_000
    assert "  As runtime edges: 43.2 s -> 19.1 s (-55.9%); all 11 elements still built" in said
    spoken = _say(capsys, "correlate", RUN, PLANE2)
    assert (
        "Replaying this run with those edges moved to runtime-depends, every element still built — same durations, "
        "same capacity — "
        "finishes in 19.1 s against 43.2 s: 24.1 s less\n"
    ) in spoken


def test_with_an_element_fixed_the_kept_figure_is_replayed_with_it_fixed(capsys):
    """`core.bst` is fixed, pruned by the drop, and the head of seven dropped edges."""
    edges, _ = _restructuring(capsys)
    projected, said = _whatif(capsys, edges, "--element", "core.bst")
    assert "core.bst" in projected["pruned"] and projected["kept_elements_us"] == 14 * S
    assert re.search(r"As runtime edges with the fixes above: .+? -> 14\.0 s ", said), said


def test_one_pruned_element_is_that_element(capsys):
    projected, said = _whatif(capsys, [("lib-f.bst", "app.bst")])
    assert projected["pruned"] == ["lib-f.bst"] and ", and 1 element is no longer built\n" in said


@pytest.mark.parametrize("edges", [INTO_THE_TARGET, AMONG_LIBRARIES], ids=["into-the-target", "among-libraries"])
def test_a_drop_that_prunes_nothing_prints_no_second_figure(capsys, edges):
    projected, said = _whatif(capsys, edges)
    assert not projected["pruned"] and "kept_elements_us" not in projected
    assert "As runtime edges" not in said and "  Replayed makespan: 43.2 s -> " in said


def _write_run(root, builds, edges, runtime=()):
    run = root / "run"
    run.mkdir()
    elements = [{"uid": uid, "cache_key": None, "requested_target": uid == "t.bst"} for uid in builds]
    deps = [{"predecessor": p, "successor": s, "dependency_type": "build"} for p, s in edges]
    deps += [{"predecessor": p, "successor": s, "dependency_type": "runtime"} for p, s in runtime]
    (run / "graph.json").write_text(json.dumps({"elements": elements, "dependencies": deps}))
    spans = [
        {"task_key": f"{uid}|BUILD|BUILD|0", "ts_us": start * S, "dur_us": dur * S, "resources": ["PROCESS"]}
        for uid, (start, dur) in builds.items()
    ]
    (run / "trace.json").write_text(json.dumps({"spans": spans}))
    context = {"trace_epsilon_us": 1000, "max_jobs": 4, "resource_capacities": {"PROCESS": 4}, "host_cpu_count": 4}
    end = max(start + dur for start, dur in builds.values())
    (run / "run-context.json").write_text(json.dumps({**context, "wall_clock": {"start_us": 0, "end_us": end * S}}))
    return str(run)


def test_a_moved_edge_still_holds_a_consumer_back_through_the_runtime_closure(tmp_path, capsys):
    """`t.bst` builds on `s.bst`, so a `p.bst` it runtime-depends on still holds `t.bst` back: 11 s, not 2."""
    run = _write_run(
        tmp_path, {"p.bst": (0, 10), "s.bst": (10, 1), "t.bst": (11, 1)}, [("p.bst", "s.bst"), ("s.bst", "t.bst")]
    )
    projected, said = _whatif(capsys, [("p.bst", "s.bst")], run=run)
    assert projected["pruned"] == ["p.bst"] and projected["kept_elements_us"] == 11 * S
    assert re.search(r"  As runtime edges: \S+ s -> 11\.0 s ", said), said


def _behind_a_runtime_dependency(root, seconds=25):
    """The fixture with `rt.bst`, a runtime dependency of `core.bst`: every build behind it waits on `rt.bst` too."""
    shutil.copytree(FIXTURE / "run", root / "run")
    shutil.copy(FIXTURE / "plane2.json", root / "plane2.json")
    graph = json.loads((root / "run/graph.json").read_text(encoding="utf-8"))
    graph["elements"].append({"uid": "rt.bst", "cache_key": None, "requested_target": False})
    graph["dependencies"].append({"predecessor": "rt.bst", "successor": "core.bst", "dependency_type": "runtime"})
    (root / "run/graph.json").write_text(json.dumps(graph), encoding="utf-8")
    trace = json.loads((root / "run/trace.json").read_text(encoding="utf-8"))
    span = {"task_key": "rt.bst|BUILD|BUILD|0", "dur_us": seconds * S, "resources": ["PROCESS"]}
    began = min(one["ts_us"] for one in trace["spans"])
    (core,) = (one["ts_us"] + one["dur_us"] for one in trace["spans"] if one["task_key"].startswith("core.bst|BUILD"))
    late = began + seconds * S - core
    for one in trace["spans"]:
        one["ts_us"] += late if one["ts_us"] >= core else 0
    trace["spans"].append({**span, "ts_us": began})
    (root / "run/trace.json").write_text(json.dumps(trace), encoding="utf-8")
    context = json.loads((root / "run/run-context.json").read_text(encoding="utf-8"))
    context["wall_clock"]["end_us"] += late
    (root / "run/run-context.json").write_text(json.dumps(context), encoding="utf-8")
    return str(root / "run")


def test_behind_a_runtime_dependency_the_three_commands_start_from_one_baseline(tmp_path, capsys):
    """Build edges alone replay 43.2 s; with `rt.bst` gating, `correlate`, `whatif` and `analyze` all say 49.1 s."""
    run, plane2 = _behind_a_runtime_dependency(tmp_path), str(tmp_path / "plane2.json")
    edges, correlates = _restructuring(capsys, run)
    block = _say(capsys, "correlate", run, plane2)
    assert "finishes in 25.0 s against 49.1 s: 24.1 s less\n" in block
    projected, said = _whatif(capsys, edges, run=run)
    assert projected["baseline_makespan_us"] == 49_150_000 and projected["kept_elements_us"] == correlates == 25 * S
    assert "  As runtime edges: 49.1 s -> 25.0 s " in said
    assert f"bga whatif {run} --drop-edge " in block
    lead = "worth 24.1 s: as runtime edges, 49.1 s becomes 25.0 s"
    assert lead in _say(capsys, "analyze", run, "--plane2", plane2)
    (found,) = json.loads(_say(capsys, "analyze", run, "--plane2", plane2, "--format", "json"))["restructuring"]
    assert (found["projection"]["replayed_baseline_us"], found["projection"]["projected_us"]) == (49_150_000, 25 * S)


@pytest.mark.parametrize(
    "figure, baseline, line",
    [(19_050_000, 43_200_000, "kept"), (20 * S, 43_200_000, None), (19_050_000, 49_150_000, None)],
    ids=["both-agree", "another-figure", "another-baseline"],
)
def test_no_step_is_printed_for_a_figure_the_command_would_not_print(capsys, figure, baseline, line):
    """The safety net: `correlate` names the `whatif` command only where it prints this figure and baseline."""
    edges, _ = _restructuring(capsys)
    analyzer, _result = cli.analyzed_with_analyzer(
        cli.create_parser().parse_args(["analyze", RUN, "--no-plane2"]), None
    )
    assert figure_line(analyzer.graph, analyzer.replay_scheduler, edges, figure, baseline) == line


def test_a_dropped_runtime_edge_is_not_called_moved_to_runtime_depends(tmp_path, capsys):
    builds = {"a.bst": (0, 10), "p.bst": (0, 1), "s.bst": (0, 1), "t.bst": (10, 1)}
    run = _write_run(tmp_path, builds, [("s.bst", "t.bst"), ("a.bst", "t.bst")], runtime=[("p.bst", "s.bst")])
    projected, said = _whatif(capsys, [("p.bst", "s.bst")], run=run)
    assert projected["pruned"] == ["p.bst"] and "moved to runtime-depends" not in said


def test_an_edge_another_dependency_still_needs_goes_on_gating(tmp_path, capsys):
    """`q.bst` runtime-depends on `p.bst` and `s.bst` builds on both: dropping `p -> s` changes nothing."""
    builds = {"p.bst": (0, 10), "q.bst": (0, 1), "s.bst": (10, 5), "t.bst": (15, 1)}
    edges = [("p.bst", "s.bst"), ("q.bst", "s.bst"), ("s.bst", "t.bst")]
    run = _write_run(tmp_path, builds, edges, runtime=[("p.bst", "q.bst")])
    projected, _said = _whatif(capsys, [("p.bst", "s.bst")], run=run)
    assert projected["makespan_after_us"] == projected["baseline_makespan_us"] == 16 * S


def test_a_replay_that_ends_later_is_not_said_to_change_nothing(capsys):
    projection = {"projected_us": 23 * S, "saving_us": 0, "replayed_baseline_us": 21 * S}
    finding = {"edges": [["a.bst", "b.bst"]], "elements": ["a.bst", "b.bst"], "projection": projection}
    coverage = {"joined_elements": 2, "plane1_elements": 2, "plane2_elements": 2, "plane1_only_with_impact": []}
    text = format_correlation({"restructuring": [finding], "actionable": [], "coverage": coverage, "note": "-"})
    assert "every element still built, finishes 2.0 s later, 23.0 s against 21.0 s — " in text
    assert "changes nothing" not in text


@pytest.mark.parametrize("missed_pull", [False, True])
def test_a_runtime_dependency_is_waited_on_at_its_build_not_its_missed_pull(tmp_path, capsys, missed_pull):
    """`q` 20 s, `p` 1 s, `s` 10 s in a chain; with `q -> p` moved, `s` still waits for `q`'s build: 30 s."""
    spans, at = [], 0
    for uid, took in (("q.bst", 20), ("p.bst", 1), ("s.bst", 10)):
        if missed_pull:
            pull = {"resources": ["DOWNLOAD"], "status": "SKIPPED"}
            spans.append({"task_key": f"{uid}|PULL|PULL|0", "ts_us": at * S, "dur_us": S, **pull})
            at += 1
        spans.append(
            {"task_key": f"{uid}|BUILD|BUILD|0", "ts_us": at * S, "dur_us": took * S, "resources": ["PROCESS"]}
        )
        at += took
    graph = {
        "elements": [{"uid": uid, "requested_target": uid == "s.bst"} for uid in ("q.bst", "p.bst", "s.bst")],
        "dependencies": [
            {"predecessor": p, "successor": s, "dependency_type": "build"}
            for p, s in (("q.bst", "p.bst"), ("p.bst", "s.bst"))
        ],
    }
    context = {
        "trace_epsilon_us": 1000,
        "resource_capacities": {"PROCESS": 3, "DOWNLOAD": 10},
        "wall_clock": {"start_us": 0, "end_us": at * S},
    }
    (tmp_path / "run").mkdir()
    for name, body in (("graph", graph), ("trace", {"spans": spans}), ("run-context", context)):
        (tmp_path / "run" / f"{name}.json").write_text(json.dumps(body), encoding="utf-8")
    plane2 = tmp_path / "plane2.json"
    never = [{"dependency": "q.bst", "element": "p.bst"}]
    plane2.write_text(
        json.dumps({"by_element": {}, "declared_vs_used": {"unused_candidates": never}}), encoding="utf-8"
    )
    assert "finishes in 30.0 s against 31.0 s: 1.0 s less\n" in _say(
        capsys, "correlate", str(tmp_path / "run"), str(plane2)
    )
