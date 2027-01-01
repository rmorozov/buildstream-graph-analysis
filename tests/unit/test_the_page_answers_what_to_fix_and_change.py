"""UX-4627, UX-4628, UX-4629: elements by what a fix saves, a box that says what one change rebuilds, a verdict on the machine.

`UX-4656`: the box is the element table's own, and the widest changes are its view and the sources' row.

Styleguide §3s.
"""

import json
import re
import subprocess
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
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  await frames(10);
  for (const id of ["elements", "machine"]) document.querySelector(`section.chapter[data-chapter="${id}"][data-open="false"] [data-chapter-open]`)?.click();
  await frames(10);
  const table = () => document.querySelector('table[data-table="elements"]');
  const heads = () => [...table().querySelectorAll("thead th")].map((th) => th.dataset.column);
  const rows = () => [...table().tBodies[0].rows].filter((tr) => !tr.hidden && tr.dataset.element).map((tr) => ({ uid: tr.dataset.element,
    raw: Object.fromEntries([...tr.cells].map((td) => [td.dataset.column, td.dataset.raw])), bar: [...tr.cells].filter((td) => td.hasAttribute("data-bar")).map((td) => td.dataset.column) }));
  const slot = document.querySelector(".preset-table"), tools = slot.querySelector(".table-tools"), more = tools.querySelector(".tools-more"), rest = tools.querySelector(".tools-rest");
  const box = (n) => n.getBoundingClientRect();
  // Two controls share a line where one's middle is inside the other.
  const lines = (nodes) => nodes.filter((n) => n?.checkVisibility()).map(box).filter((b) => b.width).sort((a, b) => a.top - b.top)
    .reduce((kept, b) => (kept.some((k) => k.bottom > (b.top + b.bottom) / 2) ? kept : [...kept, b]), []).length;
  const held = slot.querySelector(".more-rows");
  const landed = { held: held && box(held).top - box(table()).bottom, heads: heads(), rows: rows(), note: slot.querySelector(".saves-nothing")?.textContent ?? null, before: box(table()).top - box(slot.querySelector(".preset-view")).bottom,
    lines: lines([slot.querySelector(".preset-view"), ...tools.children]), caption: [...slot.querySelectorAll(":scope > .preset-body > p:not(.saves-nothing)")].map((n) => n.textContent),
    rest: rest && { shut: !rest.checkVisibility() && more.getAttribute("aria-expanded") === "false", held: [...rest.children].map((n) => n.className.split(" ")[0]) } };
  if (more) { more.click(); await frames(3); landed.rest.open = rest.checkVisibility() && more.getAttribute("aria-expanded") === "true" && more.getAttribute("aria-controls") === rest.id; }
  slot.querySelector(".by-time")?.click();
  await frames(4);
  const byTime = rows().map((row) => row.raw.element_durations);
  const view = slot.querySelector(".preset-view");
  view.selectedIndex = view.options.length - 1; view.dispatchEvent(new Event("change", { bubbles: true })); await frames(4);
  const other = { note: slot.querySelector(".saves-nothing")?.textContent ?? null, rest: slot.querySelector(".tools-rest")?.checkVisibility() ?? null };
  view.selectedIndex = 0; view.dispatchEvent(new Event("change", { bubbles: true })); await frames(4);
  for (let step = 0; step < 20 && slot.querySelector(".more-rows")?.checkVisibility(); step += 1) { slot.querySelector(".more-rows").click(); await frames(3); }
  const others = rows().filter((row) => !Number(row.raw.realizable_saving_us)).map((row) => Number(row.raw.element_durations));
  const ask = slot.querySelector("input.table-filter"), hash = location.hash, uids = rows().map((row) => row.uid);
  const type = async (text) => { ask.value = text; ask.dispatchEvent(new Event("input", { bubbles: true })); await wait(250);
    return { value: ask.value, uids: rows().map((row) => row.uid), rebuilds: rows().map((row) => Number(row.raw.rebuild_count)), badge: slot.querySelector(".table-tools .badge").textContent }; };
  const sources = document.querySelector('section[data-section="resource_blast"]');
  const asked = { box: Boolean(ask), name: ask?.placeholder ?? null, label: ask?.getAttribute("aria-label") ?? null, answer: document.querySelector('[data-chapter="elements"] .chapter-answer').textContent,
    widest: sources.querySelector(".section-answer").textContent, bars: [...sources.querySelectorAll(".bar-line")].map((li) => [li.querySelector("[data-raw]").dataset.raw, Number(li.querySelector(".bar-value").textContent.replaceAll(",", ""))]),
    under: [...sources.querySelectorAll("section")].map((n) => n.dataset.section) };
  if (ask) {
    asked.none = await type("no such thing"); asked.many = await type("layer0"); asked.last = await type(uids.at(-1));
    asked.hash = { before: hash, after: location.hash };
    table().querySelector(`tr[data-element="${CSS.escape(uids.at(-1))}"]`).cells[0].click(); await frames(4);
    asked.opened = document.querySelector(`section[data-element="${CSS.escape(uids.at(-1))}"] [data-rebuilds]`).textContent;
    view.value = "Rebuilds the most"; view.dispatchEvent(new Event("change", { bubbles: true })); ask.value = ""; ask.dispatchEvent(new Event("input", { bubbles: true })); await wait(250);
    asked.most = rows().map((row) => Number(row.raw.rebuild_count));
  }
  const lead = document.querySelector('section.chapter[data-chapter="machine"]'), cores = document.querySelector('section[data-section="utilization_envelope"]');
  const machine = { answer: lead.querySelector(".chapter-answer").textContent, first: [...lead.children].find((n) => n.dataset.section)?.dataset.section, drawn: Boolean(cores.querySelector(".lanes")),
    waited: [cores.querySelector("summary")].filter((n) => n.checkVisibility()).map((n) => n.textContent), stretches: cores.querySelectorAll(".bar-lines > .bar-line").length };
  return { landed, others, byTime, other, asked, machine, wide: document.documentElement.scrollWidth - innerWidth };
})()
"""

_WIDTHS = pytest.mark.parametrize("width", [1440, 390])

#: What a printed page says of the one element its box held.
_PAPER = """(async () => { await new Promise((d) => setTimeout(d, 400)); const box = document.querySelector('[data-section="elements"] input.table-filter');
  return { value: box.value, box: box.checkVisibility(), rows: [...document.querySelectorAll('table[data-table="elements"] > tbody > tr[data-element]')].filter((tr) => tr.checkVisibility()).map((tr) => tr.dataset.element),
    after: getComputedStyle(document.querySelector('[data-section="elements"] .table-tools .badge'), "::after").content }; })()"""

_LINKED = """(async () => { await new Promise((d) => setTimeout(d, 400)); const box = document.querySelector('[data-section="elements"] input.table-filter');
  return { value: box.value, uids: [...document.querySelectorAll('table[data-table="elements"] > tbody > tr[data-element]')].filter((tr) => !tr.hidden).map((tr) => tr.dataset.element) }; })()"""


_UNSHARED = """(async () => { await new Promise((d) => setTimeout(d, 400)); const n = document.querySelector('section[data-section="resource_blast"]');
  return { said: n?.querySelector(".section-answer").textContent, bars: n?.querySelectorAll(".bar-line").length, chapters: document.querySelectorAll("section.chapter").length }; })()"""


_UNPRICED = """(async () => { await new Promise((d) => setTimeout(d, 400));
  document.querySelector('section.chapter[data-chapter="elements"][data-open="false"] [data-chapter-open]')?.click();
  const table = document.querySelector('table[data-table="elements"]');
  const note = document.querySelector(".saves-nothing").textContent, more = () => document.querySelector(".preset-table .more-rows");
  for (let step = 0; step < 30 && more()?.checkVisibility(); step += 1) { more().click(); await new Promise((d) => requestAnimationFrame(d)); }
  return { note, said: Object.fromEntries([...table.tBodies[0].rows].filter((tr) => tr.dataset.element)
    .map((tr) => [tr.dataset.element, tr.querySelector('td[data-column="realizable_saving_us"]').textContent])) }; })()"""


def _unshared(uri, into):
    """`uri`'s page over a build no two elements of which share a source: the capture publishes the list, empty."""
    text = Path(uri.removeprefix("file://")).read_text(encoding="utf-8")
    at = re.search(r'id="bga-report">(.*?)</script>', text, re.S)
    said = json.loads(at.group(1))
    said["resource_blast"] = {**(said.get("resource_blast") or {}), "rows": []}
    into.write_text(
        text[: at.start(1)] + json.dumps(said).replace("<", "\\u003c") + text[at.end(1) :], encoding="utf-8"
    )
    return into.as_uri()


