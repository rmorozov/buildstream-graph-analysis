"""UX-3222: where a drop prunes, `whatif` also prints `correlate`'s figure for the same edges."""

import json
import pathlib

import pytest

from bga import cli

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
    line = "  If those 8 elements must still be built (each edge moved to runtime-depends, not deleted): 19.1 s."
    assert said.splitlines()[said.splitlines().index(line) - 1].startswith("  Replayed makespan: 43.2 s -> 3.1 s")
    spoken = _say(capsys, "correlate", RUN, PLANE2)
    assert (
        "Replaying this run without those edges, every element still built — same durations, same capacity — "
        "finishes in 19.1 s against 43.2 s: 24.1 s less\n"
    ) in spoken


def test_with_an_element_fixed_the_kept_figure_is_replayed_with_it_fixed(capsys):
    """`core.bst` is fixed, pruned by the drop, and the head of seven dropped edges."""
    edges, _ = _restructuring(capsys)
    projected, said = _whatif(capsys, edges, "--element", "core.bst")
    assert "core.bst" in projected["pruned"] and projected["kept_elements_us"] == 14 * S
    assert "(each edge moved to runtime-depends, not deleted): 14.0 s.\n" in said


def test_one_pruned_element_is_that_element(capsys):
    projected, said = _whatif(capsys, [("lib-f.bst", "app.bst")])
    assert projected["pruned"] == ["lib-f.bst"] and "  If that element must still be built (" in said


@pytest.mark.parametrize("edges", [INTO_THE_TARGET, AMONG_LIBRARIES], ids=["into-the-target", "among-libraries"])
def test_a_drop_that_prunes_nothing_prints_no_second_figure(capsys, edges):
    projected, said = _whatif(capsys, edges)
    assert not projected["pruned"] and "kept_elements_us" not in projected
    assert "must still be built" not in said


def _write_run(root, builds, edges):
    run = root / "run"
    run.mkdir()
    elements = [{"uid": uid, "cache_key": None, "requested_target": uid == "t.bst"} for uid in builds]
    deps = [{"predecessor": p, "successor": s, "dependency_type": "build"} for p, s in edges]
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


def test_no_line_where_moving_the_edge_to_runtime_would_show_another_figure(tmp_path, capsys):
    """`t.bst` builds on `s.bst`, so a `p.bst` it runtime-depends on still holds `t.bst` back: 11 s, not 10."""
    run = _write_run(
        tmp_path, {"p.bst": (0, 10), "s.bst": (10, 1), "t.bst": (11, 1)}, [("p.bst", "s.bst"), ("s.bst", "t.bst")]
    )
    projected, said = _whatif(capsys, [("p.bst", "s.bst")], run=run)
    assert projected["pruned"] == ["p.bst"] and "kept_elements_us" not in projected
    assert "must still be built" not in said
