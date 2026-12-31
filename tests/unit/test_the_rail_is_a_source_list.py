"""UX-667 (styleguide §3b, §3h): the side list is a source list - every row in sight, and the mark with them.

`UX-4654`: it held 82 links, disclosed a chapter at a time; it holds the page's questions, so the
three promises are read off those: all in view, the mark on the reader's one, and no fold of the
document changes the list. No scrollbox nests in it.
"""

import pathlib
import re
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tests"))

import pages
from browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)

FIXTURE = pages.FIXTURES["macro_micro"]


@pytest.fixture(scope="module")
def browser():
    with Browser(chrome) as opened:
        yield opened


@pytest.fixture(scope="module")
def uri(tmp_path_factory):
    into = tmp_path_factory.mktemp("u667")
    return pages.export_uri(FIXTURE, into)


#: At rest, after "Open everything", and with each row pressed in turn: is the mark inside the list's box?
_READ = r"""
(async () => {
  const wait = (ms) => new Promise((go) => setTimeout(go, ms));
  const nav = document.querySelector("nav.toc"), rows = [...nav.querySelectorAll("li[data-chapter]")];
  const inside = (node) => {
    const r = node.getBoundingClientRect(), box = nav.getBoundingClientRect();
    return r.height > 0 && r.top >= box.top - 1 && r.bottom <= box.bottom + 1;
  };
  const look = () => ({ rows: rows.filter(inside).length, tall: nav.scrollHeight, here: rows.filter((r) => r.hasAttribute("data-current")).map((r) => r.dataset.chapter) });
  const out = { all: rows.length, buttons: nav.querySelectorAll("button, a, input, select").length, rest: look() };
  document.querySelector('[data-all="false"]').click();
  await wait(300);
  out.opened = document.querySelectorAll('section.chapter[data-open="false"]').length;
  out.after = look();
  document.querySelector('[data-all="true"]').click();
  await wait(300);
  out.pressed = [];
  for (const row of [...rows.slice(1), rows[0]]) {
    row.querySelector("button").click();
    await wait(400);
    const box = document.querySelector(`section.chapter[data-chapter="${row.dataset.chapter}"]`).getBoundingClientRect();
    out.pressed.push({ id: row.dataset.chapter, here: look().here, mark: inside(row), seen: box.top < innerHeight && box.bottom > 0,
      open: document.querySelector(`section.chapter[data-chapter="${row.dataset.chapter}"]`).dataset.open });
  }
  return out;
})()
"""


@pytest.fixture(scope="module")
def read(browser, uri):
    return browser.measure(uri, _READ, 1440, 900)


@needs_browser
class TestTheListFollowsTheReaderNotTheFold:
    def test_at_landing_every_question_shows_and_one_is_marked(self, read):
        """`UX-4654`: a row a question, so nothing needs disclosing and none is out of sight."""
        assert read["all"] == read["buttons"] == read["rest"]["rows"] >= 5, read
        assert read["rest"]["here"] == ["decide"], read

    def test_open_everything_leaves_the_list_as_it_was(self, read):
        assert read["opened"] == 0 and read["after"]["tall"] == read["rest"]["tall"], read
        assert read["after"]["rows"] == read["all"], read

    def test_a_press_opens_its_question_and_keeps_the_mark_in_view(self, read):
        """From any question, the decision's row among them (one press from anywhere)."""
        assert len(read["pressed"]) == read["all"], read
        for one in read["pressed"]:
            assert one["here"] == [one["id"]] and one["mark"] and one["seen"] and one["open"] == "true", one


#: `UX-667`'s third clause, and `UX-318`'s nested-scrollbox mechanism
#: held to a new surface: a scrollbox nested inside the rail's own
#: scroll is the shape that item already abolished for tables.
def _rules():
    css = (REPO / "bga/viewer/style.css").read_text(encoding="utf-8")
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out = []
    for match in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        selector = " ".join(match.group(1).split())
        decls = {}
        for part in match.group(2).split(";"):
            if ":" in part:
                name, value = part.split(":", 1)
                decls[name.strip()] = value.strip()
        out.append((selector, decls))
    return out


class TestNoNestedScrollboxInTheRail:
    def test_no_descendant_of_the_rail_scrolls_on_its_own(self):
        """`.toc` itself scrolls as one sticky column (`body[data-has-toc]
        > .toc`) - that is the rail's own axis, not a nested one. A rule
        for anything *inside* it - a descendant combinator on `.toc` -
        must not add a second `overflow-y`."""
        offenders = []
        for selector, decls in _rules():
            if selector in (".toc", "body[data-has-toc] > .toc"):
                continue
            if ".toc " not in f" {selector} " and not selector.startswith(".toc "):
                continue
            value = decls.get("overflow-y") or decls.get("overflow")
            if value in ("auto", "scroll"):
                offenders.append((selector, decls))
        assert offenders == [], f"a descendant of nav.toc still scrolls on its own: {offenders}"


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))
