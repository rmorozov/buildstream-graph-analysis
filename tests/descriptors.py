"""UX-3828, UX-4604: what a test leaves open is let go, and a file that leaves too much is named.

A worker runs thousands of tests in one process, and glibc's `select` takes no descriptor of 1,024 or more: past that a
real make aborts on a pool the worker opened. `tests/conftest.py` imports the fixtures.
"""

import collections
import contextlib
import gc
import os
import stat
import threading

import pytest

MOST_A_FILE = 10  # left by one test file in one worker
MOST_A_WORKER = 512  # held at the end of any file: half of what `select` takes
_HELD: list = []  # (the test's threads, the numbers it left): `/dev/null` until those threads end
_LEFT: collections.Counter = collections.Counter()


def standing():
    """`{descriptor: what it names}` of this process."""
    out = {}
    for fd in map(int, os.listdir("/proc/self/fd")):
        with contextlib.suppress(OSError):
            out[fd] = os.readlink(f"/proc/self/fd/{fd}")
    return out


def _let_go(wanted, before):
    """`/dev/null` at the number of each pipe `wanted(name, inode)` takes, until the threads not in `before` end. A
    `HarnessThread` is not waited for: it takes a step only when its harness gives it one, and that is over."""
    fds = []
    for fd, name in standing().items():
        with contextlib.suppress(OSError):
            if stat.S_ISFIFO((at := os.fstat(fd)).st_mode) and wanted(name, at.st_ino):
                with open(os.devnull, "r+b", buffering=0) as null:
                    os.dup2(null.fileno(), fd, inheritable=False)
                fds.append(fd)
    if fds:
        threads = [one for one in threading.enumerate() if one not in before and not hasattr(one, "harness")]
        _HELD.append((threads, fds))


@pytest.fixture(autouse=True)
def pool_fifos(request):
    """`UX-3828`: a FIFO of the test's own that it leaves open is let go: a user's pipes share one quota, and past it
    Linux gives each new one 8 KB. `/dev/null` takes the number, so a thread parked on it can harm no later test."""
    before = set(threading.enumerate())
    yield
    if own := request.node.funcargs.get("tmp_path"):
        _let_go(lambda name, _ino: name.startswith(f"{own}/"), before)


@pytest.fixture
def pipes_let_go(monkeypatch):
    """For a file whose tests leave `os.pipe` ends open: they go as `pool_fifos`' do. Not for a page's: the browser that
    a worker's tests share is on pipes."""
    real, made, before = os.pipe, set(), set(threading.enumerate())

    def pipe():
        ends = real()
        made.add(os.fstat(ends[0]).st_ino)
        return ends

    monkeypatch.setattr(os, "pipe", pipe)
    yield
    _let_go(lambda name, ino: name.startswith("pipe:") and ino in made, before)


@pytest.fixture(autouse=True, scope="module")
def descriptors(request):
    """`UX-4604`: the numbers above are closed at the end of the file, once no thread of the test that left them runs."""
    before = standing()
    yield
    for threads, fds in _HELD[:]:
        if not any(one.is_alive() for one in threads):
            _HELD.remove((threads, fds))
            for fd in fds:
                if standing().get(fd) == os.devnull:  # else its owner closed it since
                    os.close(fd)
    left = {fd: name for fd, name in standing().items() if before.get(fd) != name}
    if len(left) > MOST_A_FILE:
        gc.collect()
        left = {fd: name for fd, name in standing().items() if before.get(fd) != name}
    _LEFT[request.node.nodeid] += len(left)
    assert len(left) <= MOST_A_FILE, f"{request.node.nodeid} leaves {len(left)} files open: {left}"
    held = len(standing())
    assert held <= MOST_A_WORKER, f"this worker holds {held} open files; most were left by {_LEFT.most_common(5)}"
