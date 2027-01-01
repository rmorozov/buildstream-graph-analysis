"""UX-4630, UX-4631, UX-4632: a fix says why it is slow, the CPU stands by program, an element opens on where its time went.

Styleguide §3t.
"""

import json
import re
from pathlib import Path

import pytest

from bga import shown
from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome
from tests.unit.test_an_element_opens_inside_its_table import payload

chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)
REPO = Path(__file__).resolve().parents[2]

_READ = r"""
(async () => {
  const frames = async (n) => { for (let i = 0; i < n; i += 1) await new Promise((d) => requestAnimationFrame(d)); };
  await frames(10);
  for (const id of ["elements", "time"]) document.querySelector(`section.chapter[data-chapter="${id}"][data-open="false"] [data-chapter-open]`)?.click();
  await frames(10);
  const box = (n) => n.getBoundingClientRect(), said = (n) => n?.textContent.replaceAll("\u00a0", " ") ?? null;
  const programs = (at) => [...at.querySelectorAll(":scope .programs > li")].map((li) => ({ binary: li.dataset.program, us: Number(li.dataset.cpuUs), cells: [...li.children].map(said),
    wide: li.querySelector(".reach > span").getBoundingClientRect().width / box(li.querySelector(".reach")).width, link: li.querySelector("a")?.title ?? null }));
  // `UX-4657`: what ran in an element is a list of bars.
  const ran = (at) => [...at.querySelectorAll('[data-role="what-ran"] .bar-line')].map((li) => ({ binary: li.querySelector("[data-program]").dataset.program,
    share: said(li.querySelector(".bar-aside")), took: said(li.querySelector(".bar-value")) }));
  const plan = document.querySelector(".plan"), why = document.querySelector(".plan-why");
  const fixes = { rows: [...plan.querySelectorAll("ol.horizon > li")].map((li) => ({ uid: li.dataset.element, why: said(li.querySelector(".fix-name > small")) })),
    loose: [...plan.querySelectorAll('[data-role="fixes"] > li')].map(said), after: [...plan.parentElement.children].slice([...plan.parentElement.children].indexOf(plan) + 1).map((n) => n.className),
    label: said(why?.querySelector("summary")), held: [...why?.querySelectorAll(":scope > ol.actions > li") ?? []].map(said), word: said(why?.querySelector('[data-role="run-word"]')), words: document.querySelectorAll('[data-role="run-word"]').length };
  const time = document.querySelector('section.chapter[data-chapter="time"]'), row = (id) => time.querySelector(`:scope > section[data-section="${id}"]`);
  const keys = [...time.children].map((n) => n.dataset.section).filter(Boolean), cpu = row("by_binary"), spread = row("element_duration_distribution");
  // `UX-4658`: both are rows of the time, drawn in bars once they are asked for.
  const shut = [cpu, spread].map((n) => n?.querySelector(":scope > details").open ?? null);
  for (const n of [cpu, spread]) if (n) n.querySelector(":scope > details").open = true;
  await frames(5);
  const bars = (at) => [...at.querySelectorAll(".bar-lines > li")].map((li) => ({ cells: [".bar-name", ".bar-value", ".bar-aside"].map((css) => said(li.querySelector(css))),
    wide: box(li.querySelector(".track > span")).width / box(li.querySelector(".track")).width }));
  const cost = cpu && { heading: said(cpu.querySelector("h3")), answer: said(cpu.querySelector(".section-answer")), rows: bars(cpu), at: keys.indexOf("by_binary") - keys.indexOf("critical_path_detail"),
    more: said(cpu.querySelector('a[href="#table-binary_cost"]')) };
  const durations = { open: shut[1], answer: said(spread?.querySelector("summary .section-answer")), rows: spread ? bars(spread) : [] };
  const cards = {};
  for (const tr of [...document.querySelectorAll('table[data-table="elements"] tr[data-element]')].filter((row) => row.checkVisibility()).slice(0, 10)) {
    const uid = tr.dataset.element;
    tr.cells[0].click(); await frames(3);
    const card = document.querySelector(`section[data-element="${CSS.escape(uid)}"] > details`), shut = [...card.querySelectorAll(":scope > details")];
    const parts = card.querySelector(".split");
    cards[uid] = { order: [...card.children].filter((n) => n.checkVisibility()).map((n) => n.dataset.role ?? n.className.split(" ")[0]), said: said(card.querySelector('[data-role="verdict"]')),
      parts: parts && box(parts.children[0]).width / (box(parts.children[0]).width + box(parts.children[1]).width), advice: [...card.querySelectorAll("p.advice")].map((n) => n.dataset.advice),
      rows: ran(card), more: Number(card.querySelector('[data-role="what-ran"] [data-more]')?.dataset.more ?? 0), facts: said(card.querySelector(".facts")), folds: shut.map((n) => [said(n.querySelector("summary")), n.open]),
      fields: [...card.querySelectorAll('[data-fold="element-maps"] dd')].map((dd) => dd.dataset.field) };
    const link = card.querySelector('[data-role="in-findings"]');
    if (link) { const y = scrollY; link.click(); await frames(3);
      cards[uid].named = { open: card.querySelector('[data-fold="element-ties"]').open, focus: document.activeElement.closest(".finding-ref") !== null, links: card.querySelectorAll(".finding-ref a").length, moved: Math.abs(scrollY - y) }; }
    tr.cells[0].click(); await frames(2);
  }
  return { fixes, cost, durations, cards, wide: document.documentElement.scrollWidth - innerWidth };
})()
"""

