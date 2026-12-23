"""UX-1649: a signal at any check point of `_teardown_signals` or `_signals_held` - one there, a storm from there,
seeded 2-4 - on the main thread or taken by another, leaves the caller's own mask as it was. UX-1700: under SIGINT
each deferred signal ends on the caller's own handler, and under 1-4 mixed hits; under a storm of them all - on
the main thread for `_teardown_signals`, either for `_signals_held` - a handler left in place reaches the caller's."""

import gc
import inspect
import signal
import sys
import threading
import types

import pytest

from tests import checkpoint_walk
from tools.jobserver import _io, shutdown

pytestmark = pytest.mark.skipif(
    sys.version_info < (3, 12), reason="sys.monitoring is 3.12+; the 3.12-3.14 cells run the check-point walk"
)

_DEFERRED = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT)  # UX-2287: QUIT is held too
_SEEDS = 600  # UX-2287: the teardown's old loops red in these, and in none of the walk's own 20


def _callers(signum, _frame):
    raise KeyboardInterrupt(signum)


def _teardown():
    with shutdown._teardown_signals() as interrupts, interrupts.step():
        sum(range(3))


def _held():
    with _io._signals_held():
        sum(range(3))


@pytest.fixture(params=[{signal.SIGUSR1}, {signal.SIGUSR1, signal.SIGINT}], ids=["mask_usr1", "mask_usr1_int"])
def caller(request):
    """The caller's handler on each deferred signal and its own mask, one a deferred signal is in; pytest's back after."""
    assert threading.current_thread() is threading.main_thread()
    previous = {sig: signal.signal(sig, _callers) for sig in _DEFERRED}
    mask = signal.pthread_sigmask(signal.SIG_SETMASK, request.param)
    try:
        yield request.param
    finally:
        for sig in _DEFERRED:
            signal.signal(sig, signal.SIG_IGN)  # a signal the caller's mask still holds is dropped
        signal.pthread_sigmask(signal.SIG_SETMASK, mask)
        for sig, handler in previous.items():
            signal.signal(sig, handler)


def _left(mask: set) -> dict:
    """What the run left - the mask and each deferred signal's handler - then the caller's put back, a signal a
    blocked mask still holds dropped."""
    left = {"mask": signal.pthread_sigmask(signal.SIG_BLOCK, [])} | {sig: signal.getsignal(sig) for sig in _DEFERRED}
    for sig in _DEFERRED:
        signal.signal(sig, signal.SIG_IGN)
    signal.pthread_sigmask(signal.SIG_SETMASK, mask)
    for sig in _DEFERRED:
        signal.signal(sig, _callers)
    return left


@pytest.mark.parametrize("region", [_teardown, _held], ids=["teardown_signals", "signals_held"])
@pytest.mark.parametrize("sigs", [(signal.SIGINT,), _DEFERRED], ids=["sigint", "mixed"])
def test_a_signal_at_any_check_point_leaves_the_callers_mask(caller, region, sigs):
    def judge(_mode, _plan, _raised):
        mask = _left(caller)["mask"]
        return None if mask == caller else f"mask {sorted(sig.name for sig in mask)}"

    wrong = checkpoint_walk.walk(region, judge, sigs)
    assert not wrong, f"{len(wrong)} runs: {wrong[:5]}"


@pytest.mark.parametrize("region", [_teardown, _held], ids=["teardown_signals", "signals_held"])
@pytest.mark.parametrize(("sigs", "storms"), [((signal.SIGINT,), True), (_DEFERRED, False)], ids=["sigint", "mixed"])
def test_each_deferred_signal_ends_on_the_callers_handler(caller, region, sigs, storms):
    def judge(_mode, _plan, _raised):
        left = _left(caller)
        wrong = [sig.name for sig in _DEFERRED if left[sig] is not _callers]
        return f"not the caller's: {wrong}" if wrong else None

    wrong = checkpoint_walk.walk(region, judge, sigs, storms)  # a storm of them all: UX-1700's Outcome
    assert not wrong, f"{len(wrong)} runs: {wrong[:5]}"


@pytest.mark.parametrize("region", [_teardown, _held], ids=["teardown_signals", "signals_held"])
def test_no_two_to_four_signals_leave_one_handler_unrestored(caller, region):
    """UX-2287: the handlers go back in one step, so no check point finds some back and some not."""
    total, wrong = checkpoint_walk.points(region), []
    for name, hits in checkpoint_walk.seeded(total, _DEFERRED, _SEEDS):
        checkpoint_walk.run(region, hits, "thread")
        left = _left(caller)
        wrong += [(name, sig.name) for sig in _DEFERRED if left[sig] is not _callers]
    assert not wrong, f"{len(wrong)} handlers: {wrong[:5]}"


