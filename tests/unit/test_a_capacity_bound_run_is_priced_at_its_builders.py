"""UX-2841, UX-2842, UX-2844: where the builders set the wall, savings are replays at them, none under the CPU floor,
and the text names a few rows however wide the graph is."""

import heapq
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from bga import edge_whatif, findings, slot_saving, sweep_curve
from bga.findings import MAX_JOBS_ROWS_SHOWN, _max_jobs_advice_detail, compute_findings, compute_next_steps, diagnose
from bga.report.text import _SWEEP_FIRST_ROWS, _priced_fixes, _sweep_rows_shown
from bga.whatif import CONVENTION, CONVENTION_AT_BUILDERS, render
from tests.fixtures import topologies

S = 1_000_000
ELEMENT_JS = Path(__file__).resolve().parents[2] / "bga/viewer/element.js"


def _full_slots():
    """Two builders, a 20 s chain, and a crowd beside it whose longest build is off the chain."""
    took = {"chain0.bst": 10, "big.bst": 18, "chain1.bst": 10, **{f"crowd{i}.bst": 9 for i in range(8)}}
    slots, finish, spans = [0, 0], {}, []
    for uid, seconds in took.items():
        start = max(heapq.heappop(slots), finish.get("chain0.bst", 0) if uid == "chain1.bst" else 0)
        finish[uid] = start + seconds
        heapq.heappush(slots, finish[uid])
        spans.append(topologies._span(uid, start * S, seconds * S))
    elements = [topologies._element(uid, requested_target=uid != "chain0.bst") for uid in took]
    return topologies._build(
        elements,
        [topologies._dependency("chain0.bst", "chain1.bst")],
        spans,
        wall_end_us=max(slots) * S,
        max_jobs=2,
    )


def _analyzed(tmp_path, topology):
    analyzer = topologies.build_analyzer(tmp_path, topology)
    return analyzer, analyzer.analyze()


@pytest.fixture
def full(tmp_path):
    analyzer, result = _analyzed(tmp_path, _full_slots())
    assert diagnose(result)["diagnosis"] == "capacity_bound"
    return analyzer, result


def _by_hand(tmp_path, uid):
    """The run's replay with `uid`'s span cut in the trace: no code under test in it."""
    run_context, graph, trace = _full_slots()
    for span in trace["spans"]:
        if span["task_key"].startswith(f"{uid}|"):
            span["dur_us"] = 0
    cut, _ = _analyzed(tmp_path / uid, (run_context, graph, trace))
    return cut.replay_scheduler.replay({"PROCESS": 2}).makespan_us


@pytest.mark.parametrize("uid", ["big.bst", "chain0.bst", "crowd3.bst"])
def test_the_what_if_is_the_replay_at_the_runs_builders(full, tmp_path, uid):
    document = edge_whatif.answer(*full, [uid], [])
    at = document["projected"]["at_builders"]
    assert at["builders"] == 2
    assert at["makespan_after_us"] == _by_hand(tmp_path, uid)
    assert at["saving_us"] == at["baseline_makespan_us"] - at["makespan_after_us"] > 0
    text = "\n".join(render(document))
    assert text.index("At this run's 2 builders") < text.index("On the chain alone")
    assert document["convention"] == CONVENTION_AT_BUILDERS


def test_a_chain_bound_run_reads_as_before(tmp_path):
    analyzer, result = _analyzed(tmp_path, topologies.linear_chain(n=3, duration_us=10 * S))
    document = edge_whatif.answer(analyzer, result, ["elem1.bst"], [])
    assert "at_builders" not in document["projected"] and document["convention"] == CONVENTION
    assert "builders" not in render(document)[1]
    assert not any(f["id"] == "slot-saving-ranking" for f in compute_findings(result))