_WIDTHS = pytest.mark.parametrize("width", [1440, 390])


CPU = {
    "cc1plus": 40_000_000,
    "as": 9_000_000,
    "ld": 8_000_000,
    "cmake": 5_000_000,
    "sh": 3_000_000,
    "make": 2_000_000,
    "c++": 1_000_000,
}
FULL = "holds 1.0% of the critical path - its processes waited 30.0 s for a free core, so the host was full: it needs less CPU work or more cores, not another recipe"


def _measured(said):
    """The committed build as a newer capture reads it: CPU a program, and a wait for a core on two elements."""
    for row in said["by_binary"]:
        row["cpu_us"] = CPU.get(row["binary"], 0)
        row["elements"] = 1 if row["binary"] == "ld" else 7
    said["cpu_time"]["total_cpu_us"] = sum(CPU.values())
    waits = {
        "core.bst": (30_000_000, 3_000_000, 1_201, 9),
        "lib-a.bst": (0, 1_000_000, 4, 0),
        "lib-b.bst": (5_000_000, None, 4, 0),
    }
    for entry in said["element_join"]:
        if entry["element"] in waits:
            fields = ("runq_us", "runq_cpu_us", "runq_measured", "runq_unmeasured")
            entry.update(zip(fields, waits[entry["element"]], strict=True))
        if entry["element"] == "core.bst":
            entry["recommendations"].insert(0, {"id": "starved-for-a-core", "severity": "high", "text": FULL})
    return said


def rewritten(uri, change, into):
    """`uri`'s page over a payload `change` made of its own."""
    text = Path(uri.removeprefix("file://")).read_text(encoding="utf-8")
    at = re.search(r'id="bga-report">(.*?)</script>', text, re.S)
    said = json.dumps(change(json.loads(at.group(1)))).replace("<", "\\u003c")
    into.write_text(text[: at.start(1)] + said + text[at.end(1) :], encoding="utf-8")
    return into.as_uri()


@pytest.fixture(scope="module")
def got(tmp_path_factory):
    """A long chain with two planes, the committed eleven-element build, and one with no Plane 2."""
    root = tmp_path_factory.mktemp("why")
    uris = {
        "path": pages.two_plane_uri(("--layers", "60", "--width", "2")),
        "small": pages.export_uri(REPO / "tests/fixtures/macro_micro", root, name="small.html"),
        "plain": pages.export_uri(REPO / "tests/fixtures/golden/mixed_task_kinds", root, name="plain.html"),
    }
    uris["measured"] = rewritten(uris["small"], _measured, root / "measured.html")
    with Browser(chrome) as browser:
        return {
            (name, width): {**browser.measure(uri, _READ, width, 900), "payload": payload(uri)}
            for name, uri in uris.items()
            for width in (1440, 390)
        }


