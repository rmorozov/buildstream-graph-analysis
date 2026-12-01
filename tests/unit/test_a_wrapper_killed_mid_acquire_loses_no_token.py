"""UX-1460: a wrapper signalled while it acquires pays back what it took:
nothing, some, or all. A `dd` shim on `PATH` makes the window
deterministic: `after-write` has put its bytes in the pipe and waits,
`held` has read them but not yet written, `before-read` has not read,
`ledger` has read and is writing the `acquire` row (a slow `date`). The
ledger must pair: one `acquire` then one `release`, never an `acquire`
alone, which the leak audit reads as a leak. A `dd` that sleeps past the
budget must not hold the wrapper past it. Real wrapper, real FIFO, dash
and bash; the count is the FIFO's FIONREAD.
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

# Where the shim stands when the signal lands, against the real `dd`'s read.
SHIMS = {
    "after-write": 'out=$("$REAL_DD" "$@" 2>/dev/null; printf x)\nprintf %s "${out%x}"\n: > "$MARK"\nsleep 0.8\n',
    "held": 'out=$("$REAL_DD" "$@" 2>/dev/null; printf x)\n: > "$MARK"\nsleep 0.8\nprintf %s "${out%x}"\n',
    "before-read": ': > "$MARK"\nsleep 0.8\nexec "$REAL_DD" "$@"\n',
    "ledger": 'exec "$REAL_DD" "$@"\n',
}
# UX-1460 review: the budget's probe reads nothing; each window above is the read's.
PROBE = 'case " $* " in *" count=0 "*) exec "$REAL_DD" "$@" ;; esac\n'
# The first `date` is the `acquire` row's timestamp; it sleeps there and marks the window.
SLOW_DATE = 'if [ ! -e "$MARK" ]; then : > "$MARK"; sleep 0.8; fi\nexec "$REAL_DATE" "$@"\n'


def _readable(fd):
    buf = array.array("i", [0])
    fcntl.ioctl(fd, termios.FIONREAD, buf, True)
    return buf[0]


def _path(tmp_path, bindir, timeout):
    """`timeout` puts itself in its own process group, so a group signal reaches
    `dd` only on a host without it: that host's PATH holds only what the wrapper runs."""
    if timeout:
        return f"{bindir}{os.pathsep}{os.environ['PATH']}"
    bare = tmp_path / "bare"
    bare.mkdir()
    for name in ("readlink", "date", "grep", "sleep", "nproc"):
        (bare / name).symlink_to(shutil.which(name))
    return f"{bindir}{os.pathsep}{bare}"


def _start(tmp_path, shell, shim, timeout, pool=POOL):
    fifo = tmp_path / "jobserver"
    os.mkfifo(fifo)
    fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"+" * pool)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    dd = bindir / "dd"
    dd.write_text("#!/bin/sh\n" + PROBE + SHIMS[shim])
    dd.chmod(0o755)
    if shim == "ledger":
        date = bindir / "date"
        date.write_text("#!/bin/sh\n" + SLOW_DATE)
        date.chmod(0o755)
    started = tmp_path / "tool-started"
    tool = bindir / "ld.lld"
    tool.write_text(f'#!/bin/sh\ncase "$1" in --help) exit 0 ;; esac\n: > "{started}"\n')
    tool.chmod(0o755)
    mark = tmp_path / "shim-mark"
    ledger = tmp_path / "ledger.jsonl"
    env = {
        **os.environ,
        "PATH": _path(tmp_path, bindir, timeout),
        "REAL_DD": shutil.which("dd"),
        "REAL_DATE": shutil.which("date"),
        "MARK": str(mark),
        "MAKEFLAGS": f"--jobserver-auth=fifo:{fifo}",
        "BST_TRACE_WRAPPER_CAP": str(POOL),
        "BST_TRACE_JOBSERVER_LEDGER": str(ledger),
        "BGA_WRAPPER_ACQUIRE_MS": "5000",
    }
    proc = subprocess.Popen([shutil.which(shell), str(WRAPPERS / "ld.lld")], env=env, start_new_session=True)
    for _ in range(250):
        if mark.exists():
            break
        time.sleep(0.02)
    else:
        proc.kill()
        pytest.fail("the dd shim never ran")
    return proc, fd, started, ledger


def _rows(ledger):
    """Rows a reader keeps: a group signal also kills `date`, leaving a timestamp-less row no reader parses."""
    rows = []
    for line in ledger.read_text().splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def _paired(ledger, *, group=False):
    events = [row["event"] for row in _rows(ledger)]
    if group:
        assert events in (["acquire", "release"], ["release"]), f"an acquire row with no release: {events}"
    else:
        assert events == ["acquire", "release"], "tokens were taken: one acquire, then its one release"
        assert _rows(ledger)[1]["tokens"] == POOL, "the release row names what was returned"


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT, signal.SIGHUP], ids=lambda s: s.name)
@pytest.mark.parametrize("shim", sorted(SHIMS))
@pytest.mark.parametrize("timeout", [True, False], ids=["timeout", "no-timeout"])
class TestAWrapperKilledMidAcquire:
    def test_the_wrapper_alone_signalled(self, tmp_path, timeout, shim, sig, shell):
        proc, fd, started, ledger = _start(tmp_path, shell, shim, timeout)
        os.kill(proc.pid, sig)
        proc.wait(timeout=15)
        deadline = time.monotonic() + 5
        while _readable(fd) < POOL and time.monotonic() < deadline:
            time.sleep(0.02)  # a shim the base left orphaned still pays into a dead pipe
        assert _readable(fd) == POOL, "every token is back, none lost to the window"
        assert not started.exists(), "the tool never ran"
        assert proc.returncode == -sig, "dies of the signal, never exit 0"
        _paired(ledger)
        os.close(fd)

    def test_the_whole_group_signalled(self, tmp_path, timeout, shim, sig, shell):
        """bst cancels a job by signalling its group: the shim and `dd` get it too."""
        proc, fd, started, ledger = _start(tmp_path, shell, shim, timeout)
        os.killpg(proc.pid, sig)
        proc.wait(timeout=15)
        time.sleep(1.0)
        assert _readable(fd) == POOL
        assert not started.exists()
        assert proc.returncode == -sig
        _paired(ledger, group=True)
        os.close(fd)


