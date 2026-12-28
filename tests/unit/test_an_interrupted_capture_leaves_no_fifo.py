"""UX-1486: a capture stopped by SIGINT or SIGTERM leaves no vault or proxy
FIFO and exits non-zero naming the signal; after a SIGKILL (no cleanup is
possible) the next capture in the same project starts clean.

A real tracer process runs against a fake `bst` that sleeps in `build`;
the bwrap and hook-compile steps are stubbed by a driver script.
"""

import os
import pathlib
import signal
import stat
import subprocess
import sys
import time

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]

# The step marks itself: dash drops a SIGINT that comes as it starts one (UX-2804).
_FAKE_BST = """#!/bin/sh
case "$1" in
  show) printf 'core.bst\037make\037\037\037\037\036' ;;
  build) sh -c 'echo "$$" > "$FAKE_BST_STARTED"; exec sleep "${FAKE_BST_SLEEP:-60}"' ;;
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
sys.exit(t.main(sys.argv[1:]))
"""


def _fifos(project):
    found = []
    for root, dirs, files in os.walk(project):
        for name in dirs + files:
            path = os.path.join(root, name)
            if stat.S_ISFIFO(os.lstat(path).st_mode):
                found.append(os.path.relpath(path, project))
    return sorted(found)


class _Capture:
    def __init__(self, tmp_path):
        self.tmp = tmp_path
        self.project = tmp_path / "proj"
        self.project.mkdir()
        self.bst = tmp_path / "bst"
        self.bst.write_text(_FAKE_BST)
        self.bst.chmod(0o755)
        self.driver = tmp_path / "driver.py"
        self.driver.write_text(_DRIVER.format(repo=str(REPO)))
        self.plan = tmp_path / "plan.json"
        self.plan.write_text('{"core.bst": {"slack": 1}}')
        self.n = 0

    def start(self, sleep="60"):
        self.n += 1
        started = self.tmp / f"started{self.n}"
        env = {**os.environ, "FAKE_BST_STARTED": str(started), "FAKE_BST_SLEEP": sleep}
        proc = subprocess.Popen(
            [sys.executable, str(self.driver), "run", "--jobserver", "4", "--plan", str(self.plan)]
            + [str(self.project), str(self.tmp / f"out{self.n}.json"), "--", str(self.bst), "build", "core.bst"],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=open(self.tmp / f"err{self.n}", "w"),
        )
        proc.err = self.tmp / f"err{self.n}"
        deadline = time.monotonic() + 60
        while not started.exists():
            assert proc.poll() is None, proc.err.read_text()
            assert time.monotonic() < deadline, "the fake build never started"
            time.sleep(0.05)
        return proc


@pytest.fixture
def capture(tmp_path):
    cap = _Capture(tmp_path)
    yield cap
    subprocess.run(["pkill", "-f", str(cap.bst)], check=False)


def test_a_running_capture_holds_a_vault_and_a_proxy(capture):
    proc = capture.start()
    try:
        held = _fifos(capture.project)
    finally:
        proc.kill()
        proc.wait()
    assert any(f.endswith("/jobserver") for f in held), held
    assert any(f.endswith("core.bst.fifo") for f in held), held


@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGTERM])
def test_a_signalled_capture_leaves_no_fifo_and_names_the_signal(capture, sig):
    proc = capture.start()
    proc.send_signal(sig)
    proc.wait(timeout=60)
    err = proc.err.read_text()
    assert proc.returncode == 128 + sig, err  # 130 for INT, 143 for TERM
    assert sig.name in err, err
    assert _fifos(capture.project) == [], _fifos(capture.project)


def test_the_next_capture_after_a_sigkill_starts_clean(capture):
    proc = capture.start()
    proc.kill()
    proc.wait()
    stale = _fifos(capture.project)
    assert stale, "SIGKILL left nothing behind - the guard has nothing to prove"

    second = capture.start(sleep="0")
    second.wait(timeout=60)
    err = second.err.read_text()
    assert second.returncode == 0, err
    assert [f for f in _fifos(capture.project) if f not in stale] == []