@pytest.fixture(scope="module")
def got(tmp_path_factory):
    """A build its path sets, one its builders set, an eleven-element one, and one whose host was sampled."""
    root = tmp_path_factory.mktemp("answers")
    uris = {
        "path": pages.two_plane_uri(("--layers", "60", "--width", "2")),
        "builders": pages.two_plane_uri(pages.REVIEW_SHAPE),
        "small": pages.export_uri(REPO / "tests/fixtures/macro_micro", root, name="small.html"),
        "sampled": pages.export_uri(REPO / "tests/fixtures/host_cpu", root, name="sampled.html"),
    }
    with Browser(chrome) as browser:
        kept = {
            (name, width): {**browser.measure(uri, _READ, width, 900), "payload": payload(uri)}
            for name, uri in uris.items()
            for width in (1440, 390)
        }
        seen = kept["path", 1440]["asked"]
        kept["linked"] = [
            browser.measure(uris["path"] + link, _LINKED, 1440, 900)
            # The second is the shape a link had while the question was asked in a box of its own (`UX-4628`).
            for link in (seen["hash"]["after"], f"#~w={seen['last']['value'].replace('/', '%2F')}")
        ]
        long = pages.two_plane_uri(("--layers", "90", "--width", "2"))
        kept["long"] = {**browser.measure(long, _UNPRICED, 1440, 900), "payload": payload(long)}
        kept["unshared"] = browser.measure(_unshared(uris["small"], root / "unshared.html"), _UNSHARED, 1440, 900)
        kept["paper"] = browser.measure(uris["path"] + seen["hash"]["after"], _PAPER, 718, 900, media="print")
        yield kept


