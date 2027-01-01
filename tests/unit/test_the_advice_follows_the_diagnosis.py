"""UX-2920, 2921, 2929, 2931, 2934: a fix's sentence, saving and command are one record, wherever the page draws it."""

import json
import os
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import pytest

from bga import findings, schemas, sweep_curve
from bga.cli import _price_the_pinned
from bga.findings import compute_findings, compute_headline, compute_next_steps, finding_copy_text
from tests.fixtures import topologies
from tests.unit.test_a_capacity_bound_run_is_priced_at_its_builders import S, _analyzed, _full_slots

REPO = Path(__file__).resolve().parents[2]
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def _core_bound(tmp_path, pinned, **recommendation):
    """The full-slots run, its two builders supported by its own measurements, and `pinned` asking for one job."""
    analyzer, result = _analyzed(tmp_path, _full_slots())
    result.run_instance = {"run_dir": str(tmp_path / "run")}
    result.plane2_capacity = {
        "pinned_elements": pinned,
        "cores_busy": 1.9,
        "host_cpu_count": 2,
        "saturated": True,
    }
    result.capacity_recommendation = {
        "builders": 2,
        "native_max_jobs": 1,
        "host_cpu_count": 2,
        "cores_busy": 1.9,
        "binding_constraint": "CPU",
        "recommended_builders": 2,
        "builders_change": 0,
        "constraints": [
            {"name": "graph", "allows": 4, "reason": "knee"},
            {"name": "CPU", "allows": 2, "reason": "drawn"},
        ],
        "pinned_elements": pinned,
        "sweep": [110 * S, 58 * S, 45 * S, 30 * S],
        "caveat": "one capture",
        **recommendation,
    }
    _price_the_pinned(analyzer, result)
    return result


def _built_us(uid):
    return sum(span["dur_us"] for span in _full_slots()[2]["spans"] if span["task_key"].startswith(f"{uid}|"))


def test_a_pinned_elements_step_is_priced_on_the_pinned_element(tmp_path):
    result = _core_bound(tmp_path, ["big.bst"])
    step = next(a for a in compute_headline(result)["top_actions"] if "notparallel" in a.get("step", ""))
    assert "big.bst" in step["step"]
    assert 0 < step["replayed_delta_us"] <= _built_us("big.bst"), step


def test_the_first_action_is_the_one_worth_most(tmp_path):
    result = _core_bound(tmp_path, ["crowd7.bst"])
    actions = compute_headline(result)["top_actions"]
    worths = [a.get("replayed_delta_us", 0) for a in actions]
    assert actions[0].get("element_uid") == "big.bst" and worths == sorted(worths, reverse=True), actions


@pytest.mark.parametrize(("recommended", "saving"), [(2, 30 * S), (3, 60 * S)])
def test_a_builders_step_is_priced_at_the_count_it_names(recommended, saving):
    walls = {"sweep": [100 * S, 70 * S, 40 * S], "builders": 1, "constraints": [{"name": "graph", "allows": 3}]}
    recommendation = {**walls, "binding_constraint": "CPU", "recommended_builders": recommended}
    fixes = findings._capacity_fixes(type("Run", (), {"capacity_recommendation": recommendation, "floors": {}}))
    assert f"Run with {recommended} builders" in fixes[0]["step"] and f"puts {recommended} builders" in fixes[0]["step"]
    assert fixes[0]["replayed_delta_us"] == saving
    assert sweep_curve.replayed_delta_us(walls) == 60 * S


def test_a_run_at_its_supported_count_is_not_told_to_run_with_it(tmp_path):
    result = _core_bound(tmp_path, [])
    headline = compute_headline(result)
    assert "the count this run had" in headline["sentence"] and "measure it" not in headline["sentence"]
    assert all(a.get("element_uid") for a in headline["top_actions"]), headline["top_actions"]


@pytest.mark.parametrize("pinned", [["crowd7.bst"], ["big.bst", "crowd0.bst", "crowd1.bst"]], ids=["element", "pinned"])
def test_the_runbook_opens_on_the_first_action(tmp_path, pinned):
    result = _core_bound(tmp_path, pinned)
    top = compute_headline(result)["top_actions"][0]
    steps = compute_next_steps(result)
    assert (top.get("element_uid") or top["step"]) in steps[0]["reason"], (top, steps[0])
    assert steps[0]["argv"][1] == ("blast" if top.get("element_uid") else "correlate")
    assert not any(step["argv"][1] == "sweep" for step in steps), steps
    assert not any(step["id"] == "shorten-what-the-build-waits-for" for step in steps), steps


