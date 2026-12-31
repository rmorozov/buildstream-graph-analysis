"""UX-4624, UX-4625, UX-4626: one plan of fixes, findings in topics, and a time chapter that draws no bar of one colour.

Styleguide §3r.
"""

import re
from pathlib import Path

import pytest

import tools.bga_view as view
from bga import shown
from bga.findings import FINDING_READERS
from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome
from tests.unit.test_an_element_opens_inside_its_table import payload
from tests.unit.test_docs_links_and_commands import _declared_finding_ids
from tests.unit.test_the_hero_leads_with_the_largest_saving import EVERY_EDGE, ONE_EDGE, _run
from tests.viewer_source import source

chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)
REPO = Path(__file__).resolve().parents[2]

_READ = r"""
(async () => {
  const frames = async (n) => { for (let i = 0; i < n; i += 1) await new Promise((d) => requestAnimationFrame(d)); };
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  await frames(10);
  const fix = document.querySelector(".decision-fix"), plan = document.getElementById("horizon"), list = plan.querySelector("ol.horizon");
  const answer = () => document.getElementById("whatif").textContent;
  const row = (li) => ({ uid: li.dataset.element, ticked: li.querySelector("input").checked, named: li.querySelector("input").getAttribute("aria-label"),
    after: li.dataset.makespanAfterUs ? Number(li.dataset.makespanAfterUs) : null, out: li.dataset.out,
    bar: li.querySelector(".track") ? li.querySelector('.track > [data-tone="rest"]').getBoundingClientRect().width / li.querySelector(".track").getBoundingClientRect().width : null,
    copies: li.querySelector(".copy-step")?.getAttribute("aria-label") ?? null});
  const rows = () => [...plan.querySelectorAll("ol.horizon > li")].map(row);
  plan.querySelector(".more-lines")?.click();  // a phone lands on three fixes and a count
  const landed = { rows: rows(), answer: answer(), seen: plan.checkVisibility() };
  const ask = document.querySelector('[data-role="top-question"]');
  const asked = ask && { first: Boolean(ask.compareDocumentPosition(list) & Node.DOCUMENT_POSITION_FOLLOWING), raw: Number(ask.dataset.raw), text: ask.textContent,
    copies: ask.querySelector(".copy-step")?.getAttribute("aria-label"), links: [...ask.querySelectorAll("a")].map((a) => a.getAttribute("href")) };
  const why = document.querySelector(".plan-why");
  const reasons = why && { open: why.open, ranked: [...why.querySelectorAll("ol.actions > li.action")].map((li) => li.dataset.element), held: [...why.querySelectorAll("section")].map((n) => n.dataset.section) };
  if (why) { why.open = true; reasons.shown = [...why.querySelectorAll("section")].every((n) => n.firstElementChild.checkVisibility()); why.open = false; }
  const boxes = plan.querySelectorAll("ol.horizon input");
  boxes[1]?.click();
  await frames(4);
  const without = { rows: rows(), answer: answer() };
  boxes[1]?.click();
  await frames(4);
  const back = answer();
  const topic = (n) => ({ name: n.dataset.section, open: n.querySelector(":scope > details").open, severity: n.dataset.severity, lead: n.querySelector(".section-answer").lastChild.textContent.replace(/^\d+ more: /, "").trim(),
    said: n.querySelector("summary").textContent, line: n.closest(".chapter").querySelector(":scope > .chapter-findings").textContent,
    ids: [...n.querySelectorAll("article.finding")].map((a) => a.dataset.findingId), empty: [...n.querySelectorAll("article.finding")].filter((a) => a._hydrate).length });
  // `UX-4656`: a chapter in rows holds the rest under "Also found"; a finding a row answers with is at that row's foot.
  const seats = [...document.querySelectorAll('section[data-section^="findings-"], section[data-section^="also-"]')], topics = seats.map(topic);
  const told = [...document.querySelectorAll("article.finding")].filter((n) => !seats.some((seat) => seat.contains(n))).map((n) => ({ id: n.dataset.findingId, open: n.closest("details.answer-row").open }));
  const loose = document.querySelectorAll('[data-section="findings"] > article').length;
  const last = [...document.querySelectorAll(':is(section[data-section^="findings-"], section[data-section^="also-"]) article')].at(-1);
  location.hash = `#${last?.id}`;
  await wait(300);
  const linked = last && { open: last.closest("section").querySelector(":scope > details").open, seen: last.checkVisibility(), top: last.getBoundingClientRect().top };
  await frames(2);
  const opened = last && topic(last.closest("section"));
  const time = document.getElementById("chapter-time");
  time.querySelector("[data-chapter-open]").click();
  await frames(10);
  // `UX-4658`: the time is a row a question, shut on what it says; an old name is a mark in the row that says it now.
  const lines = [...time.querySelectorAll(":scope > section[data-section]")].filter((n) => !n.hidden).map((n) => ({ id: n.id, shut: n.querySelector(":scope > details.answer-row")?.open === false, said: n.querySelector(".section-answer").textContent }));
  const chapter = { answer: time.querySelector(".chapter-answer").textContent, rows: lines, drawn: [...time.querySelectorAll(".split, .track")].filter((n) => n.checkVisibility()).length,
    old: Object.fromEntries(["overview", "attribution", "critical-path-drawn", "critical_path_detail"].map((id) => [id, document.getElementById(id)?.closest("section[data-section]").id ?? null])) };
  const parts = document.querySelector("#attribution > details");
  if (parts) { parts.open = true; parts.dispatchEvent(new Event("toggle")); await frames(4); }
  chapter.lost = [...parts?.querySelectorAll(".bar-line [data-field]") ?? []].map((n) => [n.dataset.field, Number(n.dataset.raw)]);
  return { landed, asked, reasons, without, back, topics, told, loose, linked, opened, chapter, wide: document.documentElement.scrollWidth - innerWidth };
})()
"""


