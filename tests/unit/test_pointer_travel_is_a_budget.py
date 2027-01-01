"""UX-1042 (styleguide §3l): pointer travel is a budget, per journey.

(a) Placement: each control class's offset within the block it acts on
spreads by at most one target (24 px) across the page, per viewport; dx
passes from either edge. (b) Travel: four journeys' Fitts bits
(`log2(D/W + 1)` per hop, `W` the target's smaller side) and wheel
pixels (the scroll a hop needed) stay under a bound measured on
`macro_micro` and the two-plane 1,202-element page, both size classes.
"""

import functools
import json
import os
import pathlib
import shutil
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)

#: One target, px (§3l); never widened.
SPREAD = 24
VIEWPORTS = [(1440, 900), (390, 844)]
LABELS = ["macro_micro", "both_scale"]
_BUILD = {
    "both_scale": functools.partial(pages.two_plane_run, shape=("--layers", "20", "--width", "60"), name="both_scale"),
}

#: The classes held to one place; each block is `blockOf`'s, below.
#: `copy-rows`/`top-n` joined on UX-1055 (`structured.js` builds
#: `copy-rows` first, `top-n` last in `.table-tools`'s own DOM, so
#: Tab order matches - CSS `order` alone would not).
#: `UX-4492`: a `?` has two places, each held - the head's right end, and the left edge above a block with no head.
PLACEMENT = (
    "button.collapse",
    "button.describe in a head",
    "button.describe over a block",
    "button.json-toggle",
    "button.chapter-open",
    "button.copy-rows",
    "select.top-n",
    "button.tools-more",
)
#: A class dropped from here *and* PLACEMENT reds nothing on its own -
#: the census below (`test_every_control_class_a_head_or_row_holds_is_placed`)
#: catches that gap, so this stays empty until the next unplaced find.
UNPLACED = ()
#: `top-n`/`copy-rows`'s block (`.table-tools`) wraps to more lines for
#: a nested table's narrower width, which moves their *top* with it - a
#: property of the row's own width, not of where these two sit in it.
#: The Motivation and Acceptance Test for `UX-1055` are dx only; dy
#: stays checked for every other class, whose block is a single line.
DX_ONLY = ("button.copy-rows", "select.top-n")

