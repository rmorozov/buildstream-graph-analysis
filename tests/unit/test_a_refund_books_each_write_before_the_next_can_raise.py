"""UX-1650: `_send_home` books each landed write before the next `os.write` can raise, so a KeyboardInterrupt
between two writes leaves `unsent` true; seeds 2356 and 2357 of the harness walk, and the same cut in one call.
A real SIGINT landing inside the write raises only after the booking (the round-193 breaker)."""

import os
import signal
import types

import pytest

from tests import jobserver_harness
from tools.jobserver import _io


@pytest.mark.parametrize("seed", [2356, 2357])
def test_the_walk_that_found_it_is_green(tmp_path, monkeypatch, seed):
    jobserver_harness.walk(tmp_path, monkeypatch, seed)


def test_an_interrupt_after_a_short_write_leaves_unsent_true(monkeypatch):
    read, write = os.pipe()
    owner = types.SimpleNamespace(global_fd=write, unsent=3, _log=lambda row: None)
    real, calls = os.write, []

    def one_byte_then_interrupted(fd, data):
        calls.append(len(data))
        if len(calls) > 1:
            raise KeyboardInterrupt  # what a SIGINT's handler raises at the next write
        return real(fd, bytes(data[:1]))

    monkeypatch.setattr(os, "write", one_byte_then_interrupted)
    try:
        with pytest.raises(KeyboardInterrupt):
            _io._send_home(owner)
        monkeypatch.undo()
        assert len(os.read(read, 16)) == 1
        assert owner.unsent == 2
    finally:
        os.close(read)
        os.close(write)


def test_a_real_sigint_inside_the_write_raises_after_the_booking(monkeypatch):
    before = signal.signal(signal.SIGINT, signal.default_int_handler)
    read, write = os.pipe()
    owner = types.SimpleNamespace(global_fd=write, unsent=8, _log=lambda row: None)
    real = os.write

    def lands_then_signalled(fd, data):
        landed = real(fd, data)
        os.kill(os.getpid(), signal.SIGINT)  # its handler runs at this call's end, past the bytes it moved
        return landed

    monkeypatch.setattr(os, "write", lands_then_signalled)
    try:
        with pytest.raises(KeyboardInterrupt):
            _io._send_home(owner)
        monkeypatch.undo()
        assert (len(os.read(read, 64)), owner.unsent) == (8, 0)
        assert signal.getsignal(signal.SIGINT) is signal.default_int_handler
    finally:
        signal.signal(signal.SIGINT, before)
        os.close(read)
        os.close(write)
