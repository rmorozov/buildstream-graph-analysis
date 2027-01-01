"""UX-1177: the search finds every question the side list has, and every named fold and view under them.

Chromium on the 114-element two-plane run at 1440: every question is an answer under its own text, an
answer that is a fold opens it and one that is a view picks it, the level folds' summaries read apart,
the Top-N select's name is a phrase, and a partial uid several elements share says how many. On the
heavy-binary page a press lands an element's card, a mounted binary row and a row past the bound at
the target's scroll margin, below its table's stuck tools for a row.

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

_WALK = r"""
(async () => {
  const turn = (ms = 50) => new Promise((done) => setTimeout(done, ms));
  const text = (node) => (node?.textContent ?? "").replace(/\s+/g, " ").trim();
  const jump = document.getElementById("jump");
  const hits = (typed) => {
    jump.value = typed;
    jump.dispatchEvent(new Event("input", { bubbles: true }));
    return [...document.querySelectorAll(".jump-hits button[data-jump]")].map(text);
  };
  const rail = [...document.querySelectorAll("nav.toc button")].map(text);
  const missed = rail.filter((entry) => !hits(entry).includes(entry));
  const typed = Object.fromEntries(["level 3", "critical", "leaves"].map((q) => [q, hits(q)]));
  hits("");
  const levels = [...document.querySelectorAll('#parallelism details.map[data-fold-path$=".elements"] > summary')]
    .map(text);
  const select = document.querySelector('select.top-n[aria-label^="Rows shown: Level 1"]')
    ?? document.querySelector('table[data-table="levels.1.elements"]')?.closest(".map-table")
      ?.querySelector("select.top-n");
  const press = async (typed, entry) => {
    hits(typed);
    const hit = [...document.querySelectorAll(".jump-hits button[data-jump]")].find((b) => text(b) === entry);
    hit?.click();
    await turn(300);
    return hit?.getAttribute("data-jump") ?? null;
  };
  const link = await press("level 3", "Elements · Level 3");
  const fold = document.getElementById(link ?? "");
  const hash = location.hash;
  const view = [...document.querySelectorAll("#elements select.preset-view option")].find((o) => o.textContent.startsWith("Leaves"));
  await press("leaves", view.textContent);
  const picked = view.closest("select").value === view.value;
  const ask = document.querySelector("[data-role=query-element]");
  const note = document.getElementById(ask?.getAttribute("aria-describedby") ?? "");
  let partial = null;
  if (ask) {
    const population = Number(ask.getAttribute("data-population"));
    const uids = [...document.querySelectorAll(`#${ask.getAttribute("list")} option`)].map((o) => o.value);
    const needle = "mod00";
    ask.value = needle;
    ask.dispatchEvent(new Event("input", { bubbles: true }));
    await turn();
    partial = { needle, population, says: text(note), sample: uids.slice(0, 3) };
  }
  return { rail, missed, typed, levels, selectName: select?.getAttribute("aria-label") ?? null,
           linked: link, open: fold?.open ?? null, hash, picked, partial };
})()
"""

# A press from rest, then the target's top against its section's scroll margin (where a rail press
# lands): an element's card, a mounted binary row, and a binary the bound left unmounted.
_LAND = r"""
(async () => {
  const turn = (ms = 50) => new Promise((done) => setTimeout(done, ms));
  const jump = document.getElementById("jump");
  const press = (key) => {
    jump.value = key;
    jump.dispatchEvent(new Event("input", { bubbles: true }));
    [...document.querySelectorAll(".jump-hits button[data-jump]")].find((b) => b.getAttribute("data-jump") === key)
      ?.click();
  };
  // `UX-4660`: no binary has a row at rest: its table is drawn as the jump lands, bounded, so a late name is one the bound leaves out.
  const names = [];
  for (let i = 0; !names.length && i < 1000; i += 1) {
    jump.value = `lognormal-${String(KIND === "unmounted" ? 999 - i : i).padStart(3, "0")}`;
    jump.dispatchEvent(new Event("input", { bubbles: true }));
    names.push(...[...document.querySelectorAll(".jump-hits button[data-jump^='lognormal-']")]
      .map((b) => b.getAttribute("data-jump")).filter((name) => !document.querySelector(`[data-binary="${name}"]`)));
  }
  const key = KIND === "element" ? [...document.querySelectorAll("#elements [data-element]")].pop()?.getAttribute("data-element") : names[0];
  // `UX-1260`: the side list beside the report as it is pressed.
  const rail = Boolean(document.querySelector(".toc")?.checkVisibility());
  press(key);
  await turn(1200);
  const at = KIND === "element"
    ? document.getElementById(`element-${key.replace(/[^\w-]+/g, "-")}`)
    : document.querySelector(`${location.hash.split("~")[0]} [data-binary="${key}"]`);
  const section = parseFloat(getComputedStyle(at?.closest("section[data-section]") ?? document.body).scrollMarginTop);
  // `UX-4620`: a card under its row lands with the row below the table's tools.
  const tools = at?.tagName === "TR" || at?.closest("tr.card-row") ? at.closest("table")?.parentNode?.querySelector(":scope > .table-tools") : null;
  const stuck = tools && getComputedStyle(tools).position === "sticky" ? tools.getBoundingClientRect().bottom : 0;
  const table = at?.tagName === "TR" ? at.closest("table") : null;
  const shown = table ? [...table.querySelectorAll(":scope > tbody > tr")].filter((r) => r.offsetParent).length : null;
  return { kind: KIND, rail, key, stuck: Math.round(stuck), shown, top: Math.round((at?.closest("tr.card-row")?.previousElementSibling ?? at)?.getBoundingClientRect().top ?? -1),
           margin: Math.round(Math.max(section, stuck)), section: Math.round(section), fromEnd: Math.round(document.documentElement.scrollHeight - innerHeight - scrollY),
           tag: at?.tagName ?? null, hash: location.hash.split("~")[0] };
})()
"""


@pytest.fixture(scope="module")
def landed(tmp_path_factory):
    into = tmp_path_factory.mktemp("ux1177-heavy")
    uri = pages.export_uri(pages.heavy_binary_run(into), into / "page")
    with Browser(find_chrome()) as browser:
        return [
            browser.measure(uri, f"const KIND = {kind!r};" + _LAND, 1440, 900)
            for kind in ("element", "binary", "unmounted")
        ]


@pytest.fixture(scope="module")
def walked(tmp_path_factory):
    with Browser(find_chrome()) as browser:
        return browser.measure(pages.two_plane_uri(pages.REVIEW_SHAPE), _WALK, 1440, 900)


@needs_browser
class TestJumpFindsWhatTheRailLists:
    def test_every_question_in_the_list_is_an_answer(self, walked):
        assert len(walked["rail"]) >= 5, walked["rail"]
        assert walked["missed"] == [], walked["missed"]

    def test_the_words_a_reader_types_find_the_folds_and_the_views(self, walked):
        typed = walked["typed"]
        assert "Elements · Level 3" in typed["level 3"], typed
        assert any("critical path" in hit.lower() for hit in typed["critical"]), typed
        assert any(hit.startswith("Leaves") for hit in typed["leaves"]), typed

    def test_an_answer_that_is_a_fold_opens_it_and_a_view_picks_it(self, walked):
        assert walked["linked"] and walked["hash"].split("~")[0] == f"#{walked['linked']}", walked
        assert walked["open"] is True and walked["picked"] is True, walked

    def test_each_level_fold_names_its_level(self, walked):
        levels = walked["levels"]
        assert len(levels) == 8, levels
        assert len(set(levels)) == 8, levels
        assert "Elements · Level 3 · 1 level, 14 rows" in levels, levels

    def test_the_rows_shown_select_reads_as_a_phrase(self, walked):
        assert walked["selectName"] == "Rows shown: Level 1 elements", walked["selectName"]

    def test_a_partial_uid_says_how_many_it_matched(self, walked):
        partial = walked["partial"]
        assert partial is not None, walked
        count = int(partial["says"].split(" ")[0].replace(",", ""))
        assert 1 < count < partial["population"], partial
        assert partial["says"].startswith(f"{count} elements match \"{partial['needle']}\""), partial

    def test_a_jump_lands_on_its_target(self, landed):
        for target in landed:
            assert target["key"] and target["tag"], landed
            # `UX-4486`: a card is short, so one near the foot lands where the page ends.
            assert abs(target["top"] - target["margin"]) <= 8 or target["fromEnd"] == 0 and target["top"] < 850, str(
                target
            )
        # `UX-1225`: a binary lands on its own table filtered to it, so its tools sit above the row, not over it.
        assert all(t["hash"] == "#table-by_binary" for t in landed if t["tag"] == "TR"), landed
        rows = [t for t in landed if t["tag"] == "TR"]
        assert rows, landed
        # `UX-1235`: the stuck tools are measured, not the hash: their bottom clears the row, one row is shown.
        assert all(0 < t["stuck"] <= t["top"] + 1 and t["shown"] == 1 for t in rows), rows

    def test_a_binary_lands_below_the_tools_beside_the_list_at_1440(self, landed):
        """`UX-1260`: the side list in sight, the row under the stuck tools, one row shown."""
        rows = [t for t in landed if t["kind"] != "element"]
        assert len(rows) == 2 and all(t["rail"] for t in rows), rows
        for t in rows:
            assert t["tag"] == "TR" and t["hash"] == "#table-by_binary" and t["shown"] == 1, t
            # `UX-4495`: rows shorten the chapter, so a landing near the foot is where the page ends, still under the tools.
            assert abs(t["top"] - max(t["section"], t["stuck"])) <= 8 or t["fromEnd"] == 0 and t["top"] < 850, t
            assert 0 < t["stuck"] <= t["top"] + 1, t