#: `(label, width): {journey: (bits, wheel px)}`, 3 runs (spread 0 on
#: every value) after `UX-1055`'s reorder; J2 is its worst chapter. J4
#: (table tools) is the journey `UX-1055`'s own Decomposition names as
#: extended; `UX-1044`'s fold label lengthens both_scale 390 J3; `UX-1137` and `UX-1143` (the capacity lead) re-base both 390 J3s;
#: `UX-1153`'s one-line command puts macro_micro 390's Copy on the first screen;
#: `UX-1145` re-bases both 390 rows (stacked pairs, chips on their own row);
#: `UX-1152` re-bases all four (a one-row record drawn as pairs, Why below its row).
#: Round 154's merged tree re-measured, 3 runs, spread 0.
#: `UX-1147`'s heading row lowers macro_micro 390 and re-bases both_scale 390 J3/J4 (one hop), 3 runs, spread 0.
#: `UX-1160` re-bases all four on the laid-out page (no placeholder section), 3 runs, spread 0.
#: Round 155's merged tree (`UX-1154`..`UX-1160`) re-measured, 3 runs, spread 0.
#: `UX-1191` lowers all four J4s: the header's threshold input is gone, one hop fewer; 3 runs, spread 0.
#: `UX-1350` re-bases both_scale 390 J1 to main's DejaVu reading (844, at 9.75% of 10% headroom); Inter reads 852.
#: `UX-1362` re-bases both_scale 1440 J3 (44120; `UX-1366` reads 44147): every chain element carries its saving, 2 runs, spread 0.
#: `UX-1359` re-bases macro_micro 390 J2 (1729): the below-granted-width finding's card, 2 runs, spread 0.
#: `UX-2923` re-bases it (2883): a 12% wait no longer opens the findings, so the first ? stands on the chain's longer card.
#: Round 361 re-bases all four: a finding's ? costs the press that opens its row (`UX-4484`), and in one column the picture
#: stands between the verdict and the first Copy (`UX-4482`; macro_micro 390 J1 466 -> 896). J3 and J4 wheel less.
#: `UX-4488` re-bases all four J2s: a block's ? is with its figures, under the press that opens them; `UX-4486`'s rows halve J3's wheel.
#: macro_micro 390 J2 is 17.15 in Inter and 17.72 in DejaVu Sans, which CI draws; two landings at once made it 18.81 and 20.47.
#: `UX-4494`, `UX-4495` re-base all four, the larger of Inter and DejaVu Sans: rows halve the opened page, so J3's wheel is a third and
#: the next chapter's button is often on screen, a longer hop in place of a scroll (1440 J3 5.64 -> 13.75 bits, 18,115 -> 6,915 px).
#: `UX-4623` re-bases both_scale 390 J3 (3.47 -> 4.12, DejaVu Sans): a shut chapter's button is its glyph; the whole row takes the press, which this walk does not count.
#: and macro_micro 1440 J3 (13.75 -> 17.41 bits in Inter, 12.99 in DejaVu Sans): one more next chapter is on screen, so a hop stands for a scroll (6,915 -> 5,755 px).
#: `UX-4625` re-bases three J2s and both_scale 1440 J3 (one hop), the larger of the two fonts: the findings are five rows, so their landing is the page's end and { } moves when it opens.
#: `UX-4650`..`UX-4663` re-base all four on the new page, the larger of the two fonts. On a phone the parts take 4,511 px of wheel for 12,610
#: and hop between heads that are now on one screen, 10.57 bits for 4.12; J2 halves its bits and scrolls once, 698 px; no J4 scrolls.
MEASURED = {
    ("macro_micro", 1440): {"J1": (5.03, 0), "J2": (13.55, 0), "J3": (8.42, 2939), "J4": (11.29, 0)},
    ("macro_micro", 390): {"J1": (3.06, 465), "J2": (7.16, 698), "J3": (2.64, 5130), "J4": (8.51, 0)},
    ("both_scale", 1440): {"J1": (4.95, 0), "J2": (12.46, 0), "J3": (13.32, 2535), "J4": (11.86, 0)},
    ("both_scale", 390): {"J1": (4.35, 0), "J2": (7.16, 634), "J3": (10.57, 4511), "J4": (9.43, 0)},
}
HEADROOM_BITS = 0.5
HEADROOM_WHEEL = 1.10
#: Chapters no section of which offers ?, JSON and fold together. `change`'s one-row
#: `restructuring` holds nested tables, so it stays a table (`UX-1152`'s fixer).
#: `UX-4633`: the first chapter is the plan alone, which composes many keys and so has no JSON of its own.
#: `UX-4658`: the parts drawn in rows hold no table of their own; each figure's JSON is in the list of figures.
UNOFFERED = {
    "macro_micro": ["believe", "decide", "machine", "time"],
    "both_scale": ["believe", "compare", "decide", "machine", "time"],
}

#: `UX-4627`: only a table long enough for a filter box has "more tools".
UNBOXED = {("macro_micro", "button.tools-more")}

