"""UX-1649: a signal at any check point of `_teardown_signals` or `_signals_held` - one there, a storm from there,
seeded 2-4 - on the main thread or taken by another, leaves the caller's own mask as it was."""

import signal
import sys
import threading

import pytest

from tests import checkpoint_walk
from tools.jobserver import _io, shutdown

pytestmark = pytest.mark.skipif(
    sys.version_info < (3, 12), reason="sys.monitoring is 3.12+; the 3.12-3.14 cells run the check-point walk"
)

_DEFERRED = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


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