def _saves(said):
    return {
        row["element_uid"]: us
        for row in said["critical_path_detail"]
        if (us := row.get("realizable_saving_us") or 0) > 0
    }


@needs_browser
@_WIDTHS
class TestElementsStandByWhatAFixSaves:
    def test_the_first_rows_are_the_largest_savings(self, got, width):
        seen = got["path", width]
        saves, took = _saves(seen["payload"]), seen["payload"]["elements"]["element_durations"]
        assert seen["payload"]["headline"]["diagnosis"] == "chain_bound" and len(saves) > 10
        rows = seen["landed"]["rows"]
        assert seen["landed"]["heads"] == ["element", "realizable_saving_us", "element_durations", "rebuild_count"]
        assert [float(row["raw"]["realizable_saving_us"]) for row in rows] == sorted(saves.values(), reverse=True)[:10]
        assert all(saves[row["uid"]] == float(row["raw"]["realizable_saving_us"]) for row in rows)
        assert all(row["bar"] == ["realizable_saving_us"] for row in rows), rows[0]
        assert seen["landed"]["note"].startswith(f"{len(took) - len(saves)} other elements built: ")
        assert [float(us) for us in seen["byTime"]] == sorted(took.values(), reverse=True)[:10]
        assert seen["other"]["note"] is None
        rest = seen["others"]
        assert len(rest) == len(took) - len(saves) and rest == sorted(rest, reverse=True), "the rest stand by time"

    def test_a_fix_nobody_priced_is_not_one_that_saves_nothing(self, got, width):
        seen = got["long"]
        path = seen["payload"]["critical_path_detail"]
        unpriced = {
            row["element_uid"] for row in path if row["realizable_saving_us"] is None and row["duration_us"] > 0
        }
        assert len(unpriced) > 10, "the build is too short to hold an element past the ones bga prices"
        assert {uid for uid, text in seen["said"].items() if text == "not priced"} == unpriced
        took = seen["payload"]["elements"]["element_durations"]
        assert seen["note"].startswith(
            f"{len(took) - len(_saves(seen['payload'])) - len(unpriced)} other elements built: making one faster saves nothing now. "
            f"{len(unpriced)} more on the critical path are not priced. "
        ), seen["note"]

    def test_where_the_path_does_not_set_the_length_the_order_is_time(self, got, width):
        seen = got["builders", width]
        assert seen["payload"]["headline"]["diagnosis"] != "chain_bound" and _saves(seen["payload"])
        assert seen["landed"]["heads"] == ["element", "element_durations", "rebuild_count"]
        took = sorted(seen["payload"]["elements"]["element_durations"].values(), reverse=True)
        assert [float(row["raw"]["element_durations"]) for row in seen["landed"]["rows"]] == took[:10]
        assert seen["landed"]["note"] is None

    def test_an_element_no_fix_of_which_saves_is_last_and_says_none(self, got, width):
        seen = got["small", width]
        saves = _saves(seen["payload"])
        rows = [row["uid"] for row in seen["landed"]["rows"]]
        assert len(rows) == 11 and set(rows[: len(saves)]) == set(saves) and rows[len(saves)] == "codegen.bst", rows
        assert [row["bar"] for row in seen["landed"]["rows"]] == [["realizable_saving_us"]] * len(saves) + [[]] * (
            11 - len(saves)
        )
        assert seen["landed"]["note"] is None and seen["landed"]["rest"] is None

    def test_the_tools_are_one_line_and_the_rest_is_one_press_away(self, got, width):
        for name in ("path", "builders"):
            landed = got[name, width]["landed"]
            assert landed["lines"] == (2 if width == 1440 else 3), landed[
                "lines"
            ]  # `UX-4656`: the views are a line of their own
            assert landed["caption"] == [] and landed["before"] < (60 if width == 1440 else 100), landed["before"]
            assert landed["held"] is None or landed["held"] >= 0, "the rows held back stand over the ones shown"
            assert landed["rest"]["shut"] and landed["rest"]["open"], landed["rest"]
            assert landed["rest"]["held"] == ["muted", "copy-rows", "density", "top-n"], landed["rest"]
            assert got[name, width]["other"]["rest"] is True, "another view shut what the reader opened"
            assert got[name, width]["wide"] <= 0


