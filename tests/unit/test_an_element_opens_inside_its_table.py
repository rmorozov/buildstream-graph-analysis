"""UX-4620, UX-4621, UX-4622, UX-4623: one list of elements, each question once, a foot of one-line rows, the path to scale.

Styleguide §3q.
"""

import base64
import json
import os
import re
import shutil
import subprocess
import zlib
from pathlib import Path

import pytest

from bga import shown
from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)
REPO = Path(__file__).resolve().parents[2]

_READ = r"""
(async () => {
  const frames = async (n) => { for (let i = 0; i < n; i += 1) await new Promise((d) => requestAnimationFrame(d)); };
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  await frames(10);
  const shut = [...document.querySelectorAll('section.chapter[data-open="false"]')].map((box) => {
    const button = box.querySelector("[data-chapter-open]");
    return { key: box.dataset.chapter, text: button.textContent.trim(), label: button.getAttribute("aria-label"),
      height: box.getBoundingClientRect().height, answer: box.querySelector(".chapter-answer")?.textContent ?? "" };
  });
  document.querySelector('section.chapter[data-open="false"] .chapter-head h2').click();
  await frames(4);
  const pressed = document.querySelectorAll('section.chapter[data-open="false"]').length;
  for (const b of document.querySelectorAll('section.chapter[data-open="false"] [data-chapter-open]')) b.click();
  await frames(20);
  const table = () => document.querySelector('#elements table[data-table="elements"]');
  const rows = () => [...table().tBodies[0].children].filter((tr) => tr.dataset.element);
  const name = (uid) => rows().find((tr) => tr.dataset.element === uid)?.querySelector('td[data-column="element"]');
  const state = (uid) => {
    const card = document.querySelector(`section[data-element="${uid}"]`), row = card?.closest("tr.card-row");
    return { open: card?.querySelector("details.element-row")?.open ?? null, under: row?.previousElementSibling?.dataset.element ?? null,
      seen: card?.checkVisibility() ?? false, rows: document.querySelectorAll("tr.card-row").length,
      told: name(uid)?.querySelector("a.inspect")?.getAttribute("aria-expanded") ?? null, hash: location.hash };
  };
  const loose = [...document.querySelectorAll("section.chapter > section[data-element]")].filter((n) => n.getAttribute("hidden") !== "until-found" || n.getBoundingClientRect().height > 1).length;
  const uid = rows().find((tr) => document.querySelector(`section[data-element="${tr.dataset.element}"] .advice`)).dataset.element, before = scrollY, was = history.length;
  name(uid).click();
  await frames(6);
  const opened = state(uid), moved = scrollY - before, entries = history.length - was;
  const card = document.querySelector(`section[data-element="${uid}"]`);
  const order = [...card.querySelectorAll(".advice, .element-advice, .facts, [data-focus-element], details[data-fold]")]
    .filter((n) => !n.classList.contains("element-row")).map((n) => n.matches(".facts") ? "figures" : n.matches("button") ? "button" : n.matches("details") ? "fold" : "advice");
  const figures = card.querySelector(".facts").textContent.split(" \u00b7 ");
  const head = table().querySelector('th[data-column="element"] button, th[data-column="element"]');
  head.click();
  await frames(6);
  const away = state(uid);
  const many = table().parentNode.querySelector("select.top-n");
  many.value = ""; many.dispatchEvent(new Event("change", { bubbles: true }));
  await frames(6);
  const sorted = state(uid);
  const box = table().parentNode.querySelector("input.table-filter");
  let filtered = null, back = null;
  if (box) {
    const other = rows().find((tr) => tr.dataset.element !== uid).dataset.element;
    box.value = `element:${other}`; box.dispatchEvent(new Event("input", { bubbles: true }));
    await frames(6);
    filtered = state(uid);
    box.value = ""; box.dispatchEvent(new Event("input", { bubbles: true }));
    await frames(6);
    back = state(uid);
  }
  name(uid)?.click();
  await frames(6);
  const closed = state(uid);
  location.hash = `#${card.id}`;
  await wait(300);
  const row = card.closest("tr.card-row")?.previousElementSibling?.getBoundingClientRect();
  const linked = { ...state(uid), top: row?.top ?? null };
  const stands = Object.fromEntries([...document.querySelectorAll("section[data-element]")].filter((n) => n.querySelector(".element-row > summary > .why")).map((n) => [n.dataset.element, n.querySelector(".element-row > summary > .why").textContent.trim()]));
  const questions = [...document.querySelectorAll("section.chapter > section")].filter((n) => !n.dataset.element).map((n) => n.dataset.section);
  const parts = [...document.querySelectorAll("section.chapter > section > section, section.chapter > section > details > section")].filter((n) => !n.dataset.element)
    .map((n) => [n.parentElement.closest("[data-section]").dataset.section, n.dataset.section]);
  const nothing = [...document.querySelectorAll('[data-section^="nothing-"]')].map((n) => ({ key: n.dataset.section, held: n.querySelectorAll("section").length,
    said: n.querySelector(".section-answer").textContent.split(" \u00b7 ").length, height: n.getBoundingClientRect().height }));
  const loners = [...document.querySelectorAll("section.chapter")].map((n) => [...n.children].filter((k) => k.hasAttribute("data-nothing")).length);
  // `UX-4658`: a line an element, each at its place along the path.
  document.querySelector("#critical_path_detail > details").dispatchEvent(new Event("toggle"));
  document.querySelector("#critical_path_detail .more-lines")?.click();
  const bars = Object.fromEntries([...document.querySelectorAll("#critical_path_detail .bar-line:not(.bar-head)")].map((n) => {
    const at = getComputedStyle(n.querySelector(".track > span")); return [n.querySelector("a").textContent, [parseFloat(at.getPropertyValue("--from")), parseFloat(at.getPropertyValue("--w"))]]; }));
  const wide = document.documentElement.scrollWidth - innerWidth;
  // A long name wraps before the time beside it.
  const long = rows()[0], link = long.querySelector('td[data-column="element"]');
  const words = [...link.childNodes].flatMap((n) => [n, ...n.childNodes]).filter((n) => n.nodeType === 3 && n.data.includes(".bst")).at(-1);
  words.data = "components/_private/a-name-as-long-as-real-ones-stage1.bst";
  const range = document.createRange(); range.selectNodeContents(words);
  const run = range.getBoundingClientRect().right - long.querySelector('td[data-column="element_durations"]').getBoundingClientRect().left;
  // A control of its own in the cell does its own work: the fold a name past 160 characters is, a button, a link.
  const own = {}, last = rows().at(-1), held = last.querySelector('td[data-column="element"]');
  for (const [kind, html] of [["fold", '<details class="long-text"><summary>cut</summary><p class="full-text">whole</p></details>'], ["button", "<button>x</button>"], ["link", '<a href="#findings">x</a>']]) {
    held.insertAdjacentHTML("beforeend", html);
    const node = held.lastElementChild;
    const cancelled = (target) => { let said = null; addEventListener("click", (event) => { said = event.defaultPrevented; event.preventDefault(); }, { once: true, capture: false });
      target.click(); return said; };
    const target = kind === "fold" ? node.firstElementChild : node;
    own[kind] = [cancelled(target), state(last.dataset.element).open ?? false];
    if (kind === "fold") { target.click(); own.opens = node.open; own.text = [cancelled(node.lastElementChild), state(last.dataset.element).open ?? false]; }
    node.remove();
  }
  return { own, shut, pressed, loose, uid, opened, moved, entries, order, figures, away, sorted, filtered, back, shut_again: closed, linked, stands, questions, parts, nothing, loners, bars, wide, run };
})()
"""


