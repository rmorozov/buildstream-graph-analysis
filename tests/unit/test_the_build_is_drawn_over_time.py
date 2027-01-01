"""UX-4480..4483: the decision's picture of the build, the series behind it, and an exhibit's round dots.

Styleguide §2d, §4f."""

import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from bga.analyzer import BuildEfficiencyAnalyzer
from bga.ingest.models import NormalizedTask, TaskKey, TaskKind
from bga.utilisation import over_time
from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)
HOST_CPU = REPO / "tests/fixtures/host_cpu/run"
GOLDEN = REPO / "tests/fixtures/golden/mixed_task_kinds"
SECOND = 1_000_000


def _task(name, start, finish, kind=TaskKind.BUILD):
    return NormalizedTask(
        task_key=TaskKey(name, kind, "main"),
        start_us=start * SECOND,
        finish_us=finish * SECOND,
        ready_us=start * SECOND,
    )


def _samples(*busy):
    """One reading a second from the wall's zero; the first closes no gap."""
    return {
        "header": {"monotonic_at_start": 50.0, "wall_at_start": 0.0},
        "samples": [{"t": 50.0 + at, "cpu_busy_cores": cores} for at, cores in enumerate((0.0, *busy))],
    }


class TestTheSeries:
    def test_builds_are_counted_and_a_fetch_is_not(self):
        got = over_time.compute(
            [_task("a", 0, 4), _task("b", 2, 4), _task("c", 0, 4, TaskKind.FETCH)], ["a"], None, 2, None
        )
        steps = got["elements_building"]
        assert len(steps) == over_time.STEPS
        assert (set(steps[: over_time.STEPS // 2]), set(steps[over_time.STEPS // 2 :])) == ({1.0}, {2.0})
        assert got["elements_building_mean"] == 1.5
        assert got["busy_cores"] is None and got["busy_cores_mean"] is None

    def test_a_step_no_sample_covers_is_null_and_not_idle(self):
        got = over_time.compute([_task("a", 0, 4)], [], _samples(3.0, 1.0), 1, 4)
        half = over_time.STEPS // 2
        assert (set(got["busy_cores"][: half // 2]), set(got["busy_cores"][half // 2 : half])) == ({3.0}, {1.0})
        assert set(got["busy_cores"][half:]) == {None}
        assert got["busy_cores_mean"] == 2.0

    def test_the_chain_stands_where_it_was_built(self):
        got = over_time.compute(
            [_task("b", 6, 9), _task("a", 1, 5), _task("off", 1, 2)], ["a", "b", "cached"], None, 1, 1
        )
        assert got["chain"] == [
            {"element_uid": "a", "start_offset_us": 0, "duration_us": 4 * SECOND},
            {"element_uid": "b", "start_offset_us": 5 * SECOND, "duration_us": 3 * SECOND},
        ]

    def test_nothing_built_is_no_picture(self):
        assert over_time.compute([_task("a", 0, 1, TaskKind.PULL)], ["a"], None, 1, 1) == {}

    def test_a_real_capture_agrees_with_the_envelope_and_the_occupancy(self):
        result = BuildEfficiencyAnalyzer().analyze(HOST_CPU)
        got = result.build_over_time
        assert got["span_us"] == result.occupancy["horizon_us"]
        assert (
            max(v for v in got["busy_cores"] if v is not None) <= got["cores"] == result.utilization_envelope["cores"]
        )
        assert max(got["elements_building"]) <= result.occupancy["peak_concurrency"]


_READ = r"""
(async () => {
  for (let i = 0; i < 10; i += 1) await new Promise((d) => requestAnimationFrame(d));
  document.querySelector('[data-chapter-open="machine"]').click();
  for (let i = 0; i < 10; i += 1) await new Promise((d) => requestAnimationFrame(d));
  const box = (n) => { const r = n.getBoundingClientRect(); return { left: r.left, right: r.right, top: r.top, width: r.width, height: r.height }; };
  const plot = document.querySelector("#decision .lanes-plot");
  const hero = getComputedStyle(document.body).getPropertyValue("--font-hero").trim();
  return {
    size: hero,
    heroes: [...document.querySelectorAll("body *")].filter((n) => n.childNodes.length && [...n.childNodes].some((c) => c.nodeType === 3 && c.textContent.trim())
      && getComputedStyle(n).fontSize === hero).map((n) => n.dataset.field ?? n.tagName),
    name: plot?.getAttribute("aria-label") ?? null,
    unnamed: [...(plot?.querySelectorAll("svg") ?? [])].filter((n) => n.getAttribute("aria-hidden") !== "true").length,
    lanes: [...(plot?.querySelectorAll(".lane") ?? [])].map(box),
    marks: [...(plot?.querySelectorAll(".lane-mark") ?? [])].map((n) => ({ ...box(n), title: n.title })),
    cores: (() => { const at = document.querySelector("#utilization_envelope .lanes-plot"), size = at?.querySelector(".lane").getBoundingClientRect();
      return at && { name: at.getAttribute("aria-label"), wide: size.width,
        rows: [...at.querySelectorAll(".lane-marks")].map((lane) => [...lane.children].map((n) => [n.getBoundingClientRect().left - size.left, n.getBoundingClientRect().width])) }; })(),
    twin: [...(document.getElementById(plot?.getAttribute("aria-details"))?.querySelectorAll("tbody tr") ?? [])]
      .map((row) => row.children[0].textContent),
    heading: document.getElementById("run-name").textContent,
  };
})()
"""


@pytest.fixture(scope="module")
def drawn(tmp_path_factory):
    into = tmp_path_factory.mktemp("over-time")
    uri = pages.export_uri(HOST_CPU, into)
    done = subprocess.run(
        [sys.executable, "-m", "bga.cli", "analyze", str(HOST_CPU), "--format", "json"],
        capture_output=True, text=True, cwd=REPO, timeout=120,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr[-2000:]
    with Browser(chrome) as browser:
        yield json.loads(done.stdout), {w: browser.measure(uri, _READ, w, h) for w, h in ((1440, 900), (390, 844))}


@needs_browser
@pytest.mark.parametrize("width", [1440, 390])
class TestThePicture:
    def test_every_lane_is_on_one_axis_and_names_what_it_holds(self, drawn, width):
        got = drawn[1][width]
        assert len(got["lanes"]) == 3, got
        assert len({(round(lane["left"]), round(lane["right"])) for lane in got["lanes"]}) == 1, got["lanes"]
        assert "builders" in got["name"] and "cores busy" in got["name"] and "critical path" in got["name"]
        assert got["unnamed"] == 0, "a lane is read out as an image with no name"

    def test_a_mark_stands_where_its_build_ran(self, drawn, width):
        ran, got = drawn[0]["build_over_time"], drawn[1][width]
        lane = got["lanes"][0]
        assert len(got["marks"]) == len(ran["chain"]) == len(got["twin"])
        for step, mark, row in zip(ran["chain"], got["marks"], got["twin"]):
            assert mark["left"] - lane["left"] == pytest.approx(
                step["start_offset_us"] / ran["span_us"] * lane["width"], abs=1
            )
            assert mark["width"] == pytest.approx(step["duration_us"] / ran["span_us"] * lane["width"], abs=1)
            assert mark["title"].startswith(step["element_uid"]) and row == step["element_uid"]

    def test_the_machine_chapter_draws_when_a_core_was_idle(self, drawn, width):
        """`UX-4487`: on the build's own axis, one mark a stretch."""
        payload, got = drawn[0], drawn[1][width]["cores"]
        assert "cores busy" in got["name"] and "a core idle" in got["name"], got
        start, span = payload["occupancy"]["horizon_start_us"], payload["build_over_time"]["span_us"]
        rows = [
            row
            for row in payload["underutilized_intervals"]
            if row["end_us"] > start and row["start_us"] < start + span
        ]
        assert rows and len(got["rows"][0]) == len(rows), got
        for row, (left, wide) in zip(rows, got["rows"][0]):
            at = max(0, row["start_us"] - start) / span
            assert left == pytest.approx(at * got["wide"], abs=1), row
            assert wide == pytest.approx((min(1, (row["end_us"] - start) / span) - at) * got["wide"], abs=1), row

    def test_the_build_s_length_is_the_one_line_at_the_hero_size(self, drawn, width):
        assert drawn[1][width]["heroes"] == ["total_duration_us"]


@needs_browser
def test_a_run_nobody_named_is_headed_by_what_it_built(drawn):
    targets = drawn[0]["run_instance"].get("targets")
    assert drawn[1][1440]["heading"] == (targets[0] if targets else "run")  # `UX-4654`: the name alone


_ORDER = r"""
(async () => {
  const decision = document.querySelector("#decision");
  const read = async () => { for (let i = 0; i < 3; i += 1) await new Promise((d) => requestAnimationFrame(d));
    const shown = [...decision.children].filter((n) => n.getBoundingClientRect().height > 0);
    const top = (n) => n.getBoundingClientRect().top;
    const fixes = top(decision.querySelector(".section-head, h2"));
    return { above: shown.filter((n) => top(n) < fixes - 1).map((n) => n.className), picture: top(decision.querySelector(".lanes")) < fixes }; };
  const out = [await read()];
  // A headline from an analysis that carries its own record has this fold (`renderProvenance`).
  decision.querySelector(".lanes").insertAdjacentHTML("beforebegin", '<details class="provenance"><summary>Why this?</summary></details>');
  return [...out, await read()];
})()
"""


@needs_browser
def test_the_picture_stands_above_the_fixes_whatever_is_over_it(tmp_path):
    with Browser(chrome) as browser:
        plain, folded = browser.measure(pages.export_uri(HOST_CPU, tmp_path), _ORDER)
    assert plain["picture"] and folded["picture"], (plain, folded)
    assert len(folded["above"]) == len(plain["above"]) + 1, (plain, folded)


_SAID = r"""
const { installDocument } = await import(process.env.BGA_DOM_SHIM);
installDocument();
const { SECTION_ANSWERS } = await import(process.env.BGA_REPO + "/bga/viewer/sections.js");
const { partMachine, partTime } = await import(process.env.BGA_REPO + "/tests/viewer.mjs");
// `UX-4658`, `UX-4659`: a value of the time or machine part is read off the row its question is.
const ROW = { floors: "attribution", utilisation: "capacity_recommendation", ready_queue: "capacity_recommendation", cache: "cache", underutilized_intervals: "utilization_envelope" };
const said = ([key, value, more]) => {
  if (!ROW[key]) return SECTION_ANSWERS[key](value, more);
  const payload = { attribution: {}, occupancy: { average_concurrency: 1, peak_concurrency: 1 }, [key]: value, ...more };
  const row = [partTime, partMachine].flatMap((part) => part.draw({ payload, run: {}, schemas: {}, ask: () => null })).find((one) => one?.id === ROW[key]);
  const fold = row.querySelector("details");
  fold.open = true;
  fold.dispatchEvent({ type: "toggle" });
  return row.textContent;
};
process.stdout.write(JSON.stringify(JSON.parse(process.env.BGA_ASK).map(said)));
"""


def _said(*asked):
    """What each `(section, value, payload)` opens with."""
    env = dict(os.environ, BGA_REPO=str(REPO), BGA_DOM_SHIM=str(REPO / "tests/dom_shim.mjs"), BGA_ASK=json.dumps(asked))
    done = subprocess.run(
        ["node", "--input-type=module", "-e", _SAID], capture_output=True, text=True, env=env, timeout=60
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def _stretch(at, took, *building):
    return {
        "start_offset_us": at * 10**6,
        "duration_us": took * 10**6,
        "building": [{"element": uid} for uid in building],
        "busy_cores": 1.0,
        "capacity_cores": 4,
    }


@needs_node
def test_a_stretch_is_named_only_where_the_analysis_counts_them():
    """`UX-4487`: a table without the count lists samples, `build_over_time` or not; one that is cut names the longest it lists."""
    rows = [_stretch(4, 2), _stretch(6, 3, "a.bst")]
    idle = {"available": True, "underutilized_share": 0.5, "overcommitted_share": 0}
    old = {"build_over_time": {"span_us": 40 * 10**6}, "utilization_envelope": idle}
    new = {**old, "utilization_envelope": {**idle, "underutilized_stretches": 2}}
    cut = {**old, "utilization_envelope": {**idle, "underutilized_stretches": 57}}
    key = "underutilized_intervals"
    samples, both, listed, none = _said([key, rows, old], [key, rows, new], [key, rows, cut], [key, [], new])
    assert "50.0% of the sampled build." in samples and "stretch" not in samples, samples
    assert "50.0% of the sampled build, in 2 stretches; the longest took 3.0 s." in both, both
    assert "50.0% of the sampled build, in 57 stretches; the longest listed took 3.0 s." in listed, listed
    assert "Never, while an element ran or was ready." in none, none
    # What was building in a stretch is its bar's own name, the longest first.
    assert both.index("a.bst") < both.index("nothing"), both


_CHAIN = {"members": ["a.bst", "b.bst"], "weighted_duration_us": 5_000_000}


@needs_node
@pytest.mark.parametrize(
    ("key", "value", "sentence"),
    [
        # A share of capacity with a task counted as a core, never of the builders' time.
        (
            "utilisation",
            {"useful_share": 0.25, "idle_share": 0.7, "wasted_share": 0},
            "Counting a running task as one core, 25.0% of the capacity went on work that was kept, and 70.0% had no task.",
        ),
        (
            "utilisation",
            {"useful_share": 0.25, "idle_share": 0.7, "wasted_share": 0.05},
            "Counting a running task as one core, 25.0% of the capacity went on work that was kept, "
            "5.0% on work that was thrown away, and 70.0% had no task.",
        ),
        ("utilisation", {"useful_share": None, "idle_share": None, "wasted_share": None}, None),
        # The projection zeroes every element without slack: every path as long, not only the one shown.
        (
            "sensitivity",
            {"critical_path_us": 9_000_000, "total_improvable_time_us": 5_000_000},
            "A projection: the critical path takes 9.0 s; if every element on it, and on any path as long, took no time, "
            "the longest path left would be 5.0 s shorter.",
        ),
        (
            "joint_saving",
            {"elements": ["a.bst"], "joint_saving_us": 3_000_000, "sum_of_individual_us": 3_000_000},
            "A projection: if this element took no time, the critical path would be 3.0 s shorter.",
        ),
        (
            "joint_saving",
            {"elements": ["a.bst", "b.bst"], "joint_saving_us": 3_000_000, "sum_of_individual_us": 4_000_000},
            "A projection: if these 2 elements took no time, the critical path would be 3.0 s shorter; "
            "priced one at a time, their savings add up to 4.0 s.",
        ),
        # The bound holds the durations as they were.
        (
            "floors",
            {"certified_headroom": 0},
            "With every task as long as it was, no schedule on the same resources finishes sooner.",
        ),
        (
            "floors",
            {"certified_headroom": 2_000_000},
            "With every task as long as it was, no schedule on the same resources finishes more than 2.0 s sooner.",
        ),
        ("floors", {"certified_headroom": None}, None),
        # The depth counts dependencies, not elements.
        (
            "graph_metrics",
            {"num_elements": 9, "num_edges": 12, "max_depth": 4, "max_parallelism": 3},
            "9 elements and 12 dependencies, 4 on the longest chain; 3 in the widest level.",
        ),
        (
            "bottleneck",
            {"choke_points": [], "serial_chains": [_CHAIN]},
            "No one element is upstream or downstream of all the others; the heaviest unbranched chain is a.bst then b.bst, 5.0 s.",
        ),
        (
            "bottleneck",
            {"choke_points": ["a.bst"], "serial_chains": [_CHAIN, {**_CHAIN, "members": ["c.bst", "d.bst"]}]},
            "1 element upstream or downstream of all the others; one of the heaviest unbranched chains is a.bst then b.bst, 5.0 s.",
        ),
        (
            "cache",
            {"built_elements": 6, "cached_elements": 2, "hit_share": 0.25},
            "2 elements; 6 were built.The cache answered for 25.0% of the two together.",
        ),
        ("cache", {"built_elements": 6, "cached_elements": None, "hit_share": None}, "This run does not say."),
    ],
)
def test_an_answer_says_what_its_field_measures(key, value, sentence):
    """`UX-4488`: the unit, the denominator and the assumption are the field's own; a tie is said, a missing figure is no answer."""
    [said] = _said([key, value, {}])
    if sentence is None:
        assert "of the capacity" not in said and "no schedule on the same" not in said, said
    else:
        # The shim reads a figure set inside a sentence after it.
        assert all(part in said for part in sentence.split(" 2.0 s ")), said


@needs_node
def test_the_ready_queue_answers_only_where_it_counts_free_builders():
    value = {"nonzero_fraction": 0.1, "peak_depth": 3}
    value = {**value, "counts": "builder_free"}
    counted, silent = _said(["ready_queue", value, {}], ["ready_queue", {**value, "counts": "dependency_ready"}, {}])
    assert "Ready work waited beside a free slot for 10.0% of the build, 3 tasks at once at most." in counted, counted
    assert "Ready work" not in silent, silent


_DOTS = r"""
(async () => {
  document.querySelector('[data-toc-chapter="machine"]').click();
  document.querySelector("#parallelism > details").open = true;
  for (let i = 0; i < 20; i += 1) await new Promise((d) => requestAnimationFrame(d));
  const line = document.querySelector(".series.exhibit svg.sparkline");
  const at = line.getScreenCTM();
  return { stretch: at.a / at.d, dots: [...line.querySelectorAll(".spark-point")].map((n) => {
    const s = getComputedStyle(n);
    return { tag: n.tagName, length: n.getTotalLength(), effect: s.vectorEffect, cap: s.strokeLinecap, wide: parseFloat(s.strokeWidth) }; }) };
})()
"""


@needs_browser
def test_a_dot_on_a_stretched_exhibit_is_round(tmp_path):
    """The box is stretched, so a circle in it is an oval: a dot is a round cap in screen pixels."""
    with Browser(chrome) as browser:
        got = browser.measure(pages.export_uri(GOLDEN, tmp_path), _DOTS)
    assert got["stretch"] > 2, got
    assert got["dots"]
    for dot in got["dots"]:
        assert dot["tag"] == "path" and dot["length"] == 0 and dot["wide"] >= 5, dot
        assert (dot["effect"], dot["cap"]) == ("non-scaling-stroke", "round"), dot
