"""UX-4633, UX-4634, UX-4635: findings stand under the question they answer, the graph is drawn, one list says what was checked.

Styleguide §3u.
"""

import re
from collections import Counter
from pathlib import Path

import pytest

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome
from tests.unit.test_a_fix_says_why_it_is_slow import rewritten
from tests.unit.test_an_element_opens_inside_its_table import payload
from tests.viewer_source import source

chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)
REPO = Path(__file__).resolve().parents[2]
GRADES = ["critical", "high", "medium", "low", "info"]

_READ = r"""
(async () => {
  const frames = async (n) => { for (let i = 0; i < n; i += 1) await new Promise((d) => requestAnimationFrame(d)); };
  const said = (n) => n?.textContent.replaceAll("\u00a0", " ").trim() ?? null, box = (n) => n.getBoundingClientRect();
  await frames(10);
  const chapters = {}, shut = {}, openAtRest = document.querySelector('[data-section="graph_metrics"] > details')?.open;
  for (const node of document.querySelectorAll("section.chapter")) {
    const line = node.querySelector(":scope > .chapter-findings");
    if (line) shut[node.dataset.chapter] = { said: said(line), seen: line.checkVisibility(), href: line.querySelector("a").getAttribute("href"), id: node.dataset.open };
  }
  const link = document.querySelector('.chapter-findings a[href="#findings-elements"]');
  let landed = null;
  if (link) {
    const from = Math.round(scrollY);
    link.click(); await frames(20);
    const seat = document.getElementById("findings-elements").closest("section[data-section]");
    landed = { top: box(seat).top, open: seat.querySelector(":scope > details").open, line: link.checkVisibility(), high: innerHeight };
  }
  for (const node of document.querySelectorAll('section.chapter[data-open="false"] [data-chapter-open]')) node.click();
  await frames(10);
  for (const node of document.querySelectorAll("section.chapter")) {
    // `UX-4656`: a finding a row answers with stands at that row's foot; the rest keep one row, "Also found" in a chapter drawn in rows.
    const seat = node.querySelector(':scope > :is(section[data-section^="findings"], section[data-section^="also-"])');
    const own = [...node.querySelectorAll("article.finding")].filter((n) => !seat?.contains(n));
    if (!seat && !own.length) continue;
    const row = seat?.querySelector(":scope > details");
    if (row) row.open = true;
    for (const card of own) card.closest("details.answer-row").open = true;
    await frames(3);
    const read = (n) => ({ id: n.dataset.findingId, grade: n.dataset.severity, written: !n._hydrate, note: "noteOf" in n.dataset });
    const told = own.map((n) => ({ ...read(n), row: n.closest("section[data-section]").dataset.section, seen: n.checkVisibility() }));
    if (!seat) { chapters[node.dataset.chapter] = { told, cards: [] }; continue; }
    const every = () => [...seat.querySelectorAll("article.finding")].map((n) => [n.checkVisibility(), !n._hydrate]);
    const held = every(), all = [...seat.querySelectorAll("button")].find((n) => /^Show all/.test(n.textContent));
    all?.click();
    await frames(2);
    chapters[node.dataset.chapter] = { told, heading: said(seat.querySelector("h3")), answer: said(seat.querySelector(".section-answer")), grade: said(seat.querySelector(".badge")) ?? seat.querySelector(".grade").getAttribute("aria-label"), row: Boolean(row), held, after: all ? every() : null,
      cards: [...seat.querySelectorAll("article.finding")].map(read) };
  }
  const loose = [...document.querySelectorAll('section[data-section="findings"] article.finding')].map((n) => n.dataset.findingId);
  const graph = document.querySelector('section[data-section="graph_metrics"]'), plot = graph?.querySelector(".levels-plot");
  // `UX-4656`: the drawing is a row, so its figures are under a line of their own, not in a fold in a fold.
  const levels = graph && { answer: said(graph.querySelector(".section-answer")), key: [...graph.querySelectorAll(".levels-key li")].map(said), high: plot && box(plot).height,
    bars: plot && [...plot.children].map((n) => ({ at: Number(n.dataset.level), all: Number(n.dataset.all), built: Number(n.dataset.built), path: "onPath" in n.dataset, tall: getComputedStyle(n).backgroundSize.match(/[\d.]+(?=px)/g).map(Number) })),
    fold: graph.querySelector("dl.pairs")?.previousElementSibling && [said(graph.querySelector("dl.pairs").previousElementSibling), openAtRest] };
  const trust = document.querySelector('section.chapter[data-chapter="believe"]'), checks = trust.querySelector(".checks");
  const inside = [...trust.querySelectorAll(":scope > section")].map((n) => n.id);
  const believe = { inside, answer: said(trust.querySelector(".chapter-answer")), rows: [...checks?.children ?? []].map((li) => [li.dataset.good === "true", ...[...li.children].slice(1).map(said)]), captured: said(trust.querySelector("#run_instance")), question: said(checks?.closest("section").querySelector("h3")) };
  const reader = document.querySelector('body > header select[data-role="reader"]'), hid = [], owned = [];
  for (const { value } of reader?.options ?? []) {
    reader.value = value;
    reader.dispatchEvent(new Event("change"));
    await frames(3);
    // `UX-4655`: a chosen reader's own answers stand on the first screen, each a link to its block.
    const lead = [...document.querySelectorAll('[data-role="reader-lead"][data-reader] a[href^="#"]')];
    owned.push(...lead);
    hid.push(...lead.filter((n) => !box(n).height || !document.getElementById(n.getAttribute("href").slice(1))).map((n) => `${value} ${n.getAttribute("href")}`));
  }
  const target = reader && document.getElementById("plane2_coverage"), to = target && document.querySelector('main a[href="#plane2_coverage"]');
  to?.click(); await frames(20);
  const roles = { hid, owned: owned.length, reached: to ? box(target).top > 0 && box(target).top < innerHeight && target.closest("section.chapter").dataset.open === "true" : null };
  return { roles, shut, landed, chapters, loose, levels, believe, chaptersNow: [...document.querySelectorAll("section.chapter")].map((n) => n.dataset.chapter), wide: document.documentElement.scrollWidth - innerWidth };
})()
"""
_WIDTHS = pytest.mark.parametrize("width", [1440, 390])


