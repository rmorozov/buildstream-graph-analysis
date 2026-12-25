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


def write_run(root, builds, edges, cpu=None, physical=2, logical=4, report="native-report.json"):
    """A run under `root/run`, with `root/<report>` when `cpu` is given: `native-report.json` published, `plane2.json` stored."""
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
        (root / report).write_text(json.dumps({"cpu_time": {"per_element": per}}))
    return run


def whatif(capsys, run, edge, fmt="json", also=()):
    drops = [arg for pair in (edge, *also) for arg in ("--drop-edge", *pair)]
    assert main(["whatif", str(run), *drops, "--format", fmt]) == 0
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
    assert "spread over its attempts by duration" in text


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
        "removed_us": 0, "moved_us": 10 * S, "moved_bound_us": None, "moved_bound_measured_us": 3 * S,
        "moved_bound_cores": 2,
        "moved_bound_cores_source": "host_physical_cores", "moved_bound_head": "a.bst",
        "moved_bound_unmeasured": ["b.bst"], "cpu_coverage": {"attributed": 1, "builds": 2, "unresolved_rate": 0.0},
    }  # fmt: skip
    text = "\n".join(_split_lines(projected, 100 * S))
    assert "no CPU rate measured for head b.bst. The measured heads alone fit at most 3.0 s." in text
    assert "bounded by spare CPU" not in text and "maximum" not in text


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


def test_a_stored_snapshot_report_bounds_the_moved_part_as_a_published_one_does(tmp_path, capsys):
    """The store's `plane2.json` sits beside `run/` as `native-report.json` does for a published capture."""
    run = write_run(tmp_path, REORDER, REORDER_EDGES, REORDER_CPU, report="plane2.json")
    assert whatif(capsys, run, ("x.bst", "h.bst"))["moved_bound_us"] == 0


def test_the_snapshot_report_wins_over_a_published_one_beside_it(tmp_path, capsys):
    idle = dict.fromkeys(REORDER_CPU, 0.1)
    run = write_run(tmp_path, REORDER, REORDER_EDGES, REORDER_CPU, report="plane2.json")
    (tmp_path / "native-report.json").write_text(json.dumps({"cpu_time": {"per_element": {
        uid: {"cpu_us": int(seconds * S)} for uid, seconds in idle.items()}}}))  # fmt: skip
    assert whatif(capsys, run, ("x.bst", "h.bst"))["moved_bound_us"] == 0


@pytest.mark.parametrize("report", ["plane2.json", "native-report.json"])
def test_an_oversize_report_is_refused_not_parsed(tmp_path, capsys, monkeypatch, report):
    run = write_run(tmp_path, REORDER, REORDER_EDGES, REORDER_CPU, report=report)
    monkeypatch.setattr("bga.plane2.VIEW_MAX_BYTES", 10)
    projected = whatif(capsys, run, ("x.bst", "h.bst"))
    assert projected["moved_bound_us"] is None and "the viewer parses" in projected["moved_bound_refusal"]
    assert "the viewer parses, so it is not read here" in whatif(capsys, run, ("x.bst", "h.bst"), "text")


# Two 10 s pairs, a 1 s join between and a 1 s target: `x -> h` dropped at each, 42 s -> 22 s, nothing pruned.
SUCCESSIVE = {
    "x1.bst": (0, 10),
    "h1.bst": (10, 10),
    "j1.bst": (20, 1),
    "x2.bst": (21, 10),
    "h2.bst": (31, 10),
    "t.bst": (41, 1),
}
SUCCESSIVE_EDGES = [
    ("x1.bst", "h1.bst"), ("x1.bst", "j1.bst"), ("h1.bst", "j1.bst"), ("j1.bst", "x2.bst"),
    ("j1.bst", "h2.bst"), ("x2.bst", "h2.bst"), ("x2.bst", "t.bst"), ("h2.bst", "t.bst"),
]  # fmt: skip
SUCCESSIVE_CPU = {uid: dur for uid, (_start, dur) in SUCCESSIVE.items()}


