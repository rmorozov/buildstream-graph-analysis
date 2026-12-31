"""UX-4494, UX-4495, UX-4496: one list of fixes, a row per question, and drawings that show something.

Styleguide §3p.
"""

import json
import re
import shutil
import subprocess
import urllib.parse
from pathlib import Path

import pytest

from bga.shown import duration
from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)

# `UX-4658`: the bar's buckets stand as a list under "What was lost outside building?", a line each, by size.
_LOST = r"""
  const bars = (id) => [...document.querySelectorAll(`#${id} .bar-line`)].filter((n) => n.querySelector(".track > span"));
  const wide = (n) => n.querySelector(".track > span").getBoundingClientRect().width;
  for (const row of document.querySelectorAll("#attribution > details, #element_duration_distribution > details")) row.open = true;
  await frames(20);
  const lost = bars("attribution").map((n) => { const said = n.querySelector("[data-field]"); return [said.dataset.field.split(".")[1], Number(said.dataset.raw), wide(n)]; });
"""

_READ = r"""
(async () => {
  const frames = async (n) => { for (let i = 0; i < n; i += 1) await new Promise((d) => requestAnimationFrame(d)); };
  await frames(10);
  const payload = JSON.parse(document.getElementById("bga-report").textContent);
  document.querySelector(".fix-card > .more-lines")?.click();
  // `UX-4624`: the plan's rows and the steps beside them; what ranked each fix is a row of the fold under them.
  const shown = [...document.querySelectorAll(".decision ol > li")].filter((li) => !li.closest(".plan-why"));
  const ranked = (uid) => [...document.querySelectorAll(".decision .plan-why li.action")].find((li) => uid && li.dataset.element === uid);
  const fixes = { rows: shown.map((li) => ({ uid: li.dataset.element ?? null, step: li.dataset.step ?? ranked(li.dataset.element)?.dataset.step ?? null,
      copies: (li.querySelector(".copy-step[data-argv]") ?? li.querySelector(".next-command"))?.dataset.argv ?? null,
      button: li.querySelector(".copy-step")?.checkVisibility() ?? false,
      why: (ranked(li.dataset.element) ?? li).querySelector("p.why")?.textContent ?? null })) };
  const shut = [...document.querySelectorAll("section.chapter > section[hidden]")].reduce((sum, n) => sum + n.getBoundingClientRect().height + parseFloat(getComputedStyle(n).marginTop) + parseFloat(getComputedStyle(n).marginBottom), 0);
  for (const b of document.querySelectorAll('section.chapter[data-open="false"] [data-chapter-open]')) b.click();
  await frames(20);
  __FULL__
  const loose = [...document.querySelectorAll("section.chapter > section > :is(.section-answer, .section-lead)")]
    .map((n) => n.closest("[data-section]").dataset.section);
  // `UX-4622`: a part of a question is seen once its question is open.
  const answers = [...document.querySelectorAll("section.chapter > section > details.answer-row")].map((d) => {
    const summary = d.querySelector(":scope > summary"), said = summary.querySelector(".section-answer");
    const [q, a] = [summary.querySelector("h3"), said].map((n) => n.getBoundingClientRect());
    return { key: d.closest("[data-section]").dataset.section, shut: !d.open, said: said.textContent, seen: said.checkVisibility(),
      beside: a.left >= q.right - 1 && Math.abs(a.top - q.top) < 12, under: a.top >= q.bottom - 1, folds: d.querySelectorAll(":scope > .rest").length };
  });
  const key = answers.find((a) => a.shut && a.seen).key;
  location.hash = `#${key}`;
  await frames(20);
  const linked = document.querySelector(`#${key} > details`).open;
  __LOST__
  const plan = document.getElementById("horizon"), answer = document.getElementById("whatif");
  const state = () => ({ out: [...plan.querySelectorAll(".horizon > li[data-out]")].map((n) => n.dataset.out === "true"),
    source: answer.dataset.source, text: answer.textContent, us: Number(answer.dataset.makespanUs ?? NaN) });
  const boxes = [...plan.querySelectorAll("input")];
  const whole = state();
  boxes[1].click();
  const less = state();
  boxes[1].click();
  const tool = { boxes: boxes.length, tools: document.querySelectorAll('[data-section="whatif"]').length, whole, less, back: state() };
  // `UX-4658`: a bar is a step's share of all the work, and beside it stands how many elements took that long.
  const bins = bars("element_duration_distribution").map((n) => [n.querySelector(".bar-aside").textContent, wide(n)]);
  return { fixes, shut, loose, answers, linked, lost, tool, bins, wide: document.documentElement.scrollWidth - innerWidth,
    payload: { steps: payload.next_steps, attribution: payload.attribution, lengths: payload.element_duration_distribution, horizon: payload.optimization_horizon,
      took: Object.values(payload.elements.element_durations), diagnosis: payload.headline.diagnosis } };
})()
""".replace("__FULL__", pages.FULL_LAYOUT_JS).replace("__LOST__", _LOST)


