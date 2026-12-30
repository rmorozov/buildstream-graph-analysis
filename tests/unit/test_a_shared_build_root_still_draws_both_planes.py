"""UX-4461, UX-4462: a project whose elements share one build root, as freedesktop-sdk's do.

The hook then tags every process with that root or with a source folder. The report resolves each sandbox to its element;
the timeline and the CPU curves read the tag.
"""

import gzip
import json
import shutil

import pytest

from bga.cli import main as bga
from tools import bga_timeline as timeline
from tools.bst_native_build_tracer import attach_element_cpu_series

GOLDEN = "tests/fixtures/golden/mixed_task_kinds"

_LOG = "[wrapper][2026-08-21 12:00:00,000] INFO: Executing command: bst build all.bst\n" + "".join(
    f"[wrapper][2026-08-21 12:00:0{at},100] INFO: [00:00:00][{key}][   build:{element}] {what}\n"
    for at, key, element, what in (
        (0, "aaaaaaaa", "lib/a.bst", "START Building"),
        (1, "bbbbbbbb", "lib/b.bst", "START Building"),
        (4, "bbbbbbbb", "lib/b.bst", "SUCCESS Building"),
        (5, "aaaaaaaa", "lib/a.bst", "SUCCESS Building"),
    )
)


def _line(event, pid, invocation, ts, tag):
    return f"{event} pid={pid} ppid=1 ts={ts:.6f} element={tag} inv={invocation} cmd=cc\n"


_RAW = (
    _line("START", 2, 700, 1000.0, "buildstream-build")
    + _line("START", 2, 800, 1001.0, "buildstream-build")
    + _line("END", 2, 800, 1003.0, "buildstream-build")
    + _line("END", 2, 700, 1004.5, "buildstream-build")
)
_NAMED = {"700": "lib/a.bst", "800": "lib/b.bst"}


@pytest.fixture
def snapshot(tmp_path):
    def make(resolved, raw=_RAW):
        path = tmp_path / "20260821T120000Z"
        path.mkdir()
        (path / "build.log").write_text(_LOG)
        shutil.copytree(GOLDEN, path / "run")
        (path / "run" / "expected_output.json").unlink()
        with gzip.open(path / "plane2.log.gz", "wt") as handle:
            handle.write(raw)
        if resolved is not None:
            (path / "plane2.json").write_text(json.dumps({"invocation_correlation": {"resolved": resolved}}))
        return path

    return make


@pytest.mark.parametrize("fmt", timeline.FORMATS)
def test_each_sandbox_is_drawn_under_its_element(snapshot, tmp_path, fmt):
    path = snapshot(_NAMED)
    drawn = timeline.render(str(path), str(tmp_path / "out"), quiet=True, fmt=fmt)
    assert (drawn["planes"], drawn["anchor"]) == (["1", "2"], "lib/a.bst")
    spans, _records = timeline._spans_and_records(str(path / "plane2.log.gz"), fmt, timeline.sandbox_names(str(path)))
    assert {name: entry["earliest"] for name, entry in spans.items()} == {"lib/a.bst": 1000.0, "lib/b.bst": 1001.0}
    if fmt == timeline.FORMAT_CHROME:
        text = (tmp_path / "out").read_text()
        assert "lib/b.bst" in text and "buildstream-build" not in text


def test_one_elements_lanes_are_its_own(snapshot, tmp_path):
    path = snapshot(_NAMED)
    only = timeline.render(str(path), None, quiet=True, only_element="lib/b.bst", tracks_only=True)
    none = timeline.render(str(path), None, quiet=True, only_element="lib/none.bst", tracks_only=True)
    assert only["tracks"] > none["tracks"]


@pytest.mark.parametrize("resolved", (None, {}, {"700": "other.bst"}))
def test_planes_with_no_shared_name_draw_plane_1_and_say_so(snapshot, tmp_path, resolved):
    path = snapshot(resolved)
    for fmt in timeline.FORMATS:
        drawn = timeline.render(str(path), str(tmp_path / fmt), quiet=True, fmt=fmt)
        assert drawn["planes"] == ["1"] and "no process to an element" in drawn["omitted"]


def test_the_page_is_written_either_way(snapshot, tmp_path):
    path = snapshot({})
    page = tmp_path / "page.html"
    assert bga(["view", str(path / "run"), "--export", str(page), "--no-browser"]) == 0
    assert page.stat().st_size > 100_000


def test_a_cpu_curve_is_its_elements():
    rows = [
        {"t": t, "pid": pid, "root": root, "element": "buildstream-build", "cpu_us": int(t * rate)}
        for root, pid, rate in ((700, 71, 1e6), (800, 81, 5e5), ("9.1", 91, 1e6))
        for t in (1.0, 2.0)
    ]
    report = {}
    attach_element_cpu_series(report, rows, _NAMED)
    assert report["cpu_time"]["per_element_series"] == {
        "buildstream-build": [[2_000_000, 1.0]],
        "lib/a.bst": [[2_000_000, 1.0]],
        "lib/b.bst": [[2_000_000, 0.5]],
    }
