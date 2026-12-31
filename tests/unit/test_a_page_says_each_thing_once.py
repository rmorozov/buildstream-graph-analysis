"""UX-4490, UX-4491, UX-4492: a repeat is one line, a table opens on ten rows, and a head is one quiet row.

Styleguide §3o.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
pytestmark = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)

_READ = r"""
(async () => {
  const frames = async (n) => { for (let i = 0; i < n; i += 1) await new Promise((d) => requestAnimationFrame(d)); };
  const kids = (n) => [...n.children];
  await frames(10);
  // `UX-4633`, `UX-4658`: every finding is under the row of its question, or the last row of its chapter.
  const seats = [...document.querySelectorAll("section.chapter > section > details.answer-row")].filter((row) => row.querySelector("article.finding")), later = seats.at(-1);
  const found = { loose: document.querySelectorAll('section[data-section="findings"], section.chapter > article.finding').length,
    seats: seats.map((seat) => ({ open: seat.open, rest: /^(findings|also)-/.test(seat.closest("section").id), said: seat.querySelector("summary").textContent,
      grades: [...seat.querySelectorAll("article.finding")].map((one) => one.dataset.severity), badge: seat.querySelector("summary .badge").textContent.toLowerCase() })) };
  for (const b of document.querySelectorAll('section.chapter[data-open="false"] [data-chapter-open]')) b.click();
  await frames(20);
  __FULL__
  const twins = [...document.querySelectorAll("details.twin-row:not(.answer-row)")].map((d) => {
    const s = d.closest("section[data-section]");
    const shut = !d.open && s.getBoundingClientRect().height;
    return { key: s.dataset.section, shut, under: s.parentElement.closest("section[data-section]")?.dataset.section ?? null,
      said: d.querySelector("summary").textContent };
  });
  const jump = document.querySelector("#critical_path_detail details.twin-row");
  location.hash = "#critical_path_detail";
  await frames(20);
  const linked = jump?.open ?? null;
  __TABLES__
  await frames(3);
  // `UX-4495`: a block with an answer is a shut row; its table and its tools are read with it open.
  for (const d of document.querySelectorAll("details.answer-row")) d.open = true;
  await frames(3);
  const own = (t) => [...t.tBodies].flatMap((b) => [...b.rows]).filter((r) => !r.hidden && !r.matches(".fold-row"));
  const tables = [...document.querySelectorAll("table[data-table]")].filter((t) => t.checkVisibility()).map((t) => {
    const tools = t.parentElement.querySelector(":scope > .table-tools"), more = t.nextElementSibling;
    const bars = own(t).map((r) => r.querySelector(":scope > td[data-bar]")).filter(Boolean);
    const tops = tools ? kids(tools).filter((n) => n.checkVisibility() && n.getBoundingClientRect().height)
      .map((n) => { const r = n.getBoundingClientRect(); return (r.top + r.bottom) / 2; }) : [];
    return { key: t.dataset.table, listed: Boolean(t.closest("#figures")), total: Number(t.dataset.rows), shown: own(t).length, chain: Boolean(t.querySelector(".fold-row")),
      more: more?.matches?.("button.more-rows") && !more.hidden ? more.textContent : null, strip: Boolean(tools?.querySelector(".density")),
      lines: tops.length ? Math.max(...tops) - Math.min(...tops) : 0,
      bars: bars.map((td) => [Number(td.dataset.raw), Number(td.style.getPropertyValue("--bar"))]) };
  });
  const pick = [...document.querySelectorAll("button.more-rows")].find((b) => b.checkVisibility());
  const table = pick?.previousElementSibling, before = table && own(table).length;
  pick?.click();
  await frames(3);
  const opened = table && { before, after: own(table).length, total: Number(table.dataset.rows), left: pick.hidden };
  const heads = [...document.querySelectorAll("section[data-section] > .section-head, .answer-row > .section-head")].filter((h) => h.checkVisibility() && !h.closest("#figures")).map((h) => {
    const at = (s) => h.querySelector(`:scope > ${s}`)?.getBoundingClientRect();
    const title = at("h3") ?? at("h4"), json = h.querySelector(":scope > .json-toggle");
    const line = h.parentElement.matches(".answer-row") || title && ["button.collapse", "button.describe", "button.json-toggle"].map(at).filter(Boolean)
      .every((r) => r.top < title.bottom && r.bottom > title.top && r.top < title.top + 24);
    return { id: h.closest("section").id, line, json: json && [json.textContent, json.getAttribute("aria-label"), getComputedStyle(json).borderTopColor],
      stray: kids(h.parentElement).some((n) => n.matches("button.describe")) };
  });
  const door = [...document.querySelectorAll(".section-head > button.describe")].find((b) => !b.closest("section").parentElement.closest("details:not([open])")
    && b.closest("section").querySelector(":scope > details:is(.rest, .answer-row)"));
  door?.click();
  await frames(2);
  const box = door?.closest("section");
  const doored = door && { open: box.querySelector(":scope > details:is(.rest, .answer-row)").open,
    seen: [...box.querySelectorAll(".description")].some((n) => n.checkVisibility()) };
  const rail = (name) => [...document.querySelectorAll("#run-menu button")].find((b) => b.textContent.trim() === name);
  const all = (open) => seats.every((seat) => seat.open === open) && [...document.querySelectorAll("details:is(.twin-row, .rest)")].every((d) => d.open === open);
  const last = later.querySelector("article.finding[id]");
  location.hash = `#${last.id}`;
  await frames(20);
  const met = later.open;
  rail("Open everything").click();
  await frames(3);
  const expanded = all(true);
  rail("Shut everything").click();
  await frames(3);
  const collapsed = all(false);
  const step = async (go) => { history[go](); await new Promise((d) => setTimeout(d, 150)); await frames(3); };
  await step("back");
  const back = all(true);
  await step("back");
  const first = [...document.querySelectorAll("details:is(.twin-row, .rest)")].some((d) => !d.open);
  await step("forward");
  const forward = all(true);
  const rowOf = (a) => document.querySelector(`#${a.dataset.where} tr[data-element="${CSS.escape(a.closest("[data-element]").dataset.element)}"]`);
  const held = [...document.querySelectorAll('a[data-where="elements"], a[data-where="bottleneck"]')].filter((a) => !rowOf(a));
  const reached = [];
  for (const a of held.slice(0, 2)) {
    a.click();
    await new Promise((d) => setTimeout(d, 400));
    const box = rowOf(a)?.getBoundingClientRect();
    reached.push(Boolean(box?.height && box.top >= 0 && box.bottom <= innerHeight));
  }
  return { found, twins, linked, tables, opened, heads, doored, reached, ways: { met, expanded, collapsed, back, first, forward } };
})()
""".replace("__FULL__", pages.FULL_LAYOUT_JS).replace("__TABLES__", pages.EVERY_TABLE_JS)


@pytest.fixture(scope="module")
def got(tmp_path_factory):
    into = tmp_path_factory.mktemp("once")
    uri = pages.export_uri(pages.two_plane_run(into, ("--layers", "8", "--width", "14")), into)
    with Browser(chrome) as browser:
        yield {width: browser.measure(uri, _READ, width, height) for width, height in ((1440, 900), (390, 844))}


WIDTHS = pytest.mark.parametrize("width", [1440, 390])


@WIDTHS
def test_the_findings_open_on_their_chapters_gravest_and_count_the_rest(got, width):
    found = got[width]["found"]
    # One list of the rest a chapter, whatever its other rows answer with.
    assert found["loose"] == 0 and len(found["seats"]) >= 2 and sum(seat["rest"] for seat in found["seats"]) <= 5, found
    rank = ["critical", "high", "medium", "low", "info"].index
    for seat in found["seats"]:
        assert not seat["open"], seat
        if seat["rest"]:
            assert re.search(rf"\({len(seat['grades'])}\)|{len(seat['grades'])} more: ", seat["said"]), seat
        assert rank(seat["badge"]) == min(map(rank, seat["grades"])), seat


@WIDTHS
def test_a_repeat_is_one_line_under_its_drawing_and_a_link_opens_it(got, width):
    twins = {twin["key"]: twin for twin in got[width]["twins"]}
    # `UX-4658`: the path and what was lost beside it are rows of their own.
    drawn = {"optimization_horizon": "decision"}
    assert set(drawn) <= set(twins), twins
    for key, twin in twins.items():
        assert twin["shut"] and twin["shut"] < (40 if width == 1440 else 70), twin
        assert " as " in twin["said"], twin
        if key in drawn:
            # `UX-4624`, `UX-4626`: in the one line of figures of the question that draws it.
            assert twin["under"] == drawn[key], twin
    assert got[width]["linked"] is True


@WIDTHS
def test_every_way_in_reaches_what_a_line_holds(got, width):
    """A link to a later finding, Open everything, Shut everything, and Back and Forward over them, on every fold."""
    assert got[width]["ways"] == dict.fromkeys(("met", "expanded", "collapsed", "back", "first", "forward"), True)


@WIDTHS
def test_a_card_names_and_lands_a_row_its_table_holds_back(got, width):
    """`Also in` on an element's card, for a row past the first ten."""
    assert got[width]["reached"] == [True, True]