_BAR = r"""
(async () => {
  const frames = async (n) => { for (let i = 0; i < n; i += 1) await new Promise((d) => requestAnimationFrame(d)); };
  document.querySelector("[data-chapter-open=time]").click();
  await frames(5);
  __LOST__
  return { held: JSON.parse(document.getElementById("bga-report").textContent).attribution, lost };
})()
""".replace("__LOST__", _LOST)


_PAPER = r"""
[...document.querySelectorAll("details.answer-row > summary")].map((s) => {
  return [s.closest("section").dataset.section, s.querySelector("h3").getBoundingClientRect().height];
})
"""


_TOOLS = r"""
[...document.querySelectorAll(".table-tools")].flatMap((bar) => {
  const at = [...bar.children].flatMap((n) => (n.matches(".density") ? [...n.children] : [n])).map((n) => [n.className || n.tagName, n.getBoundingClientRect()])
    .filter(([, r]) => r.width > 1);
  return at.flatMap(([a, p], i) => at.slice(i + 1).filter(([, q]) => p.left < q.right - 1 && q.left < p.right - 1 && p.top < q.bottom - 1
    && q.top < p.bottom - 1).map(([b]) => `${bar.closest("[data-section]")?.dataset.section}: ${a} over ${b}`));
})
"""

_OPEN_TOOLS = (
    r"""
(async () => {
  document.querySelectorAll('section.chapter[data-open="false"] [data-chapter-open]').forEach((b) => b.click());
  for (let i = 0; i < 20; i += 1) await new Promise((d) => requestAnimationFrame(d));
  __TABLES__
  for (let i = 0; i < 20; i += 1) await new Promise((d) => requestAnimationFrame(d));
  __FULL__
  return [[...document.querySelectorAll(".table-tools .density")].filter((n) => n.getBoundingClientRect().width).length, __TOOLS__];
})()
""".replace("__TOOLS__", _TOOLS.strip())
    .replace("__TABLES__", pages.EVERY_TABLE_JS)
    .replace("__FULL__", pages.FULL_LAYOUT_JS)
)


def _with_buckets(uri, into):
    """The page at `uri` with four of the buckets outside building planted."""
    text = Path(urllib.parse.unquote(urllib.parse.urlparse(uri).path)).read_text(encoding="utf-8")
    held = re.search(r'<script[^>]* id="bga-report">([\s\S]*?)</script>', text)
    report = json.loads(held.group(1))
    report["attribution"].update(idle_us=400_000, resource_wait_us=3_000_000, scheduler_wait_us=1_000_000)
    path = into / "buckets.html"
    path.write_text(
        text[: held.start(1)] + json.dumps(report).replace("<", "\\u003c") + text[held.end(1) :], encoding="utf-8"
    )
    return path.as_uri()


@pytest.fixture(scope="module")
def got(tmp_path_factory):
    uri = pages.export_uri(pages.FIXTURES["macro_micro"], tmp_path_factory.mktemp("rows"))
    with Browser(chrome) as browser:
        seen = {width: browser.measure(uri, _READ, width, height) for width, height in ((1440, 900), (390, 844))}
        # A run that lost time to more than one thing.
        two_plane = _with_buckets(pages.two_plane_uri(), tmp_path_factory.mktemp("bar"))
        yield {
            **seen,
            "bar": {width: browser.measure(two_plane, _BAR, width, 900) for width in (1440, 390)},
            "paper": browser.measure(uri, _PAPER, width=718, media="print"),
            "foot": browser.measure(uri, _FOOT, 1440, 900),
        }


