"""UX-1365, UX-1680: a published capture is `run/` next to `native-report.json`; analyze uses it when it is the run's, else names it.

Page: styleguide §1b, a published field reaches a reader.
"""

import contextlib
import io
import json
import pathlib
import re
import shutil
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tests"))

import pages
from browser import Browser, find_chrome

from bga import plane2

FIXTURE = REPO / "tests/fixtures/macro_micro"
chrome = find_chrome()
NO_CHROME = "no chrome/chromium for the geometry guards (set BGA_CHROME)"


def _analyze(run, *extra):
    from bga.cli import main

    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(io.StringIO()):
        main(["analyze", str(run), *extra])
    return buffer.getvalue()


def _seconds():
    spans = json.loads((FIXTURE / "run/trace.json").read_text())["spans"]
    return {span["task_key"].split("|")[0]: span["dur_us"] / 1e6 for span in spans}


def _timed(report, change=None):
    """Give the report the element times that a capture of this run has, or `change`'s."""
    document, took = json.loads(report.read_text()), _seconds()
    for row in document["per_element_parallelism"]:
        row["element_span_s"] = took[row["element"]] - 0.4
    if change:
        change(document)
    report.write_text(json.dumps(document))


def _published(tmp_path, where):
    """`where` is the folder that holds native-report.json, relative to the run dir. It holds no element times, as before 0.6."""
    top = tmp_path / "capture"
    shutil.copytree(FIXTURE / "run", top / "run")
    target = (top / "run" / where).resolve()
    shutil.copy(FIXTURE / "plane2.json", target / "native-report.json")
    return top / "run", target / "native-report.json"


@pytest.mark.parametrize("where", [".", "..", "../.."])
def test_the_report_is_named_with_the_correlate_command(tmp_path, where):
    run, report = _published(tmp_path, where)
    text = _analyze(run)
    assert "was not captured" not in text
    assert f"`bga correlate {run} {report}`" in text
    assert json.loads(_analyze(run, "--format", "json"))["plane2_absence"].count(str(report)) == 2


@pytest.mark.parametrize("where", [".", "..", "../.."])
def test_the_runs_own_report_reads_as_if_it_were_passed(tmp_path, where):
    run, report = _published(tmp_path, where)
    _timed(report)
    alone, passed = (json.loads(_analyze(run, *extra, "--format", "json")) for extra in ((), ("--plane2", str(report))))
    assert alone["plane2_coverage"]["processes"] > 0
    alone.pop("fingerprint"), passed.pop("fingerprint")
    assert alone == passed
    assert _analyze(run) == _analyze(run, "--plane2", str(report))
    assert "raw trace log it was built from was not kept" in plane2.absence(str(run))
    assert "asked not to read it" in _analyze(run, "--no-plane2")


def _another_build(document):
    document["by_element"]["zlib.bst"] = 3


def _slower(document):
    document["per_element_parallelism"][0]["element_span_s"] += 1.5


def _faster(document):
    longest = max(document["per_element_parallelism"], key=lambda row: row["element_span_s"])
    longest["element_span_s"] -= 10


def _short_of_one(document):
    del document["by_element"]["codegen.bst"]
    document["per_element_parallelism"] = [
        r for r in document["per_element_parallelism"] if r["element"] != "codegen.bst"
    ]


def _untimed(document):
    """Named among the elements, with no time: its processes never ended in the report."""
    _short_of_one(document)
    document["by_element"]["codegen.bst"] = 3


def _endless(document):
    document["per_element_parallelism"][0]["element_span_s"] = float("inf")


def _unattributed(document):
    document["element_attribution"]["reliable"] = False


def _broken(document):
    document["per_element_parallelism"] = ["core.bst"]


@pytest.mark.parametrize(
    "change, why",
    [
        (_another_build, "it traced zlib.bst, which this run did not build"),
        (_slower, "so it is from another run"),
        (_faster, "so it is from another run"),
        (_short_of_one, "it holds no time of codegen.bst, which this run built for 7.0 s"),
        (_untimed, "it holds no time of codegen.bst, which this run built for 7.0 s"),
        (_endless, "could not be compared"),
        (_unattributed, "names no element"),
        (_broken, "could not be compared"),
    ],
)
def test_another_runs_report_one_level_up_is_named_and_not_used(tmp_path, change, why):
    run, report = _published(tmp_path, "../..")
    _timed(report, change)
    document = json.loads(_analyze(run, "--format", "json"))
    assert "plane2_coverage" not in document or not document["plane2_coverage"]
    assert why in document["plane2_absence"] and f"`bga correlate {run} {report}`" in document["plane2_absence"]


