"""UX-3414: a rebuild count is the elements whose cache key moves; a runtime-only consumer is not one."""

import json
import random

from bga.blast import answer
from bga.cli import main
from bga.ingest.models import DependencyEdge, Element, Graph

KINDS = ("manual", "cmake", "stack")


def _graph(uids, edges, kinds=None):
    """`edges` are `(predecessor, successor, how)`: `build`, `runtime`, or `all` (both, BuildStream's default)."""
    return Graph(
        elements=[Element(uid=u, element_kind=(kinds or {}).get(u, "manual")) for u in uids],
        dependencies=[
            DependencyEdge(p, s, "runtime" if how == "runtime" else "build", also_runtime=how == "all")
            for p, s, how in edges
        ],
    )


def _keys(uids, edges, touched):
    """The key model: a key hashes its own source and the keys of its build dependencies and their runtime closure."""
    build = {u: [p for p, s, how in edges if s == u and how != "runtime"] for u in uids}
    runtime = {u: [p for p, s, how in edges if s == u and how != "build"] for u in uids}
    keys = {}
    for uid in uids:  # topological: every predecessor comes first
        scope, stack = set(), list(build[uid])
        while stack:
            dep = stack.pop()
            if dep not in scope:
                scope.add(dep)
                stack.extend(runtime[dep])
        keys[uid] = hash((uid, uid == touched, tuple((d, keys[d]) for d in sorted(scope))))
    return keys


def moved(uids, edges, touched):
    before, after = _keys(uids, edges, None), _keys(uids, edges, touched)
    return {u for u in uids if before[u] != after[u]}


def random_dag(seed, hows=("build", "runtime", "all")):
    rng = random.Random(seed)
    uids = [f"e{i:02d}.bst" for i in range(rng.randint(2, 12))]
    density = rng.choice((0.1, 0.25, 0.5))
    edges = [(p, s, rng.choice(hows)) for j, s in enumerate(uids) for p in uids[:j] if rng.random() < density]
    return uids, edges


def depths(uids, edges, touched):
    """Each rebuilt element's depth: the fewest rebuilt elements on a path to it from the touched one."""
    rebuilt = moved(uids, edges, touched)
    best = {touched: 0}
    for uid in uids:
        for p, s, _how in edges:
            if s == uid and p in best:
                step = best[p] + (uid in rebuilt)
                best[uid] = min(step, best.get(uid, step))
    return {u: best[u] for u in rebuilt}


def test_a_blast_on_random_graphs_is_the_key_models():
    cut = 0
    for seed in range(300):
        uids, edges = random_dag(seed)
        graph = _graph(uids, edges)
        for touched in uids:
            got = answer(graph, {}, touched, None, None)
            want = moved(uids, edges, touched)
            assert set(got["blast_elements"]) == want, (seed, touched, edges)
            tree = got["blast_tree"]
            assert len(tree) == len(want), (seed, touched, edges)
            assert {r["element_uid"]: r["depth"] for r in tree} == depths(uids, edges, touched), (seed, touched, edges)
            cut += len(want) > 1 and any(p == touched and how == "runtime" and s not in want for p, s, how in edges)
    assert cut > 50, "the sweep reached too few graphs where a runtime consumer is left out"


def test_an_element_behind_a_runtime_only_one_is_still_drawn():
    edges = [("engine.bst", "net.bst", "runtime"), ("net.bst", "app.bst", "runtime"), ("app.bst", "all.bst", "all")]
    uids = ["engine.bst", "net.bst", "app.bst", "all.bst"]
    got = answer(_graph(uids, edges, {"all.bst": "stack"}), {}, "engine.bst", None, None)
    assert [(r["element_uid"], r["depth"]) for r in got["blast_tree"]] == [("engine.bst", 0), ("all.bst", 1)]
    assert got["blast_count"] == 2


def test_with_no_runtime_edge_every_element_downstream_rebuilds():
    for seed in range(50):
        uids, edges = random_dag(seed, hows=("build",))
        for touched in uids:
            downstream = {touched}
            for p, s, _how in sorted(edges, key=lambda e: uids.index(e[1])):
                if p in downstream:
                    downstream.add(s)
            got = answer(_graph(uids, edges), {}, touched, None, None)
            assert set(got["blast_elements"]) == downstream, (seed, touched)