_FOOT = r"""
(async () => {
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  await wait(500);
  __LINK__
  const mark = () => document.querySelector("nav.toc li[data-current]")?.dataset.chapter ?? null;
  const got = [];
  // `UX-4654`: a link to each of the page's last eight blocks, then the last question's own row.
  for (const s of [...document.querySelectorAll("section.chapter > section[data-section][id]")].slice(-8)) {
    linkTo(s.id).click();
    await wait(400);
    got.push([s.closest(".chapter").dataset.chapter, mark()]);
  }
  const last = [...document.querySelectorAll("nav.toc [data-toc-chapter]")].at(-1);
  last.click();
  await wait(400);
  got.push([last.dataset.tocChapter, mark()]);
  return got;
})()
""".replace("__LINK__", pages.LINK_JS)


WIDTHS = pytest.mark.parametrize("width", [1440, 390])


@needs_browser
@WIDTHS
def test_a_published_step_is_in_the_row_of_the_fix_it_runs(got, width):
    fixes, steps = got[width]["fixes"], got[width]["payload"]["steps"]
    named = [row["uid"] for row in fixes["rows"] if row["uid"]]
    assert len(named) == len(set(named)) > 1, fixes
    rows = {row["step"]: row for row in fixes["rows"] if row["step"]}
    assert sorted(rows) == sorted(step["id"] for step in steps), rows
    for step in steps:
        row = rows[step["id"]]
        assert row["copies"].startswith(" ".join(step["argv"][:2])), row
        assert row["why"] in (step["reason"], None) or step["reason"], row
        if step["argv"][1] == "blast":
            assert row["uid"] == step["argv"][2], row


@needs_browser
@WIDTHS
def test_every_row_copies_its_own_command(got, width):
    rows = got[width]["fixes"]["rows"]
    assert all(row["copies"] and row["button"] for row in rows), rows
    assert all(row["uid"] is None or row["uid"] in row["copies"] for row in rows), rows


@needs_browser
@WIDTHS
def test_a_block_with_an_answer_is_one_shut_row_that_says_it(got, width):
    page = got[width]
    # A block that carries its chapter's drawing stays open.
    assert set(page["loose"]) <= {"utilization_envelope", "graph_metrics"}, page["loose"]
    assert len(page["answers"]) > 16, len(page["answers"])
    where = "beside" if width == 1440 else "under"
    bad = [
        row
        for row in page["answers"]
        if not (row["shut"] and row["seen"] and row["said"].strip() and row[where]) or row["folds"]
    ]
    assert not bad, bad
    assert page["shut"] == 0, "a shut chapter keeps no line and no margin of its rows"
    assert page["linked"], "a link to a block opens its row"
    assert page["wide"] <= 0, page["wide"]


@needs_browser
def test_paper_gives_the_question_the_whole_line(got):
    """Paper hides a fold's arrow: with its column left, the question stood in 16 px, a letter or two a line."""
    assert len(got["paper"]) > 20, got["paper"]
    assert [row for row in got["paper"] if not 0 < row[1] < 50] == []


@needs_browser
def test_the_rail_marks_what_was_pressed_at_the_foot_of_the_page(got):
    """`UX-4499`: the page ends before a last section reaches the reading line, and the rail named the one above it."""
    assert len(got["foot"]) == 9 and len({row[0] for row in got["foot"]}) > 1, got["foot"]
    assert [row for row in got["foot"] if row[0] != row[1]] == []


@needs_browser
@pytest.mark.parametrize("width", [980, 1200, 1300, 1440])
def test_no_tool_of_a_table_stands_over_another(width):
    """`UX-4498`: a caption shrank under its own words, and the list of row counts stood over its last figure."""
    with Browser(chrome) as browser:
        bars, over = browser.measure(pages.two_plane_uri(), _OPEN_TOOLS, width, 900)
    assert bars > 2
    assert over == []


