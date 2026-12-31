"""Round 165's walk: the rail's "you are here" glyph is drawn inside its link and inside the rail.

The glyph is a `::before`; its left edge is derived from the computed style
the browser lays it out with. Chromium on `macro_micro` at 1440x900 (rail
column, `overflow: auto`) and 390x844 (the drawer, opened as a reader does).

Styleguide §3h.
"""

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

needs_browser = pytest.mark.skipif(find_chrome() is None, reason=NO_BROWSER)

_MARK = r"""
(async () => {
  const frames = async (n) => { for (let i = 0; i < n; i += 1) await new Promise((d) => requestAnimationFrame(d)); };
  const toc = document.querySelector(".toc"), select = document.getElementById("go-to");
  const box = document.querySelector('section.chapter[data-chapter="machine"]');
  box.querySelector("[data-chapter-open]").click();  // open, so the page is long enough to bring it to the top
  await frames(12);
  box.scrollIntoView();
  await frames(12);
  const row = document.querySelector("[data-toc-chapter][aria-current]"), other = document.querySelector("[data-toc-chapter]:not([aria-current])");
  const look = (n) => { const s = getComputedStyle(n), r = n.getBoundingClientRect(); return { ground: s.backgroundColor, weight: s.fontWeight, left: r.left, right: r.right }; };
  const rail = toc.getBoundingClientRect(), at = select.getBoundingClientRect(), chosen = select.options[select.selectedIndex];
  return { here: box.getAttribute("aria-label"), said: row.textContent, mark: look(row), rest: look(other), rail: { left: rail.left, right: rail.right },
           select: { said: chosen.textContent, seen: at.width > 0 && at.top >= 0 && at.bottom <= innerHeight } };
})()
"""


@pytest.fixture(scope="module")
def marks(tmp_path_factory):
    uri = pages.export_uri(pages.FIXTURES["macro_micro"], tmp_path_factory.mktemp("mark"), "macro_micro.html")
    with Browser(find_chrome()) as browser:
        return {width: browser.measure(uri, _MARK, width, height) for width, height in ((1440, 900), (390, 844))}


@needs_browser
def test_the_mark_is_a_ground_and_a_weight_inside_the_rail(marks):
    """`UX-4654`: the row's own ground is the mark, so it is in the rail as far as its row is."""
    got = marks[1440]
    mark, rest, rail = got["mark"], got["rest"], got["rail"]
    assert got["said"] == got["here"], got
    assert mark["ground"] != rest["ground"] and int(mark["weight"]) >= 600 > int(rest["weight"]), got
    assert rail["left"] - 0.5 <= mark["left"] < mark["right"] <= rail["right"] + 0.5, got


@needs_browser
def test_the_phone_s_select_names_where_the_reader_is(marks):
    assert marks[390]["select"] == {"said": marks[390]["here"], "seen": True}, marks[390]
