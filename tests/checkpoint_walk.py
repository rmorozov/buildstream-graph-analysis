"""A signal landing at each check point of a region - where CPython runs a pending signal's Python handler.

A check point is a function's start or resume (PY_START, PY_RESUME), a C call's return (C_RETURN, which `CALL`
turns on) or a backward jump, read with `sys.monitoring` (3.12+), on the main thread only. `walk` runs a region
once per point - one hit there, a storm from there to its end - and over seeded runs of 2-4 hits; `at_hit` lands
at a site's k-th hit (a site is a code object and offset). Mode `main` sends the signal to the main thread with
`pthread_kill`, so a mask defers it; mode `thread` runs the installed handler at the point whatever the mask, as
when another, unmasked thread took it.
"""

import collections
import gc
import random
import signal
import sys
import threading
from collections.abc import Callable, Iterator
from typing import Optional

MODES = ("main", "thread")
Hits = Callable[[int, tuple], Optional[int]]  # (point number, site) -> the signal landing there, or None


def _jump_raise_is_handled() -> bool:
    """Whether a raise in a JUMP callback reaches the enclosing `finally`: 3.13 yes, 3.12 and 3.14 no (measured)."""
    monitoring = getattr(sys, "monitoring", None)
    if monitoring is None:
        return False
    tool, ran = next(i for i in range(6) if monitoring.get_tool(i) is None), []

    def loop() -> None:
        try:
            for _ in range(2):
                pass
        finally:
            ran.append("finally")

    def raised(code, at, to) -> None:
        if code is loop.__code__ and to < at and not ran:
            ran.append("jump")
            raise LookupError

    monitoring.use_tool_id(tool, "checkpoint_walk probe")
    try:
        monitoring.register_callback(tool, monitoring.events.JUMP, raised)
        monitoring.set_events(tool, monitoring.events.JUMP)
        try:
            loop()
        except LookupError:
            pass
        finally:
            monitoring.set_events(tool, 0)
    finally:
        monitoring.register_callback(tool, monitoring.events.JUMP, None)
        monitoring.free_tool_id(tool)
    return ran == ["jump", "finally"]


_JUMP_RAISES = _jump_raise_is_handled()  # where it is not, a jump's landing is carried to the next point


class _Landing:
    def __init__(self, hits: Hits, mode: str):
        self.hits, self.mode, self.points, self.carried = hits, mode, 0, None
        self.main = threading.main_thread().ident or 0

    def point(self, code, at: int, jump: bool = False) -> None:
        if code.co_filename == __file__ or threading.get_ident() != self.main:  # a handler runs on the main thread
            return
        self.points += 1
        sig, self.carried = self.hits(self.points, (code, at)) or self.carried, None
        if sig is None:
            return
        if jump and not _JUMP_RAISES:
            self.carried = sig  # lands at the next point, where the state is the jump's
            return
        if self.mode == "main":
            signal.pthread_kill(self.main, sig)  # its handler runs here unless masked
            return
        handler = signal.getsignal(sig)
        if callable(handler):
            handler(sig, None)


