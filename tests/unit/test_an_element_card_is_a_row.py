"""UX-4486, UX-4488, UX-4489: an element's card opens as one row, a block of figures folds under its answer, and the rail lists a cell's fold by its row's name.

Styleguide §3n, §3h."""

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
HOST_CPU = REPO / "tests/fixtures/host_cpu/run"
pytestmark = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)

_READ = r"""
(async () => {
  const frames = async (n) => { for (let i = 0; i < n; i += 1) await new Promise((d) => requestAnimationFrame(d)); };
  await frames(10);
  for (const b of document.querySelectorAll('section.chapter[data-open="false"] [data-chapter-open]')) b.click();
  await frames(20);
  const cards = [...document.querySelectorAll("section.chapter > section[data-element]")];
  const rows = cards.map((s) => { const d = s.querySelector(":scope > details.element-row");
    return { uid: s.dataset.element, open: d?.open ?? null, name: d?.querySelector("summary h3")?.textContent,
      took: d?.querySelector("summary .took")?.textContent, inside: d?.querySelectorAll("summary a, summary button").length,
      drawn: s.querySelector('dd[data-field="duration_us"]')?.textContent ?? "", height: s.getBoundingClientRect().height }; });
  const all = (text) => [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === text).click();
  const last = cards.at(-1);
  location.hash = `#${last.id}`;
  await frames(20);
  const linked = last.querySelector("details.element-row").open;
  cards[1].querySelector("[data-focus-element]").click();
  await frames(5);
  const focused = cards[1].querySelector("details.element-row").open;
  const drawn = [...document.querySelectorAll('#elements table[data-table="elements"] > tbody > tr[data-element]')];
  const named = drawn.length > 5 && drawn.every((tr) => tr.getBoundingClientRect().height > 0);
  document.querySelector("[data-focus-element][aria-pressed=true]").click();
  all("Open everything");
  await frames(20);
  const expanded = cards.every((s) => s.querySelector("details.element-row").open);
  all("Shut everything");
  await frames(20);
  const collapsed = cards.every((s) => !s.querySelector("details.element-row").open);
  const rest = [...document.querySelectorAll("details.rest")].map((d) => ({ key: d.closest("[data-section]").dataset.section, open: d.open,
    // `UX-4626`: a fold in a fold stands under that one's own line.
    above: d.parentElement.tagName === "DETAILS" || [...d.parentElement.children].slice(0, [...d.parentElement.children].indexOf(d)).some((n) => /section-(answer|lead)|exhibit|whatif-answer|path-strip|map-table|reach-said|lanes|trust|^plan$|^actions$/.test(n.className)
      && n.textContent.trim().length > 20), pairs: d.querySelectorAll(":scope > dl > dt").length, said: d.querySelector("summary").textContent }));
  const loose = [...document.querySelectorAll('section.chapter:not([data-chapter="decide"]) > section[data-section]')].filter((s) => !s.dataset.element
    && [...s.children].some((n) => /section-(answer|lead)|exhibit/.test(n.className))
    && [...s.children].some((n) => n.tagName === "DL" && [...n.children].filter((k) => k.tagName === "DT").length > 4)).map((s) => s.dataset.section);
  __TABLES__
  await frames(5);
  // `UX-4654`: the search's answers for the words the folds of a cell are named with.
  const jump = document.getElementById("jump"), entries = [];
  for (const word of new Set([...document.querySelectorAll("details.map[id] > summary")].flatMap((n) => n.textContent.toLowerCase().match(/[a-z]{3,}/g) ?? []))) {
    jump.value = word;
    jump.dispatchEvent(new Event("input", { bubbles: true }));
    for (const b of document.querySelectorAll('.jump-hits button[data-jump]')) {
      const row = document.getElementById(b.dataset.jump)?.closest("td")?.parentElement;
      if (document.getElementById(b.dataset.jump)?.matches("details.map") && !entries.some((one) => one.key === b.dataset.jump)) entries.push({ key: b.dataset.jump,
        name: b.textContent, cell: Boolean(row), timed: /_us$/.test(row?.querySelector("td").dataset.column ?? "") });
    }
  }
  const folded = [...document.querySelectorAll("section[data-section] td:first-child")].filter((td) => /_us$/.test(td.dataset.column ?? "")
    && td.parentElement.querySelector("details.map")).length;
  return { rows, linked, focused, named, expanded, collapsed, rest, loose, entries, folded };
})()
""".replace("__TABLES__", pages.EVERY_TABLE_JS)


