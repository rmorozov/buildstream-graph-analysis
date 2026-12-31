"""`UX-4656`: the page has one table of elements, whatever is asked of it, and the chapter on a change stands in its chapter.

The page asked "which element" of one table and "what if I change it" of three boxes in a chapter of their own
(styleguide §3v).
"""

import json
from pathlib import Path

import pytest

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome
from tests.viewer_source import VIEWER

chrome = find_chrome()

_READ = r"""
(async () => {
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  await wait(300);
  const chapter = document.querySelector('section.chapter[data-chapter="elements"]');
  chapter.querySelector("[data-chapter-open]").click();
  await wait(100);
  const table = () => document.querySelector('#elements table[data-table="elements"]');
  const rows = () => [...table().tBodies[0].children].filter((tr) => tr.dataset.element && !tr.hidden && tr.checkVisibility());
  const figures = (column) => rows().map((tr) => Number(tr.querySelector(`td[data-column="${column}"]`)?.dataset.raw || NaN));
  // Every table keyed by element, wherever it stands: its columns say whether it is a list of the elements.
  const keyed = [...document.querySelectorAll("main table[data-table]")].filter((t) => t.querySelector('th[data-column="element_durations"], th[data-column="rebuild_count"]')).map((t) => t.dataset.table);
  const seat = document.querySelector("#elements .preset-bar"), list = seat.querySelector("select.preset-view");
  const buttons = [...seat.querySelectorAll(".views button")];
  const views = {};
  for (const button of buttons) {
    if (button.checkVisibility()) button.click(); else { list.value = button.dataset.view; list.dispatchEvent(new Event("change", { bubbles: true })); }
    await wait(20);
    const ranked = table().querySelector("thead th:nth-child(2)").dataset.column;
    views[button.textContent] = { ranked, columns: [...table().querySelectorAll("thead th")].map((th) => th.dataset.column), said: list.value === button.dataset.view,
      pressed: buttons.filter((one) => one.getAttribute("aria-pressed") === "true").map((one) => one.textContent), first: figures(ranked).filter((n) => n === n).slice(0, 10),
      tables: document.querySelectorAll('#elements table[data-table="elements"]').length };
  }
  list.selectedIndex = 0; list.dispatchEvent(new Event("change", { bubbles: true }));
  await wait(20);
  const box = table().parentNode.querySelector("input.table-filter"), uid = rows()[0].dataset.element;
  box.value = uid; box.dispatchEvent(new Event("input", { bubbles: true }));
  await wait(50);
  const named = rows().map((tr) => tr.dataset.element);
  box.value = ""; box.dispatchEvent(new Event("input", { bubbles: true }));
  const land = {};
  for (const id of ["change", "chapter-change", "rebuilds", "resource_blast", "blast", "findings-change"]) {
    if (chapter.dataset.open === "true") chapter.querySelector("[data-chapter-open]").click();
    location.hash = `#${id}`;
    await wait(250);
    const node = document.getElementById(id), at = node?.closest("section.chapter");
    let shut = 0;
    for (let up = node?.parentElement; up; up = up.parentElement) shut += up.tagName === "DETAILS" && !up.open;
    land[id] = [at?.dataset.chapter ?? null, at?.dataset.open ?? null, shut];
  }
  return { keyed, offered: buttons.some((one) => one.checkVisibility()), listed: list.options.length, buttons: buttons.length, views, uid, named, land,
    chapters: [...document.querySelectorAll("section.chapter")].map((one) => one.dataset.chapter), asked: chapter.querySelectorAll("input[type=search]:not(.table-filter)").length,
    hint: box.placeholder, wide: document.documentElement.scrollWidth - innerWidth,
    questions: [...chapter.querySelectorAll(":scope > section[data-part] > details > summary > h3")].map((h) => h.textContent) };
})()
"""

#: Which figure each button ranks by; the table is the same one under all of them.
_RANKS = {
    "What a fix saves": "realizable_saving_us",
    "Longest": "element_durations",
    "On the path": "element_durations",
    "Big, off the path": "element_durations",
    "Waited for a core": "runq_us",
    "Rebuilds the most": "rebuild_count",
}


@pytest.fixture(scope="module")
def got():
    uri = pages.two_plane_uri(pages.REVIEW_SHAPE)
    with Browser(chrome) as browser:
        yield {width: browser.measure(uri, _READ, width, height) for width, height in ((1440, 900), (390, 844))}


