"""UX-3001: a line the log refused is said, though no later process of its sandbox writes one: by the hook and the spine
with an empty file, by the tracer with a header of pid 0, and by the report.
"""

import json
import os
import pathlib
import shutil
import subprocess

import pytest

from tests.capture_cells import Cell
from tests.unit import test_an_element_left_out_for_a_shared_pid_is_listed as listed
from tests.unit.test_a_refused_block_is_said_and_marks_nothing import Sandbox, built  # noqa: F401 - a fixture
from tests.unit.test_two_sandboxes_of_one_pid_are_two_everywhere import ROOT, _capture
from tools import bst_native_build_tracer as tracer
from tools.native_trace.bwrap_shim import build_shim_argv

REPO = pathlib.Path(__file__).resolve().parents[2]
CC = shutil.which("cc") or shutil.which("gcc")
needs_cc = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")


def _setenv(argv, name):
    return next((argv[at + 2] for at, word in enumerate(argv) if word == "--setenv" and argv[at + 1] == name), None)


@needs_cc
@pytest.mark.parametrize("opens", ("1", ""), ids=("opens", "no opens"))
def test_a_line_the_disk_refused_leaves_the_file(built, tmp_path, opens):  # noqa: F811
    box = Sandbox(built, tmp_path)
    assert box.run("true", opens=opens).returncode == 0 and not box.refused.exists()
    assert box.run("true", log="/dev/full", opens=opens).returncode == 0 and box.refused.exists()


@needs_cc
def test_so_does_one_whose_log_cannot_be_opened(built, tmp_path):  # noqa: F811
    box = Sandbox(built, tmp_path)
    assert box.run("true", log=tmp_path, opens="").returncode == 0 and box.refused.exists()


@needs_cc
def test_so_does_a_line_of_the_spines(tmp_path):
    spine, refused = tmp_path / "spine", tmp_path / "refused"
    subprocess.run([CC, "-O2", "-o", spine, REPO / "tools" / "native_trace" / "spine.c"], check=True)
    env = {**os.environ, "BST_TRACE_ELEMENT": "a.bst", "BST_TRACE_INVOCATION": "7"}
    env["BST_TRACE_OPENS_REFUSED"] = str(refused)
    log = tmp_path / "log"
    subprocess.run([spine, "--", "true"], env={**env, "BST_TRACE_LOG": str(log)}, check=True)
    if "START" not in log.read_text():
        pytest.skip("this host refuses ptrace")
    assert not refused.exists()
    subprocess.run([spine, "--", "true"], env={**env, "BST_TRACE_LOG": "/dev/full"}, check=True)
    assert refused.exists()


@pytest.mark.parametrize("opens", ("1", ""))
def test_the_shim_names_the_file_with_opens_or_without(monkeypatch, opens):
    monkeypatch.setenv("BST_TRACE_OPENS", opens)
    argv = build_shim_argv("/bwrap", ["--dir", "/x", "sh"], "/host", "/tmp/.t", "/h.so", "/log", invocation_id=4)
    assert _setenv(argv, "BST_TRACE_OPENS_REFUSED") == "/tmp/.t/opens-refused-4"


def _said(tmp_path, trace, named, *pids):
    """The capture as `copy_out` leaves it, with the hook's file for each of `pids`."""
    bind = tmp_path / "bind"
    bind.mkdir()
    os.mkfifo(bind / "opens-refused-9")  # any sandbox may put one there
    for pid in pids:
        (bind / f"opens-refused-{pid}").touch()
    tracer.say_the_refused(trace, str(bind), named["invocation_log_path"])
    return trace, named


def _judged(tmp_path, monkeypatch, *pids, edit=lambda text: text, shared=False, **kwargs):
    trace, named = _capture(tmp_path / "x", 3, shared, **kwargs)
    text = edit(pathlib.Path(trace).read_text())
    pathlib.Path(trace).write_text(text)
    made = _said(tmp_path, trace, named, *pids)
    judged, uncovered = listed._verdict_of(tmp_path, monkeypatch, *made)
    report = tracer.load_and_summarize(trace, **{**named, "project_dir": None})
    uncovered.pop(ROOT, None)
    return judged, uncovered, (report.get("unreadable") or {}).get("opens_blocks", 0)


def test_the_sandboxs_element_is_withheld_and_no_other(tmp_path, monkeypatch):
    judged, uncovered, blocks = _judged(tmp_path, monkeypatch, 8)
    assert judged == {"a.bst", "c.bst"} and "cuts short 1 block" in uncovered["b.bst"] and blocks == 1


