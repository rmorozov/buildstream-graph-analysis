"""UX-1178: the compact page keeps its layout, and Expand all and the rail keep the reader's place.

At 390 a stacked table (rows that print their own `::before` labels)
drew its `thead` as well - 87 px on `restructuring`, 204 px on
`serialization_point_risks` (macro_micro) - and a code name broke at its
hyphen. After Expand all the current chapter sat 456-686 px under the
top, and a rail press on the chapter you were on pushed an entry.
`binary_cost` quantity cells ("695 ms") break across lines at 320.

Styleguide §3f.
"""

import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tests"))

import pages

from tests.browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)

#: One line at the compact type size.
LINE_PX = 24

_OPEN = r"""
const open = async () => {
  for (const box of document.querySelectorAll("section.chapter")) {
    box.setAttribute("data-open", "true");
    for (const s of box.querySelectorAll(":scope > section[data-section]")) s.removeAttribute("hidden");
  }
  document.querySelectorAll("details").forEach((d) => { d.open = true; });
  await new Promise((done) => setTimeout(done, 500));
};
"""

_LAYOUT = (
    _OPEN
    + r"""
(async () => {
  await open();
  """
    + pages.EVERY_TABLE_JS
    + r"""
  const lines = (node) => {
    const range = document.createRange();
    range.selectNodeContents(node);
    return new Set([...range.getClientRects()].map((r) => Math.round(r.top))).size;
  };
  const stacked = [...document.querySelectorAll("table")].filter((t) => t.matches(':not([data-table="elements"]):has(td table)'))  // `UX-4620`: an open card's cell makes no table of tables
    .map((t) => ({
      id: t.closest("[data-section]")?.getAttribute("data-section"),
      head: t.querySelector(":scope > thead")?.getBoundingClientRect().height ?? 0,
      width: Math.round(t.getBoundingClientRect().width),
      box: Math.round(t.parentElement.getBoundingClientRect().width),
    }));
  const code = [...document.querySelectorAll("main code")]
    .filter((c) => !/\s/.test(c.textContent.trim()) && lines(c) > 1)
    .map((c) => c.textContent.slice(0, 40));
  const cells = [...document.querySelectorAll('table[data-table^="binary_cost"] td.num')];
  return { stacked, code, cells: cells.length,
           wrapped: cells.filter((c) => lines(c) > 1).map((c) => c.textContent) };
})()
"""
)

_TOP = (
    _OPEN
    + r"""
(async () => {
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  const rows = [...document.querySelectorAll(".toc li[data-chapter]")];
  const id = rows[Math.min(2, rows.length - 1)].getAttribute("data-chapter");
  const press = () => document.querySelector(`[data-toc-chapter="${id}"]`).click();
  const before = history.length;
  press();
  await wait(300);
  const pushed = history.length - before;
  press();
  await wait(300);
  const again = history.length - before;
  const all = [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === "Open everything");
  all.click();
  await wait(1500);
  const box = document.querySelector(`section.chapter[data-chapter="${id}"]`);
  const margin = parseFloat(getComputedStyle(box).scrollMarginTop) || 0;
  return { id, pushed, again, off: box.getBoundingClientRect().top - margin };
})()
"""
)

#: The reader scrolls a frame after Expand all, inside the landing's settle.
_YIELD = r"""
(async () => {
  const frame = () => new Promise((done) => requestAnimationFrame(() => done()));
  const all = [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === "Open everything");
  all.click();
  await frame();
  const to = Math.min(window.scrollY + 1500, document.documentElement.scrollHeight - window.innerHeight);
  window.scrollTo(0, to);
  await new Promise((done) => setTimeout(done, 1500));
  return { to, at: window.scrollY };
})()
"""