def test_a_report_over_the_bound_is_not_read(tmp_path, monkeypatch):
    from bga import plane2

    run, report = _published(tmp_path, "..")
    _timed(report)
    monkeypatch.setattr(plane2, "VIEW_MAX_BYTES", 1000)
    assert "read here" in json.loads(_analyze(run, "--format", "json"))["plane2_absence"]


@pytest.mark.parametrize(
    ("task", "span", "own"), [(8191.8, 8180.5, True), (1943.8, 1926.5, True), (8191.8, 8114.5, False)]
)
def test_a_long_build_of_another_commit_is_not_this_ones(task, span, own):
    """Seconds of published captures: LLVM and GCC in their own run, and LLVM in another commit's."""
    native = {"by_element": {"a.bst": 1}, "per_element_parallelism": [{"element": "a.bst", "element_span_s": span}]}
    assert (plane2._another_run(native, {"a.bst": task}) is None) is own


@pytest.mark.parametrize(
    ("spans", "said"),
    [
        ({"a.bst:core.bst": 99.5, "b.bst:core.bst": 49.5}, None),
        ({"a.bst:core.bst": 149.5}, "its a.bst:core.bst ran for"),  # both builds as one
        ({"a.bst:core.bst": 99.5}, "it holds no time of b.bst:core.bst"),
        ({"c.bst:core.bst": 99.5}, "it traced c.bst:core.bst"),
        ({"core.bst": 99.5}, "its core.bst may be any of 2 elements of this run"),
        ({"core.bst": 99.5, "b.bst:core.bst": 49.5}, None),  # the short one is the other
    ],
)
def test_one_last_name_under_two_junctions_is_two_elements(spans, said):
    rows = [{"element": name, "element_span_s": span} for name, span in spans.items()]
    native = {"by_element": dict.fromkeys(spans, 1), "per_element_parallelism": rows}
    why = plane2._another_run(native, {"a.bst:core.bst": 100.0, "b.bst:core.bst": 50.0})
    assert why.startswith(said) if said else why is None


def test_the_runs_builds_keep_their_junction(tmp_path):
    spans = [("a.bst:core.bst", 0, 100), ("b.bst:core.bst", 100, 50)]
    keys = ("task_key", "ts_us", "dur_us")
    rows = [dict(zip(keys, (f"{uid}|BUILD|BUILD|0", at * 10**6, dur * 10**6))) for uid, at, dur in spans]
    (tmp_path / "trace.json").write_text(json.dumps({"spans": rows}))
    assert plane2._build_seconds(str(tmp_path)) == {"a.bst:core.bst": 100.0, "b.bst:core.bst": 50.0}


def test_an_analysis_is_not_reused_after_the_unused_report_changes(tmp_path):
    run, report = _published(tmp_path, "..")
    stamps = []
    for change in (_slower, _another_build):
        _timed(report, change)
        stamps.append(json.loads(_analyze(run, "--format", "json"))["fingerprint"])
    assert stamps[0] != stamps[1]


def test_the_page_drops_an_analysis_stored_before_the_report_was_used(tmp_path):
    from tools import bga_view

    run, report = _published(tmp_path, "..")
    (run.parent / "analyze.json").write_text(_analyze(run, "--format", "json"))
    assert bga_view.served_analysis(str(run))["plane2_absence"]
    _timed(report)
    assert bga_view.served_analysis(str(run)) is None


def test_the_page_keeps_why_the_report_was_not_used(tmp_path):
    from tools import bga_view

    run, _report = _published(tmp_path, "..")
    document = json.loads(_analyze(run, "--format", "json"))
    for elsewhere in (False, True):
        said = bga_view.named_here(document, str(run), elsewhere)["plane2_absence"]
        assert said.endswith("It was not joined here: it holds no element's time to compare with this run."), said


def test_no_report_anywhere_still_says_not_captured(tmp_path):
    shutil.copytree(FIXTURE / "run", tmp_path / "capture" / "run")
    assert "Plane 2 was not captured" in _analyze(tmp_path / "capture" / "run")


@pytest.mark.skipif(chrome is None, reason=NO_CHROME)
@pytest.mark.medium
def test_the_page_names_the_report_too(tmp_path):
    run, report = _published(tmp_path, "..")
    uri = pages.export_uri(run, tmp_path / "out")
    look = "document.body.textContent.replace(/\\s+/g, ' ')"
    with Browser(chrome) as browser:
        text = browser.measure(uri, look, 1440, 900)
    # the export copies the capture, so the paths are the copy's
    assert re.search(
        r"Plane 2 not attached to this run: a report exists at \S+/native-report\.json; `bga correlate \S+/run ", text
    )
