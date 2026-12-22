"""UX-1496: `bga snapshot` stopped by SIGTERM says "Interrupted" and exits 143,
as Ctrl-C says it and exits 130; a fake `bst` sleeps in `build`."""

import os
import pathlib
import signal
import subprocess
import sys
import time

import pytest

from tools import bst_native_build_tracer

REPO = pathlib.Path(__file__).resolve().parents[2]

_FAKE_BST = """#!/bin/sh
case "$1" in
  show) printf 'core.bst\\037make\\037\\037\\037\\037\\036' ;;
  build) echo "$$" > "$FAKE_BST_STARTED"; [ -n "$FAKE_BST_EXIT" ] && exit "$FAKE_BST_EXIT"; sleep 60 ;;
esac
"""

_DRIVER = """
import os, sys
sys.path.insert(0, {repo!r})
from tools import bst_native_build_tracer as t
t.compile_hook = lambda d: None
t.compile_token = lambda d: None
t.compile_jsgate = lambda d: None
t.install_bwrap_shim = lambda d: "/usr/bin/bwrap"
t.write_bwrap_shim = lambda d: os.path.join(d, "bwrap")
t.probe_bwrap_shim = lambda p: None
from tools import bga_snapshot
sys.exit(bga_snapshot.main(sys.argv[1:]))
"""


def _start(tmp_path, **extra_env):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "project.conf").write_text("name: proj\nmin-version: 2.0\n")
    bst = tmp_path / "bst"
    bst.write_text(_FAKE_BST)
    bst.chmod(0o755)
    driver = tmp_path / "driver.py"
    driver.write_text(_DRIVER.format(repo=str(REPO)))
    started = tmp_path / "started"
    err = tmp_path / "err"
    env = {
        **os.environ,
        **extra_env,
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "FAKE_BST_STARTED": str(started),
        "BGA_NO_PROGRESS": "1",
    }
    proc = subprocess.Popen(
        [sys.executable, str(driver), "--project", str(project), "--no-compare", "--", "bst", "build", "core.bst"],
        cwd=project,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=open(err, "w"),
    )
    return proc, err, started, bst


@pytest.fixture
def snapshot_run(tmp_path):
    proc, err, started, bst = _start(tmp_path)
    deadline = time.monotonic() + 60
    while not started.exists():
        assert proc.poll() is None, err.read_text()
        assert time.monotonic() < deadline, "the fake build never started"
        time.sleep(0.05)
    yield proc, err
    if proc.poll() is None:
        proc.kill()
    subprocess.run(["pkill", "-f", str(bst)], check=False)


@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGTERM])
def test_a_signalled_snapshot_says_interrupted_and_exits_with_the_signal(snapshot_run, sig):
    proc, err = snapshot_run
    proc.send_signal(sig)
    proc.wait(timeout=60)
    text = err.read_text()
    assert proc.returncode == 128 + sig, text
    assert "\nInterrupted. The capture was kept in " in text, text


def test_the_tracer_exports_every_interrupt_status():
    assert frozenset({129, 130, 131, 143}) == bst_native_build_tracer.INTERRUPT_EXIT_STATUSES


def test_a_bst_that_exits_143_by_itself_is_not_an_interrupt(tmp_path):
    """Breaker find: the status alone would call a build's own 143 an interrupt."""
    proc, err, _started, _bst = _start(tmp_path, FAKE_BST_EXIT="143")
    proc.wait(timeout=120)
    text = err.read_text()
    assert proc.returncode == 143, text
    assert "Interrupted. The capture was kept" not in text, text