@pytest.mark.parametrize("shell", SHELLS)
def test_a_dd_that_ignores_term_and_sleeps_past_the_budget_is_cut_off_at_it(tmp_path, shell):
    """`timeout` alone sends TERM, which the read ignores: only `-s KILL` bounds the wait."""
    fifo = tmp_path / "jobserver"
    os.mkfifo(fifo)
    fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"+" * POOL)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    dd = bindir / "dd"
    dd.write_text("#!/bin/sh\ntrap '' TERM\nexec sleep 8\n")
    dd.chmod(0o755)
    tool = bindir / "ld.lld"
    tool.write_text('#!/bin/sh\ncase "$1" in --help) exit 0 ;; esac\n')
    tool.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}",
        "MAKEFLAGS": f"--jobserver-auth=fifo:{fifo}",
        "BST_TRACE_WRAPPER_CAP": str(POOL),
        "BGA_WRAPPER_ACQUIRE_MS": "300",
    }
    start = time.monotonic()
    proc = subprocess.run([shutil.which(shell), str(WRAPPERS / "ld.lld")], env=env, timeout=20, capture_output=True)
    took = time.monotonic() - start
    assert proc.returncode == 0
    assert took < 4, f"a 300 ms budget held the wrapper {took:.1f} s: the read outlived it"
    assert _readable(fd) == POOL, "a read that took nothing writes nothing back"
    os.close(fd)


@pytest.mark.parametrize("shell", SHELLS)
def test_a_signal_before_anything_was_taken_writes_no_row(tmp_path, shell):
    """Nothing read: no `acquire`, so no `release` either."""
    proc, fd, started, ledger = _start(tmp_path, shell, "before-read", True, pool=0)
    os.kill(proc.pid, signal.SIGTERM)
    proc.wait(timeout=15)
    assert proc.returncode == -signal.SIGTERM
    assert not started.exists()
    assert _readable(fd) == 0
    assert not ledger.exists() or _rows(ledger) == []
    os.close(fd)


# UX-1460 review: the budget expiring after the read must not kill the handoff; one expiring
# before it (a stalled probe) takes nothing and runs the tool on its implicit token.
HANDOFF_SHIMS = {
    "every-call": 'out=$("$REAL_DD" "$@" 2>/dev/null; printf x)\nsleep 0.8\nprintf %s "${out%x}"\n',
    "after-a-read": 'out=$("$REAL_DD" "$@" 2>/dev/null; printf x)\n[ -z "${out%x}" ] || sleep 0.8\nprintf %s "${out%x}"\n',
    "stalled-probe": 'case " $* " in *" count=0 "*) exec sleep 8 ;; esac\nexec "$REAL_DD" "$@"\n',
}


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("shim", sorted(HANDOFF_SHIMS))
def test_a_budget_that_expires_after_the_read_loses_no_token(tmp_path, shell, shim):
    """Under a 150 ms budget: a `dd` slow to hand over what it read gives the wrapper all three;
    a probe the budget expires (`every-call`, `stalled-probe`) means no read - the pool ends at three."""
    fifo = tmp_path / "jobserver"
    os.mkfifo(fifo)
    fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"+" * POOL)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    dd = bindir / "dd"
    dd.write_text("#!/bin/sh\n" + HANDOFF_SHIMS[shim])
    dd.chmod(0o755)
    width = tmp_path / "width"
    tool = bindir / "ld.lld"
    tool.write_text(f'#!/bin/sh\ncase "$1" in --help) exit 0 ;; esac\nprintf %s "$1" > "{width}"\n')
    tool.chmod(0o755)
    ledger = tmp_path / "ledger.jsonl"
    env = {
        **os.environ,
        "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}",
        "REAL_DD": shutil.which("dd"),
        "MAKEFLAGS": f"--jobserver-auth=fifo:{fifo}",
        "BST_TRACE_WRAPPER_CAP": str(POOL),
        "BST_TRACE_JOBSERVER_LEDGER": str(ledger),
        "BGA_WRAPPER_ACQUIRE_MS": "150",
    }
    start = time.monotonic()
    proc = subprocess.run([shutil.which(shell), str(WRAPPERS / "ld.lld")], env=env, timeout=20, capture_output=True)
    took = time.monotonic() - start
    assert proc.returncode == 0, proc.stderr
    assert _readable(fd) == POOL, "a read the budget cut off after it took the tokens lost them"
    held = POOL if shim == "after-a-read" else 0
    rows = _rows(ledger)
    assert [(row["event"], row["tokens"]) for row in rows] == [("acquire", held), ("release", held)]
    assert width.read_text() == f"--threads={held + 1}", (
        "a read past the budget is the wrapper's; none, the implicit token"
    )
    assert took < 4, f"the budget held the wrapper {took:.1f} s"
    os.close(fd)
