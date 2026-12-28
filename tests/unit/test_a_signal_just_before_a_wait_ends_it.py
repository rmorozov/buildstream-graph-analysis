"""UX-4040: a signal that comes between the main thread's last look and its `poll` ends that wait, not the next one.

`_Late.poll` raises the signal and polls in one C call: Python's handler only sets its flag, and no bytecode runs before
the kernel sleeps. `POLL_S` is raised so that the wait's own end is no answer."""

import ctypes
import functools
import operator
import os
import select
import signal
import subprocess
import time
import types

import pytest

from tools import bst_run_wrapped, capture_owner

LONG_S = 3.0
SOON_S = 1.0  # against `LONG_S`, on a loaded machine too
INT = signal.SIGINT


@pytest.fixture(autouse=True)
def handlers():
    before = {sig: signal.getsignal(sig) for sig in capture_owner.SIGNALS}
    signal.signal(INT, signal.default_int_handler)
    yield
    for sig, handler in before.items():
        signal.signal(sig, handler)


class _Late:
    """A poll object whose first `poll` is late: the signal comes before it."""

    left = 0

    def __init__(self):
        self.real = POLL()
        self.register = self.real.register

    def poll(self, *args):
        if _Late.left == 0:
            return self.real.poll(*args)
        _Late.left -= 1
        rose = functools.partial(ctypes.PyDLL(None)["raise"], int(INT))
        return list(map(operator.call, (rose, functools.partial(self.real.poll, *args))))[1]


POLL = select.poll


@pytest.fixture
def late(monkeypatch):
    monkeypatch.setattr(bst_run_wrapped, "POLL_S", LONG_S)
    monkeypatch.setattr(capture_owner.select, "poll", _Late)
    monkeypatch.setattr(_Late, "left", 1)


@pytest.fixture
def sleeper():
    with subprocess.Popen(["sleep", "60"], stdout=subprocess.PIPE) as proc:
        yield proc
        proc.kill()


def _full_pipe():
    out, into = os.pipe()
    os.set_blocking(into, False)
    while True:
        try:
            os.write(into, b"x" * 4096)
        except BlockingIOError:
            return out, into


def _log(owner):
    """A log whose reader reads nothing, waiting for room."""
    out, into = _full_pipe()
    try:
        bst_run_wrapped._Log._waited(types.SimpleNamespace(owner=owner, fd=into))
    finally:
        os.close(out)
        os.close(into)


WAITS = {
    "for the build": lambda proc, owner: bst_run_wrapped.wait_open(proc, owner),
    "for its next line": lambda proc, owner: bst_run_wrapped._read_to_eof(proc.stdout, owner, print, bytearray()),
    "for the log's reader": lambda _proc, owner: _log(owner),
}


def _gap(wait, proc, before=lambda _owner: None):
    """What an entry that only waits returns, and how long after the signal."""

    def body():
        owner = capture_owner.current()
        before(owner)
        with owner.held():
            wait(proc, owner)

    began = time.monotonic()
    return capture_owner.entry(body), time.monotonic() - began


@pytest.mark.parametrize("wait", WAITS.values(), ids=WAITS)
def test_a_signal_just_before_the_poll_ends_that_wait(late, sleeper, wait):
    status, gap = _gap(wait, sleeper)
    assert (status, _Late.left) == (128 + INT, 0) and gap < SOON_S, (status, gap)


def test_the_control_with_nothing_to_wake_it_the_wait_runs_its_length(late, sleeper):
    status, gap = _gap(WAITS["for the build"], sleeper, before=lambda owner: owner._unlisten())
    assert status == 128 + INT and gap >= LONG_S, "the cell holds no signal back: it proves nothing"


def test_a_byte_of_a_signal_already_heard_is_nobodys_output(sleeper):
    """Recorded while held: its byte is still there at the next wait, which finds nothing ready and goes on."""
    owner = capture_owner.Owner()
    owner.install()
    try:
        os.kill(os.getpid(), INT)
        assert owner.first == INT
        owner.seen.clear()
        assert owner.polled({sleeper.stdout.fileno(): select.POLLIN}, LONG_S) == []
        began = time.monotonic()
        assert owner.polled({sleeper.stdout.fileno(): select.POLLIN}, 0.05) == []
        assert time.monotonic() - began >= 0.05, "the byte was left there, and every later wait spins"
    finally:
        owner.leave()


@pytest.mark.parametrize("theirs", [False, True], ids=["none", "an event loop's"])
def test_the_callers_own_wakeup_descriptor_and_every_other_are_given_back(theirs):
    ours = os.pipe2(os.O_NONBLOCK) if theirs else (-1, -1)
    signal.set_wakeup_fd(ours[1], warn_on_full_buffer=False)
    try:
        before = os.listdir("/proc/self/fd")
        listening = []
        assert capture_owner.entry(lambda: listening.append(bool(capture_owner.current().wake)) or 0) == 0
        assert listening == [not theirs] and os.listdir("/proc/self/fd") == before
    finally:
        assert signal.set_wakeup_fd(-1) == ours[1]
        for fd in ours[: 2 * theirs]:
            os.close(fd)