def test_one_the_hook_has_said_is_counted_once(tmp_path, monkeypatch):
    header = f"OPENS pid=4 element={ROOT} inv=8 unique=1 dropped=0 part=0\n"
    judged, _uncovered, blocks = _judged(tmp_path, monkeypatch, 8, edit=lambda text: header + text)
    assert judged == {"a.bst", "c.bst"} and blocks == 1


@pytest.mark.parametrize("tags", (None, {name: name for name in ("a.bst", "b.bst", "c.bst")}), ids=("one", "its own"))
def test_every_sandbox_of_a_shared_pid_may_be_the_one(tmp_path, monkeypatch, tags):
    judged, uncovered, _blocks = _judged(tmp_path, monkeypatch, 7, shared=True, tags=tags)
    assert judged == set() and set(uncovered) == {"a.bst", "b.bst", "c.bst"}


def test_one_with_no_row_may_be_any_elements(tmp_path, monkeypatch):
    judged, uncovered, _blocks = _judged(tmp_path, monkeypatch, 55)
    assert judged == set() and "a record of this capture was cut or lost" in uncovered["a.bst"]


BLOCK = f"OPENS pid=4 element={ROOT} inv=9 unique=3 dropped=0 part=0\n/usr/a\n"


@pytest.mark.parametrize(
    "edit",
    (lambda text: text[:-6], lambda text: text + BLOCK, lambda text: text + BLOCK + "/us"),
    ids=("in an END", "between two paths", "in a path"),
)
def test_a_log_the_disk_cut_still_ends_there(tmp_path, monkeypatch, edit):
    judged, _uncovered, _blocks = _judged(tmp_path, monkeypatch, 8, edit=edit)
    assert judged == set(), "every later block may be lost"


def test_a_capture_without_opens_gains_no_read_set(tmp_path):
    trace, named = _capture(tmp_path / "x", 2, False)
    with open(trace) as handle:
        kept = [line for line in handle if line.startswith(("START", "END"))]
    pathlib.Path(trace).write_text("".join(kept))
    whole = tracer.load_and_summarize(trace, **named, project_dir=str(tmp_path))
    report = tracer.load_and_summarize(*_said(tmp_path, trace, named, 8)[:1], **named, project_dir=str(tmp_path))
    assert report.pop("unreadable") == {"trace_lines": 1, "opens_blocks": 0, "invocation_rows": 0}
    assert report == whole


@pytest.mark.parametrize("log", ("absent", "empty", "full", "link", "fifo"))
def test_a_log_that_takes_no_line_is_said_to_be_cut(tmp_path, log):
    trace, bind, theirs = tmp_path / "trace.log", tmp_path / "bind", tmp_path / "theirs"
    bind.mkdir()
    (bind / "opens-refused-8").touch()
    theirs.write_text("mine\n")
    {
        "absent": lambda: None,
        "empty": trace.touch,
        "full": lambda: trace.symlink_to("/dev/full"),
        "link": lambda: trace.symlink_to(theirs),
        "fifo": lambda: os.mkfifo(trace),
    }[log]()
    with pytest.raises(tracer.TraceCutShort) as cut:
        tracer.say_the_refused(str(trace), str(bind), str(tmp_path / "none"))
    assert tracer._trace_disk_filled([("/elsewhere/raw", cut.value)], str(tmp_path))
    assert theirs.read_text() == "mine\n"


SANDBOX = """#!/bin/sh
row='{"invocation_id": 8, "dir_tag": "core.bst", "started_at": 1.0, "started_monotonic": 0.5}'
echo "$row" >> "$BST_TRACE_INVOCATION_LOG"
: > "$BST_TRACE_BIND_SRC/opens-refused-8"
{log}
bst build core.bst
"""
A_START = 'echo "START pid=2 ppid=1 ts=1.0 element=core.bst inv=8 cmd=/usr/bin/cc" > "$BST_TRACE_BIND_SRC/trace.log"'


@pytest.mark.parametrize("log, code", ((A_START, 0), (":", 1)), ids=("a log", "all of it refused"))
def test_a_capture_says_so_before_its_scratch_goes(tmp_path, log, code):
    raw = tmp_path / "raw"
    script = SANDBOX.replace("{log}", log)
    with Cell(tmp_path, wrapper=script, extra=("--raw-log", str(raw)), CELL_SECONDS="0.1") as cell:
        cell.start()
        assert cell.wait() == code, cell.said()
        report = json.loads(cell.out.read_text())
        if code == 0:
            assert raw.read_text().endswith("\nOPENS pid=0 element=core.bst inv=8 unique=1 dropped=0\n")
            assert report["unreadable"]["trace_lines"] == 1 and not report.get("lost_records")
        else:
            assert report["lost_records"] == ["raw"] and "lost: " in cell.said()
