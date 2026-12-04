"""UX-1462 review 4: `PoolShutdown`, the one stop order and the one fd close."""

import contextlib
import os
import time
from typing import Optional

from ._io import _EXITED, _HANDED, _HANDOFF_LOCK, _OUTLIVED, _append_row, _error_text, _fd_identity

_STOP_RAISED = "a pool worker's stop() raised: what it moved after its last row is unread"


class PoolShutdown:
    """UX-1462 review 4: the one shutdown order `run_traced_build` uses. Every writer of the shared vault
    stops before the last final row is read: admission first (its stop sends `unsent` home), then the
    controller (its tick grows and withdraws), then the broker, whose row is the definitive one. A thread
    past its join makes every later row unknown; admission's unpaid tokens are owed in the broker's.
    `close` is the teardown: an fd a live thread may still use is closed by that thread, not under it."""

    def __init__(self, controller, broker, admission):
        self.controller, self.broker, self.admission = controller, broker, admission
        self._begun: dict = {}  # UX-1526: loop -> its step's outcome, written once worker.stop is entered

    def stop(self) -> None:
        """Each step not yet begun runs; one that raises makes each later row unknown, and `close` still follows.
        A BaseException in a step sets that worker's `_stop`, lets the rest run, then the first is re-raised."""
        unknown, first = None, None
        for loop, worker in (("admission", self.admission), ("pool", self.controller), ("broker", self.broker)):
            if worker is None:
                continue
            try:
                if loop not in self._begun:
                    peers = {} if loop == "admission" else {"peer_unknown": unknown}
                    if loop == "broker":
                        peers["peer_unsent"] = self.admission.unsent if self.admission is not None else 0
                    self._step(worker, loop, **peers)
                stopped = None if worker.stopped else _OUTLIVED  # review 5: its row may be refused
                unknown = self._begun[loop] or unknown or getattr(worker, "unknown", None) or stopped
            except BaseException as raised:
                first, unknown = first or raised, unknown or _STOP_RAISED
                worker._stop.set()  # its thread exits at its next check and closes what `close` hands it
        if first is not None:
            raise first

    def _step(self, worker, loop: str, **peers) -> None:
        outcome = _STOP_RAISED
        try:
            worker.stop(**peers)
            outcome = None
        except Exception as exc:
            _append_row(
                worker.ledger_path,
                {"event": "error", "loop": f"{loop}-stop", "error": _error_text(exc), "t": time.time()},
            )
        finally:
            self._begun[loop] = outcome

    def close(self, *fds: Optional[int]) -> None:
        """Each fd closed now, or - while any pool thread outlives its join - handed to those threads, the
        last of which closes it as it exits: a resumed worker never writes into a reused fd number."""
        workers = (self.admission, self.controller, self.broker)
        threads = [getattr(worker, name, None) for worker in workers for name in ("_thread", "_audit_thread")]
        with _HANDOFF_LOCK:
            live = {thread for thread in threads if thread is not None and thread.is_alive() and thread not in _EXITED}
            owned = [fd for fd in fds if fd is not None]
            if live:
                _HANDED.extend([(fd, set(live)) for fd in owned])
                return
            seen: dict = {}  # UX-1526 review: each fd's file before any close, so an interrupt closes the rest once
            try:
                for fd in owned:
                    seen[fd] = _fd_identity(fd)
                for fd in owned:
                    with contextlib.suppress(OSError):
                        os.close(fd)
            finally:
                for fd in owned:
                    if fd not in seen or (seen[fd] is not None and _fd_identity(fd) == seen[fd]):
                        with contextlib.suppress(OSError):
                            os.close(fd)