@pytest.mark.parametrize(
    "back, cuts", [(True, 1), (True, 2), (False, 1)], ids=["back once", "back twice", "swapped in"]
)
@pytest.mark.parametrize("nth", range(4))
@pytest.mark.parametrize("region", [_teardown, _held], ids=["teardown_signals", "signals_held"])
def test_a_swap_cut_inside_its_c_call_leaves_the_callers_handlers(caller, region, nth, back, cuts, monkeypatch):
    """A signal another thread took is raised by `signal()` itself, between two handlers."""
    real, seen, raised = _io._signal, [], []

    def cut(sig, handler):
        if (handler is _callers) is back:
            seen.append(sig)
            if len(seen) % 4 == nth and len(raised) < cuts:
                raised.append(sig)
                raise KeyboardInterrupt(sig)
        return real.signal(sig, handler)

    monkeypatch.setattr(_io, "_signal", types.SimpleNamespace(signal=cut, pthread_sigmask=real.pthread_sigmask))
    with pytest.raises(KeyboardInterrupt):
        region()
    left = _left(caller)
    assert len(raised) == cuts
    assert left["mask"] == caller
    assert [left[sig] for sig in _DEFERRED] == [_callers] * 4


@pytest.mark.parametrize("region", [_teardown, _held], ids=["teardown_signals", "signals_held"])
@pytest.mark.parametrize("second", range(1, 9))
def test_a_cut_swap_in_and_one_raise_more_leave_the_callers_handlers(caller, region, second, monkeypatch):
    """Two signals another thread took: one inside the swap in, one at any later C call of the module's."""
    real, calls = _io._signal, []

    def cutting(name):
        def call(*args):
            back = getattr(real, name)(*args)
            swapped = name == "signal" and args[1] is not _callers
            if calls or swapped:
                calls.append(name)
            if len(calls) in (2, 2 + second):
                raise KeyboardInterrupt(name)
            return back

        return call

    cut = types.SimpleNamespace(signal=cutting("signal"), pthread_sigmask=cutting("pthread_sigmask"))
    monkeypatch.setattr(_io, "_signal", cut)
    monkeypatch.setattr(shutdown, "_signal", cut)
    with pytest.raises(KeyboardInterrupt):
        region()
    left = _left(caller)
    assert left["mask"] == caller
    assert [left[sig] for sig in _DEFERRED] == [_callers] * 4


@pytest.mark.parametrize("region", [_teardown, _held], ids=["teardown_signals", "signals_held"])
def test_a_handler_the_caller_changes_as_the_block_opens_is_the_one_put_back(caller, region, monkeypatch):
    """A caller's handler that ran just before the mask went on had its own change undone by the block's end."""
    real, blocked = _io._signal, []

    def mask(how, sigs):
        if not blocked:
            signal.signal(signal.SIGHUP, signal.SIG_IGN)
        blocked.append(how)
        return real.pthread_sigmask(how, sigs)

    cut = types.SimpleNamespace(signal=real.signal, pthread_sigmask=mask)
    monkeypatch.setattr(_io, "_signal", cut)
    monkeypatch.setattr(shutdown, "_signal", cut)
    region()
    assert signal.getsignal(signal.SIGHUP) is signal.SIG_IGN
    assert signal.getsignal(signal.SIGTERM) is _callers


def _swallows(sig, handler) -> bool:
    """A handler a cut restore left in place, sent `sig`: does it fail to reach the caller's own?"""
    if handler is _callers:
        return False
    try:
        handler(sig, None)
    except KeyboardInterrupt:
        return False
    return True


@pytest.mark.parametrize(
    ("region", "modes"),
    [(_teardown, ("main",)), (_held, checkpoint_walk.MODES)],
    ids=["teardown_signals", "signals_held"],
)
def test_a_storm_of_them_all_leaves_no_handler_that_swallows_a_signal(caller, region, modes):
    def judge(_mode, _plan, _raised):
        left = _left(caller)
        wrong = [sig.name for sig in _DEFERRED if _swallows(sig, left[sig])]
        return f"swallowed: {wrong}" if wrong else None

    wrong = checkpoint_walk.walk(region, judge, _DEFERRED, modes=modes)  # a cut restore forwards, once closed
    assert not wrong, f"{len(wrong)} runs: {wrong[:5]}"


def _suspended() -> list:
    """Each guard generator a walk dropped at its `yield`: a later collection closes it and replays its signals."""
    codes = {shutdown._teardown_signals.__wrapped__.__code__, _io._signals_held.__wrapped__.__code__}
    return [
        found for found in gc.get_objects() if inspect.isgenerator(found) and found.gi_code in codes and found.gi_frame
    ]


@pytest.mark.parametrize("region", [_teardown, _held], ids=["teardown_signals", "signals_held"])
def test_a_walk_leaves_no_guard_for_a_later_collection_to_close(caller, region):
    checkpoint_walk.walk(region, lambda *_: _left(caller) and None, _DEFERRED)
    left = _suspended()
    assert not left, f"{len(left)} dropped guards; collected on a pool thread, one replays its signal into a test"