def test_a_step_that_says_not_to_raise_capacity_offers_no_sweep(tmp_path):
    result = _core_bound(tmp_path, ["crowd7.bst"])
    result.attribution = {"execution_on_chain_us": 16 * S, "resource_wait_us": 40 * S}
    wait = next(f for f in compute_findings(result) if f["id"] == "wait-category")
    assert "do NOT raise capacity" in wait["step"]["text"]
    assert "sweep" not in wait["step"]["command"] and "correlate" in wait["step"]["command"]


def test_a_command_is_offered_once_with_both_reasons(tmp_path):
    _, result = _analyzed(tmp_path, topologies.linear_chain(n=3, duration_us=10 * S))
    result.run_instance = {"run_dir": str(tmp_path / "run")}
    steps = compute_next_steps(result)
    twice = [argv for argv, count in Counter(tuple(s["argv"]) for s in steps).items() if count > 1]
    assert not twice, twice
    said = steps[0]["reason"]
    assert "longest thing on the critical path" in said and "first thing to fix" in said, steps[0]
    # Two sentences of it took the phone past its wheel budget on CI's fonts.
    assert said.count(steps[0]["argv"][2]) == 1 and len(said) <= 130, said


def test_a_copied_finding_holds_the_cards_step_and_no_key(tmp_path):
    result = _core_bound(tmp_path, ["crowd7.bst"])
    found = compute_findings(result)
    assert sum("command" in f["step"] for f in found) >= 2
    for finding in found:
        text = finding_copy_text(finding, result)
        for part in ("text", "command"):
            assert finding["step"].get(part, "") in text, (finding["id"], text)
        said = [line for line in text.splitlines() if line.strip() not in map(str.strip, finding["detail"])]
        keys = [line for line in said if re.match(r"\s+[a-z0-9]+(_[a-z0-9]+)+ |.* [a-z]+(_[a-z]+)+$", line)]
        assert not keys, (finding["id"], keys)