@pytest.fixture(scope="module")
def got(tmp_path_factory):
    uri = pages.export_uri(HOST_CPU, tmp_path_factory.mktemp("cards"))
    with Browser(chrome) as browser:
        yield {width: browser.measure(uri, _READ, width, height) for width, height in ((1440, 900), (390, 844))}


@pytest.mark.parametrize("width", [1440, 390])
class TestAnElementCardIsARow:
    def test_it_lands_shut_with_its_name_and_what_it_took(self, got, width):
        rows = got[width]["rows"]
        assert len(rows) > 5
        for row in rows:
            assert row["open"] is False and row["name"] == row["uid"] and row["inside"] == 0, row
            assert row["took"] and row["took"] in row["drawn"], row
            assert row["height"] < 130, row

    def test_a_link_and_focus_open_it_and_focus_keeps_every_name(self, got, width):
        assert got[width]["linked"] and got[width]["focused"] and got[width]["named"]

    def test_expand_all_and_collapse_all_reach_it(self, got, width):
        assert got[width]["expanded"] and got[width]["collapsed"]

    def test_a_block_of_figures_folds_under_what_it_says(self, got, width):
        rest = got[width]["rest"]
        # A block with an answer is a row of its own (`test_a_chapter_is_questions_and_answers.py`); these are what is left.
        # `UX-4658`: the parts drawn in rows hold none.
        assert len(rest) >= 2, rest
        for fold in rest:
            assert fold["open"] is False and fold["above"], fold
            if fold["said"].startswith("All "):
                noun = "claims" if fold["key"] == "provenance" else "figures"
                assert fold["said"].endswith(f" {noun}") and (
                    noun == "claims" or fold["said"] == f"All {fold['pairs']} figures"
                ), fold
        assert got[width]["loose"] == []

    def test_the_search_lists_a_cell_s_fold_only_by_its_row_s_name(self, got, width):
        entries = got[width]["entries"]
        assert got[width]["folded"] > 0, "no row of a time holds a fold here"
        # `UX-4622`: the tables with folds in their cells are parts of a question now; `_FOLDS` holds the naming.
        assert entries and not [entry for entry in entries if entry["timed"]], entries
        names = [entry["name"] for entry in entries if entry["cell"]]
        assert len(names) == len(set(names)), names


_FOLDS = r"""
const { installDocument } = await import(process.env.BGA_DOM_SHIM);
installDocument();
const { el } = await import(process.env.BGA_REPO + "/bga/viewer/format.js");
const { jumpTargets, nameFolds } = await import(process.env.BGA_REPO + "/bga/viewer/nav.js");
const fold = (name) => el("details", { class: "map" }, el("summary", {}, name));
const row = (column, first, name) => el("tr", {}, el("td", { "data-column": column }, first), el("td", {}, fold(name)));
const said = (...rows) => {
  const section = el("section", { "data-section": "s", id: "s" }, fold("Own"), fold("Second"), el("table", {}, el("tr", {}, el("th", {}, "Level")), ...rows));
  nameFolds(section);
  return jumpTargets(el("main", {}, section), {}).map((one) => one.text).slice(1);
};
const inside = () => el("tr", {}, el("td", { "data-column": "elements" }, fold("Elements")));
process.stdout.write(JSON.stringify([said(row("level", "3", "Elements"), row("level", "4", "Elements")),
  said(inside(), inside()), said(row("start_offset_us", "9 s", "Building"))]));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_two_folds_of_one_name_with_no_row_name_are_left_out_of_the_search():
    env = dict(os.environ, BGA_REPO=str(REPO), BGA_DOM_SHIM=str(REPO / "tests/dom_shim.mjs"))
    done = subprocess.run(
        ["node", "--input-type=module", "-e", _FOLDS], capture_output=True, text=True, env=env, timeout=60
    )
    assert done.returncode == 0, done.stderr
    own = ["Own", "Second"]
    assert json.loads(done.stdout) == [[*own, "Elements · Level 3", "Elements · Level 4"], own, own]


_GRAVEST = r"""
const { installDocument } = await import(process.env.BGA_DOM_SHIM);
installDocument();
const { el } = await import(process.env.BGA_REPO + "/bga/viewer/format.js");
const { ensureElementSection } = await import(process.env.BGA_REPO + "/bga/viewer/element.js");
const said = (...grades) => ensureElementSection({ critical_path_detail: [{ element_uid: "a.bst", duration_us: 1 }],
  element_join: [{ element: "a.bst", recommendations: grades.map((severity, at) => ({ id: `r${at}`, severity, text: `${severity} ${at}` })) }],
}, el("main", {}), "a.bst").querySelector("summary").querySelector(".why").textContent;
process.stdout.write(JSON.stringify([said("info", "medium", "high", "high"), said("info", "medium"), said("info", "info")]));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_a_row_says_the_gravest_advice_its_card_has():
    env = dict(os.environ, BGA_REPO=str(REPO), BGA_DOM_SHIM=str(REPO / "tests/dom_shim.mjs"))
    done = subprocess.run(
        ["node", "--input-type=module", "-e", _GRAVEST], capture_output=True, text=True, env=env, timeout=60
    )
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == ["High 2", "Medium 1", ""]  # `UX-4620`: a note stands out of nothing


