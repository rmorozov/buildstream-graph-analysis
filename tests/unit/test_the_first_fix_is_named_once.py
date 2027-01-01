"""UX-3421: under a larger never-read edges step, the element step says it comes after those edges."""

import json
import pathlib

import pytest

from bga import cli, edge_whatif, findings, next_steps

REPO = pathlib.Path(__file__).resolve().parents[2]
MACRO = REPO / "tests/fixtures/macro_micro/run"
PLANE2 = REPO / "tests/fixtures/macro_micro/plane2.json"
AFTER = "After those edges, core.bst"


def _said(capsys, argv):
    assert cli.main(argv) == 0
    return capsys.readouterr().out


def _next(text):
    """The reason of each printed step."""
    return [line.strip() for line in text.split("\nNext:\n", 1)[1].splitlines() if not line.startswith("    ")]


def _one_edge(tmp_path):
    """The fixture's report with one never-read edge, too cheap to lead."""
    report = json.loads(PLANE2.read_text(encoding="utf-8"))
    declared = report["declared_vs_used"]
    declared["unused_candidates"] = [
        c for c in declared["unused_candidates"] if (c["dependency"], c["element"]) == ("lib-e.bst", "lib-f.bst")
    ]
    assert declared["unused_candidates"], "the fixture's edge is gone"
    path = tmp_path / "plane2.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    return path


def test_under_a_larger_edges_step_the_element_comes_after_it(capsys):
    edges, element, *_ = _next(_said(capsys, ["analyze", str(MACRO), "--plane2", str(PLANE2)]))
    assert "never-read build edges" in edges
    assert element.startswith(f"{AFTER} is the first element to fix: worth up to 12.1 s on the graph as built — "), (
        element
    )


def test_correlate_says_the_same_order(capsys):
    edges, element, *_ = _next(_said(capsys, ["correlate", str(MACRO), str(PLANE2)]))
    assert "edges priced together" in edges
    assert element.startswith(f"{AFTER} heads the ranked rows: what fixing it would save on the graph as built."), (
        element
    )


def test_with_no_larger_edges_step_the_sentences_are_as_they_were(tmp_path, capsys):
    plane2 = str(_one_edge(tmp_path))
    element = _next(_said(capsys, ["analyze", str(MACRO), "--plane2", plane2]))[0]
    assert element.startswith("core.bst is the first thing to fix, worth up to 12.1 s: the longest thing"), element
    ranked = _next(_said(capsys, ["correlate", str(MACRO), plane2]))[0]
    assert ranked.startswith("core.bst heads the ranked rows: what fixing it would save."), ranked


def test_one_edge_is_said_as_one():
    one = findings._first_fix_reason("a.bst", 2_000_000, "", [{"edges": [["b.bst", "a.bst"]]}])
    assert one == "After that edge, a.bst is the first element to fix: worth up to 2.0 s on the graph as built — " + (
        "this is what changing it rebuilds."
    )


@pytest.mark.parametrize(("edges", "them"), [(1, "that edge"), (2, "those edges")])
def test_correlates_element_step_counts_the_edges(monkeypatch, edges, them):
    monkeypatch.setattr(edge_whatif, "figure_line", lambda *a: "kept")
    named = [["b.bst", f"a{at}.bst"] for at in range(edges)]
    joined = {
        "restructuring": [
            {"edges": named, "projection": {"saving_us": 1, "projected_us": 1, "replayed_baseline_us": 2}}
        ],
        "actionable": [{"element": "a0.bst"}],
    }
    steps = next_steps.correlate_steps(joined, "run", {"a0.bst": 1}, graph=object(), scheduler=object())
    (element,) = [step["reason"] for step in steps if "heads the ranked rows" in step["reason"]]
    assert element.startswith(f"After {them}, a0.bst heads the ranked rows"), element


def test_the_joint_order_says_it_comes_after_the_edges_too(tmp_path, capsys):
    said = _said(capsys, ["analyze", str(MACRO), "--plane2", str(PLANE2)])
    assert "-> After the never-read build edges, start with core.bst, then the rest." in said
    assert "-> Start with core.bst" not in said
    plain = _said(capsys, ["analyze", str(MACRO), "--plane2", str(_one_edge(tmp_path))])
    assert "-> Start with core.bst, then the rest." in plain