#: `UX-1160`: every section laid out - an unrendered one is 600 px of
#: `contain-intrinsic-size`, not the geometry a reader scrolls through.
_PRELUDE = (
    pages.FULL_LAYOUT_JS
    + r"""
const frames = (n) => new Promise((r) => {
  let i = 0;
  const step = () => (++i >= n ? r() : requestAnimationFrame(step));
  requestAnimationFrame(step);
});
// Double rAF, repeated until the scroll position holds.
async function settle() {
  let y = -1;
  for (let i = 0; i < 30 && y !== scrollY; i++) { y = scrollY; await frames(2); }
}
const vis = (n) => { const r = n.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
const $ = (s, root = document) => [...root.querySelectorAll(s)].filter(vis);
let pos = null;
const steps = [];
// Open sections still deferred: each is sized by its placeholder until drawn.
let placeholders = 0;
const lazy = () => [...document.querySelectorAll("section.chapter > section[data-section]:not([hidden])")]
  .filter((n) => getComputedStyle(n).contentVisibility === "auto").length;
async function hop(label, n, click = true) {
  placeholders = Math.max(placeholders, lazy());
  if (!n || !vis(n)) { steps.push({label, missing: true}); return; }
  let r = n.getBoundingClientRect();
  let wheel = 0;
  if (r.top < 0 || r.bottom > innerHeight) {
    const y0 = scrollY;
    n.scrollIntoView({block: "center"});
    await settle();
    wheel = Math.abs(scrollY - y0);
    r = n.getBoundingClientRect();
  }
  const c = {x: r.left + r.width / 2, y: r.top + r.height / 2};
  const d = pos ? Math.hypot(c.x - pos.x, c.y - pos.y) : 0;
  const w = Math.min(r.width, r.height);
  steps.push({label, d: Math.round(d), w: Math.round(w), wheel: Math.round(wheel),
              bits: pos ? Math.log2(d / w + 1) : 0});
  pos = c;
  if (click) { n.click(); await settle(); }
}
async function journey(fn) {
  pos = null; steps.length = 0; placeholders = 0;
  scrollTo(0, 0); await settle();
  await fn();
  return {steps: [...steps], placeholders};
}
"""
)