def test_successive_reorders_sum_their_windows_rather_than_bounding_the_whole_by_one(tmp_path, capsys):
    """Eight physical cores, one per task: both savings fit, in separate windows."""
    run = write_run(tmp_path, SUCCESSIVE, SUCCESSIVE_EDGES, SUCCESSIVE_CPU, physical=8, logical=8)
    projected = whatif(capsys, run, ("x1.bst", "h1.bst"), also=[("x2.bst", "h2.bst")])
    assert (projected["baseline_makespan_us"], projected["makespan_after_us"]) == (42 * S, 22 * S)
    assert projected["pruned"] == [] and projected["moved_us"] == 20 * S
    assert projected["moved_bound_us"] == 20 * S


# Two chains reordered at once: both heads move into 0-10 s.
PARALLEL = {"x1.bst": (0, 10), "h1.bst": (10, 10), "x2.bst": (0, 10), "h2.bst": (10, 10), "t.bst": (20, 1)}
PARALLEL_EDGES = [
    ("x1.bst", "h1.bst"), ("h1.bst", "t.bst"), ("x1.bst", "t.bst"),
    ("x2.bst", "h2.bst"), ("h2.bst", "t.bst"), ("x2.bst", "t.bst"),
]  # fmt: skip


def test_heads_moving_into_overlapping_windows_are_not_summed(tmp_path, capsys):
    cpu = {uid: dur for uid, (_start, dur) in PARALLEL.items()}
    run = write_run(tmp_path, PARALLEL, PARALLEL_EDGES, cpu, physical=8, logical=8)
    projected = whatif(capsys, run, ("x1.bst", "h1.bst"), also=[("x2.bst", "h2.bst")])
    assert projected["moved_us"] == 10 * S
    assert projected["moved_bound_us"] is None and projected["moved_bound_overlap"] == ["h1.bst", "h2.bst"]
    text = whatif(capsys, run, ("x1.bst", "h1.bst"), "text", also=[("x2.bst", "h2.bst")])
    assert "The moved part is unbounded: heads h1.bst, h2.bst move into overlapping windows." in text


@pytest.mark.parametrize("sizes", [(10, 10), (10, 30)])
def test_an_element_built_twice_has_its_cpu_spread_over_the_attempts_not_repeated(sizes):
    """20 CPU-s over two attempts integrate back to 20 CPU-s, not 20 per attempt."""
    from types import SimpleNamespace

    from bga.edge_whatif import _cpu_rates
    from bga.ingest.models import NormalizedTask, TaskKey, TaskKind

    spans, at = [], 0
    for attempt, dur in enumerate(sizes):
        key = TaskKey("a.bst", TaskKind.BUILD, "BUILD", attempt)
        spans.append(NormalizedTask(task_key=key, ready_us=at, start_us=at, finish_us=at + dur * S))
        at += dur * S
    report = {"cpu_time": {"per_element": {"a.bst": {"cpu_us": 20 * S}}}}
    rate, _coverage = _cpu_rates(spans, SimpleNamespace(elements=[SimpleNamespace(uid="a.bst")]), report)
    integrated = sum(rate(str(t.task_key), t.start_us, t.finish_us) * (t.finish_us - t.start_us) for t in spans)
    assert integrated == pytest.approx(20 * S)


def test_a_cascaded_head_is_summed_over_its_own_displacement_only(tmp_path, capsys):
    """On 2 cores with 1.5-core `x` builds, `h1` fits 5 s beside `x1` and `h2` its own 10 s window, not 15."""
    cpu = {**SUCCESSIVE_CPU, "x1.bst": 15, "x2.bst": 15}
    run = write_run(tmp_path, SUCCESSIVE, SUCCESSIVE_EDGES, cpu, physical=2, logical=2)
    projected = whatif(capsys, run, ("x1.bst", "h1.bst"), also=[("x2.bst", "h2.bst")])
    assert projected["moved_us"] == 20 * S and projected["moved_bound_us"] == 15 * S


def test_one_unmeasured_head_leaves_the_whole_moved_part_unbounded(tmp_path, capsys):
    """Eight cores fit both heads' 20 s; without `h2`'s CPU the 10 s of `h1` is a subtotal, not a bound."""
    cpu = {k: v for k, v in SUCCESSIVE_CPU.items() if k != "h2.bst"}
    run = write_run(tmp_path, SUCCESSIVE, SUCCESSIVE_EDGES, cpu, physical=8, logical=8)
    projected = whatif(capsys, run, ("x1.bst", "h1.bst"), also=[("x2.bst", "h2.bst")])
    assert projected["moved_us"] == 20 * S and projected["moved_bound_unmeasured"] == ["h2.bst"]
    assert projected["moved_bound_us"] is None and projected["moved_bound_measured_us"] == 10 * S
    text = whatif(capsys, run, ("x1.bst", "h1.bst"), "text", also=[("x2.bst", "h2.bst")])
    assert "no CPU rate measured for head h2.bst. The measured heads alone fit at most 10.0 s." in text
    assert "bounded by spare CPU" not in text