def _grave(said):
    """Two critical findings, one of them of a kind the page has never met."""
    said["findings"][0]["severity"] = "critical"
    said["findings"].insert(
        1, {**said["findings"][0], "id": "nobody-knows-this", "title": "Something new", "evidence": {}}
    )
    return said


def _few(said):
    said["findings"] = said["findings"][:4]
    return said


def _many(said):
    """More findings than a chapter opens on, all in one of them."""
    first = said["findings"][-1]
    said["findings"] += [{**first, "id": f"nobody-knows-{at}", "title": f"Number {at}"} for at in range(60)]
    return said


def _doubted(said):
    """A run with every reason to doubt it: cached work, a failed task, tasks with no time, a record that disagrees."""
    said["confidence"].update(
        run_mode="incremental", task_coverage=0.5, failed_task_count=2, critical_path_cached=["core.bst"]
    )
    said["confidence"]["run_identity_available"] = False
    said["timestamp_agreement"].update(tasks_compared=5, tasks_shorter_than_bst=0)
    del said["elements"]["element_durations"]["codegen.bst"]
    ran = said["task_durations_us"]
    del ran["codegen.bst|BUILD|BUILD|0"]
    ran["app.bst|FETCH|FETCH|0"] = ran.pop("app.bst|BUILD|BUILD|0")
    gates = said["confidence"]["hard_gates"]
    gates[next(iter(gates))] = False
    said["violations"] = [
        {"type": "ordering_violation"},
        {"type": "build_failed", "failed_count": 1, "failed_elements": ["lib-a.bst"]},
    ]
    said["cpu_time"].update(measured_processes=10, unmeasured_processes=90)
    return said


