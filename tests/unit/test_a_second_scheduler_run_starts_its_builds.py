"""UX-2612: a token home in the iteration whose harvest stopped the loop leaves nothing queued for bst's next run.

bst 2.8.2's `Scheduler.run` makes a new loop and never clears `_sched_handle`: a `_sched()` the patch's reader called on
the stopping one left the next run a handle that never fires.
"""

import asyncio
import os

import pytest

from tests.jobserver_harness import MiniBst
from tools.jobserver import bst_scheduler


def _run(bst, loop, first):
    """`Scheduler.run`: a fresh loop, `_sched`, `run_forever`, close; whether it ended by itself."""
    bst.loop, hung = loop, []
    guard = loop.call_later(3, lambda: (hung.append(1), loop.stop()))
    bst._sched()
    loop.call_soon(first)
    loop.run_forever()
    guard.cancel()
    loop.close()
    return not hung


@pytest.mark.parametrize("home", ["before", "in", "after"])
def test_the_second_run_starts_every_build(tmp_path, home):
    os.mkfifo(tmp_path / "vault")
    vault = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    bst = MiniBst(asyncio.new_event_loop(), 4, vault)
    bst.ready = 2  # an empty vault: one build on bst's slot, the reader armed for the other

    def one_ends():
        bst.completed(bst._active_jobs[0], "OK")
        bst.loop.call_soon(bst.loop.call_soon, the_last_ends)

    def the_last_ends():
        if home == "before":
            os.write(vault, b"+")
            bst.loop.call_later(0.05, bst.completed, bst._active_jobs[0], "OK")
            return
        bst.completed(bst._active_jobs[0], "OK")
        if home == "in":
            os.write(vault, b"+")

    try:
        assert _run(bst, bst.loop, one_ends) and bst.started == 2
        if home == "after":
            os.write(vault, b"+")
        assert bst._sched_handle is None, "a handle of the closed loop is left"
        bst.tokens = bst_scheduler.TokenResources(bst.resources, bst, bst_scheduler.Vault(vault))
        bst.ready, before = 3, bst.started

        def finish():
            for job in list(bst._active_jobs):
                bst.completed(job, "OK")
            if bst.ready or bst._active_jobs:
                bst.loop.call_later(0.01, finish)

        ended = _run(bst, asyncio.new_event_loop(), finish)
        assert (ended, bst.started - before) == (True, 3)
        assert bst_scheduler._readable(vault) == 1
    finally:
        os.close(vault)