_LINKED = r"""
const { installDocument } = await import(process.env.BGA_DOM_SHIM);
installDocument();
const { el } = await import(process.env.BGA_REPO + "/bga/viewer/format.js");
const { applyView, captureView } = await import(process.env.BGA_REPO + "/bga/viewer/viewstate.js");
const root = el("main", {});
for (const [key, tag] of [["element", "section"], ["finding", "article"], ["rest", "section"]]) {
  for (const n of [1, 2]) root.append(el(tag, { id: `${key}-${n}` }, el("details", { "data-fold": key })));
}
const folds = [...root.querySelectorAll("details")];
for (const at of [1, 2, 5]) folds[at].open = true;
const view = captureView(root);
for (const fold of folds) fold.open = false;
applyView(root, view);
process.stdout.write(JSON.stringify(folds.map((fold) => Boolean(fold.open))));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_a_link_opens_the_rows_that_were_open_and_no_other():
    """One name for every row opened all of them on Back and from a pasted link."""
    env = dict(os.environ, BGA_REPO=str(REPO), BGA_DOM_SHIM=str(REPO / "tests/dom_shim.mjs"))
    done = subprocess.run(
        ["node", "--input-type=module", "-e", _LINKED], capture_output=True, text=True, env=env, timeout=60
    )
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == [False, True, True, False, False, True]


_SAVINGS = r"""
(async () => {
  for (let i = 0; i < 10; i += 1) await new Promise((d) => requestAnimationFrame(d));
  const said = (css) => [...document.querySelectorAll(css)].map((n) => n.textContent.trim()).filter(Boolean);
  [...document.querySelectorAll("#horizon input[type=checkbox]")].findLast((box) => box.checked).click();
  document.querySelector("[data-chapter-open=elements]").click();
  return { path: said('#table-critical_path_detail th[data-column="realizable_saving_us"]'), rows: said('#elements th[data-column="realizable_saving_us"]'), fixes: said('.decision-fix .fix-head').concat(said('.decision-fix .fix-saves [data-raw]').filter((t) => !/^\u2212|^nothing$/.test(t))),
    picked: said("#whatif[data-source=published]"),
    basis: [...document.querySelectorAll('#elements th[data-column="realizable_saving_us"], .decision-fix span[data-field$="saving_us"]')].filter((n) => n.textContent).map((n) => n.title) };
})()
"""


def test_a_saving_is_said_as_a_ceiling(tmp_path):
    """Every saving is a replay with the element at no time at all, which no fix delivers."""
    uri = pages.export_uri(HOST_CPU, tmp_path)
    with Browser(chrome) as browser:
        got = browser.measure(uri, pages.every_table(_SAVINGS), 1440, 900)
    assert all(got.values()), got
    assert (got["rows"], got["path"]) == (
        ["A fix saves, alone"],
        ["Fixing it shortens the path by"],
    )  # each says "most" on a press
    assert ["saves at most" in t for t in got["fixes"]] == [True], got["fixes"]
    assert [
        t
        for t in got["picked"]
        if not re.match(r"If the (one|\d+) ticked took no time at all, the (build|critical path) would drop ", t)
    ] == []
    assert all("takes no time" in t for t in got["basis"]), got["basis"]