@needs_browser
@_WIDTHS
class TestAChangeIsAnsweredWhereItIsAsked:
    @pytest.mark.parametrize("name", ["path", "builders"])
    def test_a_name_typed_says_its_published_reach(self, got, name, width):
        seen, said = got[name, width]["asked"], got[name, width]["payload"]
        reach = said["elements"]["blast_radius"]
        assert seen["name"] == f"Any of {len(reach):,} by name: what if I change it?" and seen["label"]
        (uid,) = seen["last"]["uids"]
        assert uid == seen["last"]["value"] and seen["last"]["rebuilds"] == [reach[uid]["rebuild_count"]]
        count, us = reach[uid]["rebuild_count"], reach[uid]["weighted_duration_us"]
        words = f"{count:,} other{'s rebuild' if count != 1 else ' rebuilds'}" if count else "Nothing else rebuilds"
        assert seen["opened"].replace("\u00a0", " ") == words + (
            f", {shown.duration(us)} of work." if count and us else "."
        )

    def test_a_small_build_has_each_reach_in_sight(self, got, width):
        seen = got["small", width]
        reach = seen["payload"]["elements"]["blast_radius"]
        assert {row["uid"]: int(row["raw"]["rebuild_count"]) for row in seen["landed"]["rows"]} == {
            uid: row["rebuild_count"] for uid, row in reach.items()
        }

    def test_a_name_that_is_none_or_many_says_so(self, got, width):
        seen, reach = got["path", width]["asked"], got["path", width]["payload"]["elements"]["blast_radius"]
        assert seen["none"]["uids"] == [] and seen["none"]["badge"] == f"none of {len(reach):,} match", seen["none"]
        many = sum("layer0" in uid for uid in reach)
        assert many > 10 and seen["many"]["badge"] == f"{many:,} matched" and len(seen["many"]["uids"]) == many, seen[
            "many"
        ]

    def test_the_widest_are_a_view_and_a_row(self, got, width):
        seen, said = got["path", width]["asked"], got["path", width]["payload"]
        reach, sources = said["elements"]["blast_radius"], said["resource_blast"]["rows"]
        counts = sorted((row["rebuild_count"] for row in reach.values()), reverse=True)
        assert seen["most"] == counts[:10]
        named = re.search(r"A change to (\S+) rebuilds ([\d,]+) others?, the most", seen["answer"])
        assert named and reach[named[1]]["rebuild_count"] == int(named[2].replace(",", "")), seen["answer"]
        most = max(row["blast_count"] for row in sources)
        assert dict(seen["bars"]) == {row["identity"]: row["blast_count"] for row in sources[: len(seen["bars"])]}
        assert seen["bars"][0][1] == most and seen["bars"][0][0] in seen["widest"] and f"{most:,}" in seen["widest"]
        assert seen["under"] == ["blast", "source-figures"]


