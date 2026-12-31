"""UX-2923, 2924, 2926, 2928: a severity, a fold and a row follow what they are worth; a duration prints one way."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import networkx as nx
import pytest

from bga import shown
from bga.findings import SEVERITY_HIGH, SEVERITY_INFO, _opportunity_findings, compute_findings
from bga.structural.analyzer import ElementDependencyGraph, StructuralAnalyzer
from tests.unit.test_a_capacity_bound_run_is_priced_at_its_builders import _analyzed, _full_slots
from tests.viewer_source import source

REPO = Path(__file__).resolve().parents[2]
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
MIN = 60_000_000


def _node(body):
    source = "const { makeNode, installDocument } = await import(process.env.BGA_DOM_SHIM); installDocument();\n" + body
    done = subprocess.run(
        ["node", "--input-type=module", "-e", source],
        capture_output=True,
        text=True,
        cwd=REPO,
        timeout=90,
        env=dict(os.environ, BGA_DOM_SHIM=str(REPO / "tests" / "dom_shim.mjs")),
    )
    assert done.returncode == 0, done.stderr[-3000:]
    return json.loads(done.stdout)


# ----------------------------------------------------------------- UX-2923


def _waiting(tmp_path, share):
    _, result = _analyzed(tmp_path, _full_slots())
    waited = int(result.total_duration_us * share)
    result.attribution = {
        "execution_on_chain_us": result.total_duration_us - waited,
        "resource_wait_us": waited,
    }
    return result


@pytest.mark.parametrize("share", [0.0, 0.004, 0.022, 0.049])
def test_a_wait_under_five_percent_is_a_note(tmp_path, share):
    found = _opportunity_findings(_waiting(tmp_path, share), True)
    waits = [f for f in found if f["id"] in ("wait-category", "execution-bound")]
    assert waits and all(f["severity"] == SEVERITY_INFO for f in waits), waits


@pytest.mark.parametrize("share", [0.2, 0.872])
def test_a_large_wait_stays_high(tmp_path, share):
    (wait,) = [f for f in _opportunity_findings(_waiting(tmp_path, share), False) if f["id"] == "wait-category"]
    assert wait["severity"] == SEVERITY_HIGH


@pytest.mark.parametrize(("binding", "severity"), [("graph", SEVERITY_INFO), ("CPU", SEVERITY_HIGH)])
def test_fewer_builders_is_high_only_where_more_of_them_contend(tmp_path, binding, severity):
    _, result = _analyzed(tmp_path, _full_slots())
    result.capacity_recommendation = {
        "builders": 4,
        "native_max_jobs": 1,
        "host_cpu_count": 4,
        "cores_busy": 1.0,
        "binding_constraint": binding,
        "recommended_builders": 2,
        "builders_change": -2,
        "constraints": [{"name": binding, "allows": 2, "reason": "planted"}],
        "pinned_elements": [],
        "caveat": "one capture",
    }
    (row,) = [f for f in compute_findings(result) if f["id"] == "capacity-recommendation"]
    assert row["severity"] == severity and "2 builders" in row["title"], row


# ----------------------------------------------------------------- UX-2924

_CHAIN = """
const { foldPath, renderCriticalPath, liftedCriticalPath } = await import("./tests/viewer.mjs");
const took = __TOOK__;
const rows = took.map((us, i) => ({ element_uid: `e${i}.bst`, duration_us: us, share_of_path: 0.1 }));
const all = (n, pred, out = []) => { if (pred(n)) out.push(n); for (const c of n.children ?? []) all(c, pred, out); return out; };
const text = (n) => (n.children ?? []).length ? (n._text ?? "") + n.children.map(text).join("") : (n._text ?? "");
const strip = all(renderCriticalPath({ critical_path_detail: rows }), (n) => n.className === "path-strip")[0];
const table = liftedCriticalPath({ critical_path_detail: rows }, undefined);
const body = all(table, (n) => n.tagName === "tbody")[0];
console.log(JSON.stringify({
  runs: foldPath(rows),
  drawn: strip.children.filter((c) => !c.hidden).map((c) => c.attrs["data-element"] ?? text(c)),
  listed: body.children.filter((r) => !r.hidden).map((r) => r.attrs["data-fold-rows"] ? text(r) : text(r.children[0])),
}));
"""


def _chain(took):
    return _node(_CHAIN.replace("__TOOK__", json.dumps(took)))


@needs_node
def test_the_fold_keeps_the_longest_and_boxes_the_ones_that_took_no_time():
    # The freedesktop chain's shape: four cached heads, and its second-longest element past the sixth.
    took = [0, 0, 0, 0, 135, 1820, 1, 6, 597, 23, 148, 469, 39]
    out = _chain([us * 1_000_000 for us in took])
    assert out["drawn"] == ["4 took no time", *(f"e{i}.bst" for i in range(4, 13))]
    assert out["listed"][0].startswith("4 took no time (13 elements in all)"), out["listed"]
    assert any(row.startswith("e8.bst") for row in out["listed"]), out["listed"]


@needs_node
def test_a_folded_stretch_keeps_the_chains_order():
    out = _chain([100 if i in (9, 10, 25) else 10 for i in range(30)])
    at = [name for name in out["drawn"] if name.endswith(".bst")]
    assert {"e9.bst", "e10.bst", "e25.bst"} <= set(at), out["drawn"]
    assert at == sorted(at, key=lambda uid: int(uid[1:-4])), out["drawn"]
    hidden = sum(len(run.get("folded", ())) for run in out["runs"])
    assert hidden + len(at) == 30 and all(len(run["folded"]) > 1 for run in out["runs"] if "folded" in run)


@needs_node
def test_a_chain_of_near_equal_elements_folds_too():
    # Every other element is a little longer: picking nine draws the gaps between them, 18 of 22 rows. `UX-4623`: 15 lines hold more.
    out = _chain([10 + (i % 2) for i in range(22)])
    assert len(out["runs"]) <= 15 and len(out["drawn"]) <= 15, out["drawn"]


@needs_node
def test_a_short_chain_does_not_fold():
    out = _chain([0, 0, 0, 5, 5, 5, 5, 5, 5, 5])
    assert out["drawn"] == [f"e{i}.bst" for i in range(10)]


# ----------------------------------------------------------------- UX-2926


def _chains(edges, durations):
    graph = nx.DiGraph(edges)
    analyzer = StructuralAnalyzer(ElementDependencyGraph(G=graph), {}, element_durations=durations)
    return analyzer._find_serial_chains()


def test_one_element_to_split_is_one_row():
    partners = [f"cached{i}.bst" for i in range(6)]
    edges = [(p, "heavy.bst") for p in partners] + [("heavy.bst", "next.bst"), ("next.bst", "last.bst")]
    idle = [("off0.bst", "off1.bst"), ("off1.bst", "off2.bst")]
    rows = _chains([*edges, *idle], {"heavy.bst": 30 * MIN, "last.bst": 2 * MIN})
    assert [row.best_split for row in rows].count("heavy.bst") == 1, rows
    assert rows[0].members == ["heavy.bst", "next.bst", "last.bst"], rows[0]
    assert all(row.weighted_duration_us for row in rows), "a chain that took no time has nothing to split"
    assert [row.rank for row in rows] == list(range(1, len(rows) + 1))


# ----------------------------------------------------------------- UX-2928

_SPELLED = {
    0.4 * 1e6: "400 ms",
    89 * 1e6: "89.0 s",
    59 * MIN: "59.0 min",
    89 * MIN: "1 h 29 min",
    90 * MIN: "1 h 30 min",
    136.5 * MIN: "2 h 17 min",
    204 * MIN: "3 h 24 min",
    240 * MIN: "4 h",
}


@needs_node
def test_a_duration_prints_one_way_in_the_text_and_on_the_page():
    out = _node(f"""
const {{ duration, bar }} = await import("./tests/viewer.mjs");
const text = (n) => (n.children ?? []).length ? (n._text ?? "") + n.children.map(text).join("") : (n._text ?? "");
console.log(JSON.stringify({json.dumps(list(_SPELLED))}.map((us) => [duration(us), text(bar("x", us, us, {{}}))])));
""")
    assert [row[0] for row in out] == list(_SPELLED.values())
    assert [shown.duration(us) for us in _SPELLED] == list(_SPELLED.values())
    assert all(spelled in drawn for spelled, drawn in out), out


@needs_node
def test_the_first_action_says_its_saving_as_the_findings_do():
    text = source("renderDecision")
    # `UX-4655`: the column says "saves at most", and the one speller says how much.
    assert '"saves at most"' in text and "\\u2212${duration(us)}" in text
    assert not [p.name for p in (REPO / "bga" / "viewer").glob("*.js") if "function seconds(" in p.read_text("utf-8")]