@WIDTHS
def test_a_table_opens_on_ten_rows_and_says_how_many_more(got, width):
    long = [t for t in got[width]["tables"] if t["total"] > 12 and not t["chain"]]
    assert len(long) >= 4, long
    for table in long:
        assert table["shown"] == 10, table
        assert table["strip"] or not table["bars"], table
        if table["total"] <= 200:
            assert table["more"] == f"Show {table['total'] - 10} more rows", table
    short = [t for t in got[width]["tables"] if t["total"] <= 12]
    assert len(short) > 3 and all(t["shown"] == t["total"] and not t["strip"] and t["more"] is None for t in short), (
        short
    )
    opened = got[width]["opened"]
    assert opened["before"] == 10 and opened["after"] == opened["total"] and opened["left"], opened


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_two_rows_past_the_ten_are_not_worth_a_press():
    tables = Path(__file__).resolve().parents[2] / "bga" / "viewer" / "tables.js"
    source = (
        f"import {{ openingBound }} from {json.dumps(tables.as_uri())};"
        "console.log(JSON.stringify([[12], [13], [80, true], [81, true]].map(([n, chain]) => openingBound([], n, chain)?.top.n ?? null)));"
    )
    result = subprocess.run(
        ["node", "--input-type=module", "-e", source], capture_output=True, text=True, check=True, timeout=30
    )
    assert json.loads(result.stdout) == [None, 10, None, 10]


