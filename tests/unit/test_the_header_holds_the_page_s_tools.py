"""`UX-4654`: the header says which build and holds every tool; the side list is the page's questions and nothing else (styleguide §3h, §3i)."""

import pytest

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

pytestmark = pytest.mark.skipif(not find_chrome(), reason=NO_BROWSER)

_READ = """(async () => {
  const wait = (ms) => new Promise((go) => setTimeout(go, ms)), q = (s) => document.querySelector(s), all = (s) => [...document.querySelectorAll(s)];
  const press = (key, on = document.body) => on.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true }));
  const seen = (s) => Boolean(q(s)?.checkVisibility()), here = () => q(".toc [data-current]").dataset.chapter;
  const out = { name: q("#run-name").textContent, when: q("#run-instant").textContent, boxes: all("section.chapter").map((b) => b.getAttribute("aria-label")),
    list: all(".toc li").map((li) => li.textContent), extra: all(".toc :is(a, input, select, p)").length, goTo: all("#go-to option").map((o) => o.textContent),
    seen: { list: seen(".toc"), goTo: seen("#go-to"), when: seen("#run-instant") }, tall: q("body > header").getBoundingClientRect().height };
  press("/"); out.focus = document.activeElement.id;
  const type = (text) => { q("#jump").value = text; q("#jump").dispatchEvent(new Event("input", { bubbles: true })); };
  type("b");
  out.took = all(".jump-hits .palette-facts").map((n) => Number(n.dataset.durationUs)); out.groups = all(".palette-group").map((n) => n.textContent);
  type("no such thing"); out.none = q("#jump-none").textContent;
  press("Escape", q("#jump")); out.cleared = [q("#jump").value, all(".jump-hits li").length]; document.activeElement.blur();
  const menu = q("#run-menu .row-menu"); menu.open = true; await wait(50);
  const box = menu.querySelector(".menu-list").getBoundingClientRect();
  out.menu = [...menu.querySelectorAll(".menu-list > :is(button, label)")].map((n) => n.textContent.trim()); out.fits = box.left >= 0 && box.right <= innerWidth;
  const [open, shut] = ["false", "true"].map((v) => menu.querySelector(`[data-all="${v}"]`));
  open.click(); await wait(100); out.opened = all('section.chapter[data-open="false"]').length;
  shut.click(); await wait(100); out.shut = all('section.chapter[data-open="true"]').length;
  document.body.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true })); out.left = menu.open;
  scrollTo(0, 0); await wait(200);
  out.steps = [here()]; for (const key of ["]", "]", "[", "[", "["]) { press(key); out.steps.push(here()); }
  const select = q("#go-to"); select.value = "machine"; select.dispatchEvent(new Event("change", { bubbles: true })); await wait(400);
  const head = q("body > header").getBoundingClientRect(), chapter = q("#chapter-machine").getBoundingClientRect();
  out.gone = { here: here(), open: q("#chapter-machine").dataset.open, clear: chapter.top - head.bottom, stays: head.bottom, end: Math.ceil(innerHeight + scrollY) >= document.documentElement.scrollHeight };
  out.wide = document.documentElement.scrollWidth - innerWidth;
  return out;
})()"""


@pytest.fixture(scope="module")
def got(tmp_path_factory):
    uri = pages.export_uri(pages.REPO / "tests/fixtures/macro_micro/run", tmp_path_factory.mktemp("header"))
    with Browser(find_chrome()) as page:
        return {width: page.measure(uri, _READ, width=width, height=900) for width in (1440, 390)}


@pytest.mark.parametrize("width", [1440, 390])
class TestTheHeaderHoldsTheTools:
    def test_the_side_list_is_the_questions(self, got, width):
        out = got[width]
        assert len(out["boxes"]) >= 5 and out["list"] == out["goTo"] == out["boxes"] and out["extra"] == 0
        assert (out["seen"]["list"], out["seen"]["goTo"]) == (width == 1440, width == 390)

    def test_the_header_is_the_build(self, got, width):
        assert "bga" not in got[width]["name"] and not got[width]["name"].startswith("Build of")

    def test_a_search_answers_by_time_then_questions(self, got, width):
        out = got[width]
        assert out["focus"] == "jump" and [one.split(",")[0] for one in out["groups"][:2]] == ["Elements", "Questions"]
        assert 1 < len(out["took"]) <= 6 and out["took"] == sorted(out["took"], reverse=True)
        assert out["none"].startswith("Nothing by that name") and out["cleared"] == ["", 0]

    def test_the_menu_holds_the_rest(self, got, width):
        out = got[width]
        assert out["menu"] == [
            "Copy a link to this view",
            "Open everything",
            "Shut everything",
            "Copy tables as Markdown",
            "See this run as JSON",
        ]
        assert out["fits"] and out["opened"] == 0 and out["shut"] == 1 and out["left"] is False

    def test_a_step_is_a_question(self, got, width):
        order = list(got[width]["steps"])
        assert (
            order[0] == order[4] == order[5] == "decide"
            and order[1] == order[3]
            and len({order[0], order[1], order[2]}) == 3
        )

    def test_a_question_chosen_is_opened_under_what_stays_of_the_header(self, got, width):
        gone = got[width]["gone"]
        assert gone["here"] == "machine" and gone["open"] == "true" and gone["clear"] >= 0, gone
        # `UX-4659`: the chapter is short enough that the page can end before its heading is at the top.
        assert gone["clear"] <= 40 or gone["end"], gone
        assert gone["stays"] <= 72 and got[width]["wide"] <= 0


def test_the_builds_of_the_store_are_in_the_menu(tmp_path_factory):
    """The page over all builds is linked only where the server says it has one."""
    pick = """(async () => {
      const { runSelector } = await import("/nav.js"), said = [];
      const store = { snapshots: [{ stamp: "a", has_run: true }, { stamp: "b", has_run: true }] };
      for (const many of [true, false]) { const seat = document.querySelector("main").cloneNode(false); runSelector(seat, store, { document, current: "b", many }); said.push(seat.querySelectorAll('a[href="many.html"]').length); }
      return [document.querySelectorAll("#run-menu #bga-run option").length, ...said];
    })()"""
    with pages.served_store_page(tmp_path_factory.mktemp("store")) as url, Browser(find_chrome()) as page:
        assert page.measure(url, pick) == [4, 1, 0]