def bad_report(tmp_path, capsys, write):
    run = write_run(tmp_path, SUCCESSIVE, SUCCESSIVE_EDGES, physical=8, logical=8)
    write(tmp_path / "plane2.json")
    projected = whatif(capsys, run, ("x1.bst", "h1.bst"))
    assert projected["moved_us"] == 10 * S and projected["moved_bound_us"] is None
    text = whatif(capsys, run, ("x1.bst", "h1.bst"), "text")
    return projected["moved_bound_refusal"], text


def test_a_truncated_plane_2_file_is_refused_and_the_replay_still_returns(tmp_path, capsys):
    refusal, text = bad_report(tmp_path, capsys, lambda path: path.write_text('{"cpu_time": {"per_el'))
    assert refusal.startswith("Plane 2 is not valid JSON") and refusal in text


def test_a_plane_2_file_that_is_not_utf_8_is_refused(tmp_path, capsys):
    refusal, text = bad_report(tmp_path, capsys, lambda path: path.write_bytes(b"\xff\xfe{"))
    assert refusal.startswith("Plane 2 is not valid JSON") and refusal in text


@pytest.mark.parametrize("body", ["[1, 2]", "null", '"text"'])
def test_a_plane_2_file_that_is_not_an_object_is_refused(tmp_path, capsys, body):
    refusal, text = bad_report(tmp_path, capsys, lambda path: path.write_text(body))
    assert "not an object" in refusal and refusal in text


def test_an_unreadable_plane_2_file_is_refused(tmp_path, capsys, monkeypatch):
    import builtins

    real = builtins.open

    def refuse(path, *args, **kwargs):
        if str(path).endswith("plane2.json"):
            raise PermissionError(13, "Permission denied", str(path))
        return real(path, *args, **kwargs)

    def write(path):
        path.write_text("{}")
        monkeypatch.setattr(builtins, "open", refuse)

    refusal, text = bad_report(tmp_path, capsys, write)
    assert refusal == "Plane 2 could not be read: Permission denied" and refusal in text


def test_a_bounded_moved_part_carries_no_subtotal(tmp_path, capsys):
    run = write_run(tmp_path, SUCCESSIVE, SUCCESSIVE_EDGES, SUCCESSIVE_CPU, physical=8, logical=8)
    projected = whatif(capsys, run, ("x1.bst", "h1.bst"), also=[("x2.bst", "h2.bst")])
    assert projected["moved_bound_us"] == 20 * S and projected["moved_bound_measured_us"] is None


def test_overlapping_heads_beside_an_unmeasured_one_leave_no_subtotal(tmp_path, capsys):
    """`h1` and `h2` overlap, so their sum is no subtotal either; `h3` has no CPU. Each head is the longest ready build."""
    heads = dict.fromkeys(("h1.bst", "h2.bst", "h3.bst"), (10, 11))
    builds = {**PARALLEL, "x3.bst": (0, 10), **heads, "t.bst": (21, 1)}
    edges = [*PARALLEL_EDGES, ("x3.bst", "h3.bst"), ("h3.bst", "t.bst"), ("x3.bst", "t.bst")]
    cpu = {uid: dur for uid, (_start, dur) in builds.items() if uid != "h3.bst"}
    run = write_run(tmp_path, builds, edges, cpu, physical=8, logical=8)
    projected = whatif(capsys, run, ("x1.bst", "h1.bst"), also=[("x2.bst", "h2.bst"), ("x3.bst", "h3.bst")])
    assert projected["moved_bound_overlap"] == ["h1.bst", "h2.bst"]
    assert projected["moved_bound_unmeasured"] == ["h3.bst"]
    assert projected["moved_bound_us"] is None and projected["moved_bound_measured_us"] is None


