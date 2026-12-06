"""UX-1005: `AdmissionBroker`, which grants sandbox starts one admission token each, least slack first."""

import collections
import os
import statistics
import threading
import time
from typing import Optional

from ._io import (
    _START,
    _STOP_GRACE_S,
    _UNCOUNTED,
    JOBSERVER_BROKER_INTERVAL_S,
    _append_row,
    _complete_rows,
    _drain_into_unsent,
    _drain_vault,
    _log_malformed,
    _put_tokens,
    _read_tokens,
    _run_guarded,
    _send_home,
    _thread_exits,
)


class AdmissionBroker:
    """UX-1005 track C, the Decision's own mechanism: ranks the shims
    *waiting to start* by slack, least first, rather than letting the
    kernel wake admission-pool FIFO readers in no order at all. `Broker`'s
    sibling - same slack/median/tie-by-arrival shape - but over waiting
    requests instead of running elements' token draw.

    A waiting shim (`bwrap_shim._admitted_via_broker`) appends its own
    `{element, pid, t}` row to `requests_path` and blocks on its own
    per-element FIFO (`proxy_fds`, `create_jobserver_proxies`'s same
    shape); `tick()` reads whatever is new there, ranks every request
    still pending by `(slack_for(element), t)` - `t` is arrival order,
    the fallback for an element `plan` never named - and grants one
    admission-pool token per ranked request until the pool (drained from
    `global_fd`) runs out, returning the rest to it unspent. A request
    naming an element with no FIFO (no `--plan`, or a kind table miss)
    is left pending forever here - harmless, because the shim itself
    times out and falls back to the raw global FIFO on its own.
    """

    def __init__(
        self, global_fd: int, proxy_fds: dict, plan: dict, requests_path: str, ledger_path: Optional[str] = None
    ):
        self.global_fd = global_fd
        self.proxy_fds = dict(proxy_fds)
        self.plan = dict(plan)
        self.median_slack = statistics.median(self.plan.values()) if self.plan else 0
        self.requests_path = requests_path
        self.ledger_path = ledger_path
        self._requests_read, self._requests_at = 0, _START  # complete rows; where the last ended
        self._pending: list[dict] = []
        # UX-1527: per element, tokens put in its FIFO and not drained never exceed requests no withdraw closed
        self._asked: collections.Counter = collections.Counter()  # element -> requests read, not withdrawn
        self._sent: collections.Counter = collections.Counter()  # element -> tokens put in its FIFO, not drained
        self._open: collections.Counter = collections.Counter()  # (element, pid) -> requests read, not withdrawn
        self._withdrawn: list = []  # (element, pid) of withdraw rows read and not yet drained for
        self.grants = 0
        self.unsent = 0  # UX-1462 review 3: read from the vault, refused on the way back
        self.unknown: Optional[str] = None  # UX-1462 review 5: why its stop could not count every token
        self.interval_s = JOBSERVER_BROKER_INTERVAL_S
        self._stop = threading.Event()
        self._thread = None
        self.stopped = True
        os.set_blocking(global_fd, False)

    def slack_for(self, element: str):
        return self.plan.get(element, self.median_slack)

    def _log(self, row: dict) -> None:
        _append_row(self.ledger_path, row)

    def _scan_requests(self) -> None:
        rows, self._requests_at = _complete_rows(self.requests_path, self._requests_at)
        _log_malformed(self, "requests", rows)
        for row in rows:
            element, pid = (row.get("element"), row.get("pid")) if row else (None, None)
            if element is None or pid is None:
                continue
            if row.get("event") == "withdraw":
                self._withdraw(element, pid)
                continue
            self._open[element, pid] += 1
            self._asked[element] += 1
            self._pending.append({"element": element, "pid": pid, "t": row.get("t", 0.0)})
        self._requests_read += len(rows)

    def _withdraw(self, element: str, pid) -> None:
        """UX-1527: a withdrawn shim reads its FIFO no more: its request leaves `_pending` if there, and
        `_trim_pending` and `_drain_withdrawn` take what its element's other requests no longer need."""
        if not self._open[element, pid]:
            return  # closes no request read
        self._open[element, pid] -= 1
        self._asked[element] -= 1
        own = [r for r in self._pending if (r["element"], r["pid"]) == (element, pid)]
        if own:
            self._pending.remove(own[-1])
        self._withdrawn.append((element, pid))

    def _drain_withdrawn(self) -> None:
        """UX-1527: each withdraw drains its element's surplus (`_sent` over `_asked`) into unsent; a read
        failing past its tries raises and the drain waits for the next tick."""
        while self._withdrawn:
            element, pid = self._withdrawn[0]
            fd, drained = self.proxy_fds.get(element), 0
            while fd is not None and self._sent[element] > self._asked[element]:
                got = len(_read_tokens(fd, self._sent[element] - self._asked[element]))
                if not got:
                    break
                self.unsent += got
                self._sent[element] -= got
                drained += got
            self._withdrawn.pop(0)
            row = {"event": "admission_withdrawn", "element": element, "pid": pid, "tokens": drained}
            self._log(row | {"t": time.time()})

    def _trim_pending(self) -> None:
        """UX-1527: an element's pending requests never outnumber its requests no token covers (`_asked` less
        `_sent`); the latest go - a sibling read the token one of them was waiting for."""
        room: dict = {}
        kept = []
        for request in self._pending:
            element = request["element"]
            room.setdefault(element, self._asked[element] - self._sent[element])
            if room[element] > 0:
                kept.append(request)
                room[element] -= 1
        self._pending = kept

    def tick(self) -> None:
        """One control step: rank everything still pending by slack (ties,
        and anything `plan` never named, by arrival - `t`), then hand out
        whatever the global pool has to the front of that order. The
        mutation this guards against is exactly "sort by arrival" alone -
        a later, least-slack arrival would then never overtake an
        earlier, high-slack one."""
        _send_home(self)
        carried = self.unsent
        self._scan_requests()
        self._drain_withdrawn()  # one thread: every earlier grant has landed, so each byte is drained or read once
        self._trim_pending()
        rank = sorted(self._pending, key=lambda request: (self.slack_for(request["element"]), request["t"]))
        for request in rank if self._pending and _drain_vault(self) else []:
            if self.unsent <= 0:
                break
            fd = self.proxy_fds.get(request["element"])
            if fd is None or _put_tokens(fd, 1).unsent:
                continue
            self.unsent -= 1
            self._sent[request["element"]] += 1
            self._pending.remove(request)  # at once: a tick that raises later never admits it twice
            self.grants += 1
            self._log(
                {"event": "admission_grant", "element": request["element"], "pid": request["pid"], "t": time.time()}
            )
        _send_home(self, carried)

    def _run(self) -> None:
        try:
            _run_guarded(self, self.tick, self.interval_s, "admission")
        finally:
            _thread_exits()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if not self._stop.is_set():  # UX-1701: set before the step; `set` takes the lock an interrupt strands
            self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self.interval_s + _STOP_GRACE_S)
            if self._thread.is_alive():
                self._thread.join(timeout=2 * _STOP_GRACE_S)
            self.stopped = not self._thread.is_alive()
        if self.stopped:  # UX-1462 review 3: what the vault refused back goes home once, as `Broker._settle` does
            for fd in self.proxy_fds.values():  # UX-1462 review 4: a grant no shim read goes home with it
                try:
                    _drain_into_unsent(self, fd)
                except OSError:
                    self.unknown = _UNCOUNTED  # review 5: the proxy cannot be inspected; closing it may lose a token
            _send_home(self)
