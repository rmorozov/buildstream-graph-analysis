"""UX-1398: an edge what-if splits work removed from work moved, and caps the moved part by spare physical cores.

`REORDER` drops `x -> h`: nothing is pruned, `h` moves into 0-10 s beside `x`, `o1` and `o2`, whose
rates sum to 2.5 cores (`o2` at the unresolved bucket's 0.7). On 2 physical cores that leaves no room.
"""

import json

import pytest

from bga.cli import main

S = 1_000_000
REORDER = {"x.bst": (0, 10), "o1.bst": (0, 10), "o2.bst": (0, 10), "h.bst": (10, 10), "t.bst": (20, 1)}
REORDER_EDGES = [("x.bst", "h.bst"), ("h.bst", "t.bst"), ("x.bst", "t.bst"), ("o1.bst", "t.bst"), ("o2.bst", "t.bst")]
# Seconds of CPU per element; `o2.bst` is unattributed and the bucket holds its 7 s.
REORDER_CPU = {"x.bst": 8, "o1.bst": 10, "h.bst": 10, "t.bst": 1, "buildstream-build": 7}
PRUNE = {"a.bst": (0, 2), "p.bst": (0, 5), "d.bst": (5, 5), "t.bst": (10, 1)}
PRUNE_EDGES = [("a.bst", "t.bst"), ("p.bst", "d.bst"), ("d.bst", "t.bst")]


def write_run(root, builds, edges, cpu=None, physical=2, logical=4):
    """A run under `root/run`, with `root/native-report.json` when `cpu` is given."""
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
    end = max(start + dur for start, dur in builds.values())
    context = {
        "trace_epsilon_us": 1000,
        "wall_clock": {"start_us": 0, "end_us": end * S},
        "max_jobs": 4,
        "resource_capacities": {"PROCESS": 4},
        "host_cpu_count": logical,
        **({"host_physical_cores": physical} if physical else {}),
    }
    (run / "run-context.json").write_text(json.dumps(context))
    if cpu is not None:
        per = {uid: {"cpu_us": seconds * S} for uid, seconds in cpu.items()}
        (root / "native-report.json").write_text(json.dumps({"cpu_time": {"per_element": per}}))
    return run


def whatif(capsys, run, edge, fmt="json"):
    assert main(["whatif", str(run), "--drop-edge", *edge, "--format", fmt]) == 0
    out = capsys.readouterr().out
    return json.loads(out)["edges"]["projected"] if fmt == "json" else out


def test_a_pruning_drop_reads_removed_work_and_nothing_moved(tmp_path, capsys):
    projected = whatif(capsys, write_run(tmp_path, PRUNE, PRUNE_EDGES, {"a.bst": 2}), ("d.bst", "t.bst"))
    assert projected["pruned"] == ["d.bst", "p.bst"]
    assert (projected["removed_us"], projected["moved_us"]) == (8 * S, 0)
    assert projected["saving_us"] == projected["removed_us"] + projected["moved_us"]


def test_a_reorder_into_a_saturated_window_is_bounded_at_nothing(tmp_path, capsys):
    """Replayed, `h` moving saves 10 s; 2.5 cores of others on 2 physical leave it none."""
    projected = whatif(capsys, write_run(tmp_path, REORDER, REORDER_EDGES, REORDER_CPU), ("x.bst", "h.bst"))
    assert projected["pruned"] == [] and projected["removed_us"] == 0
    assert projected["moved_us"] == 10 * S
    assert projected["moved_bound_us"] == 0
    assert (projected["moved_bound_cores"], projected["moved_bound_cores_source"]) == (2, "host_physical_cores")
    assert projected["cpu_coverage"]["unresolved_rate"] == pytest.approx(0.7)


def test_a_reorder_onto_idle_cores_keeps_the_whole_replayed_saving(tmp_path, capsys):
    run = write_run(tmp_path, REORDER, REORDER_EDGES, REORDER_CPU, physical=8, logical=8)
    projected = whatif(capsys, run, ("x.bst", "h.bst"))
    assert projected["moved_bound_us"] == projected["moved_us"] == 10 * S


def test_without_plane_2_the_moved_part_is_unbounded(tmp_path, capsys):
    run = write_run(tmp_path, REORDER, REORDER_EDGES)
    projected = whatif(capsys, run, ("x.bst", "h.bst"))
    assert projected["moved_us"] == 10 * S and projected["moved_bound_us"] is None
    assert "The moved part is unbounded by host capacity: no Plane 2 report beside this run." in whatif(
        capsys, run, ("x.bst", "h.bst"), "text"
    )


