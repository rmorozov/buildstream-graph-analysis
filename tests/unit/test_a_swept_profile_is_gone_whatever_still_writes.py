"""UX-2756: the sweep removes a dead worker's profile whatever its dying
Chrome still writes, or says what stopped it.

`_sweep_stale` waited only for processes whose command line names the
profile and removed it once with every error ignored, so a helper still
writing left the profile behind and nothing said why. No browser is
needed: the leftover here is a shell and its child.
"""

import contextlib
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tests"))

import browser


@pytest.fixture
def orphan(tmp_path, monkeypatch):
    """A profile whose owner is gone, in a temp directory of this test's own."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    done = subprocess.Popen(["true"])
    done.wait()
    profile = tmp_path / f"bga-geometry-{done.pid}-x"
    profile.mkdir()
    (profile / "Cookies").write_text("x")
    return profile


def test_a_profile_written_to_while_it_is_removed_is_gone(orphan, monkeypatch):
    real, writes = shutil.rmtree, []

    def raced(path, *args, **kwargs):
        real(path, *args, **kwargs)
        if len(writes) < 3:
            writes.append(path)
            pathlib.Path(path, "Default").mkdir(parents=True)

    monkeypatch.setattr(browser.shutil, "rmtree", raced)
    browser._sweep_stale()
    assert len(writes) == 3, "the late write never happened, so this proved nothing"
    assert not orphan.exists()


def test_a_removal_that_raises_is_tried_again(orphan, monkeypatch):
    real, raised = shutil.rmtree, []

    def refuses_once(path, *args, **kwargs):
        if not raised:
            raised.append(path)
            if not kwargs.get("ignore_errors"):
                raise OSError(39, "Directory not empty", path)
            return
        real(path, *args, **kwargs)

    monkeypatch.setattr(browser.shutil, "rmtree", refuses_once)
    browser._sweep_stale()
    assert raised and not orphan.exists()


def test_the_removal_waits_for_the_whole_group(orphan, monkeypatch):
    """The child's command line does not name the profile, and its death lands 0.3 s after its leader's."""
    leader = subprocess.Popen(
        ["sh", "-c", 'sleep 600 & echo $!; exec tail -f /dev/null --pid="$$" "$1"', "sh", str(orphan / "Cookies")],
        stdout=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    child = None
    alive_at_removal, real_rmtree, real_killpg = [], shutil.rmtree, os.killpg

    def late(group, _signal):
        assert group == leader.pid
        os.kill(leader.pid, signal.SIGKILL)
        threading.Timer(0.3, real_killpg, (group, signal.SIGKILL)).start()

    def watched(path, *args, **kwargs):
        alive_at_removal.append(browser._alive_in({leader.pid}))
        real_rmtree(path, *args, **kwargs)

    try:
        child = int(leader.stdout.readline())
        deadline = time.time() + 10
        # Until its exec the forked child still carries the shell's command line, profile and all.
        while (named := browser._pids_under(str(orphan))) != [leader.pid] and time.time() < deadline:
            time.sleep(0.01)
        assert named == [leader.pid], f"{named} name the profile, not the leader {leader.pid} alone"
        assert child in browser._alive_in({leader.pid})
        monkeypatch.setattr(browser.os, "killpg", late)
        monkeypatch.setattr(browser.shutil, "rmtree", watched)
        browser._sweep_stale()
    finally:
        monkeypatch.undo()
        with contextlib.suppress(ProcessLookupError):
            os.killpg(leader.pid, signal.SIGKILL)
        leader.wait()
        leader.stdout.close()
    assert alive_at_removal == [[]], f"removed while {alive_at_removal} could still write"
    assert not orphan.exists()


def test_a_profile_that_stays_is_said_with_its_reason(orphan, monkeypatch):
    def refuses(path, *args, **kwargs):
        if not kwargs.get("ignore_errors"):
            raise OSError(16, "Device or resource busy", path)

    monkeypatch.setattr(browser.shutil, "rmtree", refuses)
    monkeypatch.setattr(browser, "REAP_TIMEOUT_S", 0.2)
    started = time.time()
    with pytest.warns(UserWarning, match="is still there: .*busy.*still alive: nothing"):
        browser._sweep_stale()
    assert time.time() - started < 5