def test_a_run_that_records_no_builders_is_not_priced_at_a_default(tmp_path):
    names = [f"e{i:02}.bst" for i in range(16)]
    spans = [topologies._span(uid, i // 4 * 10 * S, 10 * S) for i, uid in enumerate(names)]
    elements = [topologies._element(uid, requested_target=True) for uid in names]
    run_context, graph, trace = topologies._build(elements, [], spans, wall_end_us=40 * S)
    run_context = {k: v for k, v in run_context.items() if k not in ("max_jobs", "resource_capacities")}
    analyzer, result = _analyzed(tmp_path, (run_context, graph, trace))
    assert diagnose(result)["diagnosis"] == "capacity_bound"
    document = edge_whatif.answer(analyzer, result, ["e00.bst"], [])
    assert "at_builders" not in document["projected"] and document["convention"] == CONVENTION
    assert not any(f["id"] == "slot-saving-ranking" for f in compute_findings(result))


def _worse_when_shorter():
    """Two builders, eight builds: with e0 instant the longest-first replay ends at 21 s, not 20 s."""
    took = [6, 5, 8, 5, 2, 8, 5, 1]
    starts = [0, 0, 6, 5, 10, 12, 14, 19]
    spans = [topologies._span(f"e{i}.bst", starts[i] * S, took[i] * S) for i in range(8)]
    elements = [topologies._element(f"e{i}.bst", requested_target=True) for i in range(8)]
    edges = [topologies._dependency(f"e{a}.bst", f"e{b}.bst") for a, b in ((0, 2), (1, 5), (6, 7))]
    return topologies._build(elements, edges, spans, wall_end_us=20 * S, max_jobs=2)


def _with_a_cache_job(capacities, resource="CACHE"):
    """Two builders, 20 builds of 10 s, then `late.bst`: a 9 s pull on `resource` and its 9 s build."""
    spans = [topologies._span(f"b{i}.bst", i // 2 * 10 * S, 10 * S) for i in range(20)]
    spans.append(topologies._span("late.bst", 91 * S, 9 * S, kind="PULL", phase="PULL", resources=(resource,)))
    spans.append(topologies._span("late.bst", 100 * S, 9 * S))
    elements = [
        topologies._element(uid, requested_target=True) for uid in [f"b{i}.bst" for i in range(20)] + ["late.bst"]
    ]
    return topologies._build(elements, [], spans, wall_end_us=109 * S, max_jobs=2, resource_capacities=capacities)


def test_a_run_short_of_downloads_is_not_said_to_lack_builders(tmp_path):
    spans = []
    for i in range(10):
        spans.append(
            topologies._span(f"d{i}.bst", i * 10 * S, 10 * S, kind="FETCH", phase="FETCH", resources=("DOWNLOAD",))
        )
        spans.append(topologies._span(f"d{i}.bst", (i + 1) * 10 * S, S))
    elements = [topologies._element(f"d{i}.bst", requested_target=True) for i in range(10)]
    capacities = {"PROCESS": 8, "DOWNLOAD": 1}
    topology = topologies._build(elements, [], spans, wall_end_us=101 * S, max_jobs=8, resource_capacities=capacities)
    analyzer, result = _analyzed(tmp_path, topology)
    assert diagnose(result)["diagnosis"] == "capacity_bound"
    text = "\n".join(render(edge_whatif.answer(analyzer, result, ["d0.bst"], [])))
    assert "101.000s -> 101.000s" in text and "On the chain alone: 10.000s" in text, text
    assert "unlimited builders" not in text and "short of builder" not in text, text


def test_every_recorded_resource_is_in_the_replay(tmp_path):
    analyzer, result = _analyzed(tmp_path, _with_a_cache_job({"PROCESS": 2, "CACHE": 1}))
    assert diagnose(result)["diagnosis"] == "capacity_bound"
    priced = edge_whatif.answer(analyzer, result, ["late.bst"], [])["projected"]["at_builders"]
    assert (priced["baseline_makespan_us"], priced["saving_us"]) == (109 * S, 9 * S)


def test_a_replay_that_leaves_a_task_out_is_no_price(tmp_path):
    analyzer, result = _analyzed(tmp_path, _with_a_cache_job({"PROCESS": 2}))
    assert "at_builders" not in edge_whatif.answer(analyzer, result, ["b0.bst"], [])["projected"]
    assert slot_saving.ranking(analyzer.replay_scheduler, analyzer.graph.dependencies, {}) == {}


@pytest.mark.parametrize("resource", ["DOWNLOAD", "UPLOAD", "CACHE"])
@pytest.mark.parametrize("slots", [None, 1])
def test_a_resource_with_no_recorded_slots_is_not_priced_at_a_guess(tmp_path, resource, slots):
    recorded = {"PROCESS": 2, **({resource: slots} if slots else {})}
    analyzer, result = _analyzed(tmp_path, _with_a_cache_job(recorded, resource))
    projected = edge_whatif.answer(analyzer, result, ["late.bst"], [])["projected"]
    assert ("at_builders" in projected) is bool(slots)
    assert bool(slot_saving.ranking(analyzer.replay_scheduler, analyzer.graph.dependencies, {})) is bool(slots)


def test_a_replay_that_ends_later_says_so(tmp_path):
    analyzer, result = _analyzed(tmp_path, _worse_when_shorter())
    assert diagnose(result)["diagnosis"] == "capacity_bound"
    document = edge_whatif.answer(analyzer, result, ["e0.bst"], [])
    assert document["projected"]["at_builders"]["saving_us"] == -1 * S
    assert "20.000s -> 21.000s (1.000s longer" in "\n".join(render(document))
    others = {f"e{i}.bst" for i in range(2, 8)}
    assert slot_saving.ranking(analyzer.replay_scheduler, analyzer.graph.dependencies, {}, skip=others) == {}, (
        "e0 and e1 both end later"
    )


def test_the_ranking_leads_with_the_largest_replayed_saving(full):
    analyzer, result = full
    found = {f["id"]: f for f in compute_findings(result)}
    rows = found["slot-saving-ranking"]["evidence"]["rows"]
    every = {t.task_key.element_uid for t in analyzer.replay_scheduler.tasks}
    saves = {uid: slot_saving.replayed(analyzer.replay_scheduler, [uid])["saving_us"] for uid in every}
    assert rows[0]["element_uid"] == "big.bst" and rows[0]["saving_us"] == max(saves.values())
    assert "blast-radius-ranking" not in found


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_no_other_finding_prices_or_ranks_the_chain(full):
    """The report names one element to shorten first, and the path's figures are not the build's."""
    _, result = full
    by_id = {f["id"]: f for f in compute_findings(result)}
    assert by_id["slot-saving-ranking"]["step"]["text"] == "Shorten big.bst first."
    assert not {"joint-saving", "latent-heavies"} & set(by_id)
    table = by_id["time-concentration"]
    assert "why_none" in table["step"]
    assert "fixing it shortens the path by 2.0 s" in table["detail"][0]
    assert not any("saves" in line or "no room left" in line for line in table["detail"])


def test_the_next_command_is_for_the_element_the_replay_names(full):
    _, result = full
    steps = compute_next_steps(result)
    assert [s["argv"][2] for s in steps if s["argv"][1] == "blast"] == ["big.bst"]
    # UX-2921: no recommendation was measured, so the first action is the sweep, and it opens the commands too.
    assert [s["argv"][1] for s in steps[:2]] == ["sweep", "blast"]
    assert "worth 9.0 s" in steps[1]["reason"]
    result.plane2_coverage = {"by_coverage": {"hook-only": 1}}
    assert "correlate" not in {s["argv"][1] for s in compute_next_steps(result)}, "it has no line for one off the path"


def test_the_teams_units_price_the_replayed_savings(full):
    _, result = full
    priced = _priced_fixes(result, compute_findings(result))
    assert priced[0] == ("big.bst", 9 * S)
    assert priced[-1] == ("the top 3 together", 19 * S)


def test_the_page_does_not_answer_a_full_run_from_the_chains_plan():
    plan = {"optimization_horizon": [{"element_uid": "a", "makespan_after_us": 7}]}
    script = f"""import {{ publishedPrefix }} from {json.dumps(ELEMENT_JS.as_uri())};
      for (const diagnosis of ["chain_bound", "capacity_bound"])
        console.log(publishedPrefix({{...{json.dumps(plan)}, headline: {{diagnosis}}}}, ["a"]));"""
    done = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60)
    assert done.stdout.split() == ["7", "null"], done.stderr


def _recommendation(walls, allows):
    return {"sweep": walls, "builders": 1, "constraints": [{"name": "graph", "allows": allows}]}


@pytest.mark.parametrize(
    ("floor", "delta", "said"),
    [(None, 60 * S, "the replay puts"), (30 * S, 60 * S, "the replay puts"), (70 * S, 30 * S, "cannot take it below")],
    ids=["unmeasured", "idle cores", "on the floor"],
)
def test_no_promise_goes_under_the_cpu_floor(floor, delta, said):
    recommendation = _recommendation([100 * S, 40 * S], 2)
    assert sweep_curve.replayed_delta_us(recommendation, floor) == delta
    assert said in sweep_curve.replayed_clause(recommendation, floor)


def test_the_first_action_passes_the_floor():
    recommendation = {**_recommendation([100 * S, 40 * S], 2), "binding_constraint": "cpu", "recommended_builders": 2}
    result = SimpleNamespace(capacity_recommendation=recommendation, floors={"lb_cpu_us": 70 * S})
    assert "cannot take it below" in findings._capacity_step(result)[1]
    assert findings._capacity_fixes(result)[0]["replayed_delta_us"] == 30 * S


def _advice(count):
    def priced(i):
        return {"cost_us": i * S, "projected_us": 100 * S + i * S, "replayed_baseline_us": 100 * S}

    names = [f"e{i:04}.bst" for i in range(count)]
    return {
        "elements": [
            {"element": n, "max_jobs_change": True, "current_max_jobs": 4, "recommended_max_jobs": 1, "priced": priced(i)}
            for i, n in enumerate(names)
        ],
        "priced_jointly": {"elements": names, **priced(count)},
    }  # fmt: skip


def test_the_max_jobs_lines_do_not_grow_with_the_graph():
    small, large = (_max_jobs_advice_detail(_advice(n)) for n in (300, 2400))
    assert len(small) == len(large) == MAX_JOBS_ROWS_SHOWN + 2
    assert large[0].strip().startswith("e2399.bst")
    assert "and 2,395 more elements" in large[-2] and max(map(len, large)) < 250


@pytest.mark.parametrize("tasks", [300, 2400])
def test_the_sweep_stops_where_the_curve_is_flat(tasks):
    sweeps = [{"capacity": {"PROCESS": n}, "makespan_us": max(3000 // n, 100) * S} for n in range(1, tasks + 1)]
    shown = _sweep_rows_shown(sweeps)
    assert shown[:_SWEEP_FIRST_ROWS] == sweeps[:_SWEEP_FIRST_ROWS] and shown[-1] is sweeps[-1]
    assert len(shown) < 40
    assert _sweep_rows_shown(sweeps[:9]) == sweeps[:9]