def _node(script):
    env = dict(os.environ, BGA_DOM_SHIM=str(REPO / "tests/dom_shim.mjs"))
    setup = """const shim = await import(process.env.BGA_DOM_SHIM);
      globalThis._makeNode = shim.makeNode; shim.installDocument();
      const all = (n, p, f = []) => { if (!n) return f; if (p(n)) f.push(n);
        (n.children ?? []).forEach((c) => all(c, p, f)); return f; };
    """
    done = subprocess.run(
        ["node", "--input-type=module", "-e", setup + script],
        capture_output=True,
        text=True,
        cwd=REPO,
        env=env,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@needs_node
def test_a_copied_key_is_named_as_the_card_names_it():
    keys = {key: node.get(schemas.QUANTITY) for key, node in schemas.EVIDENCE_QUANTITIES.items()}
    page = _node(f"""const {{ title, readerLabel }} = await import("./bga/viewer/format.js");
      const keys = {json.dumps(keys)}, values = {json.dumps(list(schemas.READER_VALUES))};
      console.log(JSON.stringify([Object.fromEntries(Object.entries(keys).map(([k, q]) => [k, title(k, q)])),
        Object.fromEntries(values.map((v) => [v, readerLabel(v)]))]));""")
    assert page == [{k: schemas.evidence_label(k, q) for k, q in keys.items()}, schemas.READER_VALUES]


_WHATIF = {
    "total_duration_us": 110 * S,
    "headline": {
        "diagnosis": "capacity_bound",
        "top_actions": [{"step": "Raise"}, {"element_uid": "off.bst"}, {"element_uid": "b.bst"}],
    },
    "optimization_horizon": [
        {"element_uid": "a.bst", "saving_us": 20 * S, "makespan_after_us": 80 * S, "cumulative_saving_us": 20 * S},
        {"element_uid": "b.bst", "saving_us": 10 * S, "makespan_after_us": 70 * S, "cumulative_saving_us": 30 * S},
    ],
}


@needs_node
@pytest.mark.parametrize(
    ("diagnosis", "pick", "projected", "said"),
    [
        ("capacity_bound", "off.bst", {"at_builders": {"builders": 2, "baseline_makespan_us": 100 * S,
         "makespan_after_us": 88 * S, "saving_us": 12 * S}}, "saving 12.0 s"),
        ("capacity_bound", "off.bst", {"at_builders": {"builders": 2, "baseline_makespan_us": 100 * S,
         "makespan_after_us": 101 * S, "saving_us": -S}}, "1.0 s longer"),
        ("chain_bound", "b.bst", None, "the most they can save: 20.0 s"),
    ],
    ids=["replay", "worse", "published"],
)  # fmt: skip
def test_the_what_if_offers_the_ranked_fixes_and_says_the_saving(diagnosis, pick, projected, said):
    payload = {**_WHATIF, "headline": {**_WHATIF["headline"], "diagnosis": diagnosis}}
    out = _node(f"""const {{ renderHorizon }} = await import("./bga/viewer/part_first.js");
      const section = renderHorizon({json.dumps(payload)}, async () => ({{ projected: {json.dumps(projected)} }}));
      const boxes = all(section, (n) => n.attrs["data-whatif-element"]);
      boxes.find((n) => n.attrs["data-whatif-element"] === "{pick}").listeners.change[0]();
      await new Promise((r) => setTimeout(r, 0));
      console.log(JSON.stringify({{ offered: boxes.map((n) => n.attrs["data-whatif-element"]),
        said: all(section, (n) => n.attrs["data-role"] === "whatif-answer")[0].textContent }}));""")
    assert out["offered"] == ["a.bst", "b.bst", "off.bst"], "the plan in its order, then a ranked fix it does not hold"
    assert said in out["said"], out["said"]


@needs_node
def test_the_headline_table_names_each_fix_and_its_worth():
    actions = [
        {"step": "Run with 6 builders", "replayed_delta_us": 60 * S, "finding_id": "capacity-recommendation"},
        {"element_uid": "a.bst", "replayed_delta_us": 5 * S, "finding_id": "slot-saving-ranking"},
        {"element_uid": "b.bst", "saving_us": 4 * S, "finding_id": "time-concentration"},
    ]
    node = schemas.schema(schemas.ANALYZE)["properties"]["headline"]["properties"]["top_actions"]
    rows = _node(f"""const {{ buildTable }} = await import("./bga/viewer/structured.js");
      const node = {json.dumps(node)};
      const {{ table }} = buildTable("top_actions", {json.dumps(actions)}, node, node);
      console.log(JSON.stringify(all(table, (n) => String(n.tagName).toLowerCase() === "tr" && all(n, (c) => String(c.tagName).toLowerCase() === "td").length)
        .map((tr) => ({{ element: tr.attrs["data-element"] ?? null, cells: tr.children.map((td) => td.textContent) }}))));""")
    assert [row["element"] for row in rows] == [None, "a.bst", "b.bst"], rows
    assert "Run with 6 builders" in rows[0]["cells"][0]
    assert [row["cells"][1] for row in rows] == ["60.0 s", "5.0 s", "4.0 s"], rows
    assert not any("none" in cell.lower() for row in rows for cell in row["cells"]), rows


@needs_node
@pytest.mark.parametrize("order", [1, -1])
def test_a_command_stands_in_the_row_of_the_fix_it_runs_and_no_other(tmp_path, order):
    """`UX-4494`: two capacity fixes share one finding, and the first one's command was drawn on both."""
    result = _core_bound(tmp_path, ["big.bst"], recommended_builders=3)
    headline = compute_headline(result)
    steps = compute_next_steps(result, headline)
    fixes = [action for action in headline["top_actions"] if action.get("step")]
    assert len(fixes) == 2 and len({fix["finding_id"] for fix in fixes}) == 1, fixes
    owed = [[" ".join(s["argv"]) for s in steps if fix["step"] in s["reason"]] for fix in fixes][::order]
    assert sorted(map(len, owed)) == [0, 1], steps
    report = {"schema": schemas.ANALYZE, "headline": {**headline, "top_actions": fixes[::order]}, "next_steps": steps}
    rows = _node(f"""const {{ renderDecision }} = await import("./bga/viewer/part_first.js");
      const every = (n) => [n, ...(n.children ?? []).flatMap(every)], attr = (n, name) => n.getAttribute?.(name);
      const list = every(renderDecision({json.dumps(report)}, () => {{}}, {{}})).find((n) => attr(n, "id") === "decision-next");
      console.log(JSON.stringify(every(list).filter((n) => n.tagName === "li" && n.className !== "fix-line").map((li) => [li.textContent,
        every(li).filter((n) => attr(n, "class") === "next-command").map((n) => attr(n, "data-argv"))])));""")
    drawn = [next(argvs for text, argvs in rows if fix["step"] in text) for fix in fixes[::order]]
    assert drawn == owed, rows
    assert sorted(argv for _, argvs in rows for argv in argvs) == sorted(" ".join(s["argv"]) for s in steps), rows