@needs_browser
@WIDTHS
def test_the_bar_holds_every_bucket_by_its_figure(got, width):
    # `UX-4626`, `UX-4658`: every bucket outside building that held any time, the largest first and its bar the measure of the rest.
    for page in (got["bar"][width], {"held": got[width]["payload"]["attribution"], "lost": got[width]["lost"]}):
        held = {key: us for key, us in page["held"].items() if us and key != "execution_on_chain_us"}
        assert {key: us for key, us, _ in page["lost"]} == held, page
        by_figure = [us for _, us, _ in page["lost"]]
        assert by_figure == sorted(by_figure, reverse=True)
        for _, us, wide in page["lost"]:
            assert wide > 0 and abs(wide / page["lost"][0][2] - us / by_figure[0]) < 0.03, page["lost"]
    assert len(got["bar"][width]["lost"]) > 1


@needs_browser
@WIDTHS
def test_the_plan_carries_the_boxes_and_its_answer_follows_them(got, width):
    tool, plan = got[width]["tool"], got[width]["payload"]["horizon"]
    assert tool["tools"] == 0 and tool["boxes"] >= len(plan) > 1, tool
    assert f"from {duration(plan[0]['makespan_after_us'] + plan[0]['saving_us'])} to " in tool["whole"]["text"], tool
    assert tool["whole"]["source"] == "published" and not any(tool["whole"]["out"][: len(plan)]), tool
    assert tool["whole"]["us"] == plan[-1]["makespan_after_us"], tool
    # The second fix left out: its bar and every one after it assumed it, and the page cannot price the rest.
    assert tool["less"]["out"][: len(plan)] == [False] + [True] * (len(plan) - 1), tool
    assert tool["less"]["source"] == ("published" if len(plan) == 2 else "command"), tool
    assert tool["back"] == tool["whole"], tool


@needs_browser
@WIDTHS
def test_the_columns_count_the_published_durations(got, width):
    page = got[width]
    steps = [step for step in page["payload"]["lengths"]["steps"] if step["elements"]]
    assert sum(step["elements"] for step in steps) == len(page["payload"]["took"])
    assert [int(re.match(r"[\d,]+", said)[0].replace(",", "")) for said, _ in page["bins"]] == [
        step["elements"] for step in steps
    ]
    whole = max(wide / step["work_share"] for (_, wide), step in zip(page["bins"], steps) if step["work_share"])
    for (_, wide), step in zip(page["bins"], steps):
        assert abs(wide / whole - step["work_share"]) < 0.02, page["bins"]


_TITLES = r"""
document.querySelectorAll('section.chapter[data-open="false"] [data-chapter-open]').forEach((press) => press.click());
document.querySelectorAll('details.answer-row').forEach((row) => { row.open = true; });
[...document.querySelectorAll('article .finding-row > summary > .title')].filter((t) => t.children.length > 1).map((t) => {
  const text = [...t.childNodes].find((n) => n.nodeType === 3 && n.textContent.trim());
  const range = document.createRange();
  range.selectNodeContents(text);
  const [title, badge, pill] = [range, t.children[0], t.children[1]].map((n) => n.getBoundingClientRect());
  return { said: t.textContent, beside: title.left >= badge.right && title.top < badge.bottom, below: title.top >= badge.bottom - 1,
    left: title.left - pill.left, under: pill.top >= title.bottom - 1 };
})
"""


@needs_browser
@WIDTHS
def test_a_finding_that_is_still_open_keeps_its_title_s_line(tmp_path, width):
    """`UX-4497`: its second badge took the title's column, so the title stood in 5rem, a word a line."""
    uri = pages.in_place_uri(
        pages.two_plane_run(tmp_path, ("--layers", "4", "--width", "10"), runs=2), tmp_path, "still.html"
    )
    with Browser(chrome) as browser:
        rows = browser.measure(uri, _TITLES, width, 900)
    assert len(rows) >= 3, rows
    place = "beside" if width == 1440 else "below"
    assert [row for row in rows if not row[place] or abs(row["left"]) > 1 or not row["under"]] == []


_SAID = r"""
import { SECTION_ANSWERS as say } from "__SECTIONS__";
const cases = JSON.parse(process.argv[2]);
console.log(JSON.stringify(cases.map(([key, value]) => key === "trust" ? trustChecks(value)?.textContent : say[key](value, { [key]: value }))));
"""