#: `UX-1208`: the reader reads at `y`, presses `press` from there, then Back. `UX-4654`: the header's row
#: of tools stays in sight, so there is no climb to a rail and no place to remember across one.
_RAILED = r"""
(async () => {
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  // Under load the page is still laying out after a fixed wait: measure once height and scrollY hold for 250 ms.
  const settle = async () => {
    for (let last = "", i = 0; i < 40; i++) {
      const now = `${document.documentElement.scrollHeight}:${Math.round(scrollY)}`;
      if (now === last) return;
      last = now;
      await wait(250);
    }
  };
  scrollTo(0, Math.min(9000, document.documentElement.scrollHeight - innerHeight));
  await settle();
  const y = scrollY;
  // UX-1350: the block read, since a scrollY moves under the reader as unrendered sections settle.
  const under = Math.max(0, document.querySelector("body > header").getBoundingClientRect().bottom) + 1;
  let read = null;
  for (let at = under; !read && at < innerHeight; at += 8) read = document.elementFromPoint(innerWidth / 2, at).closest("main [id]");
  const readTop = read.getBoundingClientRect().top;
  const tool = document.querySelector(PRESS === "all" ? "#run-menu summary" : "#go-to"), seat = tool.getBoundingClientRect();
  const reach = seat.top >= 0 && tool.contains(document.elementFromPoint(seat.left + 9, seat.top + 9));
  if (PRESS === "chapter") {
    tool.value = document.querySelector("#go-to option").value;
    tool.dispatchEvent(new Event("change", { bubbles: true }));
  } else if (PRESS === "all") {
    document.querySelector("#run-menu [data-all='false']").click();
  } else {
    const link = document.querySelector("main a").cloneNode(true);
    link.href = "#" + [...document.querySelectorAll("section.chapter section[data-section][id]")].find((s) => !s.closest("details")).id;
    document.body.append(link);
    link.click();
  }
  await wait(1200);
  const after = Math.round(scrollY);
  await new Promise((done) => {
    addEventListener("popstate", () => setTimeout(done, 600), { once: true });
    history.back();
  });
  await settle();
  return { y: Math.round(y), after, reach, back: Math.round(scrollY), height: innerHeight, read: read.id,
           drift: Math.round(read.getBoundingClientRect().top - readTop) };
})()
"""


@pytest.fixture(scope="module")
def uris(tmp_path_factory):
    return pages.pages(tmp_path_factory, "narrow")


@pytest.fixture(scope="module")
def big(tmp_path_factory):
    return pages.two_plane_uri(("--layers", "20", "--width", "60"))


@pytest.fixture(scope="module")
def browser():
    if chrome is None:
        pytest.skip(NO_BROWSER)
    with Browser(chrome) as opened:
        yield opened


@needs_browser
@pytest.mark.parametrize("label", sorted(pages.FIXTURES))
def test_a_stacked_table_shows_no_header_and_fills_its_box(browser, uris, label):
    got = browser.measure(uris[label], _LAYOUT, width=390, height=844)
    if label == "macro_micro":
        assert got["stacked"], "macro_micro has stacked tables"
    for table in got["stacked"]:
        assert table["head"] == 0, table
        assert table["width"] == table["box"], table


@needs_browser
@pytest.mark.parametrize("label", sorted(pages.FIXTURES))
def test_no_code_name_breaks_inside_a_token(browser, uris, label):
    got = browser.measure(uris[label], _LAYOUT, width=390, height=844)
    assert got["code"] == []


@needs_browser
@pytest.mark.parametrize("width", [390, 320])
def test_no_binary_cost_quantity_wraps(browser, uris, width):
    got = browser.measure(uris["macro_micro"], _LAYOUT, width=width, height=844)
    assert got["cells"] > 0
    assert got["wrapped"] == []


@needs_browser
@pytest.mark.parametrize("width", [390, 1440])
@pytest.mark.parametrize("label", sorted(pages.FIXTURES))
def test_expand_all_keeps_the_current_chapter_at_the_top(browser, uris, label, width):
    got = browser.measure(uris[label], _TOP, width=width, height=844)
    assert abs(got["off"]) <= LINE_PX, got


@needs_browser
@pytest.mark.parametrize("label", sorted(pages.FIXTURES))
def test_a_press_on_the_current_chapter_adds_no_entry(browser, uris, label):
    got = browser.measure(uris[label], _TOP, width=1440, height=844)
    assert got["pushed"] <= 1, got
    assert got["again"] == got["pushed"], got


@needs_browser
@pytest.mark.parametrize("width", [390, 1440])
def test_a_reader_who_scrolls_during_the_landing_is_not_pulled_back(browser, uris, width):
    got = browser.measure(uris["macro_micro"], _YIELD, width=width, height=844)
    assert got["to"] > 0 and abs(got["at"] - got["to"]) <= LINE_PX, got


@needs_browser
@pytest.mark.parametrize("press", ["link", "all", "chapter"])
@pytest.mark.parametrize("label", ["big", *sorted(pages.FIXTURES)])
def test_back_after_a_link_a_question_or_open_everything_lands_where_the_reader_read(browser, uris, big, label, press):
    drive = _RAILED.replace("PRESS", f'"{press}"')
    got = browser.measure({**uris, "big": big}[label], drive, width=390, height=844)
    # `UX-4490`, `UX-4633`: golden's landed page is 2.6 screens at 390.
    assert got["y"] > 0.8 * got["height"], got
    assert abs(got["drift"]) <= LINE_PX, got
    assert got["reach"], "the control is out of the reader's sight"