def payload(uri):
    text = Path(uri.removeprefix("file://")).read_text(encoding="utf-8")
    packed = re.search(r'id="bga-report-gz">([^<]*)</script>', text)
    if not packed:
        return json.loads(re.search(r'id="bga-report">(.*?)</script>', text, re.S).group(1))
    return json.loads(zlib.decompress(base64.b64decode(packed.group(1)), 47))


@pytest.fixture(scope="module")
def got():
    uri = pages.two_plane_uri(pages.REVIEW_SHAPE)
    said = payload(uri)
    kept = {
        "path": said["critical_path_detail"],
        "took": said["elements"]["element_durations"],
        "head": said["headline"],
    }
    with Browser(chrome) as browser:
        yield {
            width: {**browser.measure(uri, _READ, width, height), "payload": kept}
            for width, height in ((1440, 900), (390, 844))
        }


@needs_browser
@pytest.mark.parametrize("width", [1440, 390])
class TestAnElementOpensInsideItsTable:
    def test_a_press_on_its_name_opens_its_card_under_its_row(self, got, width):
        seen = got[width]
        assert seen["loose"] == 0, "shut cards stand as a second list"
        opened = seen["opened"]
        assert opened["open"] and opened["under"] == seen["uid"] and opened["seen"] and opened["rows"] == 1, opened
        assert opened["told"] == "true" and seen["entries"] == 0 and abs(seen["moved"]) < 2, seen["moved"]
        closed = seen["shut_again"]
        assert not closed["open"] and closed["rows"] == 0 and closed["told"] == "false", closed

    def test_a_control_inside_the_name_keeps_its_own_press(self, got, width):
        own = got[width]["own"]
        assert own.pop("opens") is True, own
        assert own == dict.fromkeys(("fold", "text", "button", "link"), [False, False]), own

    def test_a_long_name_does_not_run_into_its_time(self, got, width):
        assert got[width]["run"] <= 0, got[width]["run"]

    def test_a_sort_keeps_the_card_with_its_row_and_a_filter_does_not_lose_it(self, got, width):
        seen = got[width]
        assert seen["away"]["open"] and seen["away"]["under"] is None and seen["away"]["seen"], seen["away"]
        assert seen["sorted"]["under"] == seen["uid"], seen["sorted"]
        assert seen["filtered"]["open"] and seen["filtered"]["under"] is None and seen["filtered"]["seen"], seen[
            "filtered"
        ]
        assert seen["back"]["under"] == seen["uid"], seen["back"]

    def test_a_link_lands_on_its_row(self, got, width):
        linked = got[width]["linked"]
        assert linked["open"] and linked["under"] == got[width]["uid"], linked
        assert 0 <= linked["top"] < 300, linked  # clear of the page's own bar, in the first third

    def test_a_card_says_what_is_wrong_then_figures_then_buttons_then_folds(self, got, width):
        order = got[width]["order"]
        ranks = [["advice", "figures", "button", "fold"].index(kind) for kind in order]
        assert ranks == sorted(ranks) and {"advice", "figures", "button", "fold"} <= set(order), order
        assert 2 <= len(got[width]["figures"]) <= 6, got[width]["figures"]

    def test_a_card_says_what_fixing_it_saves_or_that_it_is_off_the_path(self, got, width):
        """`UX-4627`: the table has its own column for it now; the card's row keeps the sentence.

        `UX-4670`: the path does not set this run's length and no fix is priced, so the path's savings are not said
        (`test_a_fix_saves_one_figure_on_the_page.py` has the priced ones).
        """
        seen = got[width]
        path = [row["element_uid"] for row in seen["payload"]["path"]]
        least = sum(row["duration_us"] for row in seen["payload"]["path"]) / 100
        head = seen["payload"]["head"]
        on_path = [row.get("realizable_saving_us") or 0 for row in seen["payload"]["path"]]
        assert head["diagnosis"] == "scheduler_bound" and len(seen["stands"]) > 10, head
        assert sum(us >= least for us in on_path) > 3, on_path
        for uid, said in seen["stands"].items():
            assert "aves up to" not in said, (uid, said)
            assert "ff the critical path" not in said or (uid not in path and seen["payload"]["took"][uid] >= least), (
                uid,
                said,
            )

    def test_each_question_stands_once_and_an_empty_search_is_one_line(self, got, width):
        seen = got[width]
        assert len(seen["parts"]) >= 6 and not {part for _, part in seen["parts"]} & set(seen["questions"]), seen[
            "parts"
        ]
        assert seen["nothing"] and max(seen["loners"]) <= 1, (seen["nothing"], seen["loners"])
        for line in seen["nothing"]:
            assert line["held"] == line["said"] >= 2, line

    def test_a_shut_chapter_is_one_row_and_the_row_is_the_press(self, got, width):
        seen = got[width]
        assert len(seen["shut"]) > 3 and seen["pressed"] == len(seen["shut"]) - 1, seen["pressed"]
        for box in seen["shut"]:
            assert box["text"] == "▸" and re.fullmatch(r"Sections · \d+: .+\?", box["label"]), box
            # `UX-4633`: a chapter's row says how many findings it holds, on a line of its own.
            assert box["answer"] and box["height"] < (112 if width == 1440 else 212), box

    def test_the_path_is_drawn_in_order_and_to_scale(self, got, width):
        bars = got[width]["bars"]
        path = got[width]["payload"]["path"]
        # `UX-4658`: a line an element that took any time, where it ran, as long as it took.
        took = [row for row in path if row["duration_us"]]
        assert len(took) > 2 and set(bars) == {row["element_uid"] for row in took}, bars
        places = [bars[row["element_uid"]] for row in took]
        assert places == sorted(places), places
        longest = max(row["duration_us"] for row in took)
        widest = max(long for _, long in places)
        for row, (start, long) in zip(took, places):
            assert abs(long / widest - row["duration_us"] / longest) < 0.01 and start >= 0 and start + long < 1.001, row
        assert got[width]["wide"] <= 0


_HOURS = r"""
const { quantity } = await import(process.env.BGA_REPO + "/bga/viewer/format.js");
process.stdout.write(JSON.stringify(JSON.parse(process.env.US).map((us) => quantity(us, "duration_us"))));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_an_hour_is_said_in_hours_and_the_page_and_the_findings_agree():
    us = [int(minutes * 6e7) for minutes in (1.4, 1.6, 59.94, 59.96, 60, 60.4, 83.6, 90, 119.6, 137)]
    env = dict(os.environ, BGA_REPO=str(REPO), US=json.dumps(us))
    done = subprocess.run(
        ["node", "--input-type=module", "-e", _HOURS], capture_output=True, text=True, env=env, timeout=60
    )
    assert done.returncode == 0, done.stderr
    said = ["84.0 s", "1.6 min", "59.9 min", "1 h", "1 h", "1 h", "1 h 24 min", "1 h 30 min", "2 h", "2 h 17 min"]
    assert json.loads(done.stdout) == said == [shown.duration(one) for one in us]
