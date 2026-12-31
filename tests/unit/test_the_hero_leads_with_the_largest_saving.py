"""`UX-2848`, styleguide §1c: the page's fixes never print a larger saving below a smaller one, and a larger edge is asked beside them.

`h` is the longest element, and `q` beside it holds its saving to 1 s: time order is h, m, d; saving order m, d, h.
"""

import json
import re

import pytest

import tools.bga_view as view
from bga.cli import main
from bga.findings import _top_question
from tests.browser import NO_BROWSER, Browser, find_chrome

S = 1_000_000
BUILDS = {"h.bst": (0, 10), "q.bst": (0, 9), "m.bst": (10, 6), "d.bst": (16, 5), "t.bst": (21, 1)}
CHAIN = [("h.bst", "m.bst"), ("q.bst", "m.bst"), ("m.bst", "d.bst")]
#: The target takes everything through `d`, so dropping `m` from `d` is worth 16 s; or takes each itself, and no edge prunes.
ONE_EDGE = [*CHAIN, ("d.bst", "t.bst")]
EVERY_EDGE = [*ONE_EDGE, ("h.bst", "t.bst"), ("q.bst", "t.bst"), ("m.bst", "t.bst")]

chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)


def _run(root, edges):
    run = root / "run"
    run.mkdir()
    elements = [{"uid": uid, "cache_key": None, "requested_target": uid == "t.bst"} for uid in BUILDS]
    deps = [{"predecessor": p, "successor": s, "dependency_type": "build"} for p, s in edges]
    (run / "graph.json").write_text(json.dumps({"elements": elements, "dependencies": deps}))
    spans = [
        {"task_key": f"{uid}|BUILD|BUILD|0", "ts_us": at * S, "dur_us": dur * S, "resources": ["PROCESS"]}
        for uid, (at, dur) in BUILDS.items()
    ]
    (run / "trace.json").write_text(json.dumps({"spans": spans}))
    context = {
        "trace_epsilon_us": 1000,
        "wall_clock": {"start_us": 0, "end_us": 22 * S},
        "resource_capacities": {"PROCESS": 4},
        "host_cpu_count": 8,
    }
    (run / "run-context.json").write_text(json.dumps(context))
    return run


def _analyze(run, capsys, *fmt):
    assert main(["analyze", str(run), *fmt]) == 0
    return capsys.readouterr().out


def test_the_actions_never_print_a_larger_saving_below_a_smaller(tmp_path, capsys):
    headline = json.loads(_analyze(_run(tmp_path, ONE_EDGE), capsys, "-f", "json"))["headline"]
    rows = [(row["element_uid"], row["saving_us"]) for row in headline["top_actions"]]
    assert rows == [("m.bst", 6 * S), ("d.bst", 5 * S), ("h.bst", 1 * S)]


def test_the_report_lists_them_in_the_same_order(tmp_path, capsys):
    out = _analyze(_run(tmp_path, ONE_EDGE), capsys)
    assert re.findall(r"^    (\w)\.bst .*-> fixing it saves", out, re.M)[:3] == ["m", "d", "h"], out


def test_an_edge_worth_more_than_every_fix_is_asked(tmp_path, capsys):
    run = _run(tmp_path, ONE_EDGE)
    asked = json.loads(_analyze(run, capsys, "-f", "json"))["headline"]["top_question"]
    assert (asked["element_uid"], asked["predecessor"], asked["removed_us"]) == ("d.bst", "m.bst", 16 * S)
    assert "  Worth asking: Does d.bst need m.bst to build?" in _analyze(run, capsys)


def test_no_edge_worth_more_asks_nothing(tmp_path, capsys):
    run = _run(tmp_path, EVERY_EDGE)
    assert "top_question" not in json.loads(_analyze(run, capsys, "-f", "json"))["headline"]
    assert "Worth asking" not in _analyze(run, capsys)


@pytest.mark.parametrize("removed,asks", ((5, False), (6, False), (7, True)))
def test_an_edge_worth_the_same_as_a_fix_is_not_asked(removed, asks):
    edge = {
        "id": "pruning-edge",
        "evidence": {"edges": [{"predecessor": "p", "successor": "s", "removed_us": removed}]},
    }
    assert bool(_top_question([edge], [{"saving_us": 6}, {"saving_us": 2}])) is asks


def test_unpriced_actions_leave_nothing_to_compare_with():
    edge = {"id": "pruning-edge", "evidence": {"edges": [{"predecessor": "p", "successor": "s", "removed_us": 7}]}}
    assert _top_question([edge], [{"element_uid": "a"}]) is None


@needs_browser
@pytest.mark.medium
def test_the_page_asks_beside_the_list(tmp_path):
    page = tmp_path / "page.html"
    view.export(str(_run(tmp_path, ONE_EDGE)), str(page))
    with Browser(chrome) as opened:
        seen = opened.measure(
            page.as_uri(),
            """(() => {
              // `UX-4624`: the plan, with what ranked it in the fold under it.
              const list = document.querySelector("#decision .plan-why ol.actions"), plan = document.querySelector("#decision ol.horizon");
              const asked = document.querySelector('#decision [data-role="top-question"]');
              return { worth: [...list.querySelectorAll('[data-field="saving_us"]')].map((node) => Number(node.dataset.raw)),
                       above: Boolean(asked && plan && asked.compareDocumentPosition(plan) & Node.DOCUMENT_POSITION_FOLLOWING), text: asked?.textContent,
                       link: document.querySelector(asked?.querySelector("a").getAttribute("href")) !== null };
            })()""",
        )
    assert seen["worth"] == sorted(seen["worth"], reverse=True) and len(seen["worth"]) == 3
    assert seen["above"] and seen["link"] and seen["text"].startswith("Does d.bst need m.bst"), seen