def _join(said):
    return {entry["element"]: entry for entry in said.get("element_join") or []}


def _why(said, uid):
    entry = _join(said).get(uid) or {}
    top = entry.get("dominant_binary") or {}
    narrow = any(one["id"] == "below-granted-width" for one in entry.get("recommendations") or [])
    granted = entry.get("resolved_jobs") or entry.get("requested_jobs")
    return ", ".join(
        part
        for part in (
            f"took {shown.duration(said['elements']['element_durations'][uid])}",
            f"{shown.share(top['cpu_share'])} of its measured CPU in {top['binary']}" if top.get("cpu_share") else None,
            f"{entry['cores_busy']:.1f} of {granted} cores busy" if narrow else None,
        )
        if part
    )


@needs_browser
@_WIDTHS
class TestEachFixSaysWhyItIsSlow:
    @pytest.mark.parametrize("name", ["path", "small", "plain"])
    def test_a_row_says_what_it_took_and_on_what(self, got, name, width):
        seen = got[name, width]
        rows = seen["fixes"]["rows"]
        assert rows and seen["wide"] <= 0
        # `UX-4655`: a fix the plan does not hold says so after what it took.
        assert [row["why"] for row in rows] == [_why(seen["payload"], row["uid"]) for row in rows]

    def test_the_three_figures_are_all_met(self, got, width):
        whys = [row["why"] for name in ("path", "small", "plain") for row in got[name, width]["fixes"]["rows"]]
        assert any("cores busy" in why for why in whys) and any(" of its measured CPU in " in why for why in whys)
        assert any("," not in why for why in whys), "a build with no Plane 2 says the time alone"

    def test_what_is_under_the_list_is_one_line(self, got, width):
        for name in ("path", "small", "plain"):
            fixes, said = got[name, width]["fixes"], got[name, width]["payload"]
            uids = [row["uid"] for row in fixes["rows"]]
            assert fixes["after"] == ["rest plan-why"], fixes["after"]
            # Only a page that travels says "RUN" for the run's directory.
            travels = any("RUN" in step["argv"] for step in said["next_steps"])
            assert fixes["label"] == "Why this order, and the commands"
            assert fixes["words"] == travels and (
                not travels or fixes["word"].startswith("RUN in a command stands for")
            )
            assert not any(uid in text for text in fixes["loose"] for uid in uids), fixes["loose"]
            other = [step for step in said["next_steps"] if not any(uid in json.dumps(step) for uid in uids)]
            assert len([row for row in fixes["loose"] if "bga snapshot" not in row]) <= len(other), (
                "a step about no element of the plan stays in sight"
            )
            if name == "path":
                assert not travels and fixes["loose"], "the steps about no element of the plan went out of sight"


@needs_browser
@_WIDTHS
class TestTheCpuStandsByProgram:
    def test_the_costliest_programs_worst_first(self, got, width):
        cost, said = got["measured", width]["cost"], got["measured", width]["payload"]
        ranked = sorted(CPU.items(), key=lambda one: -one[1])
        rows = {row["binary"]: row for row in said["by_binary"]}
        assert cost["heading"] == "Which programs used the CPU?" and cost["at"] == 1
        assert [row["cells"][0].split(" ")[0] for row in cost["rows"]][: len(ranked)] == [name for name, _ in ranked]
        for row, (name, us) in zip(cost["rows"], ranked):
            assert abs(row["wide"] - us / ranked[0][1]) < 0.01
            assert row["cells"][1] == shown.duration(us) and row["cells"][2].startswith(f"{rows[name]['calls']:,} run")
        assert cost["rows"][0]["cells"][0] == "cc1plus C++ compiler, in 7 elements"
        assert cost["rows"][2]["cells"][0].endswith("in 1 element")

    def test_the_sentence_names_the_costliest(self, got, width):
        cost = got["measured", width]["cost"]
        assert cost["answer"] == "cc1plus, C++ compiler: 40.0 s of 68.0 s of CPU, in 7 elements."
        held = len(got["measured", width]["payload"]["by_binary"])
        assert cost["more"] == f"All {held} programs, and which element ran each"

    def test_with_no_cpu_measured_it_ranks_by_runs(self, got, width):
        cost, said = got["small", width]["cost"], got["small", width]["payload"]
        most = max(row["calls"] for row in said["by_binary"])
        assert cost["heading"] == "Which programs ran?" and cost["answer"].endswith(
            f" the most: {most:,} times. "
            + ("Their CPU was not read one by one." if said.get("cpu_time") else "No CPU was read.")
        )
        assert cost["rows"][0]["cells"][1] == f"{most:,}" and got["plain", width]["cost"] is None

    def test_the_spread_of_durations_is_a_row_with_its_answer(self, got, width):
        spread, held = got["path", width]["durations"], got["path", width]["payload"]["element_duration_distribution"]
        drawn = [step for step in held["steps"] if step["elements"]]
        assert spread["open"] is False and "of all the work" in spread["answer"]
        assert [row["cells"][1] for row in spread["rows"]] == [shown.duration(step["work_us"]) for step in drawn]