_PAPER = r"""
(() => { const box = (n) => n.getBoundingClientRect();
  return { bars: [...document.querySelectorAll(".fix-line > .track")].map((n) => box(n).width), short: [...document.querySelectorAll(".fix-line > .fix-then")].map((n) => box(n.closest(".fix-lines")).right - box(n).right),
    lines: [...document.querySelectorAll(".fix-saves, .fix-then, [data-section^=\"findings-\"] .answer-row > summary .badge")].filter((n) => n.textContent).map((n) => box(n).height / parseFloat(getComputedStyle(n).lineHeight)) }; })()
"""


@pytest.fixture(scope="module")
def got(tmp_path_factory):
    """Four builds: a path with an edge to ask about, one with none, and one whose builders set the length, and one with a wait before it."""
    root = tmp_path_factory.mktemp("plan")
    uris = {"wide": pages.two_plane_uri(pages.REVIEW_SHAPE)}
    for name, edges in (("asked", ONE_EDGE), ("plain", EVERY_EDGE)):
        (root / name).mkdir()
        view.export(str(_run(root / name, edges)), str(root / f"{name}.html"))
        uris[name] = (root / f"{name}.html").as_uri()
    view.export(str(REPO / "tests/fixtures/macro_micro"), str(root / "rest.html"))
    uris["rest"] = (root / "rest.html").as_uri()
    with Browser(chrome) as browser:
        yield {
            (name, width): {**browser.measure(uri, _READ, width, 900), "payload": payload(uri)}
            for name, uri in uris.items()
            for width in (1440, 390)
        } | {"paper": browser.measure(uris["wide"], _PAPER, 718, 900, media="print")}


def test_every_finding_has_one_chapter():
    text = source("ANSWERS_IN")
    table = text.split("export const ANSWERS_IN = {", 1)[1].split("\n};", 1)[0]
    held = re.findall(r'"([a-z0-9]+(?:-[a-z0-9]+)+|confidence|criticality)"', table)
    assert len(held) == len(set(held)), "a finding under two chapters"
    assert set(held) == _declared_finding_ids() | set(FINDING_READERS)


@needs_browser
@pytest.mark.parametrize("width", [1440, 390])
class TestThePageOpensOnOnePlan:
    @pytest.mark.parametrize("name", ["asked", "plain"])
    def test_the_fixes_are_the_path_s_plan_with_a_running_total(self, got, name, width):
        seen = got[name, width]
        plan, now = seen["payload"]["optimization_horizon"], seen["payload"]["optimization_horizon"][0]
        now = now["makespan_after_us"] + now["saving_us"]
        rows = seen["landed"]["rows"]
        assert seen["landed"]["seen"] and [row["uid"] for row in rows][: len(plan)] == [
            step["element_uid"] for step in plan
        ]
        for row, step in zip(rows, plan, strict=False):
            assert row["ticked"] and row["after"] == step["makespan_after_us"], row
            assert abs(row["bar"] - max(step["makespan_after_us"] / now, 0.002)) < 0.01, row
        for row in rows:
            assert re.fullmatch(rf"Copy command: bga blast {row['uid']} \S+", row["copies"]), row
            assert row["named"] == f"Fix {row['uid']}"
        said = [shown.duration(plan[-1]["makespan_after_us"]), shown.duration(now)]
        assert f"drop from {said[1]} to {said[0]}" in seen["landed"]["answer"].replace("\u00a0", " ")

    def test_a_fix_left_out_dims_what_stood_on_it(self, got, width):
        seen = got["asked", width]
        assert [row["out"] for row in seen["without"]["rows"]] == ["false"] + ["true"] * 4
        assert "bga whatif" in seen["without"]["answer"] and "d.bst" not in seen["without"]["answer"]
        assert seen["back"] == seen["landed"]["answer"]

    def test_the_dependency_worth_more_is_linesfirst(self, got, width):
        asked, question = got["asked", width]["asked"], got["asked", width]["payload"]["headline"]["top_question"]
        assert got["plain", width]["asked"] is None
        assert asked["first"] and asked["raw"] == question["removed_us"], asked
        assert asked["copies"].endswith(f" --drop-edge {question['predecessor']} {question['element_uid']}"), asked
        assert asked["links"] == ["#element-d-bst", "#element-m-bst", "#finding-pruning-edge"]
        assert question["text"].split("? ")[0] in asked["text"] and shown.duration(question["removed_us"]) in asked[
            "text"
        ].replace("\u00a0", " "), asked

    def test_what_ranked_them_is_one_fold(self, got, width):
        for name in ("asked", "plain"):
            reasons, ranked = got[name, width]["reasons"], got[name, width]["payload"]["headline"]["top_actions"]
            assert not reasons["open"] and reasons["ranked"] == [row["element_uid"] for row in ranked], reasons
            assert reasons["held"] == ["headline", "optimization_horizon", "joint_saving"] and reasons["shown"], reasons

    def test_a_path_that_does_not_set_the_length_leads_no_list(self, got, width):
        seen = got["wide", width]
        assert seen["payload"]["headline"]["diagnosis"] != "chain_bound"
        assert not seen["landed"]["seen"] and seen["landed"]["rows"], "the plan is one press away"
        assert seen["reasons"]["ranked"] == [
            row.get("element_uid", "") for row in seen["payload"]["headline"]["top_actions"]
        ]


