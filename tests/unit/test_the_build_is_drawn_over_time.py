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
from bga.utilisation.envelope import INTERVALS_MAX
from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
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
    assert drawn[1][1440]["heading"] == (f"Build of {targets[0]}" if targets else "run")


_ORDER = r"""
(async () => {
  const decision = document.querySelector("#decision");
  const read = async () => { for (let i = 0; i < 3; i += 1) await new Promise((d) => requestAnimationFrame(d));
    const shown = [...decision.children].filter((n) => n.getBoundingClientRect().height > 0);
    const top = (n) => n.getBoundingClientRect().top;
    const fixes = top(decision.querySelector(".section-head, h2"));
    return { above: shown.filter((n) => top(n) < fixes - 1).map((n) => n.className), picture: top(decision.querySelector(".lanes")) < fixes,
      beside: Math.abs(top(decision.querySelector(".decision-fix")) - top(decision.querySelector(".decision-next"))) }; };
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
    assert plain["beside"] < 1 and folded["beside"] < 1, (plain, folded)


_STRETCH = r"""
const { installDocument } = await import(process.env.BGA_DOM_SHIM);
installDocument();
const { SECTION_ANSWERS } = await import(process.env.BGA_REPO + "/bga/viewer/sections.js");
const rows = [{ start_offset_us: 4e6, duration_us: 2e6 }, { start_offset_us: 6e6, duration_us: 3e6 }];
const read = { utilization_envelope: { overcommitted_share: 0.5 } };
const said = (payload) => SECTION_ANSWERS.overcommitted_intervals(rows, payload);
const cut = Array.from({ length: Number(process.env.BGA_CAP) }, () => rows[1]);
process.stdout.write(JSON.stringify([said(read), said({ ...read, build_over_time: {} }),
  SECTION_ANSWERS.overcommitted_intervals(cut, { ...read, build_over_time: {} }),
  SECTION_ANSWERS.overcommitted_intervals(cut.slice(1), { ...read, build_over_time: {} })]));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_an_older_analysis_names_no_longest_stretch():
    """`UX-4487`: before `build_over_time` its rows are samples, so each is as long as the sampler's step."""
    env = dict(
        os.environ, BGA_REPO=str(REPO), BGA_DOM_SHIM=str(REPO / "tests/dom_shim.mjs"), BGA_CAP=str(INTERVALS_MAX)
    )
    done = subprocess.run(
        ["node", "--input-type=module", "-e", _STRETCH], capture_output=True, text=True, env=env, timeout=60
    )
    assert done.returncode == 0, done.stderr
    covered = "There was more work than cores for 50.0% of the build."
    whole = f"{covered} The longest stretch took 3.0 s, from 6.0 s on."
    # A table at its cap may have lost the longest one, so the sentence speaks of the rows it has.
    cut = f"{covered} The longest of the {INTERVALS_MAX} listed took 3.0 s, from 6.0 s on."
    assert json.loads(done.stdout) == [covered, whole, cut, whole]


_PROJECTED = r"""
const { installDocument } = await import(process.env.BGA_DOM_SHIM);
installDocument();
const { SECTION_ANSWERS: said } = await import(process.env.BGA_REPO + "/bga/viewer/sections.js");
const joint = (n) => said.joint_saving({ elements: Array(n).fill("a.bst"), joint_saving_us: 3e6, sum_of_individual_us: 4e6 });
process.stdout.write(JSON.stringify([joint(1), joint(2), said.sensitivity({ critical_path_us: 9e6, total_improvable_time_us: 5e6 })]));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_a_projected_saving_is_said_as_one():
    """`UX-4488`: both figures come from a graph with the elements at no time at all, which no fix delivers."""
    env = dict(os.environ, BGA_REPO=str(REPO), BGA_DOM_SHIM=str(REPO / "tests/dom_shim.mjs"))
    done = subprocess.run(
        ["node", "--input-type=module", "-e", _PROJECTED], capture_output=True, text=True, env=env, timeout=60
    )
    assert done.returncode == 0, done.stderr
    for said in json.loads(done.stdout):
        assert said.startswith("A projection: if ") and " took no time, " in said, said


_DOTS = r"""
(async () => {
  document.querySelector('[data-toc="parallelism"]').click();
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