#: J1, J3, then placement with every chapter open, then J4 - one load.
_DOCUMENT = (
    "(async () => {"
    + _PRELUDE
    + r"""
  const out = {};
  out.J1 = await journey(async () => {
    await hop("verdict", $(".diagnosis")[0], false);
    await hop("first next step's Copy", $("#decision button.copy-step")[0]);
  });
  out.J3 = await journey(async () => {
    for (const b of $("section.chapter button.chapter-open")) {
      await hop("chapter " + b.getAttribute("data-chapter-open"), b);
    }
  });
  const shut = [...document.querySelectorAll("button.chapter-open")]
    .filter((b) => b.getAttribute("aria-expanded") !== "true").length;
  const head = (n) => {
    const s = n.closest("section[data-section]");
    const h = s && s.querySelector(".section-head");
    return h && h.contains(n) ? h : null;
  };
  const blockOf = {
    "button.collapse": head,
    "button.json-toggle": head,
    // `UX-1157`: the door sits just before the `dl` it describes.
    "button.describe in a head": head,
    "button.describe over a block": (n) => head(n) ? null : n.closest("h2, h3, h4")
      || (n.nextElementSibling?.matches("dl") ? n.nextElementSibling : n.parentNode),
    "button.chapter-open": (n) => n.closest(".chapter-head"),
    // `UX-1055`: the block is the tool row itself, not the whole table
    // - the Motivation's own claim is that both follow a variable run
    // of *siblings inside `.table-tools`* (the badge, preset, pager),
    // never the table's height, so the row is what "one place" means.
    "button.copy-rows": (n) => n.closest(".table-tools"),
    "select.top-n": (n) => n.closest(".table-tools"),
    "button.tools-more": (n) => n.closest(".table-tools"),
  };
  const placement = {};
  for (const [cls, find] of Object.entries(blockOf)) {
    placement[cls] = [];
    for (const n of $(cls.split(" ")[0])) {
      const b = find(n);
      if (!b) continue;
      const r = n.getBoundingClientRect(), br = b.getBoundingClientRect();
      placement[cls].push({left: r.left - br.left, right: br.right - r.right,
                           top: r.top - br.top});
    }
  }
  out.placement = {shut, classes: placement};
  // `UX-1055`: the census a dropped class used to escape. Every
  // `button`/`select` sitting *directly* in a section head, a chapter
  // head or a tool row - read off the page itself, never off
  // `blockOf`'s own keys, so a class removed from both PLACEMENT and
  // UNPLACED still shows up here. Direct children only: `button.describe`
  // owns its block, not a head (it sits just before its `dl`, per
  // `format.js`), so it is out of this census on
  // purpose; a nested one (`button.page-prev`/`-next`, inside
  // `.table-pager`) is `.table-tools`'s own row and not this one's.
  const containers = document.querySelectorAll(
    "section[data-section] .section-head, .chapter-head, .table-tools");
  const census = new Set();
  for (const root of containers) {
    for (const n of root.querySelectorAll(":scope > button, :scope > select")) {
      census.add(`${n.tagName.toLowerCase()}.${n.className.split(" ")[0]}`);
    }
  }
  out.census = [...census].sort();
  // `UX-1055`: CSS `order` can move a control on screen without moving
  // it in the Tab sequence (WCAG 2.4.3/1.3.2) - none of these controls
  // carry `tabindex`, so DOM order *is* Tab order, and this reads each
  // `.table-tools` row's controls in that order against their own
  // (top, left) reading order (rows first, left to right within a
  // wrapped row's own line).
  // A wrapped line's own items land within a few px of each other
  // (`align-items: center` staggers each by its own height); a real
  // line break is a whole row height away - 20px sits between them on
  // every measured table.
  const LINE = 20;
  out.tabOrder = [...document.querySelectorAll(".table-tools")].map((tt) => {
    const kids = [...tt.querySelectorAll("button, select, input")].filter(vis);
    const rects = kids.map((n) => n.getBoundingClientRect());
    const byTop = kids.map((_, i) => i).sort((a, b) => rects[a].top - rects[b].top);
    const lines = [];
    for (const i of byTop) {
      const line = lines.at(-1);
      if (line && rects[i].top - rects[line[0]].top < LINE) line.push(i);
      else lines.push([i]);
    }
    const visual = lines.flatMap(
      (line) => line.sort((a, b) => rects[a].left - rects[b].left));
    return { table: tt.parentNode.querySelector("table")?.getAttribute("data-table"),
             dom: kids.map((_, i) => i), visual };
  }).filter((row) => row.dom.length > 1);
  let table = null;
  // `UX-4660`: a run's other tables are drawn when they are asked for, so the journey starts where a link to one lands.
  __TABLES__
  await settle();
  out.J4 = await journey(async () => {
    // The longest table offering the full tool row (`viewstate.js`'s lookup).
    const tools = (t) => t.parentNode?.querySelector(":scope > .table-tools");
    const t = $("table[data-table]")
      // `UX-1191`: a table whose box takes a threshold, the header input it replaced.
      .filter((t) => /[<>]/.test(tools(t)?.querySelector("input.table-filter")?.placeholder ?? ""))
      .sort((a, b) => b.rows.length - a.rows.length)[0];
    const row = t && tools(t);
    row?.scrollIntoView({ block: "center" });
    await settle();
    await hop("table filter", row && $("input.table-filter", row)[0], false);
    await hop("top-n", row && $("select.top-n", row)[0], false);
    await hop("sort first header", t && $("th", t)[0]);
    await hop("copy rows", row && $("button.copy-rows", row)[0], false);
    table = t && t.getAttribute("data-table");
  });
  out.J4.table = table;
  out.chapters = [...document.querySelectorAll("nav.toc button.toc-chapter-open")]
    .map((b) => b.getAttribute("data-toc-chapter"));
  return out;
})()""".replace("__TABLES__", pages.EVERY_TABLE_JS)
)

