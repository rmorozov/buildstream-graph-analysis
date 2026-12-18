"""UX-1575: slack's density and the mesh claim are counted over the elements this run built, not the ones it restored.

`REBUILD` is a two-element chain a -> b, and b also needs ten cached elements whose restore takes as long as a:
all twelve have zero slack, ten off the path, which is a mesh only of restores.
"""

import json

from bga.cli import main

MS = 1000


def write_run(root, tasks, edges):
    run = root / "run"
    run.mkdir(parents=True)
    elements = [
        {"uid": uid, "cache_key": None, "requested_target": uid == "b.bst"}
        for uid in dict.fromkeys(t[0] for t in tasks)
    ]
    deps = [{"predecessor": p, "successor": s, "dependency_type": "build"} for p, s in edges]
    (run / "graph.json").write_text(json.dumps({"elements": elements, "dependencies": deps}))
    spans = [
        {"task_key": f"{uid}|{kind}|{kind}|0", "ts_us": start * MS, "dur_us": dur * MS, "resources": ["PROCESS"]}
        for uid, kind, start, dur in tasks
    ]
    (run / "trace.json").write_text(json.dumps({"spans": spans}))
    end = max(start + dur for _, _, start, dur in tasks)
    context = {
        "wall_clock": {"start_us": 0, "end_us": end * MS},
        "max_jobs": 16,
        "resource_capacities": {"PROCESS": 16},
    }
    (run / "run-context.json").write_text(json.dumps(context))
    return run


def findings(capsys, run):
    assert main(["analyze", str(run), "--format", "json"]) == 0
    return {f["id"]: f for f in json.loads(capsys.readouterr().out)["findings"]}


REBUILD = [("a.bst", "BUILD", 0, 1000), ("b.bst", "BUILD", 1000, 1000)]
CACHED = [(f"x{k}.bst", "PULL", 0, 1000) for k in range(10)]
REBUILD_EDGES = [("a.bst", "b.bst")] + [(f"x{k}.bst", "b.bst") for k in range(10)]
DIAMOND = [("q.bst", "BUILD", 0, 1000), ("u.bst", "BUILD", 1000, 1000), ("w.bst", "BUILD", 1000, 1000)]
DIAMOND += [("m.bst", "BUILD", 2000, 1000), ("b.bst", "BUILD", 3000, 1000)]
DIAMOND_EDGES = [("q.bst", "u.bst"), ("q.bst", "w.bst"), ("u.bst", "m.bst"), ("w.bst", "m.bst"), ("m.bst", "b.bst")]


def test_restored_elements_do_not_make_a_two_element_rebuild_a_mesh(tmp_path, capsys):
    found = findings(capsys, write_run(tmp_path, REBUILD + CACHED, REBUILD_EDGES))
    assert "mesh-graph" not in found, found["mesh-graph"]
    assert found["chain-graph"]["evidence"] == {"zero_slack_share": 1.0, "zero_slack_off_path": 0}


def test_the_order_names_what_its_number_is(tmp_path, capsys):
    found = findings(
        capsys, write_run(tmp_path, [("a.bst", "BUILD", 0, 2000), ("b.bst", "BUILD", 2000, 1000)], REBUILD_EDGES[:1])
    )
    (order,) = [line for line in found["joint-saving"]["detail"] if "In this order: " in line]
    assert "a.bst (build 1.0 s after it) -> b.bst (build 0 ms after it)" in order, order


def test_built_elements_in_two_chains_still_read_as_two_chains(tmp_path, capsys):
    found = findings(capsys, write_run(tmp_path, DIAMOND, DIAMOND_EDGES))
    assert found["mesh-graph"]["evidence"] == {"zero_slack_share": 1.0, "zero_slack_off_path": 1}


def test_restores_with_slack_do_not_dilute_the_rebuild_set(tmp_path, capsys):
    quick = [(f"x{k}.bst", "PULL", 0, 500) for k in range(10)]
    found = findings(capsys, write_run(tmp_path, REBUILD + quick, REBUILD_EDGES))
    assert found["chain-graph"]["evidence"] == {"zero_slack_share": 1.0, "zero_slack_off_path": 0}


def test_a_run_with_no_build_task_makes_no_zero_slack_claim(tmp_path, capsys):
    cached = [(f"x{k}.bst", "PULL", 0, 1000) for k in range(4)]
    found = findings(capsys, write_run(tmp_path, cached, [("x0.bst", "x1.bst")]))
    assert "mesh-graph" not in found and "chain-graph" not in found, list(found)


def test_the_headline_names_its_population(tmp_path, capsys):
    found = findings(capsys, write_run(tmp_path, REBUILD + CACHED, REBUILD_EDGES))
    assert found["chain-graph"]["title"].startswith("2 of 2 built elements (100.0%) have zero slack"), found