@needs_browser
def test_paper_names_the_element_its_box_held(got):
    """A box prints nothing, so the table's own count has to say which element it was asked about."""
    paper = got["paper"]
    assert paper["value"] and not paper["box"] and paper["rows"] == [paper["value"]], paper
    assert paper["value"] in paper["after"], paper


@needs_browser
def test_a_link_carries_the_element_asked_about(got):
    uid = got["path", 1440]["asked"]["last"]["value"]
    assert got["linked"] == [{"value": uid, "uids": [uid]}] * 2
    assert uid != got["path", 1440]["landed"]["rows"][0]["uid"]


@needs_browser
@_WIDTHS
def test_the_machine_s_chapter_opens_on_its_drawing(got, width):
    seen, said = got["sampled", width]["machine"], got["sampled", width]["payload"]
    assert seen["drawn"] and seen["first"] == "capacity_recommendation"  # `UX-4659`: the builders, then the cores
    assert re.match(r"(Yes|Mostly|No): \d+\.\d of 4 cores were busy on average", seen["answer"]), seen["answer"]
    longest = max(said["underutilized_intervals"], key=lambda row: row["duration_us"])
    assert len(seen["waited"]) == 1 and shown.duration(longest["duration_us"]) in seen["waited"][0].replace(
        "\u00a0", " "
    )
    assert seen["waited"][0].startswith("When did a core stand idle?")
    assert seen["stretches"] >= min(8, len(said["underutilized_intervals"]))
    plain = got["small", width]["machine"]
    assert not plain["drawn"] and plain["first"] == "capacity_recommendation" and "builder slots" in plain["answer"]


def _verdict(**fields):
    """The machine chapter's sentence over a made payload."""
    envelope = {"available": True, "overcommitted_share": 0.0, "underutilized_share": 0.0, "swapped_bytes": 0, **fields}
    ran = {"busy_cores_mean": 3.8, "cores": 4}
    said = {
        "utilization_envelope": envelope,
        "build_over_time": ran,
        "capacity_recommendation": {"verdict": "Keep 4 builders: the graph allows 5."},
    }
    script = (
        "import { partMachine } from './bga/viewer/part_machine.js';"
        f"console.log(partMachine.answer({json.dumps({'payload': said})}))"
    )
    return subprocess.run(
        ["node", "--input-type=module", "-e", script], cwd=REPO, capture_output=True, text=True, check=True, timeout=60
    ).stdout.strip()


@pytest.mark.parametrize(
    ("fields", "said"),
    [
        (
            {"underutilized_share": 0.075, "overcommitted_share": 0.918},
            "Yes: 3.8 of 4 cores were busy on average, and more builders would only wait for one. Keep 4 builders.",
        ),
        ({"underutilized_share": 0.1}, "Yes: 3.8 of 4 cores were busy on average. Keep 4 builders."),
        (
            {"underutilized_share": 0.11},
            "Mostly: 3.8 of 4 cores were busy on average, and a core stood idle with work to do for 11.0% of the sampled build. Keep 4 builders.",
        ),
        (
            {"underutilized_share": 0.5},
            "No: 3.8 of 4 cores were busy on average, and a core stood idle with work to do for 50.0% of the sampled build. Keep 4 builders.",
        ),
        (
            {"overcommitted_share": 0.3, "swapped_bytes": 2**30},
            "Yes: 3.8 of 4 cores were busy on average, and more builders would only wait for one. It moved 1.0 GiB to and from swap. Keep 4 builders.",
        ),
    ],
)
def test_the_machine_s_verdict_is_a_yes_or_a_no(fields, said):
    assert _verdict(**fields) == said


@needs_browser
def test_a_build_whose_elements_share_no_source_still_has_its_page(got):
    """The capture publishes the shared sources as an empty list, and the widest of none is not a row."""
    seen = got["unshared"]
    assert seen["chapters"] > 4 and seen["bars"] == 0 and seen["said"] == "No source is taken by two elements.", seen