@needs_browser
@_WIDTHS
class TestAnElementOpensOnWhereItsTimeWent:
    def test_it_says_what_it_ran_and_waited(self, got, width):
        """The CPU beside a wait is that of the processes the wait was read for, and the rest are counted."""
        cards = got["measured", width]["cards"]
        core, idle, other = cards["core.bst"], cards["lib-a.bst"], cards["lib-b.bst"]
        assert core["said"] == (
            "1,201 of its 1,210 processes ran for 3.0 s of CPU and waited 30.0 s for a free core."
            " It needs less work or more cores, not a new recipe. Made faster, it saves up to 12.1 s."
        ), core["said"]
        assert abs(core["parts"] - 3 / 33) < 0.01
        assert "starved-for-a-core" not in core["advice"], "the sentence says it"
        assert (
            idle["said"].startswith("It ran for 1.0 s")
            and " for a free core." in idle["said"]
            and other["said"].startswith("It took ")
            and other["parts"] is None
        ), (idle["said"], other["said"])

    @pytest.mark.parametrize("name", ["path", "small", "measured"])
    def test_what_ran_is_its_costliest_programs(self, got, name, width):
        seen = got[name, width]
        cost = seen["payload"]["binary_cost"]
        met = 0
        for uid, card in seen["cards"].items():
            held = [row for row in cost if row["element"] == uid]
            ran = sorted((row for row in held if row["cpu_us"]), key=lambda row: -row["cpu_us"])[:4]
            assert [row["binary"] for row in card["rows"]] == [row["binary"] for row in ran]
            assert [[row["share"], row["took"]] for row in card["rows"]] == [
                [shown.share(row["cpu_share"]), shown.duration(row["cpu_us"])] for row in ran
            ]
            assert card["more"] == (len(held) - len(ran) if ran else 0)
            assert not (ran and "cpu-concentration" in card["advice"]), "the first row says it"
            met += bool(ran)
        assert met > 3

    @pytest.mark.parametrize("name", ["path", "small", "plain", "measured"])
    def test_its_verdict_leads_and_its_figures_are_one_line_and_two_folds(self, got, name, width):
        seen = got[name, width]
        for uid, card in seen["cards"].items():
            labels = [label.split(" · ")[0] for label, _ in card["folds"]]
            assert labels in (["Where else it is named", "All figures"], ["All figures"]) and not any(
                o for _, o in card["folds"]
            )
            parts = ["verdict", "advice", "element-sides", "facts"]
            order = [parts.index(part) for part in card["order"] if part in parts]
            assert order == sorted(order) and card["order"][0] == "verdict", card["order"]
            entry = _join(seen["payload"]).get(uid) or {}
            if entry.get("peak_rss_bytes"):
                assert "largest process" in card["facts"] and "peak_rss_bytes" in card["fields"]
            held = {key for key in ("cpu_us", "cpu_coverage", "saving_share") if entry.get(key) is not None}
            assert held <= set(card["fields"]), "the fold holds every figure"
            if named := card.get("named"):
                assert named["open"] and named["focus"] and named["links"] >= 1
                assert f"in {named['links']} finding" in card["facts"]