@WIDTHS
def test_a_bar_is_its_figure_against_the_largest(got, width):
    barred = [t["bars"] for t in got[width]["tables"] if t["bars"]]
    assert len(barred) > 3, got[width]["tables"]
    for bars in barred:
        assert len(bars) > 3, bars
        for raw, share in bars:
            assert abs(share - raw / max(r for r, _ in bars)) < 0.001, bars


def test_the_tools_above_a_table_are_one_line(got):
    # `UX-4660`: a table drawn on its press, inside the list of every figure, has a list's width.
    tall = {t["key"]: t["lines"] for t in got[1440]["tables"] if t["lines"] > 8 and not t["listed"]}
    assert tall == {}


@WIDTHS
def test_a_head_is_one_row_and_its_controls_are_quiet(got, width):
    heads = got[width]["heads"]
    assert len(heads) > 12, heads
    assert [h["id"] for h in heads if not h["line"]] == []
    assert [h["id"] for h in heads if h["stray"]] == []
    worn = [h["json"] for h in heads if h["json"]]
    assert worn and all(text == "{ }" and name.startswith("View as JSON: ") for text, name, _ in worn), worn
    assert {border for _, _, border in worn} == {"rgba(0, 0, 0, 0)"}, worn
    assert got[width]["doored"] == {"open": True, "seen": True}