#: J2 for one chapter: its row in the list (`UX-4654`: a phone's select), its first section's row, ?, JSON twice, fold.
_RAIL = (
    "(async () => {"
    + _PRELUDE
    + r"""
  const cid = __CHAPTER__;
  const listed = document.querySelector(`nav.toc button.toc-chapter-open[data-toc-chapter="${cid}"]`), select = document.getElementById("go-to");
  const way = [listed, select].filter(vis);
  // `UX-4495`: a question's row folds by its own line.
  const DOORS = ["button.describe", "button.json-toggle", "button.collapse, .answer-row > summary"];
  let walked = true;
  const j = await journey(async () => {
    await hop("rail row", way[0], way[0] === listed);
    if (way[0] === select) { select.value = cid; select.dispatchEvent(new Event("change", { bubbles: true })); await settle(); }
    // The chapter's first section offering all three; none walks no further.
    const owned = (sec, s) => [...sec.querySelectorAll(s)]
      .filter((n) => n.closest("section[data-section]") === sec)[0];
    const sec = $(`#chapter-${cid} > section[data-section]`).find((s) => DOORS.every((d) => owned(s, d)));
    if (!sec) { walked = false; return; }
    const own = (s) => owned(sec, s);
    // `UX-4484`: a `?` in a shut row costs the press that opens the row.
    const row = own("button.describe").closest("details:not([open])");
    if (row) await hop("row", row.querySelector("summary"));
    await hop("?", own("button.describe"));
    await hop("JSON", own("button.json-toggle"));
    await hop("JSON (close)", own("button.json-toggle"));
    await hop("fold", own(DOORS[2]));
  });
  j.ways = way.length;
  j.walked = walked;
  return j;
})()"""
)


def totals(journey):
    """`(bits, wheel px, missing labels)` over one journey's hops."""
    hops = journey["steps"]
    return (
        sum(h.get("bits", 0) for h in hops),
        sum(h.get("wheel", 0) for h in hops),
        [h["label"] for h in hops if h.get("missing")],
    )


def spread(values):
    return max(values) - min(values)


def walk(browser, uri, width, height):
    """Every journey on one page at one viewport, J2 per chapter."""
    out = browser.measure(uri, _DOCUMENT, width, height)
    out["J2"] = {
        cid: browser.measure(uri, _RAIL.replace("__CHAPTER__", json.dumps(cid)), width, height)
        for cid in out["chapters"]
    }
    return out


def build(root):
    """`{label: file uri}` under `root`, a fixed-length path: the page
    prints the run's path, and a longer one wraps differently."""
    made = {}
    into = root / "macro_micro"
    made["macro_micro"] = pages.export_uri(pages.FIXTURES["macro_micro"], into, "macro_micro.html")
    for label, make in _BUILD.items():
        into = root / label
        made[label] = pages.in_place_uri(make(into), into, f"{label}.html")
    return made


@pytest.fixture(scope="module")
def browser():
    with Browser(chrome) as opened:
        yield opened


@pytest.fixture(scope="module")
def walked(browser):
    root = pathlib.Path(f"/tmp/bga-travel-{os.getpid():010d}")
    shutil.rmtree(root, ignore_errors=True)
    try:
        uris = build(root)
        yield {(label, size): walk(browser, uris[label], *size) for label in LABELS for size in VIEWPORTS}
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _page(size):
    return f"{size[0]}x{size[1]}"


@needs_browser
@pytest.mark.parametrize("label", LABELS)
@pytest.mark.parametrize("size", VIEWPORTS, ids=_page)
@pytest.mark.parametrize("cls", PLACEMENT)
def test_a_control_class_sits_at_one_place(walked, label, size, cls):
    placement = walked[label, size]["placement"]
    assert placement["shut"] == 0, f"{label}: J3 left chapters shut"
    rows = placement["classes"][cls]
    if (label, cls) in UNBOXED:
        assert rows == [], f"{label} grew a filter box; drop its row here"
        return
    assert rows, f"{label} at {_page(size)}: no visible {cls} in its block"
    dx = min(spread([r["left"] for r in rows]), spread([r["right"] for r in rows]))
    dy = spread([r["top"] for r in rows])
    assert dx <= SPREAD, (
        f"{label} at {_page(size)}: {len(rows)} {cls}, offset in its block "
        f"spreads dx {dx:.1f}px > {SPREAD}px (styleguide §3l)"
    )
    if cls not in DX_ONLY:
        assert dy <= SPREAD, (
            f"{label} at {_page(size)}: {len(rows)} {cls}, offset in its "
            f"block spreads dy {dy:.1f}px > {SPREAD}px (styleguide §3l)"
        )