def run(region: Callable[[], object], hits: Hits, mode: str) -> Optional[BaseException]:
    """`region()` with `hits(n, site)`'s signal landing at check point n (None: none there); what it raised, or None.
    A signal still tripped when it ends runs its handler here, and what that raises is not the region's."""
    monitoring = sys.monitoring
    tool = next(i for i in range(6) if monitoring.get_tool(i) is None)
    landing, events, raised = _Landing(hits, mode), monitoring.events, None
    monitoring.use_tool_id(tool, "checkpoint_walk")
    monitoring.register_callback(tool, events.PY_START, landing.point)
    monitoring.register_callback(tool, events.PY_RESUME, landing.point)
    monitoring.register_callback(tool, events.C_RETURN, lambda code, at, _fn, _arg: landing.point(code, at))
    monitoring.register_callback(
        tool, events.JUMP, lambda code, at, to: landing.point(code, at, True) if to < at else None
    )
    unraisable, sys.unraisablehook = sys.unraisablehook, _unwalked  # a raise a dropped generator's close met
    try:
        # C_RETURN cannot be set on its own: CALL turns it on, and only C_RETURN has a callback
        monitoring.set_events(tool, events.PY_START | events.PY_RESUME | events.CALL | events.JUMP)
        region()
    except BaseException as exc:  # the region's own outcome, judged by the caller
        raised = exc.with_traceback(None)  # its frames hold the guard: kept, a later test's collection closes it
    _settled(monitoring.set_events, tool, 0)
    _settled(gc.collect, 0)  # a generator the region dropped in a cycle is closed while the hook is the walk's
    sys.unraisablehook = unraisable
    for event in (events.PY_START, events.PY_RESUME, events.C_RETURN, events.JUMP):
        _settled(monitoring.register_callback, tool, event, None)
    _settled(monitoring.free_tool_id, tool)
    for _ in range(8):  # one tripped signal's handler per check point; a raising one leaves the rest tripped
        _settled(signal.pthread_sigmask, signal.SIG_BLOCK, ())  # a C call that runs tripped handlers
    return raised


def _unwalked(_unraisable) -> None:
    """Code here is no check point: a hook the walk would interrupt fails the run for the hook's sake."""


def _settled(step: Callable, *args) -> None:
    for _ in range(8):
        try:
            step(*args)
            return
        except BaseException:  # a handler's raise after the region: the walk reads state, not this
            continue


def points(region: Callable[[], object]) -> int:
    """How many check points `region` passes with no signal landing."""
    seen = []
    run(region, lambda n, _site: seen.append(n), "thread")
    return len(seen)


def hits_of(region: Callable[[], object]) -> list[tuple[tuple, int]]:
    """Each check point `region` passes with no signal landing, as (site, k) - its k-th hit there - so a path that
    moves elsewhere still finds the same one."""
    seen: collections.Counter = collections.Counter()
    order = []

    def hits(_n: int, site: tuple) -> None:
        seen[site] += 1
        order.append((site, seen[site]))

    run(region, hits, "thread")
    return order


def at_hit(site: tuple, k: int, sig: int) -> Hits:
    """`sig` landing at `site`'s k-th hit, and nowhere else."""
    seen = collections.Counter()

    def hits(_n: int, at: tuple) -> Optional[int]:
        seen[at] += 1
        return sig if at == site and seen[at] == k else None

    return hits


def plans(total: int, sigs: tuple, storms: bool = True, seeds: int = 20) -> Iterator[tuple[str, Hits]]:
    """Each of `sigs` at each point; a storm cycling through them from each point on; `seeds` runs of 2-4 points."""
    for at in range(1, total + 1):
        for sig in sigs:
            yield f"one {signal.Signals(sig).name} at {at}", lambda n, _site, at=at, sig=sig: sig if n == at else None
        if storms:
            yield f"storm from {at}", lambda n, _site, at=at: sigs[n % len(sigs)] if n >= at else None
    yield from seeded(total, sigs, seeds)


def seeded(total: int, sigs: tuple, seeds: int) -> Iterator[tuple[str, Hits]]:
    for seed in range(seeds):
        rng = random.Random(seed)
        chosen = {at: rng.choice(sigs) for at in rng.sample(range(1, total + 1), rng.randint(2, min(4, total)))}
        yield f"seed {seed} at {sorted(chosen)}", lambda n, _site, chosen=chosen: chosen.get(n)


def walk(
    region: Callable[[], object],
    judge: Callable[[str, str, Optional[BaseException]], Optional[str]],
    sigs: tuple,
    storms: bool = True,
    modes: tuple = MODES,
) -> list[str]:
    """`judge(mode, plan, raised)` after every planned run in each mode; what it complained of, prefixed by the run."""
    total, wrong = points(region), []
    assert total, "the region passed no check point: the walk would read nothing"
    for mode in modes:
        for name, hits in plans(total, sigs, storms):
            complaint = judge(mode, name, run(region, hits, mode))
            if complaint:
                wrong.append(f"{mode} {name}: {complaint}")
    return wrong
