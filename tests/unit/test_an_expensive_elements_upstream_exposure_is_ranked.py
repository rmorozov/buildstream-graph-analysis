"""UX-1578: elements are ranked by own duration x upstream elements that build, and `blast` says the same count.

`wide` takes 10 s on 20 builders' worth of upstream; `long` takes 1,000 s on 5, beside a stack that builds nothing.
Counting upstream alone ranks `wide` first; the cost of a trigger ranks `long`. A trigger is what BuildStream's cache
key covers: a runtime-only dependency is not one, a build dependency's runtime closure is (Codex on #366).
"""

import json
from pathlib import Path

import pytest

from bga.cli import main

MS = 1000


def write_run(root):
    run = root / "run"
    run.mkdir(parents=True)
    wide = [f"w{k:02d}.bst" for k in range(20)]
    deep = [f"d{k}.bst" for k in range(5)]
    builds = dict.fromkeys(wide + deep, (0, 1000, "manual"))
    builds["stack.bst"] = (0, 1_000, "stack")
    builds["wide.bst"] = (1_000, 10_000, "manual")
    builds["long.bst"] = (1_000, 1_000_000, "manual")
    elements = [
        {"uid": uid, "cache_key": None, "element_kind": kind, "requested_target": uid in ("wide.bst", "long.bst")}
        for uid, (_, _, kind) in builds.items()
    ]
    edges = [(uid, "wide.bst") for uid in wide] + [(uid, "long.bst") for uid in [*deep, "stack.bst"]]
    deps = [{"predecessor": p, "successor": s, "dependency_type": "build"} for p, s in edges]
    (run / "graph.json").write_text(json.dumps({"elements": elements, "dependencies": deps}))
    spans = [
        {"task_key": f"{uid}|BUILD|BUILD|0", "ts_us": start * MS, "dur_us": dur * MS, "resources": ["PROCESS"]}
        for uid, (start, dur, _) in builds.items()
    ]
    (run / "trace.json").write_text(json.dumps({"spans": spans}))
    end = max(start + dur for start, dur, _ in builds.values())
    context = {
        "wall_clock": {"start_us": 0, "end_us": end * MS},
        "max_jobs": 32,
        "resource_capacities": {"PROCESS": 32},
    }
    (run / "run-context.json").write_text(json.dumps(context))
    return run


def exposure(run):
    from bga.analyzer import BuildEfficiencyAnalyzer
    from bga.findings import compute_findings

    analyzer = BuildEfficiencyAnalyzer()
    analyzer.load(run)
    result = analyzer.analyze(run)
    (finding,) = [f for f in compute_findings(result) if f["id"] == "upstream-exposure"]
    return finding, result.upstream_exposure


def test_a_long_element_with_few_upstream_outranks_a_short_one_with_many(tmp_path, capsys):
    _finding, rows = exposure(write_run(tmp_path))
    assert [row["element_uid"] for row in rows][:2] == ["long.bst", "wide.bst"], rows
    assert rows[1]["upstream_building"] == 20 and rows[1]["exposure_us"] == 10_000 * MS * 20


def test_a_stack_is_not_a_trigger(tmp_path, capsys):
    _finding, rows = exposure(write_run(tmp_path))
    assert rows[0]["upstream_building"] == 5, rows[0]


def test_the_key_finding_names_the_count_and_the_duration(tmp_path, capsys):
    finding, _rows = exposure(write_run(tmp_path))
    assert finding["title"].startswith("5 upstream elements that build under long.bst"), finding["title"]