def _said(*cases):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    root = Path(__file__).resolve().parents[2]
    shim = f'await import("{(root / "tests" / "dom_shim.mjs").as_uri()}");'
    # `UX-4660`: the clocks are one line of the list of checks.
    pairs = f'const {{ trustChecks }} = await import("{(root / "bga" / "viewer" / "pairs.js").as_uri()}");'
    pairs = pairs + 'installDocument();'
    shim = shim.replace("await import", "const { installDocument } = await import")
    code = shim + _SAID.replace('import { SECTION_ANSWERS as say } from "__SECTIONS__";',
        f'const {{ SECTION_ANSWERS: say }} = await import("{(root / "bga" / "viewer" / "sections.js").as_uri()}");' + pairs).replace("process.argv[2]", "process.argv[1]")  # fmt: skip
    done = subprocess.run(
        [node, "--input-type=module", "-e", code, json.dumps(cases)],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return json.loads(done.stdout)


def test_a_tie_is_not_said_as_the_one_longest():
    phase = lambda name, us: {"phase": name, "elapsed_us": us}
    overhead = {"total_us": 4_000_000, "fraction_of_horizon": 0.1}
    one, tied = _said(
        ["pipeline_overhead", {**overhead, "phases": [phase("A", 3_000_000), phase("B", 1_000_000)]}],
        ["pipeline_overhead", {**overhead, "phases": [phase("A", 2_000_000), phase("B", 2_000_000)]}],
    )
    assert "\u201cA\u201d" in one and "\u201c" not in tied, (one, tied)


def test_a_field_that_is_absent_is_not_said():
    """A sentence whose field is missing is `null`, so the block opens as it did."""
    keys = ["pipeline_overhead", "configure_phase", "joint_saving", "cpu_time", "graph_summary",
            "deferrability", "batch_opportunities", "consolidation_candidates", "leaf_analysis", "blast_radius_distribution",
            "fan_in_distribution"]  # fmt: skip
    assert _said(*[[key, None] for key in keys], *[[key, {}] for key in keys]) == [None] * (2 * len(keys))


def test_none_is_said_as_none():
    said = _said(
        [
            "trust",
            {
                "confidence": {"task_coverage": 1, "task_count": 5},
                "timestamp_agreement": {"tasks_compared": 5, "tasks_shorter_than_bst": 0, "worst_shortfall_us": 0},
            },
        ],
        [
            "trust",
            {
                "confidence": {"task_coverage": 1, "task_count": 5},
                "timestamp_agreement": {
                    "tasks_compared": 5,
                    "tasks_shorter_than_bst": 2,
                    "worst_shortfall_us": -939_000,
                },
            },
        ],
        ["deferrability", {"recommended_deferrals": [], "total_deferrable_work_us": 0}],
        ["graph_summary", {"best_case_speedup": 1.5, "bottleneck_count": 0}],
        ["leaf_analysis", {"deferrable_count": 0, "leaves_detail": {"a.bst": {}}}],
        ["configure_phase", {"available": True, "configure_cpu_us": 0, "configure_share": 0}],
    )
    assert "never reads longer" in said[0] and "longer on 2" in said[1] and "by 939 ms" in said[1], said
    said.pop(1)
    assert said[1].startswith("No element"), said
    assert "no one element" in said[2] and "none of them" in said[3] and "no CPU" in said[4], said
    assert not any(re.search(r"\b0\b", text or "") for text in said), said


def test_a_sentence_says_what_its_figure_counts():
    """The deferrable work covers more leaves than the recommended ones; the ratio is of a critical path made free."""
    waits, ratio = _said(
        ["deferrability", {"recommended_deferrals": ["test.bst"], "total_deferrable_work_us": 1_400_000}],
        ["graph_summary", {"best_case_speedup": 1.5, "bottleneck_count": 2}],
    )
    assert waits.startswith("1 element recommended for later; all that could wait is 1.4 s"), waits
    assert "unlimited capacity and a critical path that took no time" in ratio and "1.50 times" in ratio, ratio