def test_the_text_names_both_parts_and_the_physical_cores(tmp_path, capsys):
    text = whatif(capsys, write_run(tmp_path, REORDER, REORDER_EDGES, REORDER_CPU), ("x.bst", "h.bst"), "text")
    assert "Work removed (pruned elements): 0 ms; work moved alongside: 10.0 s (-47.6%) replayed" in text
    assert "at most 0 ms on 2 physical cores, head h.bst" in text
    assert "CPU attributed for 4 of 5 builds, the rest at the unresolved bucket's 0.70 cores" in text
    assert "an SMT sibling as a full CPU" in text


def test_logical_cores_are_labelled_when_physical_are_unknown(tmp_path, capsys):
    run = write_run(tmp_path, REORDER, REORDER_EDGES, REORDER_CPU, physical=None)
    assert "on 4 logical cores (physical unknown)" in whatif(capsys, run, ("x.bst", "h.bst"), "text")


def test_without_a_core_count_the_moved_part_is_unbounded(tmp_path, capsys):
    run = write_run(tmp_path, REORDER, REORDER_EDGES, REORDER_CPU, physical=None, logical=None)
    assert whatif(capsys, run, ("x.bst", "h.bst"))["moved_bound_us"] is None
    text = whatif(capsys, run, ("x.bst", "h.bst"), "text")
    assert "The moved part is unbounded by host capacity: no core count recorded." in text


@pytest.mark.parametrize(
    "cpu",
    [
        pytest.param({**REORDER_CPU, "h.bst": 0}, id="head-cpu-zero"),
        pytest.param({k: v for k, v in REORDER_CPU.items() if k not in ("h.bst", "buildstream-build")}, id="no-bucket"),
    ],
)
def test_a_head_with_no_measured_cpu_rate_has_no_bound(tmp_path, capsys, cpu):
    """A zero-rate head is never capped by `headroom_us`; claiming "at most" the whole saving would be no bound."""
    run = write_run(tmp_path, REORDER, REORDER_EDGES, cpu)
    projected = whatif(capsys, run, ("x.bst", "h.bst"))
    assert projected["moved_us"] == 10 * S
    assert projected["moved_bound_us"] is None and projected["moved_bound_unmeasured"] == ["h.bst"]
    text = whatif(capsys, run, ("x.bst", "h.bst"), "text")
    assert "The moved part is unbounded: no CPU rate measured for head h.bst." in text
    assert "bounded by spare CPU" not in text


def test_an_unmeasured_head_beside_a_measured_one_is_named_not_priced():
    from bga.edge_whatif import _split_lines

    projected = {
        "removed_us": 0, "moved_us": 10 * S, "moved_bound_us": 3 * S, "moved_bound_cores": 2,
        "moved_bound_cores_source": "host_physical_cores", "moved_bound_head": "a.bst",
        "moved_bound_unmeasured": ["b.bst"], "cpu_coverage": {"attributed": 1, "builds": 2, "unresolved_rate": 0.0},
    }  # fmt: skip
    text = "\n".join(_split_lines(projected, 100 * S))
    assert "at most 3.0 s" in text and "Bound unknown for head b.bst: no CPU rate measured." in text


SPARE_PLENTY = [(0, 10 * S, 0.8), (0, 10 * S, 1.0), (0, 10 * S, 0.7)]


def test_headroom_never_credits_more_than_the_head_rate():
    from bga.floors.cpu import headroom_us

    assert headroom_us(8, 1.0, 0, 3 * S, SPARE_PLENTY) == 3 * S
    assert headroom_us(3, 1.0, 0, 3 * S, SPARE_PLENTY) == 0.5 * 3 * S


def test_the_removed_only_replay_is_a_function(tmp_path):
    """UX-1401 prices candidate edges by the work they remove alone."""
    from bga.analyzer import BuildEfficiencyAnalyzer
    from bga.edge_whatif import _gated, gating_pairs, removed_only

    run = write_run(tmp_path, PRUNE, PRUNE_EDGES)
    analyzer = BuildEfficiencyAnalyzer()
    analyzer.load(run)
    analyzer.analyze(run)
    graph, scheduler = analyzer.graph, analyzer.replay_scheduler
    gated = _gated(scheduler.tasks, gating_pairs(graph.dependencies), set())
    assert removed_only(gated, scheduler.run_context, frozenset({"d.bst", "p.bst"})).makespan_us == 3 * S