@pytest.mark.skipif(chrome is None, reason=NO_BROWSER)
@pytest.mark.parametrize("width", [1440, 390])
class TestEveryListOfElementsIsOneTable:
    def test_there_is_one_table_of_elements_on_the_page(self, got, width):
        assert got[width]["keyed"] == ["elements"], "a second table lists the elements"
        assert got[width]["asked"] == 0 and "change it" in got[width]["hint"], (
            "the name box of the table is the question"
        )

    def test_each_view_is_that_table_ranked_by_its_own_figure(self, got, width):
        views = got[width]["views"]
        assert set(views) <= set(_RANKS) and len(views) >= 4, sorted(views)
        for name, view in views.items():
            assert view["ranked"] == _RANKS[name] and view["tables"] == 1, (name, view)
            assert view["pressed"] == [name] and view["said"], (name, view)
            assert {*_RANKS.values(), "unweighted_depth", "slack"} >= set(view["columns"][1:]), (name, view["columns"])
            if name != "On the path":  # in the order the path runs
                assert view["first"] == sorted(view["first"], reverse=True) and view["first"], (name, view["first"])

    def test_the_list_holds_every_view_and_a_phone_has_the_list_alone(self, got, width):
        seen = got[width]
        assert seen["listed"] > seen["buttons"] and seen["offered"] is (width == 1440), seen["listed"]

    def test_a_name_typed_leaves_its_row(self, got, width):
        assert got[width]["named"] == [got[width]["uid"]], got[width]["named"]

    def test_the_chapter_on_a_change_is_gone_and_its_links_land(self, got, width):
        seen = got[width]
        assert "change" not in seen["chapters"] and "elements" in seen["chapters"], seen["chapters"]
        assert seen["land"] == dict.fromkeys(seen["land"], ["elements", "true", 0]), seen["land"]
        assert (
            "Which sources rebuild the most?" in seen["questions"] and "What waits for the most?" in seen["questions"]
        )
        assert seen["wide"] <= 0


_UIDS = """[...document.querySelectorAll('#elements table[data-table="elements"] tbody tr[data-element]')].slice(0, 2).map((tr) => tr.dataset.element)"""

_YEAR = """(async () => {
  document.querySelector('section.chapter[data-chapter="elements"] [data-chapter-open]').click();
  document.querySelector("#elements").scrollIntoView();
  const name = "Costs most over a year", list = document.querySelector("#elements select.preset-view");
  for (let i = 0; i < 40 && ![...list.options].some((one) => one.value === name); i += 1) await new Promise((go) => setTimeout(go, 50));
  const button = document.querySelector(`#elements .views [data-view="${name}"]`);
  button?.click();
  const table = document.querySelector('#elements table[data-table="elements"]');
  return { offered: Boolean(button), rows: [...table.tBodies[0].rows].slice(0, 2).map((tr) => [tr.dataset.element, ...[...tr.cells].slice(1, 3).map((td) => td.dataset.raw)]),
    heads: [...table.querySelectorAll("thead th")].slice(1, 3).map((th) => th.dataset.column), said: list.value };
})()"""


@pytest.mark.skipif(chrome is None, reason=NO_BROWSER)
def test_the_year_is_one_more_view_of_it_once_its_figures_come(tmp_path):
    text = Path(pages.two_plane_uri(pages.REVIEW_SHAPE).removeprefix("file://")).read_text(encoding="utf-8")
    with Browser(chrome) as browser:
        without = browser.measure(pages.two_plane_uri(pages.REVIEW_SHAPE), _YEAR, 1440, 900)
        assert not without["offered"], "a view of figures nobody has"
        uids = browser.measure(pages.two_plane_uri(pages.REVIEW_SHAPE), _UIDS, 1440, 900)
        year = {
            "elements": {
                uids[0]: {"changes": 3, "rebuilds": 9, "build_us": 5_000_000},
                uids[1]: {"changes": 1, "rebuilds": 40, "build_us": 90_000_000},
            }
        }
        page = tmp_path / "year.html"
        page.write_text(
            text.replace(
                "</body>", f'<script type="application/json" id="bga-year">{json.dumps(year)}</script></body>', 1
            ),
            encoding="utf-8",
        )
        seen = browser.measure(page.as_uri(), _YEAR, 1440, 900)
    assert seen["said"] == "Costs most over a year" and seen["heads"] == ["year_build_us", "year_changes"], seen
    assert seen["rows"] == [[uids[1], "90000000", "1"], [uids[0], "5000000", "3"]], seen


def test_no_module_of_the_page_makes_a_second_one():
    """`presetTable` and `buildTable("elements"` are called where the table is, and nowhere else."""
    made = {path.stem: path.read_text(encoding="utf-8").count('Table("elements"') for path in VIEWER.glob("*.js")}
    assert {name for name, count in made.items() if count} == {"pairs"}, made