def unusable(tmp_path, capsys, report, **run_kwargs):
    """The replay on `REORDER` beside `report` as its `plane2.json`: its refusal, which must reach the text too."""
    run = write_run(tmp_path, REORDER, REORDER_EDGES, **{"physical": 2, **run_kwargs})
    (tmp_path / "plane2.json").write_text(json.dumps(report))
    projected = whatif(capsys, run, ("x.bst", "h.bst"))
    assert projected["moved_us"] == 10 * S and projected["moved_bound_us"] is None
    assert "cpu_coverage" not in projected and "moved_bound_measured_us" not in projected
    refusal = projected["moved_bound_refusal"]
    assert refusal in whatif(capsys, run, ("x.bst", "h.bst"), "text")
    return refusal


def per_element(**entries):
    return {"cpu_time": {"per_element": {"x.bst": {"cpu_us": 8 * S}, **entries}}}


def test_a_per_element_list_is_refused_not_raised(tmp_path, capsys):
    """The owner's case: `{"cpu_time": {"per_element": ["h.bst"]}}` raised `AttributeError` in `_cpu_rates`."""
    refusal = unusable(tmp_path, capsys, {"cpu_time": {"per_element": ["h.bst"]}})
    assert refusal == "Plane 2 cpu_time.per_element is a list, not an object, so it is not read here"


@pytest.mark.parametrize("cpu_time", [["h.bst"], "h.bst", 7, True])
def test_a_cpu_time_that_is_not_an_object_is_refused(tmp_path, capsys, cpu_time):
    assert unusable(tmp_path, capsys, {"cpu_time": cpu_time}).startswith("Plane 2 cpu_time is a ")


@pytest.mark.parametrize(
    "value",
    ["8", -1, float("nan"), float("inf"), True, [1], {"a": 1}],
    ids=["str", "negative", "nan", "inf", "bool", "list", "dict"],
)
def test_a_per_element_cpu_that_is_not_a_finite_non_negative_number_is_refused(tmp_path, capsys, value):
    refusal = unusable(tmp_path, capsys, per_element(**{"h.bst": {"cpu_us": value}}))
    assert refusal.startswith("Plane 2 cpu_time.per_element['h.bst'].cpu_us is ")


@pytest.mark.parametrize("entry", [5, "h", [1], None, True], ids=["int", "str", "list", "null", "bool"])
def test_a_per_element_entry_that_is_not_an_object_is_refused(tmp_path, capsys, entry):
    refusal = unusable(tmp_path, capsys, per_element(**{"h.bst": entry}))
    assert refusal.startswith("Plane 2 cpu_time.per_element['h.bst'] is a ")


def test_an_entry_without_cpu_is_unmeasured_not_refused(tmp_path, capsys):
    """A missing `cpu_us` is a build Plane 2 saw no CPU for, which the bound already names."""
    run = write_run(tmp_path, REORDER, REORDER_EDGES, physical=2)
    (tmp_path / "plane2.json").write_text(json.dumps(per_element(**{"h.bst": {}})))
    projected = whatif(capsys, run, ("x.bst", "h.bst"))
    assert "moved_bound_refusal" not in projected and projected["moved_bound_unmeasured"] == ["h.bst"]


@pytest.mark.parametrize("junk", [False, True], ids=["element", "bucket-key"])
def test_a_cpu_too_large_for_a_float_is_refused_not_raised(tmp_path, capsys, junk):
    """`10**400` is a JSON integer; dividing it by a wall raised `OverflowError` in `_cpu_rates`."""
    entry = {"zzz": {"cpu_us": 10**400}} if junk else {"o1.bst": {"cpu_us": 10**400}}
    refusal = unusable(tmp_path, capsys, per_element(**entry), physical=8, logical=8)
    assert "more than" in refusal and len(refusal) < 200


@pytest.mark.parametrize("junk", [False, True], ids=["element", "bucket-key"])
def test_a_cpu_no_host_could_run_at_is_refused_not_a_bound_of_nothing(tmp_path, capsys, junk):
    """`o1.bst` at 10**15 CPU-us on a 10 s build closed every spare core: bound 0 against a true 10 s."""
    entry = {"zzz": {"cpu_us": 10**15}} if junk else {"o1.bst": {"cpu_us": 10**15}}
    refusal = unusable(tmp_path, capsys, per_element(**entry), physical=8, logical=8)
    assert ("outside the graph" if junk else "gives o1.bst ") in refusal and "can hold" in refusal


