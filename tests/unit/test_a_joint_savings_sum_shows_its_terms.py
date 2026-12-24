"""UX-3420: where the joint-saving finding prints a sum of the alone savings, its terms stand beside it."""

import re

import pytest

from bga.analyzer import BuildEfficiencyAnalyzer
from bga.findings import _joint_sum, compute_findings
from bga.graph.edg import compute_joint_saving
from bga.report import text as report_text
from bga.report.text import _priced_fixes
from tests.fixtures.topologies import _build, _dependency, _element, _span, write_run_dir

S = 1_000_000
UNITS = {"s": 1, "ms": 1000}


def _finding(tmp_path, durations, edges, fetch=()):
    """`(result, joint-saving finding, analyzer)`: each element builds as soon as what it needs is built."""
    spans, done = [], {}
    for uid, seconds in durations.items():
        start = max((done[p] for p, successor in edges if successor == uid), default=0)
        fetch_us = dict(fetch).get(uid, 0) * S
        if fetch_us:
            spans.append(_span(uid, start, fetch_us, kind="FETCH", phase="FETCH", resources=("DOWNLOAD",)))
        spans.append(_span(uid, start + fetch_us, seconds * S))
        done[uid] = start + fetch_us + seconds * S
    consumed = {p for p, _s in edges}
    elements = [dict(_element(uid, requested_target=uid not in consumed), element_kind="cmake") for uid in durations]
    topology = _build(elements, [_dependency(p, s) for p, s in edges], spans, wall_end_us=max(done.values()))
    run = write_run_dir(tmp_path, topology)
    analyzer = BuildEfficiencyAnalyzer()
    analyzer.load(run)
    result = analyzer.analyze(run)
    (finding,) = [f for f in compute_findings(result) if f["id"] == "joint-saving"]
    return result, finding, analyzer


def test_a_sum_below_the_joint_figure_lists_one_term_an_element(tmp_path):
    # Two parallel branches: `b` is worth nothing alone and 6 s once `a` is fixed.
    result, finding, analyzer = _finding(tmp_path, {"a.bst": 10, "b.bst": 6, "c.bst": 2}, [])
    line = finding["detail"][0]
    assert "more than the " in line
    said = re.search(r"more than the ([\d.]+) s alone \((.*?), in the order below\): ", line)
    terms = said[2].split(" + ")
    assert len(terms) == len(finding["elements"])
    assert sum(float(value.split()[0]) / UNITS[value.split()[1]] for value in terms) == pytest.approx(
        float(said[1]), abs=0.05
    )
    order = next(row for row in finding["detail"] if "In this order: " in row).split("In this order: ")[1]
    assert [step.split(" (")[0] for step in order.split(" -> ")] == finding["elements"], "the terms' order"
    assert not [uid for uid in finding["elements"] if uid in line], "a card names an element once"
    durations = dict.fromkeys(finding["elements"], 0)
    for task in analyzer.normalized_tasks:
        durations[task.task_key.element_uid] = task.dur_us
    alone = [compute_joint_saving(analyzer.graph, durations, [uid]) for uid in finding["elements"]]
    assert sum(alone) == result.signals["joint_saving"]["sum_of_individual_us"]


def test_the_terms_add_to_the_printed_sum_where_elements_also_fetch(tmp_path):
    """The terms come from the sum's own durations, which hold the fetch the element table does not."""
    # `a` alone is worth nothing on its builds (10 s beside 12 s) and 3 s with its 5 s fetch.
    _result, finding, _analyzer = _finding(tmp_path, {"a.bst": 10, "b.bst": 12, "c.bst": 2}, [], fetch={"a.bst": 5})
    said = re.search(r"the ([\d.]+) s (?:alone|their individual savings add up to) \((.*?)\)", finding["detail"][0])
    assert said, finding["detail"][0]
    assert sum(float(v) for v in re.findall(r"([\d.]+) s\b", said[2])) == pytest.approx(float(said[1]))


def test_the_tables_first_elements_are_the_top_ones(tmp_path):
    chain = [("a.bst", "b.bst"), ("b.bst", "c.bst")]
    _result, finding, _analyzer = _finding(tmp_path, {"a.bst": 10, "b.bst": 6, "c.bst": 2}, chain)
    assert "is what the top 3 are worth together" in finding["title"]
    assert _priced_fixes(_result, compute_findings(_result))[-1][0] == "the top 3 together"


def test_elements_that_are_not_the_tables_first_are_these(tmp_path):
    # The chain `a -> d -> e -> f` leads the table; `b` enters only once `a` is fixed, on a rival branch.
    durations = {"a.bst": 20, "b.bst": 18, "d.bst": 2, "e.bst": 2, "f.bst": 2}
    edges = [("a.bst", "d.bst"), ("d.bst", "e.bst"), ("e.bst", "f.bst")]
    result, finding, _analyzer = _finding(tmp_path, durations, edges)
    shown = [d["element_uid"] for d in result.signals["critical_path_detail"]]
    assert "b.bst" in finding["elements"] and "b.bst" not in shown, (finding["elements"], shown)
    assert "is what these 3 are worth together" in finding["title"]
    assert _priced_fixes(result, compute_findings(result))[-1][0] == "these 3 together"


def test_terms_whose_rounding_misses_the_sum_take_another_decimal():
    """Two terms of 1.04 s print `1.0 s` each under a sum of `2.1 s`."""
    said, terms = _joint_sum(2_080_000, ["a.bst", "b.bst"], [1_040_000, 1_040_000], False)
    assert (said, terms) == ("2.08 s", " (1.04 s + 1.04 s)")
    assert _joint_sum(2_000_000, ["a.bst", "b.bst"], [1_000_000, 1_000_000], False) == ("2.0 s", " (1.0 s + 1.0 s)")


@pytest.mark.parametrize(
    ("rows", "title", "said"),
    [
        (("a.bst",), "the top 2", "the top 2 together"),
        (("z.bst",), "the top 2", "these 2 together"),
        (("a.bst",), "what these 2 are worth", "these 2 together"),
    ],
    ids=["its-rows", "other-rows", "the-cards-these"],
)
def test_the_priced_row_says_these_under_other_rows(monkeypatch, rows, title, said):
    actions = [{"element_uid": uid, "saving_us": S} for uid in rows]
    monkeypatch.setattr(report_text, "compute_headline", lambda *_: {"top_actions": actions})
    card = {"id": "joint-saving", "title": title, "elements": ["a.bst", "b.bst"]}
    card["evidence"] = {"joint_saving_us": 2 * S}
    assert report_text._priced_fixes(None, [card])[-1] == (said, 2 * S)
