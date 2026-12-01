"""UX-1450: a wrapper hit by SIGTERM, SIGINT or SIGHUP pays its tokens
back exactly once and dies of that signal, under dash and under bash
(which runs the EXIT trap on a fatal signal too). Real wrapper, real
FIFO, a fake tool that sleeps; the count is the FIFO's own FIONREAD.
"""

import array
import fcntl
import json
import os
import pathlib
import shutil
import signal
import subprocess
import termios
import time

import pytest

NO_SHELL = "this shell is not installed on the host"
SHELLS = [pytest.param(sh, marks=pytest.mark.skipif(not shutil.which(sh), reason=NO_SHELL)) for sh in ("dash", "bash")]

REPO = pathlib.Path(__file__).resolve().parents[2]
WRAPPERS = REPO / "tools/native_trace/wrappers"
POOL = 3


def _readable(fd):
    buf = array.array("i", [0])
    fcntl.ioctl(fd, termios.FIONREAD, buf, True)
    return buf[0]


def _start(tmp_path, shell, *, new_group=False):
    fifo = tmp_path / "jobserver"
    os.mkfifo(fifo)
    fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"+" * POOL)
    marker = tmp_path / "started"
    tool = tmp_path / "bin" / "ld.lld"
    tool.parent.mkdir()
    tool.write_text(f'#!/bin/sh\ncase "$1" in --help) exit 0 ;; esac\n: > "{marker}"\nsleep 1\n')
    tool.chmod(0o755)
    ledger = tmp_path / "ledger.jsonl"
    env = {
        **os.environ,
        "PATH": f"{tool.parent}{os.pathsep}{os.environ['PATH']}",
        "MAKEFLAGS": f"--jobserver-auth=fifo:{fifo}",
        "BST_TRACE_WRAPPER_CAP": str(POOL),
        "BST_TRACE_JOBSERVER_LEDGER": str(ledger),
        "BGA_WRAPPER_ACQUIRE_MS": "2000",
    }
    proc = subprocess.Popen([shell, str(WRAPPERS / "ld.lld")], env=env, start_new_session=new_group)
    for _ in range(250):
        if marker.exists():
            break
        time.sleep(0.02)
    else:
        proc.kill()
        pytest.fail("the fake tool never started")
    assert _readable(fd) == 0, "every token is held while the tool runs"
    return proc, fd, ledger


def _releases(ledger):
    return [row for row in map(json.loads, ledger.read_text().splitlines()) if row["event"] == "release"]


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT, signal.SIGHUP], ids=lambda s: s.name)
class TestASignalledWrapperPaysBackOnce:
    def test_the_wrapper_alone_signalled(self, tmp_path, sig, shell):
        proc, fd, ledger = _start(tmp_path, shell)
        os.kill(proc.pid, sig)
        proc.wait(timeout=10)
        assert _readable(fd) == POOL, "paid back once: neither lost nor doubled"
        assert len(_releases(ledger)) == 1
        assert proc.returncode == -sig, "dies of the signal, never exit 0"
        os.close(fd)

    def test_the_whole_group_signalled(self, tmp_path, sig, shell):
        """bst cancels a job by signalling its process group: the tool dies too."""
        proc, fd, ledger = _start(tmp_path, shell, new_group=True)
        os.killpg(proc.pid, sig)
        proc.wait(timeout=10)
        assert _readable(fd) == POOL
        assert len(_releases(ledger)) == 1
        assert proc.returncode == -sig
        os.close(fd)


@pytest.mark.parametrize("shell", SHELLS)
def test_a_stopped_then_continued_wrapper_keeps_its_tokens_until_it_exits(tmp_path, shell):
    """bst's suspend is SIGTSTP/SIGCONT: a pause is not an exit."""
    proc, fd, ledger = _start(tmp_path, shell, new_group=True)
    os.killpg(proc.pid, signal.SIGSTOP)
    time.sleep(0.2)
    assert _readable(fd) == 0, "a stopped holder still holds"
    os.killpg(proc.pid, signal.SIGCONT)
    proc.wait(timeout=10)
    assert proc.returncode == 0
    assert _readable(fd) == POOL
    assert len(_releases(ledger)) == 1
    os.close(fd)


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT], ids=lambda s: s.name)
def test_a_signal_during_repayment_pays_once_and_still_kills(tmp_path, shell, sig):
    """The tool has exited; the signal lands while the release row is written, before the bytes go back (UX-1460 review)."""
    slow, writing = tmp_path / "slow", tmp_path / "writing"
    real_date = shutil.which("date")
    stub = tmp_path / "datebin" / "date"
    stub.parent.mkdir()
    stub.write_text(f'#!/bin/sh\nif [ -e "{slow}" ]; then : > "{writing}"; sleep 0.5; fi\nexec {real_date} "$@"\n')
    stub.chmod(0o755)
    fifo = tmp_path / "jobserver"
    os.mkfifo(fifo)
    fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"+" * POOL)
    marker = tmp_path / "started"
    tool = tmp_path / "bin" / "ld.lld"
    tool.parent.mkdir()
    tool.write_text(f'#!/bin/sh\ncase "$1" in --help) exit 0 ;; esac\n: > "{marker}"\nsleep 0.2\n: > "{slow}"\n')
    tool.chmod(0o755)
    ledger = tmp_path / "ledger.jsonl"
    env = {
        **os.environ,
        "PATH": f"{tool.parent}{os.pathsep}{stub.parent}{os.pathsep}{os.environ['PATH']}",
        "MAKEFLAGS": f"--jobserver-auth=fifo:{fifo}",
        "BST_TRACE_WRAPPER_CAP": str(POOL),
        "BST_TRACE_JOBSERVER_LEDGER": str(ledger),
        "BGA_WRAPPER_ACQUIRE_MS": "2000",
    }
    proc = subprocess.Popen([shell, str(WRAPPERS / "ld.lld")], env=env)
    for _ in range(500):
        if writing.exists():
            break
        time.sleep(0.01)
    else:
        proc.kill()
        pytest.fail("the release row was never written")
    assert _readable(fd) == 0, "the row lands before the bytes go home"
    os.kill(proc.pid, sig)
    proc.wait(timeout=10)
    assert _readable(fd) == POOL, "paid back once: neither lost nor doubled"
    assert len(_releases(ledger)) == 1
    assert proc.returncode == -sig, "dies of the signal, never exit 0"
    os.close(fd)