# One graph for every published surface. `j.bst:lib.bst` has a runtime-only consumer, a build consumer
# over that runtime edge, `data.bst` is taken at runtime alone, and `lib` and `run` share one repository.
UIDS = ["tool.bst", "data.bst", "j.bst:lib.bst", "run.bst", "over.bst", "all.bst"]
EDGES = [
    ("tool.bst", "j.bst:lib.bst", "build"),
    ("j.bst:lib.bst", "run.bst", "runtime"),
    ("run.bst", "over.bst", "build"),
    ("j.bst:lib.bst", "all.bst", "runtime"),
    ("data.bst", "all.bst", "runtime"),
]
REBUILT = {u: moved(UIDS, EDGES, u) - {u} for u in UIDS}


def _write(run):
    run.mkdir()
    deps = [
        {"predecessor": p, "successor": s, "dependency_type": "runtime" if how == "runtime" else "build"}
        for p, s, how in EDGES
    ]
    spans = [
        {
            "task_key": f"{uid}|BUILD|BUILD|0",
            "ts_us": i * (i + 1) * 500_000,
            "dur_us": (i + 1) * 1_000_000,
            "resources": ["PROCESS"],
            "primary_resource": "PROCESS",
        }
        for i, uid in enumerate(UIDS)
    ]
    repo = {"kind": "git", "identity": "example.org/mono", "declared": "x", "keying": "ref", "staged_at": None}
    documents = {
        "run-context.json": {
            "trace_epsilon_us": 1000,
            "wall_start_us": 0,
            "wall_end_us": 21_000_000,
            "max_jobs": 1,
            "resource_capacities": {"PROCESS": 1},
        },
        "graph.json": {"elements": [{"uid": u} for u in UIDS], "dependencies": deps},
        "trace.json": {"spans": spans, "phases": []},
        "sources.json": {"schema": "sources/v1", "elements": {u: [repo] for u in ("j.bst:lib.bst", "run.bst")}},
    }
    for name, document in documents.items():
        (run / name).write_text(json.dumps(document))


def test_a_junction_rebuilds_what_the_elements_behind_it_re_key():
    got = answer(_graph(UIDS, EDGES), {}, "j.bst", None, None)
    assert got["resolved_as"] == "junction"
    assert set(got["blast_elements"]) == {"j.bst:lib.bst"} | REBUILT["j.bst:lib.bst"]


def test_every_published_rebuild_count_is_the_key_models(tmp_path, capsys):
    assert REBUILT["j.bst:lib.bst"] == {"over.bst"}, "the fixture lost the shape it is here for"
    _write(tmp_path / "run")
    assert main(["analyze", str(tmp_path / "run"), "--diagnostics", "--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    elements = report["elements"]
    counts = {u: len(s) for u, s in REBUILT.items()}
    assert elements["downstream_count"] == counts
    assert {u: row["downstream_count"] for u, row in elements["blast_radius"].items()} == counts
    built = {u: (i + 1) * 1_000_000 for i, u in enumerate(UIDS)}
    assert {u: row["weighted_duration_us"] for u, row in elements["blast_radius"].items()} == {
        u: sum(built[v] for v in s) for u, s in REBUILT.items()
    }
    # Leaf stays scheduling: `data.bst` re-keys nothing and `all.bst` waits on it.
    assert {u for u, row in elements["blast_radius"].items() if row["is_leaf"]} == {"over.bst", "all.bst"}

    [shared] = report["resource_blast"]["rows"]
    want = {"j.bst:lib.bst", "run.bst"} | REBUILT["j.bst:lib.bst"] | REBUILT["run.bst"]
    assert shared["blast_elements"] == sorted(want)

    bumps = {row["prefix"]: row["bump_blast_elements"] for row in report["by_junction"]["rows"]}
    assert bumps["j.bst"] == len({"j.bst:lib.bst"} | REBUILT["j.bst:lib.bst"])