def _unfit(said):
    """Sound records of a machine with cores to spare."""
    said["violations"] = [
        {"type": "resource_undersubscription", "builders": 1, "actual_demand": 1, "governing_cores": 8}
    ]
    return said


def _stopped(said):
    """A build cut short with no task failed."""
    said["violations"] = [{"type": "build_failed", "failed_count": 0}]
    return said


def _deep(said):
    """Three hundred levels: more than there is room to draw one by one."""
    said["elements"]["unweighted_depth"] = {f"e{at}.bst": at // 2 for at in range(600)}
    return said


@pytest.fixture(scope="module")
def got(tmp_path_factory):
    root = tmp_path_factory.mktemp("seats")
    uris = {
        "path": pages.two_plane_uri(("--layers", "60", "--width", "2")),
        "small": pages.export_uri(REPO / "tests/fixtures/macro_micro", root, name="small.html"),
        "plain": pages.export_uri(REPO / "tests/fixtures/golden/mixed_task_kinds", root, name="plain.html"),
    }
    changes = {"grave": _grave, "few": _few, "many": _many, "doubted": _doubted, "deep": _deep}
    for name, change in {**changes, "unfit": _unfit, "stopped": _stopped}.items():
        uris[name] = rewritten(uris["small"], change, root / f"{name}.html")
    with Browser(chrome) as browser:
        return {
            (name, width): {**browser.measure(uri, _READ, width, 900), "payload": payload(uri)}
            for name, uri in uris.items()
            for width in (1440, 390)
        }


def _seats():
    text = source("ANSWERS_IN")
    block = text[text.index("ANSWERS_IN = {") :].split("\n};")[0]
    return {name: re.findall(r'"([a-z0-9-]+)"', ids) for name, ids in re.findall(r"(\w+): \[(.*?)\]", block, re.S)}


@needs_browser
@_WIDTHS
class TestFindingsStandWithTheirQuestion:
    @pytest.mark.parametrize("name", ["path", "small", "plain", "grave"])
    def test_every_finding_is_in_one_chapter_worst_first(self, got, name, width):
        page = got[name, width]
        seats = {one: chapter for chapter, ids in _seats().items() for one in ids}
        met = Counter()
        for chapter, seat in page["chapters"].items():
            cards = [card for card in seat["cards"] if not card["note"]]
            assert {seats.get(card["id"], "believe") for card in cards} <= {chapter}, chapter
            grades = [GRADES.index(card["grade"]) for card in cards]
            told = [card for card in seat["told"] if not card["note"]]
            assert {seats.get(card["id"], "believe") for card in told} <= {chapter}, chapter
            assert all(card["seen"] and card["written"] for card in seat["told"]), seat["told"]
            met.update(card["id"] for card in seat["told"])
            if not seat["cards"]:
                continue
            many = len(seat["cards"])
            assert grades == sorted(grades) and (
                seat["heading"].endswith(f"({many})") or seat["answer"].startswith(f"{many} more: ")
            ), seat
            assert all(card["written"] for card in seat["cards"]), "a card opened with its row is written"
            assert seat["row"] and seat["grade"].lower().startswith(cards[0]["grade"]), seat["grade"]
            met.update(card["id"] for card in seat["cards"])
        assert met == Counter(one["id"] for one in page["payload"]["findings"]) and page["loose"] == []
        names = [one["heading"].split(" (")[0] for one in page["chapters"].values() if one["cards"]]
        assert len({*names} - {"Also found"}) + names.count("Also found") == len(names), "a name in the rail for each"
        assert len(page["chapters"]) >= 4 and page["wide"] <= 0

    @pytest.mark.parametrize("name", ["path", "small", "plain"])
    def test_a_shut_chapter_says_how_many_and_how_grave(self, got, name, width):
        page = got[name, width]
        assert set(page["shut"]) == set(page["chapters"])
        for chapter, line in page["shut"].items():
            cards = page["chapters"][chapter]["cards"] + page["chapters"][chapter]["told"]
            worst = min((card["grade"] for card in cards), key=GRADES.index)
            alike = sum(card["grade"] == worst for card in cards) if worst == "high" else 1
            assert line["said"].startswith(f"{alike} {worst}" if alike > 1 else worst), line
            assert line["said"].endswith(f"{len(cards)} finding{'s' * (len(cards) != 1)}"), line
            assert line["seen"] == (line["id"] == "false") and line["href"] in (
                f"#findings-{chapter}",
                f"#finding-{next(card['id'] for card in cards if card['grade'] == worst)}",
            )
        assert any(line["seen"] for line in page["shut"].values())

    def test_a_critical_one_is_said_while_its_chapter_is_shut(self, got, width):
        page = got["grave", width]
        chapter = next(
            name
            for name, seat in page["chapters"].items()
            if any(card["grade"] == "critical" for card in seat["cards"] + seat["told"]) and name != "believe"
        )
        first = page["payload"]["findings"][0]["title"]
        assert first.split()[0] in page["shut"][chapter]["said"] and page["shut"]["believe"]["said"].startswith(
            "critical"
        )
        assert any(card["id"] == "nobody-knows-this" for card in page["chapters"]["believe"]["cards"])

    def test_the_link_opens_the_chapter_and_the_row(self, got, width):
        landed = got["small", width]["landed"]
        assert landed["open"] and 0 <= landed["top"] < landed["high"] / 2 and not landed["line"], landed

    def test_a_long_list_is_bounded_and_every_card_in_sight_is_written(self, got, width):
        seat = got["many", width]["chapters"]["believe"]
        assert len(seat["held"]) > 60 and 5 < sum(seen for seen, _ in seat["held"]) < 60
        assert all(written for seen, written in seat["held"] if seen) and not all(
            written for _, written in seat["held"]
        )
        assert seat["after"] and all(seen and written for seen, written in seat["after"])

    def test_a_few_stay_together(self, got, width):
        page = got["few", width]
        assert page["loose"] and page["shut"] == {} and len(page["loose"]) == 4


@needs_browser
@_WIDTHS
class TestTheGraphIsDrawn:
    @pytest.mark.parametrize("name", ["path", "small", "doubted"])
    def test_one_count_of_levels_in_words_and_bars(self, got, name, width):
        page = got[name, width]
        depth = page["payload"]["elements"]["unweighted_depth"]
        built = {key.split("|")[0] for key in page["payload"]["task_durations_us"] if "|BUILD|" in key}
        if name == "doubted":
            built.remove("lib-a.bst")
        each = Counter(depth.values())
        on = {depth[row["element_uid"]] for row in page["payload"]["critical_path_detail"]}
        levels = page["levels"]
        assert levels["answer"] == (
            f"{len(depth):,} elements in {len(each)} levels, {max(each.values())} in the widest. The critical path stands on {len(on)} of the levels."
        )
        assert [(bar["at"], bar["all"], bar["built"], bar["path"]) for bar in levels["bars"]] == [
            (at + 1, each[at], sum(uid in built for uid, level in depth.items() if level == at), at in on)
            for at in sorted(each)
        ]
        unit = max(bar["tall"][1] for bar in levels["bars"]) / max(each.values())
        assert unit > 1 and all(
            abs(bar["tall"][1] - bar["all"] * unit) < 0.6 and abs(bar["tall"][0] - bar["built"] * unit) < 0.6
            for bar in levels["bars"]
        )
        assert levels["high"] > unit * max(each.values())
        assert levels["fold"] == ["Figures of the graph", False]
        made = sum(uid in built for uid in depth)
        assert levels["key"][0] == f"{made:,} built" and len(depth) - made == (3 if name == "doubted" else 0)
        assert made == len(depth) or levels["key"][1] == f"{len(depth) - made:,} with no finished build recorded"

    def test_a_deep_graph_shares_its_bars(self, got, width):
        levels = got["deep", width]["levels"]
        assert "in 300 levels" in levels["answer"] and len(levels["bars"]) == 100
        assert "a bar is 3 levels, as wide as the widest of them" in levels["key"]

    def test_a_shallow_graph_is_a_sentence(self, got, width):
        levels = got["plain", width]["levels"]
        assert levels["bars"] is None and levels["answer"].startswith("4 elements in 3 levels, 2 in the widest.")


@needs_browser
@_WIDTHS
class TestOneListSaysWhatWasChecked:
    def test_a_sound_run_says_so(self, got, width):
        page, found = got["small", width], got["small", width]["believe"]
        assert found["question"].startswith("What was checked") and "run" not in page["chaptersNow"]
        assert found["answer"] == "High confidence: every recorded task was timed, and no check failed."
        cpu = page["payload"]["cpu_time"]
        read, lost = cpu["measured_processes"], cpu["unmeasured_processes"]
        assert [row[:2] for row in found["rows"]] == [
            [True, f"All {page['payload']['confidence']['task_count']} recorded tasks were timed"],
            [read / (read + lost) >= 0.9, f"CPU was read for {read / (read + lost):.1%} of recorded processes"],
            [True, "The records agree with each other"],
            [False, "Programs were read inside 9 elements"],
        ]
        assert "It began at 20" in found["captured"] and "began" not in (
            got["plain", width]["believe"]["captured"] or ""
        )

    def test_a_doubtful_run_says_each_reason(self, got, width):
        found = got["doubted", width]["believe"]
        assert [row[1] for row in found["rows"] if not row[0]] == [
            "50.0% of recorded tasks were timed",
            "CPU was read for 10.0% of recorded processes",
            "The records contradict each other",
            "2 tasks failed",
            "It was not a full build",
            "Programs were read inside 9 elements",
        ]
        full = next(row for row in found["rows"] if "full build" in row[1])
        assert not found["answer"].startswith("High confidence: every") and "1 element of the critical path" in full[2]

    def test_a_contradiction_is_counted_alone(self, got, width):
        row = next(row for row in got["doubted", width]["believe"]["rows"] if "contradict" in row[1])
        assert row[2].endswith("1 contradiction found; no run id to compare")

    def test_a_row_says_no_more_than_was_recorded(self, got, width):
        timed, *rest = got["doubted", width]["believe"]["rows"]
        failed = next(row for row in rest if row[1] == "2 tasks failed")
        assert timed[2] == "BuildStream's own clock never reads longer on the 5 compared"
        assert failed[2] == "What depends on them may be missing"

    @pytest.mark.parametrize(
        ("name", "reason", "sure"),
        [("unfit", "The machine did not fit the work", True), ("stopped", "The build did not finish", False)],
    )
    def test_a_warning_is_not_a_contradiction(self, got, name, reason, sure, width):
        found, sound = got[name, width]["believe"], got["small", width]["believe"]
        assert [row for row in found["rows"] if row[1] != reason] == sound["rows"]
        assert [row[0] for row in found["rows"] if row[1] == reason] == [False]
        assert (found["answer"] == sound["answer"]) == sure

    def test_a_run_with_no_plane_two_says_what_is_missing(self, got, width):
        assert [False, "Nothing was read inside the elements"] in [
            row[:2] for row in got["plain", width]["believe"]["rows"]
        ]

    def test_a_run_of_no_known_mode_says_so(self, got, width):
        assert got["plain", width]["believe"]["rows"][-1][:2] == [
            False,
            "Whether it was a full build is not recorded",
        ]

    @pytest.mark.parametrize("name", ["path", "small", "plain"])
    def test_the_other_blocks_are_rows_after_it(self, got, name, width):
        page = got[name, width]
        rows = ["confidence", "violations", "provenance", "also-believe", "run_instance", "figures"]
        inside = page["believe"]["inside"]
        assert inside == [one for one in rows if one in inside] and {"confidence", "figures"} <= set(inside), inside
        assert ("run_instance" in page["payload"]) <= ("run_instance" in inside)

    def test_a_reader_s_own_block_is_in_sight_and_a_link_opens_what_is_shut(self, got, width):
        roles = got["small", width]["roles"]
        assert roles["owned"] and roles["hid"] == [] and roles["reached"] is True, roles
