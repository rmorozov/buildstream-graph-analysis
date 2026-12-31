"""UX-1203: the page's tools and the pager read as one set; a step, Back and the card folds keep their order.

Measured on the 1,202-element page at `ce7e193c`: "Copy link to this
view" 93x81 on three lines beside a 15 px label; Prev and Next 0 px apart
in a 15 px pager; the sort glyph on the header, outside its button; rail
Next from `latent_heavies` landed on `wall_clock_share_us`; Back kept a
filter its entry lacked; Expand all pushed nothing; an opened Binaries
fold sat beside the closed one; the elided-elements line sat atop the report.
Next after a pressed `latent_heavies` entry also skipped `joint_saving`.
`UX-1209`: the Markdown checkbox was 24x24 beside a 20 px line; now 13x13 inside a 24 px label.

`UX-4654`: the tools are rows of the page's menu and a step is a question, `[` and `]`.

Styleguide §3l.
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

SMALL_PX = 13

_LOOK = r"""
(async () => {
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  document.querySelector("#run-menu .row-menu").open = true;
  await wait(100);
  const lines = (node) => {
    const tops = new Set();
    const walk = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
    for (let text = walk.nextNode(); text; text = walk.nextNode()) {
      if (!text.textContent.trim()) continue;
      const range = document.createRange();
      range.selectNodeContents(text);
      for (const r of range.getClientRects()) tops.add(Math.round(r.top));
    }
    return tops.size;
  };
  const px = (node) => parseFloat(getComputedStyle(node).fontSize);
  const tools = [...document.querySelectorAll("#run-menu .menu-list > :is(button, label)")]
    .map((n) => ({ text: n.textContent.trim(), px: px(n), lines: lines(n) }));
  for (const box of document.querySelectorAll("section.chapter")) box.setAttribute("data-open", "true");
  for (const s of document.querySelectorAll("section[data-section][hidden]")) s.removeAttribute("hidden");
  await wait(300);
  const pagers = [...document.querySelectorAll(".table-pager")].filter((p) => p.offsetParent).map((p) => {
    const [prev, next] = [p.querySelector(".page-prev"), p.querySelector(".page-next")];
    return { px: px(p), gap: next.getBoundingClientRect().left - prev.getBoundingClientRect().right };
  });
  const sorted = [...document.querySelectorAll("th[aria-sort]")].map((th) => ({
    th: getComputedStyle(th, "::after").content,
    button: getComputedStyle(th.querySelector("button.th-sort"), "::after").content }));
  return { tools, pagers, sorted };
})()
"""

_FOLDS = r"""
(async () => {
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  const out = [];
  for (const card of document.querySelectorAll("section[data-element]")) {
    const row = card.querySelector(":scope > .element-row");
    row.open = true;
    const [one, two] = [row.querySelector(':scope > details[data-fold="element-ties"]'),
                        row.querySelector(':scope > details[data-fold="element-maps"]')];
    if (!one || !two) continue;
    // `UX-4621`: two to four folds share the line, so an opened one stands under the whole of it.
    const folds = [...row.children].filter((node) => node.matches("details"));
    card.closest("section.chapter")?.setAttribute("data-open", "true");
    card.removeAttribute("hidden");
    for (const opened of [two, one]) {
      opened.open = true;
      await wait(50);
      out.push({ uid: card.getAttribute("data-element"), opened: opened.getAttribute("data-fold"),
                 dx: Math.round(opened.getBoundingClientRect().left - Math.min(...folds.map((fold) => fold.getBoundingClientRect().left))),
                 under: folds.slice(0, folds.indexOf(opened)).every((fold) => fold.getBoundingClientRect().bottom <= opened.getBoundingClientRect().top + 1) });
      opened.open = false;
    }
  }
  return out;
})()
"""

#: Forward to the last question, a press at a time, each landed: the mark follows the page between presses.
_STEP = r"""
(async () => {
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  const here = () => document.querySelector(".toc li[data-current]").dataset.chapter;
  const want = [...document.querySelectorAll(".toc li[data-chapter]")].map((li) => li.dataset.chapter);
  const seen = [here()];
  for (let i = 1; i < want.length; i += 1) {
    document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "]", bubbles: true }));
    await wait(500);
    seen.push(here());
  }
  return { want, seen };
})()
"""

#: A question pressed in the list, not stepped to, and the page moved a little: a step goes to the one after it.
_CLICKED = r"""
(async () => {
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  const rows = [...document.querySelectorAll(".toc li[data-chapter]")];
  const here = () => document.querySelector(".toc li[data-current]").dataset.chapter;
  rows[2].querySelector("button").click();
  await wait(500);
  scrollBy(0, 10);
  await wait(300);
  const mark = here();
  document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "]", bubbles: true }));
  await wait(500);
  return { pressed: rows[2].dataset.chapter, mark, want: rows[3].dataset.chapter, seen: here() };
})()
"""

_HISTORY = r"""
(async () => {
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  const press = (text) => [...document.querySelectorAll("#run-menu button")]
    .find((b) => b.textContent.trim() === text).click();
  const open = () => [...document.querySelectorAll("section.chapter")].map((c) => c.getAttribute("data-open")).join();
  // Padding, so a Back the page did not push stays in this document.
  for (let i = 0; i < 4; i += 1) history.pushState(null, "", location.href);
  const go = (step) => new Promise((done) => {
    addEventListener("popstate", () => setTimeout(done, 800), { once: true });
    history.go(step);
  });
  const back = () => go(-1);
  // A mark on the entry, not `history.length`: a shared tab is capped at 50 entries.
  const mark = (name) => history.replaceState({ ...history.state, mark: name }, "");
  const out = { folds: open() };
  mark("start");
  press("Open everything");
  await wait(500);
  out.expand = history.state?.mark ?? "pushed";
  const expanded = open();
  mark("expanded");
  press("Shut everything");
  await wait(500);
  out.collapse = history.state?.mark ?? "pushed";
  const collapsed = open();
  await back();
  out.back = [history.state?.mark, open() === expanded];
  await back();
  out.back.push(history.state?.mark, open() === out.folds);
  // Forward re-applies each entry's folds: Collapse all left them shut.
  await go(1);
  out.forward = [open() === expanded];
  await go(1);
  out.forward.push(open() === collapsed);
  EVERY_TABLE
  const box = document.querySelector(".table-tools input.table-filter");
  if (!box) return { ...out, box: null };
  const link = (id) => { const a = document.querySelector("main a").cloneNode(true); a.href = `#${id}`; document.body.append(a); a.click(); };
  const ids = [...document.querySelectorAll("section.chapter section[data-section][id]")].filter((s) => !s.closest("details")).map((s) => s.id);
  link(ids[0]);
  await wait(500);
  const at = location.hash;
  box.value = "zzz-no-such-row";
  box.dispatchEvent(new Event("input", { bubbles: true }));
  await wait(300);
  out.filtered = location.hash !== at;
  // A followed link is no traversal: its filter stays, in the box and in the hash.
  link(ids.find((id) => `#${id}` !== at.split("~")[0]));
  await wait(500);
  out.kept = [box.value, atob(location.hash.split("~")[1] ?? "").includes("zzz-no-such-row")];
  await back();
  await back();
  out.box = box.value;
  return out;
})()
"""

_NARROW = r"""
(async () => {
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  for (let i = 0; i < 4; i += 1) history.pushState(null, "", location.href);
  const last = [...document.querySelectorAll("#go-to option")].at(-1).value;
  const select = document.getElementById("go-to");
  select.value = last;
  select.dispatchEvent(new Event("change", { bubbles: true }));
  await wait(800);
  const anchor = document.getElementById(`chapter-${last}`);
  const down = Math.round(anchor.getBoundingClientRect().top + scrollY);
  const was = Math.round(anchor.getBoundingClientRect().top);
  [...document.querySelectorAll("#run-menu button")].find((b) => b.textContent.trim() === "Open everything").click();
  await wait(500);
  await new Promise((done) => {
    addEventListener("popstate", () => setTimeout(done, 800), { once: true });
    history.back();
  });
  return { down, was, height: innerHeight, back: Math.round(anchor.getBoundingClientRect().top) };
})()
"""

#: `UX-4620`: a row with no card of its own yet opens one, so no line says elements go without.
_BARE = r"""
(async () => {
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  document.querySelector("[data-all='false']").click();
  await wait(800);
  const has = (uid) => [...document.querySelectorAll("section[data-element]")].find((one) => one.getAttribute("data-element") === uid);
  const rows = [...document.querySelectorAll('#elements table[data-table="elements"] > tbody > tr[data-element]')];
  const row = rows.find((one) => !has(one.getAttribute("data-element")));
  const uid = row?.getAttribute("data-element");
  row?.querySelector("a[href^='#element-']")?.click();
  await wait(800);
  return { note: Boolean(document.querySelector("[data-elided]")), uid: uid ?? null,
           under: row?.nextElementSibling?.querySelector("section[data-element]")?.getAttribute("data-element") ?? null };
})()
"""


@pytest.fixture(scope="module")
def uris(tmp_path_factory):
    found = pages.pages(tmp_path_factory, "oneset")
    return {**found, "big": pages.two_plane_uri(("--layers", "20", "--width", "60"))}


@pytest.fixture(scope="module")
def browser():
    if chrome is None:
        pytest.skip(NO_BROWSER)
    with Browser(chrome) as opened:
        yield opened


@needs_browser
@pytest.mark.parametrize("width", [1440, 390])
@pytest.mark.parametrize("label", ["golden", "macro_micro", "big"])
def test_the_menu_s_tools_and_the_pager_share_one_size_and_line(browser, uris, label, width):
    got = browser.measure(uris[label], _LOOK, width=width, height=844)
    assert len(got["tools"]) >= 4, got["tools"]
    assert [t for t in got["tools"] if t["px"] != SMALL_PX or t["lines"] != 1] == [], got["tools"]
    assert [p for p in got["pagers"] if p["px"] != SMALL_PX or p["gap"] <= 0] == [], got["pagers"]
    if label == "big":
        assert got["pagers"] and got["sorted"], got
    for head in got["sorted"]:
        assert head["th"] in ("none", '""') and head["button"].strip('"').strip() in "▲▼", head


_BOX = r"""
(async () => {
  document.querySelector("#run-menu .row-menu").open = true;
  await new Promise((done) => setTimeout(done, 100));
  const box = document.querySelector("input.copy-markdown");
  const label = box.closest("label");
  const b = box.getBoundingClientRect(), l = label.getBoundingClientRect();
  return { box: [b.width, b.height], label: [l.width, l.height],
           line: parseFloat(getComputedStyle(label).lineHeight) };
})()
"""


@needs_browser
@pytest.mark.parametrize("width", [1440, 390])
@pytest.mark.parametrize("label", ["golden", "macro_micro"])
def test_the_markdown_box_is_its_label_s_line(browser, uris, label, width):
    got = browser.measure(uris[label], _BOX, width=width, height=844)
    assert got["box"][1] <= got["line"] + 0.01, got
    assert got["label"][1] >= 24, got


@needs_browser
def test_an_opened_card_fold_sits_under_its_sibling(browser, uris):
    got = browser.measure(uris["macro_micro"], _FOLDS, width=1440, height=900)
    assert got, "a card with both folds"
    assert [f for f in got if f["dx"] != 0 or not f["under"]] == [], got


@needs_browser
@pytest.mark.parametrize("width", [1440, 390])
def test_a_step_visits_every_question_in_order(browser, uris, width):
    got = browser.measure(uris["big"], _STEP, width=width, height=844)
    assert len(got["want"]) >= 5 and got["seen"] == got["want"], got


@needs_browser
@pytest.mark.parametrize("width", [1440, 390])
def test_a_step_after_a_pressed_question_goes_to_the_one_after_it(browser, uris, width):
    got = browser.measure(uris["big"], _CLICKED, width=width, height=844)
    assert got["mark"] == got["pressed"] and got["seen"] == got["want"], got


@needs_browser
@pytest.mark.parametrize("label", ["golden", "macro_micro", "big"])
def test_expand_and_collapse_push_one_entry_and_back_drops_the_filter(browser, uris, label):
    got = browser.measure(uris[label], _HISTORY.replace("EVERY_TABLE", pages.EVERY_TABLE_JS), width=1440, height=900)
    assert got["expand"] == got["collapse"] == "pushed", got
    assert got["back"] == ["expanded", True, "start", True], got
    assert got["forward"] == [True, True], got
    if label != "golden":  # golden has no table long enough for a filter
        assert got["filtered"] and got["kept"] == ["zzz-no-such-row", True], got
        assert got["box"] == "", got


@needs_browser
def test_back_after_the_narrow_menu_s_open_everything_lands_the_reader_s_anchor(browser, uris):
    got = browser.measure(uris["big"], _NARROW, width=390, height=844)
    assert got["down"] > 2 * got["height"], got
    assert abs(got["back"] - got["was"]) <= 24, got


@needs_browser
def test_an_element_with_no_card_opens_one_under_its_row(browser, uris):
    got = browser.measure(uris["big"], _BARE, width=1440, height=900)
    assert got["uid"] and got["under"] == got["uid"], got
    assert not got["note"], got