@needs_browser
@pytest.mark.parametrize("width", [1440, 390])
@pytest.mark.parametrize("name", ["asked", "wide"])
class TestFindingsStandInTheirChapters:
    def test_each_finding_is_under_one_shut_row(self, got, name, width):
        seen = got[name, width]
        findings = {row["id"]: row for row in seen["payload"]["findings"]}
        assert seen["loose"] == 0 and not any(topic["open"] for topic in seen["topics"])
        assert not any(one["open"] for one in seen["told"])
        assert sorted(
            [uid for topic in seen["topics"] for uid in topic["ids"]] + [one["id"] for one in seen["told"]]
        ) == (sorted(findings))
        for topic in seen["topics"]:
            first = findings[topic["ids"][0]]
            assert topic["severity"] == first["severity"] and topic["lead"].endswith(first["title"]), topic
            assert any(one in topic["said"] for one in (f"({len(topic['ids'])})", f"{len(topic['ids'])} more: ")), topic

    def test_a_link_to_a_finding_opens_its_chapter(self, got, name, width):
        seen = got[name, width]
        assert seen["linked"]["open"] and seen["linked"]["seen"] and 0 <= seen["linked"]["top"] < 900, seen["linked"]
        assert seen["opened"]["empty"] == 0

    def test_new_findings_are_counted_on_the_shut_row(self, got, name, width):
        diff = (got[name, width]["payload"].get("findings_diff") or {}).get("new") or []
        told = sum(int(n) for topic in got[name, width]["topics"] for n in re.findall(r"(\d+) new", topic["line"]))
        assert told == len(diff) if name == "asked" else told == 2


@needs_browser
@pytest.mark.parametrize("width", [1440, 390])
class TestTheTimeChapterIsShort:
    def test_a_bar_of_one_colour_is_a_sentence(self, got, width):
        """No bar is drawn until a question is open, and what was lost is never drawn against the whole."""
        for name in ("asked", "wide", "rest"):
            chapter = got[name, width]["chapter"]
            assert chapter["drawn"] == 0 and all(row["shut"] and row["said"] for row in chapter["rows"]), chapter
            assert "attribution.execution_on_chain_us" not in dict(chapter["lost"]), name

    def test_the_rows_say_every_part_the_bar_would(self, got, width):
        for name in ("asked", "wide", "rest"):
            split = got[name, width]["payload"]["attribution"]
            lost = {k: v for k, v in split.items() if k.endswith("_us") and v and k != "execution_on_chain_us"}
            assert got[name, width]["chapter"]["lost"] == [
                [f"attribution.{k}", v] for k, v in sorted(lost.items(), key=lambda one: -one[1])
            ], name
        assert lost, "nothing was lost, so nothing is measured"

    def test_the_path_s_figures_are_one_line(self, got, width):
        for name in ("asked", "wide"):
            chapter = got[name, width]["chapter"]
            assert len([row for row in chapter["rows"] if row["id"] == "critical_path_detail"]) == 1, chapter
            assert chapter["old"] == {
                "overview": "attribution",
                "attribution": "attribution",
                "critical-path-drawn": "critical_path_detail",
                "critical_path_detail": "critical_path_detail",
            }

    def test_nothing_runs_past_the_page(self, got, width):
        assert all(got[name, width]["wide"] <= 0 for name in ("asked", "plain", "wide"))


@needs_browser
def test_a_plan_and_a_topic_keep_their_columns_on_paper(got):
    """A box, a button and a marker print none; a grid that kept their columns drew no bar and set a severity a letter a line."""
    paper = got["paper"]
    assert paper["bars"] and min(paper["bars"]) > 150 and max(paper["short"]) < 2, paper
    assert paper["lines"] and max(paper["lines"]) < 1.7, paper