def test_a_cpu_at_the_wall_times_the_logical_cores_is_kept_and_one_over_is_not(tmp_path, capsys):
    """`o1.bst` builds for 10 s on 4 logical cores: 40 CPU-s is full, 40 CPU-s and a microsecond is not."""
    run = write_run(tmp_path, REORDER, REORDER_EDGES, physical=2)
    (tmp_path / "plane2.json").write_text(json.dumps(per_element(**{"o1.bst": {"cpu_us": 40 * S}})))
    assert "moved_bound_refusal" not in whatif(capsys, run, ("x.bst", "h.bst"))
    (tmp_path / "over").mkdir()
    refusal = unusable(tmp_path / "over", capsys, per_element(**{"o1.bst": {"cpu_us": 40 * S + 1}}))
    assert "gives o1.bst " in refusal and "can hold" in refusal


BUCKET = {"buildstream-build": {"cpu_us": 7 * S}}


def test_the_unresolved_bucket_may_hold_the_run_wall_times_the_logical_cores_and_no_more(tmp_path, capsys):
    """The 21 s run on 4 logical cores holds 84 CPU-s; `buildstream-build` is 7 of them."""
    run = write_run(tmp_path, REORDER, REORDER_EDGES, physical=2)
    (tmp_path / "plane2.json").write_text(json.dumps(per_element(**BUCKET, zzz={"cpu_us": 77 * S})))
    assert "moved_bound_refusal" not in whatif(capsys, run, ("x.bst", "h.bst"))
    (tmp_path / "over").mkdir()
    refusal = unusable(tmp_path / "over", capsys, per_element(**BUCKET, zzz={"cpu_us": 77 * S + 1}))
    assert "outside the graph" in refusal


def test_a_float_beside_an_integer_too_large_for_one_is_refused_not_raised(tmp_path, capsys):
    refusal = unusable(tmp_path, capsys, per_element(zzz={"cpu_us": 10**400}, yyy={"cpu_us": 1.5}))
    assert refusal == "Plane 2 holds a number too large to be a CPU time"


@pytest.mark.parametrize("sentence", [5, ["a"], {"a": 1}], ids=["int", "list", "dict"])
def test_a_plane_2_refusal_that_is_not_a_sentence_is_read_as_one(tmp_path, capsys, sentence):
    refusal = unusable(tmp_path, capsys, {"plane2_refusal": sentence})
    assert refusal == str(sentence)


def test_a_core_count_that_is_not_a_positive_number_leaves_the_bound_open(tmp_path, capsys):
    refusal = unusable(tmp_path, capsys, per_element(), physical=-2)
    assert refusal == "the recorded core count -2 is not a positive number"


@pytest.mark.parametrize("cores", [True, "8"])
def test_a_core_count_that_is_no_number_is_refused_where_the_run_is_read(tmp_path, capsys, cores):
    """`UX-3411`: the whole run is refused, not the bound alone."""
    run = write_run(tmp_path, REORDER, REORDER_EDGES, physical=cores)
    assert main(["whatif", str(run), "--drop-edge", "x.bst", "h.bst"]) == 2
    assert f"host_physical_cores must be a number, not {json.dumps(cores)}" in capsys.readouterr().err


def test_the_unresolved_bucket_is_checked_against_the_builds_it_is_spread_over(tmp_path, capsys):
    """Only `o2.bst`'s 10 s is unattributed: on 4 logical cores it holds 40 CPU-s, and 50 read as rate 5.0, bound 0."""
    owned = {uid: {"cpu_us": REORDER_CPU[uid] * S} for uid in ("x.bst", "o1.bst", "h.bst", "t.bst")}
    run = write_run(tmp_path, REORDER, REORDER_EDGES, physical=2)
    (tmp_path / "plane2.json").write_text(json.dumps(per_element(**owned, zzz={"cpu_us": 40 * S})))
    assert "moved_bound_refusal" not in whatif(capsys, run, ("x.bst", "h.bst"))
    (tmp_path / "over").mkdir()
    refusal = unusable(tmp_path / "over", capsys, per_element(**owned, zzz={"cpu_us": 40 * S + 1}))
    assert "builds with no entry of their own" in refusal, refusal
