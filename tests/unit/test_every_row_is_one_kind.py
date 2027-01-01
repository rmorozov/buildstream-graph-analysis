"""`UX-4651`: every part of the page is drawn in the shapes of `rows.js`: one row, one bar, one fix, one menu.

A part that builds a fold of its own is a second kind of row, and the page had eleven
(styleguide §3v).
"""

import re

import pytest

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome
from tests.viewer_source import VIEWER
from tools.bga_view import _inline_module, _module_order

#: The folds each part still builds by hand; a part redrawn in `js` leaves this table, and none joins it.
_BY_HAND = {
    "part_compare": 0,
    "part_elements": 0,
    "part_first": 3,
    "part_machine": 0,
    "part_time": 0,
    "part_trust": 0,
}

_DRAWN = """(async () => {
  ROWS
  { const said = [];
  const seat = document.querySelector("main section.chapter") ?? document.querySelector("main");
  let made = 0;
  const one = row({ id: "guard-row", question: "Is there one kind of row?", answer: "Yes", grade: "medium",
    menu: [{ label: "Copy it", copy: "bga blast a.bst RUN" }, { label: "Say it", run: () => said.push("ran") }],
    body: () => { made++; return [barList(Array.from({ length: 11 }, (_, i) =>
      ({ label: `e${i}`, segments: [{ from: .25, to: .75, tone: "warn" }], value: `${i} s`, aside: "x" })), { head: ["Element", "took", "why"] }),
      views([["a", "By saving"], ["b", "By time"]], "a", (v) => said.push(v)), key("rest", "waiting"), note("Counted once.")]; } });
  seat.append(one);
  const fold = one.querySelector("details.answer-row"), out = { made: [made], said };
  fold.open = true; await new Promise((go) => setTimeout(go, 50)); out.made.push(made);
  fold.open = false; fold.open = true; await new Promise((go) => setTimeout(go, 50)); out.made.push(made);
  const lines = () => one.querySelectorAll(".bar-lines > li").length;
  out.lines = [lines()]; one.querySelector(".more-lines").click(); out.lines.push(lines(), one.querySelectorAll(".more-lines").length);
  const strip = one.querySelector(".bar-lines .track"), part = strip.firstChild, t = strip.getBoundingClientRect(), p = part.getBoundingClientRect();
  out.bar = [(p.left - t.left) / t.width, p.width / t.width].map((n) => Math.round(n * 100) / 100);
  one.querySelector('[data-view="b"]').click();
  out.pressed = [...one.querySelectorAll(".views button")].map((b) => b.getAttribute("aria-pressed"));
  const menu = one.querySelector(".row-menu"); menu.open = true;
  [...menu.querySelectorAll("button")].at(-1).click();
  menu.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
  out.menu = menu.open; out.copies = menu.querySelector("[data-copy]").getAttribute("data-copy");
  out.grade = [getComputedStyle(one.querySelector(".grade")).clipPath.startsWith("polygon"), one.querySelector(".grade").getAttribute("aria-label")];
  out.wide = document.documentElement.scrollWidth - document.documentElement.clientWidth;
  const lazy = row({ id: "guard-lazy", question: "q", answer: "a", body: () => document.createRange().createContextualFragment("<hr>") });
  seat.append(lazy); fillRows(seat); out.filled = lazy.querySelectorAll("hr").length;
  const later = row({ id: "guard-later", question: "q", answer: "a", body: () => document.createRange().createContextualFragment("<hr>") });
  seat.append(later); fillWhenIdle(seat); await new Promise((go) => setTimeout(go, 300)); out.idle = later.querySelectorAll("hr").length;
  const paper = row({ id: "guard-paper", question: "q", answer: "a", body: () => document.createRange().createContextualFragment("<hr>") });
  seat.append(paper); dispatchEvent(new Event("beforeprint")); out.paper = paper.querySelectorAll("hr").length;
  return out; }
})()"""


def _folds(path):
    return len(re.findall(r'(?:el|make|\w+Element)\("details"', path.read_text(encoding="utf-8")))


def test_no_part_adds_a_fold_of_its_own():
    counted = {path.stem: _folds(path) for path in sorted(VIEWER.glob("part_*.js"))}
    assert _folds(VIEWER / "rows.js") >= 2, "the count of folds stopped working"
    assert counted == _BY_HAND, "a part draws its rows with `row` of `rows.js`; a count that fell is written down here"


def test_rows_read_no_payload():
    """The shapes take what is already worded: a figure worked out here would be a second analysis."""
    text = (VIEWER / "rows.js").read_text(encoding="utf-8")
    assert re.findall(r'from "\./(\w+)\.js"', text) == ["format"]
    assert not re.search(r"\bpayload\b", re.sub(r"//.*|/\*.*?\*/", "", text, flags=re.S))


@pytest.mark.skipif(not find_chrome(), reason=NO_BROWSER)
@pytest.mark.parametrize("width", [1440, 390])
def test_a_row_opens_once_and_its_shapes_say_what_they_were_given(tmp_path, width):
    script = _DRAWN.replace("ROWS", "\n".join(_inline_module(name) for name in _module_order("rows.js")))
    with Browser(find_chrome()) as browser:
        got = browser.measure(pages.export_uri(pages.FIXTURES["golden"], tmp_path), script, width, 900)
    assert got["made"] == [0, 1, 1], "a body is made when its row is opened, and once"
    assert got["lines"] == [8, 11, 0]
    assert got["bar"] == [0.25, 0.5]
    assert got["pressed"] == ["false", "true"]
    assert got["said"] == ["b", "ran"]
    assert got["menu"] is False
    assert got["copies"] == "bga blast a.bst RUN"
    assert got["grade"] == [True, "medium:"], "a grade is a shape and a word, never a colour alone"
    assert got["wide"] == 0
    assert got["filled"] == 1
    assert (got["idle"], got["paper"]) == (1, 1), "the browser's search and paper read a row nobody opened"
