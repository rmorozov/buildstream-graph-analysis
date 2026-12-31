"""UX-1274: the builder sweep runs past the host to the graph's width, its curve is drawn, and its top is no knee.

Styleguide §2d."""

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from bga import sweep_curve
from bga.correlate import compute_capacity_recommendation
from bga.findings import _capacity_step
from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
#: The round-164 review's page: 2,402 elements, both planes.
PAGE_SHAPE = ("--layers", "40", "--width", "60", "--workload", "binaries")
VIEWPORTS = [(1440, 900), (390, 844)]
REPLAYED = re.compile(r"the replay puts (\d+) builders at [\d.]+ (?:s|min|h) \(replayed, no contention\)")
#: `UX-2842`: this page's replayed wall is under its CPU floor, so its step quotes the floor.
FLOORED = re.compile(r"(\d+) builders cannot take it below [\d.]+ (?:s|min|h), the CPU this build used")

_READ = r"""
(async () => {
  for (const open of document.querySelectorAll('section.chapter[data-open="false"] [data-chapter-open]')) open.click();
  for (let i = 0; i < 10; i += 1) await new Promise((d) => requestAnimationFrame(d));
  const rec = document.querySelector('[data-section="capacity_recommendation"]');
  const fold = rec.querySelector("details");
  fold.open = true;
  for (let i = 0; i < 5; i += 1) await new Promise((d) => requestAnimationFrame(d));
  // `UX-4659`: a bar a number of builders, the last standing for every number past which nothing changes.
  const bars = [...rec.querySelectorAll(".bar-lines > .bar-line")].filter((n) => /^\d/.test(n.textContent)).map((n) => {
    const track = n.querySelector(".track").getBoundingClientRect(), bar = n.querySelector(".track > span").getBoundingClientRect();
    return { name: n.querySelector(".bar-name").textContent.trim(), whole: bar.width > 0 && bar.left >= track.left - 0.5 && bar.right <= track.right + 0.5 }; });
  return {
    bars,
    step: document.querySelector('li.action [data-field="step"]')?.textContent ?? null,
    text: rec.textContent,
  };
})()
"""


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    import tools.bga_view as view

    root = tmp_path_factory.mktemp("builder-sweep")
    run = pages.two_plane_run(root, PAGE_SHAPE, name="page")
    done = subprocess.run(
        [sys.executable, "-m", "bga.cli", "analyze", str(run), "--format", "json"],
        capture_output=True,
        text=True,
        cwd=REPO,
        timeout=300,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    html = root / "page.html"
    view.export(str(run), str(html))
    yield json.loads(done.stdout), html.as_uri()
    shutil.rmtree(root, ignore_errors=True)


def test_the_sweep_reaches_past_the_host_to_sixteen(page):
    rec = page[0]["capacity_recommendation"]
    assert len(rec["sweep"]) >= 16, rec["sweep"]
    assert page[0]["agent_sizing"]["builders"]["swept_to"] == len(rec["sweep"])


def test_the_decision_names_the_floor_above_four_builders(page):
    step = page[0]["headline"]["top_actions"][0]["step"]
    said = FLOORED.search(step)
    assert said and int(said.group(1)) > 4, step


@pytest.fixture(scope="module")
def read(page):
    with Browser(chrome) as browser:
        return {width: browser.measure(page[1], _READ, width, height) for width, height in VIEWPORTS}


@pytest.mark.skipif(chrome is None, reason=NO_BROWSER)
@pytest.mark.parametrize("width", [w for w, _ in VIEWPORTS])
def test_the_sweep_is_drawn_one_bar_a_number_of_builders(page, read, width):
    got = read[width]
    rec = page[0]["capacity_recommendation"]
    count, names = len(rec["sweep"]), [bar["name"] for bar in got["bars"]]
    assert [int(name.split()[0]) for name in names] == list(range(1, len(names) + 1)), names
    # Every number swept has its bar, or the last bar says how far it goes.
    assert len(names) == count or names[-1] == f"{len(names)} to {count}", names
    assert FLOORED.search(got["step"] or ""), got["step"]
    assert not re.search(rf"knee is at {count} builders", got["text"]), got["text"]


@pytest.mark.skipif(chrome is None, reason=NO_BROWSER)
@pytest.mark.parametrize("width", [w for w, _ in VIEWPORTS])
def test_the_bars_are_whole_and_hold_the_points_the_page_names(page, read, width):
    """Round 165's walk: end marks were half-clipped, and the knee the sentence names was not drawn."""
    rec = page[0]["capacity_recommendation"]
    knee = next(c["allows"] for c in rec["constraints"] if c["name"] == "graph")
    bars = read[width]["bars"]
    assert all(bar["whole"] for bar in bars), bars
    assert len(bars) >= min(knee, len(rec["sweep"])), (knee, bars)
    assert [bar["name"] for bar in bars if "as now" in bar["name"]] == [f"{rec['builders']} as now"], bars


def test_a_knee_at_the_range_top_is_no_knee():
    rec = compute_capacity_recommendation(
        {"cores_busy": 0.5, "host_cpu_count": 4}, {}, knee=8, knee_range_top=8, builders=4
    )
    said = " ".join([rec["verdict"], *(c["reason"] for c in rec["constraints"])])
    assert "knee is at 8" not in said and "allows 8" not in said, said
    assert "no knee within 8" in said, said


def test_the_step_quotes_the_wall_at_the_knee():
    rec = {
        "binding_constraint": "host_cores",
        "host_cpu_count": 4,
        "recommended_builders": 4,
        "constraints": [{"name": "graph", "allows": 6}, {"name": "host_cores", "allows": 4, "clamped_from": 18}],
        "sweep": [6e8, 3e8, 2e8, 1.5e8, 1.2e8, 1e8, 1e8],
    }
    assert sweep_curve.replayed_clause(rec) == "the replay puts 6 builders at 1.7 min (replayed, no contention)"
    run = type("Run", (), {"capacity_recommendation": rec})()
    sentence, action = _capacity_step(run)
    # Said once: the step carries the replayed wall, the diagnosis sentence above it does not.
    assert "the replay puts 6 builders at 1.7 min" in action and "the replay puts" not in sentence


_PROBE = """
globalThis._installDocument ??= (await import(process.env.BGA_DOM_SHIM)).installDocument;
_installDocument();
const app = await import("./tests/viewer.mjs");
const said = (row) => { const fold = row.querySelector("details"); fold.open = true; fold.dispatchEvent({ type: "toggle" }); return row.textContent; };
console.log(JSON.stringify(said(app.partMachine.draw({ payload: { capacity_recommendation: JSON.parse(process.env.CARD) }, schemas: {} }).find((n) => n?.id === "capacity_recommendation"))));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
@pytest.mark.parametrize("ceiling,said", [(8, "The dependencies can use 8 or more"), (6, "The dependencies can use 6")])
def test_the_sizing_card_says_no_knee_at_the_top(ceiling, said):
    # `UX-4659`: the sizing card is the builders' row, which reads the recommendation itself.
    graph = {"name": "graph", "allows": ceiling, "reason": "read off the sweep"}
    card = {"recommended_builders": 4, "builders": 4, "constraints": [graph], "sweep": [9, 8, 7, 6, 5, 4, 3, 2]}
    done = subprocess.run(
        [shutil.which("node"), "--input-type=module", "-e", _PROBE],
        capture_output=True,
        text=True,
        cwd=REPO,
        timeout=60,
        env=dict(os.environ, BGA_DOM_SHIM=str(REPO / "tests" / "dom_shim.mjs"), CARD=json.dumps(card)),
    )
    assert done.returncode == 0, done.stderr[-3000:]
    row = json.loads(done.stdout)
    assert said in row and ("or more" in row) == (ceiling == 8), row
