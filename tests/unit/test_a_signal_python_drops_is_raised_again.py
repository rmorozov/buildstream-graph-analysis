"""UX-3432: a raise in a weakref callback or a finalizer is printed and dropped by Python; the owner raises it again."""

import gc
import signal
import sys
import time
import weakref

import pytest

from tools import capture_owner

INT, TERM = signal.SIGINT, signal.SIGTERM


class Thing:
    pass


def _callback(sig):
    thing = Thing()
    kept = weakref.ref(thing, lambda _ref: signal.raise_signal(sig))
    del thing
    return kept


def _finalizer(sig):
    class Last:
        def __del__(self):
            signal.raise_signal(sig)

    Last()


def _closed(sig):
    def body():
        try:
            yield
        finally:
            signal.raise_signal(sig)

    generator = body()
    next(generator)
    del generator


def _cycle(sig):
    first, second = Thing(), Thing()
    first.other, second.other = second, first
    first.last = weakref.finalize(first, signal.raise_signal, sig)
    del first, second
    gc.collect()


def _measured(drop, sig, mode="opened"):
    """The entry's status, the seconds from the drop to the raise, and the owner."""
    seen: dict = {}

    def span():
        began = time.monotonic()
        try:
            drop(sig)
            seen["at"] = time.monotonic()
            time.sleep(5)  # a call no byte code of ours cuts
        finally:
            seen["took"] = time.monotonic() - began

    def body():
        seen["owner"] = owner = capture_owner.current()
        getattr(owner, mode)(span)

    return capture_owner.entry(body), seen["took"], seen["owner"]


@pytest.mark.parametrize("drop", [_callback, _finalizer, _closed, _cycle])
@pytest.mark.parametrize("sig", [INT, TERM])
def test_a_dropped_raise_comes_again_at_once(capsys, drop, sig):
    before = sys.unraisablehook
    status, took, owner = _measured(drop, sig)
    assert status == 128 + sig and took < 2, "a load may cost more than the 0.1 s it takes"
    assert (owner.seen, owner.presses, owner.delivered) == ([sig], 1, 1), "one signal, counted once"
    assert "Exception ignored" not in (err := capsys.readouterr().err) and "Traceback" not in err
    assert sys.unraisablehook is before


def test_it_comes_again_in_a_span_a_hangup_does_not_cut(capsys):
    status, took, _owner = _measured(_callback, INT, mode="cut")
    assert status == 130 and took < 2


def test_one_dropped_twice_is_raised_a_third_time():
    """The second one lands in a callback too."""
    drops: list = []

    def body():
        def again(_ref):
            drops.append(time.sleep(0.05))  # the signal comes in here

        kept = _callback(INT)
        thing = Thing()
        also = weakref.ref(thing, again)
        del thing
        time.sleep(5)
        return kept, also

    began = time.monotonic()
    assert capture_owner.entry(lambda: capture_owner.current().opened(body)) == 130
    assert time.monotonic() - began < 2 and drops in ([], [None])


def test_one_dropped_as_its_span_ends_is_raised_at_the_next():
    """Held by then: no raise there, and the hold's own end has it."""
    reached: list = []

    def body():
        owner = capture_owner.current()
        with owner.held():
            owner.mode = capture_owner.OPEN
            _callback(INT)
            owner.mode = capture_owner.HELD
            time.sleep(0.1)
            reached.append(owner.delivered)
        reached.append("past the hold")

    assert capture_owner.entry(lambda: capture_owner.current().opened(body)) == 130
    assert reached == [0]


def test_another_signal_in_between_is_counted_and_the_first_is_the_status():
    seen: list = []

    def body():
        owner = capture_owner.current()
        seen.append(owner)
        owner.opened(lambda: (_callback(INT), signal.raise_signal(TERM), time.sleep(5)))

    assert capture_owner.entry(body) == 130
    assert seen[0].seen == [INT, TERM] and seen[0].unraised is None


def test_a_twin_before_it_comes_again_is_not_that_one(monkeypatch):
    """Taken for it, it would raise in the hook, where nothing sends it once more."""
    start = capture_owner._thread.start_new_thread

    def started(*args):
        signal.raise_signal(INT)
        return start(*args)

    monkeypatch.setattr(capture_owner._thread, "start_new_thread", started)
    status, took, owner = _measured(_callback, INT)
    assert status == 130 and took < 2 and owner.seen == [INT, INT]


def test_what_is_not_ours_goes_to_the_hook_before(monkeypatch):
    told: list = []
    monkeypatch.setattr(sys, "unraisablehook", lambda row: told.append(type(row.exc_value)))

    class Bad:
        def __del__(self):
            raise ValueError

    def body():
        Bad()

    assert capture_owner.entry(body) == 0
    assert told == [ValueError]