@needs_browser
@pytest.mark.parametrize("label", LABELS)
@pytest.mark.parametrize("size", VIEWPORTS, ids=_page)
def test_every_control_class_a_head_or_row_holds_is_placed(walked, label, size):
    """The gap UX-1042's verifier found: PLACEMENT and UNPLACED losing
    a class together reds nothing on their own - this reads the page's
    own heads and tool rows instead, so a dropped class still shows."""
    census = walked[label, size]["census"]
    unplaced = sorted(set(census) - {cls.split(" ")[0] for cls in PLACEMENT})
    assert not unplaced, (
        f"{label} at {_page(size)}: {unplaced} sit in a section head, "
        f"chapter head or table row but are not in PLACEMENT (styleguide "
        f"§3l)"
    )


@needs_browser
@pytest.mark.parametrize("label", LABELS)
@pytest.mark.parametrize("size", VIEWPORTS, ids=_page)
def test_a_table_tools_row_tabs_in_its_own_reading_order(walked, label, size):
    """WCAG 2.4.3/1.3.2: Tab order must match visual order. CSS `order`
    can hold `copy-rows`/`top-n` at one place on screen while leaving
    them where they always were in the DOM - this reds that, not just
    the dx bound `test_a_control_class_sits_at_one_place` reads."""
    rows = walked[label, size]["tabOrder"]
    assert rows, f"{label} at {_page(size)}: no multi-control table row"
    offenders = [r["table"] for r in rows if r["dom"] != r["visual"]]
    assert not offenders, (
        f"{label} at {_page(size)}: tables {offenders} - Tab order does "
        f"not match reading order in their tool row (styleguide §3l, "
        f"WCAG 2.4.3/1.3.2)"
    )


@needs_browser
@pytest.mark.parametrize("label", LABELS)
@pytest.mark.parametrize("size", VIEWPORTS, ids=_page)
@pytest.mark.parametrize("name", ["J1", "J2", "J3", "J4"])
def test_a_journey_stays_under_its_budget(walked, label, size, name):
    out = walked[label, size]
    if name == "J2":
        runs = out["J2"]
        assert all(j["ways"] == 1 for j in runs.values()), (
            f"{label} at {_page(size)}: the list and the select are not one of the two"
        )
        unwalked = sorted(c for c, j in runs.items() if not j["walked"])
        assert unwalked == UNOFFERED[label], (
            f"{label}: chapters with no section offering ?, JSON and fold are {unwalked}, not {UNOFFERED[label]}"
        )
        walks = [totals(j) for j in runs.values() if j["walked"]]
    else:
        walks = [totals(out[name])]
    missing = [m for w in walks for m in w[2]]
    assert not missing, f"{label} at {_page(size)}: {name} lost hops {missing}"
    bits = max(w[0] for w in walks)
    wheel = max(w[1] for w in walks)
    base_bits, base_wheel = MEASURED[label, size[0]][name]
    assert bits <= base_bits + HEADROOM_BITS, (
        f"{label} at {_page(size)}: {name} is {bits:.2f} Fitts bits, measured "
        f"{base_bits} + {HEADROOM_BITS} (styleguide §3l)"
    )
    assert wheel <= base_wheel * HEADROOM_WHEEL, (
        f"{label} at {_page(size)}: {name} needs {wheel}px of wheel, measured "
        f"{base_wheel} x {HEADROOM_WHEEL} (styleguide §3l)"
    )


@needs_browser
@pytest.mark.parametrize("label", LABELS)
@pytest.mark.parametrize("size", VIEWPORTS, ids=_page)
def test_no_journey_reads_a_placeholder(walked, label, size):
    """UX-1160: a hop across an undrawn section reads its 600 px
    placeholder, not the page - every journey walks the laid-out page."""
    out = walked[label, size]
    runs = {name: out[name] for name in ("J1", "J3", "J4")}
    runs.update({f"J2 {cid}": j for cid, j in out["J2"].items()})
    lazy = {name: j["placeholders"] for name, j in runs.items() if j["placeholders"]}
    assert not lazy, f"{label} at {_page(size)}: sections at their intrinsic-size placeholder while walked: {lazy}"