def test_blast_prints_what_builds_beneath_the_element(tmp_path, capsys):
    run = write_run(tmp_path)
    assert main(["blast", "long.bst", str(run), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["upstream_building_count"] == 5
    assert main(["blast", "long.bst", str(run)]) == 0
    assert "Built on 5 upstream elements that build" in capsys.readouterr().out


def test_the_pruned_walk_finds_what_ranking_every_element_finds(tmp_path):
    from bga.analyzer import BuildEfficiencyAnalyzer
    from bga.exposure import upstream_building, upstream_exposure
    from bga.graph.edg import compute_element_durations

    for run in (write_run(tmp_path), Path(__file__).resolve().parents[1] / "fixtures" / "macro_micro" / "run"):
        analyzer = BuildEfficiencyAnalyzer()
        analyzer.load(run)
        analyzer.analyze(run)
        kinds = analyzer._element_kind_lookup()
        durations = dict(compute_element_durations(analyzer.normalized_tasks))
        every = sorted(
            ((d * upstream_building(analyzer.graph, uid, kinds), uid) for uid, d in durations.items() if d),
            key=lambda row: (-row[0], row[1]),
        )
        assert [row["exposure_us"] for row in upstream_exposure(analyzer.graph, durations, kinds)] == [
            exposure for exposure, _ in every[:3] if exposure
        ]


def test_a_run_with_no_build_task_ranks_nothing(tmp_path):
    from bga.analyzer import BuildEfficiencyAnalyzer

    run = write_run(tmp_path)
    trace = json.loads((run / "trace.json").read_text())
    for span in trace["spans"]:
        span["task_key"] = span["task_key"].replace("|BUILD|BUILD|", "|PULL|PULL|")
    (run / "trace.json").write_text(json.dumps(trace))
    analyzer = BuildEfficiencyAnalyzer()
    analyzer.load(run)
    assert analyzer.analyze(run).upstream_exposure == []


def test_the_bound_decodes_only_the_elements_that_survive_pruning(monkeypatch):
    from bga.exposure import upstream_exposure
    from bga.graph.edg import ReachabilitySets
    from bga.ingest.models import DependencyEdge, Element, Graph

    uids = [f"e{k:03d}.bst" for k in range(400)]
    graph = Graph(
        elements=[Element(uid=uid, element_kind="manual") for uid in uids],
        dependencies=[DependencyEdge(a, b) for a, b in zip(uids, uids[1:])],
    )
    decoded = []
    original = ReachabilitySets.__getitem__
    monkeypatch.setattr(ReachabilitySets, "__getitem__", lambda self, uid: decoded.append(uid) or original(self, uid))
    rows = upstream_exposure(graph, dict.fromkeys(uids, 1_000_000), dict.fromkeys(uids, "manual"))
    assert [row["element_uid"] for row in rows] == uids[:-4:-1]
    assert sorted(set(decoded)) == sorted(uids[:-4:-1]), len(set(decoded))


def _triggers(edges):
    """`{uid: (exposure rows' trigger count, blast's)}` over manual elements, each measured at 100 s."""
    from bga.blast import answer
    from bga.exposure import upstream_exposure
    from bga.ingest.models import DependencyEdge, Element, Graph

    uids = sorted({uid for edge in edges for uid in edge[:2]})
    graph = Graph(
        elements=[Element(uid=uid, element_kind="manual") for uid in uids],
        dependencies=[DependencyEdge(*edge) for edge in edges],
    )
    rows = upstream_exposure(graph, dict.fromkeys(uids, 100 * MS * MS), dict.fromkeys(uids, "manual"), limit=len(uids))
    ranked = {row["element_uid"]: row["upstream_building"] for row in rows}
    return {uid: (ranked.get(uid, 0), answer(graph, {}, uid, None, None)["upstream_building_count"]) for uid in uids}


@pytest.mark.parametrize(("edge", "triggers"), [("runtime", 0), ("build", 1)])
def test_a_runtime_only_dependency_is_not_a_trigger(edge, triggers):
    assert _triggers([("lib.bst", "app.bst", edge)])["app.bst"] == (triggers, triggers)


def test_a_build_dependencys_runtime_closure_is_a_trigger():
    # BuildStream stages a build dependency's runtime closure, so lib is in top's cache key and not in app's.
    counts = _triggers([("lib.bst", "app.bst", "runtime"), ("app.bst", "top.bst", "build")])
    assert counts == {"app.bst": (0, 0), "lib.bst": (0, 0), "top.bst": (2, 2)}, counts
