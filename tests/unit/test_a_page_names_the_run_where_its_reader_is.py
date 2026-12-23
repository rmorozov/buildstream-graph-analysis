"""`UX-2854`, styleguide §4d: a page's commands name the run on the reader's machine, and `RUN` in a file that travels.

A capture is analysed on one machine and moved; the first path then exists nowhere.
"""

import contextlib
import io
import json
import pathlib
import shutil

import pytest

import tools.bga_view as view
from bga import plane2, run_store
from bga.cli import main
from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

REPO = pathlib.Path(__file__).resolve().parents[2]
FIXTURE = REPO / "tests/fixtures/macro_micro/run"

chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)


@pytest.fixture(scope="module")
def moved(tmp_path_factory):
    """`(first, here)`: the run's directory when it was analysed, and where the reader has it."""
    root = tmp_path_factory.mktemp("ux2854")
    here = root / "downloads" / "capture"
    first = pages.snapshot_copy(FIXTURE, root).parent
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        assert main(["analyze", str(first / "run"), "-f", "json"]) == 0
    doc = json.loads(said.getvalue())
    doc["plane2_absence"] = plane2.NATIVE_REPORT_NOT_ATTACHED.format(
        run=first / "run", report=first / "native-report.json"
    )
    (first / run_store.ANALYSIS_NAME).write_text(json.dumps(doc))
    here.parent.mkdir()
    shutil.move(first, here)
    return str(first), str(here)


def _commands(report):
    steps = [" ".join(step["argv"]) for step in report["next_steps"]]
    findings = [(finding.get("step") or {}).get("command") for finding in report["findings"]]
    copied = [
        line.strip()
        for finding in report["findings"]
        for line in finding["copy_text"].split("\n")
        if line.strip().removeprefix("Next: ").startswith("bga ")
    ]
    assert steps and any(findings) and copied
    return [line for line in (*steps, *findings, *copied, report["plane2_absence"]) if line]


def test_a_served_page_names_the_run_it_serves(moved):
    first, here = moved
    said = _commands(view.payloads(f"{here}/run")["report.json"])
    assert not [line for line in said if first in line]
    assert f"bga correlate {here}/run {here}/native-report.json" in said[-1]
    assert any(line.startswith("bga blast ") and line.endswith(f" {here}/run") for line in said)


def test_the_capture_still_says_where_it_was_taken(moved):
    first, here = moved
    assert view.payloads(f"{here}/run")["report.json"]["run_instance"]["run_dir"] == f"{first}/run"


def test_a_store_run_keeps_its_stamp(tmp_path):
    run = tmp_path / ".bga" / "runs" / "20260101T000000Z" / "run"
    run.mkdir(parents=True)
    assert view.run_named(str(run), elsewhere=True) == view.run_named(str(run)) == "@20260101T000000Z"


def test_prose_is_not_a_command():
    """A run named by one word is replaced in the command and never in a sentence."""
    report = {
        "run_instance": {"run_dir": "run"},
        "findings": [{"id": "f", "copy_text": "BGA finding: this run was slow\n  Next: bga sweep run"}],
    }
    said = view.named_here(report, "/x/run", elsewhere=True)["findings"][0]["copy_text"]
    assert said == "BGA finding: this run was slow\n  Next: bga sweep RUN"


@needs_browser
@pytest.mark.medium
def test_an_exported_page_has_no_command_with_a_machines_path(moved, tmp_path):
    first, here = moved
    page = tmp_path / "page.html"
    view.export(f"{here}/run", str(page))
    with Browser(chrome) as opened:
        seen = opened.measure(
            page.as_uri(),
            """(() => ({
              commands: [...document.querySelectorAll("code")].map((node) => node.textContent)
                .filter((text) => text.startsWith("bga ")),
              said: document.querySelector('[data-role="run-word"]')?.textContent ?? "",
            }))()""",
        )
    assert any(line.startswith("bga blast ") and line.endswith(" RUN") for line in seen["commands"]), seen
    assert not [line for line in seen["commands"] if first in line or here in line], seen
    assert "run directory on your machine" in seen["said"], seen
