"""UX-901: the token ledger - the raw rows `PoolController`/`Broker`
write and the wrapper `acquire`/`release` rows beside them, reduced to
what a report reads. `report_block()` is the one crossing the boundary
back to `bst_native_build_tracer`: every `jobserver*` report key, built
from inputs the tracer already had to read (the wrapper probe, the raw
log's pid map) rather than re-read here - this module imports stdlib
only, never the tracer or `bga`.
"""

import contextlib
import errno
import heapq
import itertools
import json
import math
import os
import sys
import zlib
from array import array
from collections import Counter, OrderedDict
from collections.abc import Iterable, Iterator
from typing import Optional

from ._io import _PSI_CPU_PATH, _PSI_MEMORY_PATH
from ._jsonl import decision_row, iter_jsonl_rows, jsonl_rows, line_rows, regular_file
from .bst_scheduler import TOOL as SCHEDULER_TOOL
from .controller import JOBSERVER_POOL_MEMORY_PSI_BOUND, MEMORY_CAUSES, REVERSAL_TICKS
from .slots import summarize_jobserver_slots

#: `UX-892`: how many points one element's width series may publish.
#: `UX-297`'s rule - the report carries reductions and the raw rows stay
#: in the ledger, which the snapshot keeps either way.
JOBSERVER_SERIES_CAP = 200


def read_decision_rows(path: Optional[str]) -> tuple[list, int]:
    """UX-3087: the decision log's rows, and how many it holds that are none (`decision_row`): a sandbox can write
    to it. `([], 0)` when the path is absent or unreadable."""
    rows: list = []
    if path:
        with contextlib.suppress(OSError), open(path, "rb", opener=regular_file) as handle:
            rows.extend(decision_row(row) for line in handle for row in line_rows(line))
    whole = [row for row in rows if row is not None]
    return whole, len(rows) - len(whole)


def read_jobserver_decisions(path: Optional[str]) -> list:
    """UX-842: `read_decision_rows` for a reader that only wants the rows."""
    return read_decision_rows(path)[0]


def read_jobserver_ledger(path: Optional[str]) -> list:
    """UX-847: the raw ledger, one dict per line. Two row shapes share this
    file - `PoolController.tick`'s (`action`, `pool`, `busy_cores`, ...) and
    UX-846's wrapper rows (`event`, `tool`, `pid`, `tokens`, `t`) - both kept
    unmodified. UX-1524: never published; `report_block` streams the file.
    Same tolerant posture as `read_jobserver_decisions`."""
    return jsonl_rows(path)


def _scalar(value: object, nullable: bool = False) -> bool:
    """A ledger id a dict key can hold: an int or a str, `None` too when `nullable`."""
    return (value is None and nullable) or (isinstance(value, (int, str)) and not isinstance(value, bool))


def _seconds(value: object) -> Optional[float]:
    """A row's `t` as finite seconds, 0.0 when absent or empty, `None` when it is not a finite number."""
    if value is None or value == "":
        return 0.0
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        seconds = float(value)
    except (ValueError, OverflowError):
        return None
    return seconds if math.isfinite(seconds) else None


def _count(value: object) -> bool:
    """A row's `tokens` or `pool`: an int, never a bool."""
    return isinstance(value, int) and not isinstance(value, bool)


def _t_us(value: object) -> Optional[int]:
    """A row's `t` as integer microseconds, `None` when it is absent, empty, or not a finite number of them."""
    seconds = None if value is None or value == "" else _seconds(value)
    if seconds is None or not math.isfinite(seconds * 1_000_000):
        return None
    return int(seconds * 1_000_000)


def _row_element(row: dict, pid_to_element: Optional[dict]) -> Optional[str]:
    """A holder row's element: its own, else the pid map's for a row with no invocation; a scheduler's row, none."""
    if row.get("tool") == SCHEDULER_TOOL:
        return None
    return row.get("element") or (None if str(row.get("inv") or "") else (pid_to_element or {}).get(row.get("pid")))


def _token_rows(ledger_rows: Iterable, pid_to_element: Optional[dict]) -> Iterator[tuple]:
    """`(element, event, holder, t, tokens)` for each well-formed wrapper row; `element` is None for an
    `acquire` no element owns. A malformed row, or a `release` no element owns, is skipped."""
    for row in ledger_rows or []:
        if not isinstance(row, dict):
            continue
        event = row.get("event")
        if event not in ("acquire", "release"):
            continue
        pid, tokens = row.get("pid"), row.get("tokens")
        if pid is None or not _holder_row_ok(row):  # what the hold and wait readers refuse, this one refuses too
            continue
        inv = str(row.get("inv") or "")
        element = _row_element(row, pid_to_element)
        if element is None:
            if event == "acquire":
                yield None, event, None, None, tokens
            continue
        if not isinstance(element, str):  # the elements are sorted: one int among them raises
            continue
        yield element, event, _holder(row, pid, inv), row.get("t"), tokens


def _holder(row: dict, pid, inv: str) -> tuple:
    """`(pid, inv, pidns)`; a relay's key carries its pipe too (UX-1543), a DTLTO distributor's its tool (UX-1651),
    so their one-token rows add."""
    holder = (pid, inv, str(row.get("pidns") or ""))
    if row.get("subpool") is not None:
        return (*holder, str(row["subpool"]))
    return (*holder, "dtlto") if row.get("tool") == "dtlto" else holder


def tokens_by_element(ledger_rows: Iterable, pid_to_element: dict) -> tuple:
    """UX-847: UX-846's wrapper `acquire` rows, joined to the element
    that owned the pid - `{element: [(event, holder, t, tokens), ...]}`,
    and the count of `acquire` rows no element owns (`unmapped`), for
    `jobserver_tokens_unmapped`.

    `UX-892`: `release` rows are kept, because a `release` closes an
    interval. UX-1451 review: a pid is unique only within its sandbox's
    namespace, so `holder` is `(pid, inv, pidns)` and the element is the
    row's own; the pid map joins only a row with no invocation (an older
    or host wrapper's). A malformed row is skipped, not raised on.
    """
    per_element: dict = {}
    unmapped = 0
    for element, event, holder, t, tokens in _token_rows(ledger_rows, pid_to_element):
        if element is None:
            unmapped += 1
        else:
            per_element.setdefault(element, []).append((event, holder, t, tokens))
    return per_element, unmapped


#: The largest finite float: `bga.plane2._tick` holds `busy_cores` to the same bound.
_FLOAT_MAX = sys.float_info.max


def _number(value: object) -> Optional[float]:
    """A finite int or float as itself, else `None` (a bool is not a number here)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if abs(value) <= _FLOAT_MAX else None  # NaN, inf and an int no float holds all fail it


def _busy(value: object) -> bool:
    """A tick's `busy_cores`: `None` (no sample yet) or a finite number, never a bool."""
    return value is None or _number(value) is not None


def ledger_reductions(ledger_rows: Iterable, capacity: Optional[int]) -> dict:
    """UX-1524: what plane2.json publishes in place of the raw ledger, in one pass - `jobserver_shares`
    over the `action` rows, `jobserver_admission_wait_by_element`, `jobserver_pool_series` (`[t_us, pool]` at
    the first tick, each tick whose pool differs from the last point, and the last tick) and
    `jobserver_rows_rejected`. One rule, `bga.plane2`'s too: `wait_us`, `pool` and `t_us` are ints and never
    bools, `element` a str, `busy_cores` None or a finite number; any other row of either kind is rejected.
    UX-1641: a pass a `LedgerRows` could not read whole publishes `None` figures, `unreadable` in the shares."""
    failed = _failures(ledger_rows)
    ticks = idle = starved = 0
    waits: dict = {}
    rejected = {"admission_wait": 0, "tick": 0}
    series: list = []
    tail = None
    for row in ledger_rows or ():
        if not isinstance(row, dict):
            continue
        if row.get("event") == "admission_wait":
            element, wait_us = row.get("element"), row.get("wait_us")
            if isinstance(element, str) and _count(wait_us):
                waits[element] = waits.get(element, 0) + wait_us
            else:
                rejected["admission_wait"] += 1
            continue
        if "action" not in row:
            continue
        busy, pool, t_us = row.get("busy_cores"), row.get("pool"), row.get("t_us")
        if not (_busy(busy) and isinstance(pool, int) and _count(pool) and isinstance(t_us, int) and _count(t_us)):
            rejected["tick"] += 1
            continue
        ticks += 1
        level = _number(busy)
        if capacity and level is not None and level < capacity - 1:
            idle, starved = idle + (pool > 0), starved + (pool == 0)
        if series and series[-1][1] == pool:
            tail = [t_us, pool]
        else:
            series.append([t_us, pool])
            tail = None
    if _failures(ledger_rows) != failed:
        return _unread_reductions("reductions")
    shared = bool(ticks and capacity)
    return {
        "jobserver_shares": {
            "tokens_idle_share": idle / ticks if shared else 0.0,
            "tokens_starved_share": starved / ticks if shared else 0.0,
            "ticks": ticks,
        },
        "jobserver_admission_wait_by_element": waits,
        "jobserver_pool_series": series + ([tail] if tail else []),
        "jobserver_rows_rejected": rejected,
    }


def _unread_reductions(why: str) -> dict:
    """`ledger_reductions`' block for a ledger not read whole (UX-1641): no figure, `unreadable` saying why."""
    return {
        "jobserver_shares": {"tokens_idle_share": None, "tokens_starved_share": None, "ticks": None, "unreadable": why},
        "jobserver_admission_wait_by_element": None,
        "jobserver_pool_series": [],
        "jobserver_rows_rejected": None,
    }


def _unread_holds(why: str) -> dict:
    return {
        "by_tool": {},
        "by_element": {},
        "unpaired": None,
        "malformed": None,
        "out_of_order": None,
        "unreadable": why,
    }


def _unread_waits(why: str) -> dict:
    return {"by_element": {}, "unmeasured": None, "unmapped": None, "malformed": None, "unreadable": why}


def _blank_unread(block: dict, why: str = "another pass") -> None:
    """Every ledger figure in `block` withheld, each keeping the reason its own pass gave (UX-1641 breaker)."""
    if "unreadable" not in block["jobserver_shares"]:
        block.update(_unread_reductions(why))
    block["jobserver_tokens_by_element"] = block["jobserver_tokens_unmapped"] = block["jobserver_slots"] = None
    for key, unread in (("jobserver_holds", _unread_holds), ("jobserver_waits", _unread_waits)):
        if "unreadable" not in block[key]:
            block[key] = unread(why)


def _width_series(events: list, end_us: Optional[int] = None, relays: Optional["_RelayPeaks"] = None) -> tuple:
    """`UX-892`: one element's held-token width over time, and how many
    intervals never closed.

    A step function, not a sample: an `acquire` opens an interval at the
    count it read and a `release` closes it, so the published point is
    the element's total holding *after* that event. A `release` with no
    paired `acquire` is skipped rather than driving the sum negative; a
    wrapper killed before its trap (`UX-852`'s leak) never releases, so
    its interval is closed at the element's span end when one is known
    and counted as open either way. `relays`, when given, books each relay hold's peak in `t` order (UX-1553).
    """
    timed = [(t_us, event, holder, tokens) for event, holder, t, tokens in events if (t_us := _t_us(t)) is not None]
    ordered = sorted(timed, key=lambda row: row[0])
    held: dict = {}
    series: list = []
    for t_us, event, holder, tokens in ordered:
        if not _held(held, event, holder, tokens):
            continue
        if relays is not None:
            relays.seen(held, holder)
        series.append([t_us, sum(held.values())])
    open_intervals = _open_rows(held)
    if held and end_us is not None:
        series.append([int(end_us), 0])
    return series, open_intervals


def _held(held: dict, event: str, holder: tuple, tokens: int) -> bool:
    """One row applied to `{holder: tokens}`, as `audit._HolderTail` reads it: a relay's rows (a 4-part
    key) add and subtract one token each, a wrapper's `acquire` sets its holder and its `release` ends it.
    False for a release of nothing held."""
    relay = len(holder) > 3
    if event == "acquire":
        held[holder] = held.get(holder, 0) + tokens if relay else tokens
        return True
    if holder not in held:
        return False
    held_tokens = held.pop(holder)
    if relay and held_tokens - tokens > 0:
        held[holder] = held_tokens - tokens
    return True


def _open_rows(held: dict) -> int:
    """The acquire rows `held` leaves open: a relay's tokens, one row each (UX-1553), a wrapper's one."""
    return sum(tokens if len(holder) > 3 else 1 for holder, tokens in held.items())


class _RelayPeaks:
    """UX-1553: a relay hold is its rows summed while any is open; each is booked at its peak, in `t` order."""

    __slots__ = ("booked", "peaks")

    def __init__(self) -> None:
        self.peaks: dict = {}
        self.booked: dict = {}

    def seen(self, held: dict, holder: tuple) -> None:
        """After `_held` applied a row of `holder`'s to `held`."""
        if len(holder) <= 3:
            return
        if holder in held:
            self.peaks[holder] = max(self.peaks.get(holder, 0), held[holder])
        elif holder in self.peaks:
            self._book(self.peaks.pop(holder))

    def _book(self, peak: int) -> None:
        self.booked[peak] = self.booked.get(peak, 0) + 1

    def close(self) -> dict:
        """`{peak: how many holds}`, the still-open holds booked at theirs."""
        for peak in self.peaks.values():
            self._book(peak)
        self.peaks = {}
        return self.booked


#: `UX-1524`: events a width series holds back to apply a slightly out-of-order element in `t` order.
_WIDTH_WINDOW = 16


class _Width:
    """One element's width series as its rows stream past: events wait in a `_WIDTH_WINDOW` heap and are
    applied in `(t_us, seq)` order, keeping only the holders still held and the first `JOBSERVER_SERIES_CAP`
    points. An event older than one already applied marks the element `disordered`, rebuilt by `_width_series`."""

    __slots__ = ("count", "disordered", "heap", "held", "last", "points", "relays", "total")

    def __init__(self) -> None:
        self.heap: list = []
        self.last: tuple = (-math.inf, -1)
        self.held: dict = {}
        self.points: list = []
        self.total = self.count = 0
        self.disordered = False
        self.relays = _RelayPeaks()

    def feed(self, t_us: int, seq: int, event: str, holder: tuple, tokens: int) -> None:
        if self.disordered:
            return
        if (t_us, seq) < self.last:
            self.disordered, self.heap, self.held, self.points, self.relays = True, [], {}, [], _RelayPeaks()
            return
        heapq.heappush(self.heap, (t_us, seq, event, holder, tokens))
        if len(self.heap) > _WIDTH_WINDOW:
            self._apply(*heapq.heappop(self.heap))

    def _apply(self, t_us: int, seq: int, event: str, holder: tuple, tokens: int) -> None:
        self.last = (t_us, seq)
        before = self.held.get(holder, 0)
        if not _held(self.held, event, holder, tokens):
            return
        self.relays.seen(self.held, holder)
        self.total += self.held.get(holder, 0) - before
        self.count += 1
        if len(self.points) < JOBSERVER_SERIES_CAP:
            self.points.append([t_us, self.total])

    def finish(self, end_us: Optional[int]) -> tuple:
        """`(points, how many the whole series had, open intervals)` - `_width_series`'s, capped."""
        while self.heap:
            self._apply(*heapq.heappop(self.heap))
        closing = [[int(end_us), 0]] if self.held and end_us is not None else []
        return (self.points + closing)[:JOBSERVER_SERIES_CAP], self.count + len(closing), _open_rows(self.held)


class LedgerRows:
    """The ledger's rows each time it is iterated: a reducer's second pass without a list. UX-1555: the first
    iteration opens the file once and fixes its size; every pass reads that open file up to that size, so an
    append or a rotation between passes is never read. A context manager; closing ends the snapshot. `failures`
    counts each pass an open (but of a missing file) or a read failed, the file ended short of that size, its bytes
    differ from the first whole pass's (a truncate and rewrite), or the snapshot was closed under it (UX-1641)."""

    def __init__(self, path: Optional[str]) -> None:
        self.path = path
        self._fd: Optional[int] = None
        self._size = 0
        self._opened = False
        self._unopenable = False
        self._crc: Optional[int] = None
        self.failures = 0

    def __enter__(self) -> "LedgerRows":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def close(self) -> None:
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None

    __del__ = close

    def _snapshot(self) -> None:
        self._opened = True
        if not self.path:
            return
        try:
            self._fd = regular_file(self.path, os.O_RDONLY)
            self._size = os.fstat(self._fd).st_size
        except OSError as error:
            self._unopenable = error.errno != errno.ENOENT
            self.close()

    def __iter__(self) -> Iterator:
        if not self._opened:
            self._snapshot()
        if self._fd is None:
            self.failures += self._unopenable or self._size > 0  # unopenable, or closed after the open
            return iter(())
        return (row for line in self._lines(self._fd) for row in line_rows(line) if row is not None)

    def _lines(self, fd: int) -> Iterator[bytes]:
        """The lines of the first `_size` bytes, read with `pread` so passes never share a file offset; each chunk
        is searched alone and a line's parts joined once, so a newline-free run reads in linear time."""
        at, parts, crc = 0, [], 0
        while at < self._size:
            try:
                chunk = os.pread(fd, min(1 << 16, self._size - at), at) if self._fd == fd else b""
            except OSError:
                chunk = b""
            if not chunk:  # a read error, a file truncated under the snapshot, or the snapshot closed
                self.failures += 1
                return
            at, crc = at + len(chunk), zlib.crc32(chunk, crc)
            start = 0
            while (end := chunk.find(b"\n", start)) >= 0:
                parts.append(chunk[start:end])
                yield b"".join(parts)
                parts, start = [], end + 1
            if start < len(chunk):
                parts.append(chunk[start:])
        if self._crc is None:
            self._crc = crc
        elif crc != self._crc:  # the same size, other bytes: rewritten under the snapshot
            self.failures += 1
        if parts:
            yield b"".join(parts)


def _failures(rows: object) -> int:
    """A `LedgerRows`' failed passes so far (UX-1641); any other iterable never fails one."""
    return getattr(rows, "failures", 0)


def _reiterable(rows: Optional[Iterable]) -> Iterable:
    """`rows` itself unless it is a one-shot iterator, which is listed so it can be read twice."""
    if rows is None:
        return []
    return list(rows) if iter(rows) is rows else rows


def _holder_key(row: dict) -> tuple:
    """`audit._row_key`'s: UX-1534's `start` keeps a reused pid's holds apart."""
    start = row.get("start")
    key = (row.get("pid"), str(row.get("inv") or ""), str(row.get("pidns") or ""))
    return (*key, start) if isinstance(start, int) and not isinstance(start, bool) and start > 0 else key


def _kth(values: array, k: int) -> float:
    """The `k`-th smallest of `values` (0-based), selected in place - no sorted copy of a night's holds."""
    lo, hi = 0, len(values) - 1
    while lo < hi:
        pivot, i, j = values[(lo + hi) // 2], lo, hi
        while i <= j:
            while values[i] < pivot:
                i += 1
            while values[j] > pivot:
                j -= 1
            if i <= j:
                values[i], values[j] = values[j], values[i]
                i, j = i + 1, j - 1
        if k <= j:
            hi = j
        elif k >= i:
            lo = i
        else:
            return values[k]
    return values[k]


def _hold_stats(group: dict, peak: int) -> dict:
    """`seconds` holds each completed hold's duration; p50 is the median, p95 nearest-rank."""
    seconds, n = group["seconds"], len(group["seconds"])
    median = 0.0
    if n:
        median = _kth(seconds, n // 2) if n % 2 else (_kth(seconds, n // 2 - 1) + _kth(seconds, n // 2)) / 2
    return {
        "holds": n,
        "p50_s": round(median, 6) if n else None,
        "p95_s": round(_kth(seconds, math.ceil(0.95 * n) - 1), 6) if n else None,
        "max_s": round(max(seconds), 6) if n else None,
        "peak_holders": peak,
        "untimed": group["untimed"],
        "audited": group["audited"],
        "audited_lower_bound_s": _rounded(group["audited_s"]),
        "open": group["open"],
        "open_lower_bound_s": _rounded(group["open_s"]),
    }


def _rounded(seconds: Optional[float]) -> Optional[float]:
    return None if seconds is None else round(seconds, 6)


def _hold_row(row: object) -> Optional[tuple]:
    """`(t, row)` for a row that opens or ends a hold, `None` for one that does neither, `()` for a malformed one."""
    if not isinstance(row, dict):
        return ()
    if row.get("pid") is None or row.get("event") not in ("acquire", "release", "leaked", "closed"):
        return None
    t = _seconds(row.get("t"))
    if t is None or not _holder_row_ok(row):
        return ()
    if row["event"] in ("acquire", "release") and not row["tokens"]:
        return None  # a helper that took no token writes `acquire 0` and `release 0`: neither opens nor closes
    return t, row


def _holder_row_ok(row: dict) -> bool:
    """A holder row with a pid the readers take: `t` a finite number, the pid hashable, `tool` and `element` a str
    or absent, a wrapper row's `tokens` a count. The hold and the wait readers refuse alike (UX-1517 breaker)."""
    return (
        _seconds(row.get("t")) is not None
        and _scalar(row["pid"])
        and isinstance(row.get("tool"), (str, type(None)))
        and isinstance(row.get("element"), (str, type(None)))
        and (row["event"] not in ("acquire", "release") or _count(row.get("tokens")))
    )


def _holder_names(acquire: dict, pid_to_element: Optional[dict]) -> tuple:
    element = _row_element(acquire, pid_to_element)
    return tuple(
        (kind, name) for kind, name in (("by_tool", acquire.get("tool")), ("by_element", element)) if name is not None
    )


#: `UX-1524`: ledger rows held back to pair holds in `t` order without listing the ledger.
_ORDER_WINDOW = 1024


def _closing_holds(owners: dict, order: OrderedDict, row: dict, left: float) -> list:
    """`(n, element, hold)` a row closes, in its order, while its `left` tokens cover them, at least one."""
    taken: list = []
    for n, own, hold in _closable(owners, order, row):
        if taken and hold[3] > left:
            break
        taken.append((n, own, hold))
        left -= hold[3]
    return taken


class _Pairing:
    """Holds open per `(pid, inv, pidns)`, as rows are taken in `t` order: a release closes the newest (UX-1583).
    UX-1584: `opens` is `{holder: {element: {n: hold}}}`, `n` the order taken, `order` `{holder: {n: element}}` -
    a row costs the holds it closes, never every element."""

    def __init__(self, pid_to_element: Optional[dict]) -> None:
        self.pid_to_element = pid_to_element
        self.opens: dict = {}
        self.order: dict = {}
        self.unpaired = 0
        self.taken = 0

    def take(self, key: int, row: dict) -> Iterator[tuple]:
        holder = _holder_key(row)
        if row["event"] == "acquire":  # a hold's key is its acquire's place among the file's: an append shifts none
            hold = (float(row.get("t") or 0), _holder_names(row, self.pid_to_element), key, row["tokens"])
            self.taken += 1
            own = str(row.get("element") or "")
            self.opens.setdefault(holder, {}).setdefault(own, OrderedDict())[self.taken] = hold
            self.order.setdefault(holder, OrderedDict())[self.taken] = own
            yield ("open", hold)
        elif self.opens.get(holder):
            # A release closes the newest hold, a relay's (one token a row) as many newest as its tokens cover
            # (UX-1583, `audit._HolderTail`'s); an audit's `leaked` or `closed` row every hold of its `of` element
            # (any, without one) its tokens cover oldest first, at least one - `audit._closing`'s rule (UX-1552).
            owners, tokens = self.opens[holder], row.get("tokens", 0)
            short = row.get("shortfall", 0) if row["event"] == "leaked" else 0  # UX-1722: owed = tokens + shortfall
            short = short if _count(short) and short > 0 else 0
            owed = (tokens if _count(tokens) else 0) + short
            if short and "seq" not in row:  # without a `seq` `audit._closing` reads every hold of `of` as through it
                owed = math.inf
            taken = _closing_holds(owners, self.order[holder], row, owed)
            rest = taken[-1][0] if short and taken else 0  # the unpaid rest stays open, so it is not audited
            for n, own, hold in taken:
                del owners[own][n], self.order[holder][n]
                if not owners[own]:
                    del owners[own]
                if n != rest:
                    yield ("close", hold, row["event"], float(row.get("t") or 0))
            if rest:  # the rest keeps its acquire's place, as `audit._closing`'s re-add does
                _, own, hold = taken[-1]
                _insert(owners.setdefault(own, OrderedDict()), rest, (*hold[:3], short))
                _insert(self.order[holder], rest, own)
            if not owners:
                del self.opens[holder], self.order[holder]
        elif row["event"] == "release":
            self.unpaired += 1


def _insert(ordered: OrderedDict, n: int, value: object) -> None:
    """`n` at its acquire's place in an OrderedDict kept in `n` order: the keys after it move behind it."""
    ordered[n] = value
    for later in [k for k in ordered if k > n]:
        ordered.move_to_end(later)


def _closable(owners: dict, order: OrderedDict, row: dict) -> Iterable:
    """`(n, element, hold)` in the order `row` closes them, read lazily: a release's newest first, a closing row's
    oldest."""
    if row["event"] == "release":
        relay = "subpool" in row or row.get("tool") == "dtlto"
        newest = ((n, own, owners[own][n]) for n, own in reversed(order.items()))
        return newest if relay else itertools.islice(newest, 1)
    if "of" in row:
        of = str(row.get("of") or "")
        return ((n, of, hold) for n, hold in owners.get(of, {}).items())
    return ((n, own, owners[own][n]) for n, own in order.items())


def _paired_holds(ledger_rows: Iterable, pid_to_element: Optional[dict]) -> Iterator[tuple]:
    """Streams `("open", hold)` at each `acquire`, `("close", hold, event, t)` when a `release`, `leaked` or
    `closed` row ends it, then `("end", unpaired, malformed, last_t, open_holds)`. A hold is `(start, names,
    key, tokens)`, the key the count of acquires before its own in the file, the row itself not kept. Rows are
    taken in `(t, file position)` order, an untimed row keeping the previous row's `t`, through an
    `_ORDER_WINDOW`-row heap: exact while no row is written that many rows out of `t` order; a row keyed before
    one already taken is counted in `out_of_order`, since it may mispair."""
    window: list = []
    pairing = _Pairing(pid_to_element)
    malformed = out_of_order = 0
    last, latest, taken, acquires = 0.0, 0.0, (-math.inf, -1), 0
    for seq, raw in enumerate(ledger_rows or []):
        read = _hold_row(raw)
        malformed += read == ()
        if not read:
            continue
        t, row = read
        latest, last = max(latest, t), t or last
        out_of_order += (last, seq) < taken  # keyed before a row already paired: it may pair with the wrong hold
        heapq.heappush(window, (last, seq, acquires, row))
        acquires += row["event"] == "acquire"
        if len(window) > _ORDER_WINDOW:
            oldest = heapq.heappop(window)
            taken = max(taken, oldest[:2])  # a late row popped first must not lower the mark: count rows
            yield from pairing.take(*oldest[2:])
    while window:
        yield from pairing.take(*heapq.heappop(window)[2:])
    still_open = [hold for owners in pairing.opens.values() for held in owners.values() for hold in held.values()]
    yield ("end", pairing.unpaired, malformed, latest, still_open, out_of_order)


def summarize_jobserver_holds(ledger_rows: Iterable, pid_to_element: Optional[dict] = None) -> dict:
    """UX-1514: hold seconds per tool and per element, `{"by_tool": {...}, "by_element": {...}, "unpaired": n, "malformed": n}`.

    A `release` closes the newest hold open on its `(pid, inv, pidns)` in `t` order, last in first out
    (UX-1583: the newest acquirer is the pid's live process), so a reused pid keeps both holds; p50/p95/max
    are completed holds only. A hold a `leaked`
    or `closed` row ended is `audited`, one never ended is `open`; each reports its longest as a
    `_lower_bound_s` (acquire to the audit row's `t`, or to the ledger's last `t`). A hold with `t` 0 or
    absent at either end is `untimed` (a sandbox without coreutils writes 0). A `release` with nothing
    open (a clock step put it before its acquire) is `unpaired`; a row with a non-numeric or non-finite
    `t`, an unhashable pid, a tool or element not a string, or an `acquire`/`release` whose `tokens` is not an
    int, is `malformed` and skipped; a zero-token `acquire` or `release` is neither. A row written more than
    `_ORDER_WINDOW` rows behind its `t` order is `out_of_order`: paired late, it may close the wrong hold.

    UX-1524: two streamed passes, so `ledger_rows` is re-iterable. The first keeps each group's completed
    durations as 8-byte floats and one byte per acquire, saying whether its hold completed; the second sweeps
    `peak_holders`, the most completed holds open at once, through a `_Peak` per group. UX-1641: a pass a
    `LedgerRows` could not read whole leaves no figure, `unreadable` naming it (`durations` or `peaks`)."""
    failed = [_failures(ledger_rows)]
    ledger_rows = _reiterable(ledger_rows)
    groups: dict = {"by_tool": {}, "by_element": {}}
    completed = bytearray()
    unpaired = malformed = out_of_order = 0
    for event in _paired_holds(ledger_rows, pid_to_element):
        if event[0] == "open":
            completed.extend(bytes(max(0, event[1][2] + 1 - len(completed))))
        elif event[0] == "close":
            _, hold, end_event, end = event
            completed[hold[2]] = _book_hold(groups, hold, end_event, end)
        else:
            _, unpaired, malformed, last_t, still_open, out_of_order = event
            for hold in still_open:
                _book_hold(groups, hold, None, last_t)
    failed.append(_failures(ledger_rows))
    peaks: dict = {}
    for event in _paired_holds(ledger_rows, pid_to_element):
        if event[0] == "end" or event[1][2] >= len(completed) or not completed[event[1][2]]:
            continue  # a hold the first pass never read (the ledger grew between them) has no duration
        edge = (event[1][0], 1) if event[0] == "open" else (event[3], 0)
        for name in event[1][1]:
            (peaks.get(name) or peaks.setdefault(name, _Peak())).feed(edge)
    failed.append(_failures(ledger_rows))
    if failed[0] != failed[-1]:
        return _unread_holds("durations" if failed[0] != failed[1] else "peaks")
    peak = {name: sweep.finish() for name, sweep in peaks.items()}
    return {
        **{
            kind: {name: _hold_stats(group, peak.get((kind, name), 0)) for name, group in named.items()}
            for kind, named in groups.items()
        },
        "unpaired": unpaired,
        "malformed": malformed,
        "out_of_order": out_of_order,
    }


def _wait_row(row: dict) -> Optional[tuple]:
    """`(want, got, wait_s)` of an `acquire` row's wait, `None` for one without it, `()` for a malformed one:
    `want` 1 or more, `got` from 0 to `want` and equal to `tokens`, `wait_s` a finite number not below 0."""
    if not any(key in row for key in ("want", "got", "wait_s")):
        return None
    want, got, tokens, wait = row.get("want"), row.get("got"), row.get("tokens"), _number(row.get("wait_s"))
    if not (isinstance(want, int) and isinstance(got, int) and _count(want) and _count(got) and _count(tokens)):
        return ()
    if wait is None or wait < 0 or want < 1 or not 0 <= got <= want or got != tokens:
        return ()
    return want, got, float(wait)


def summarize_jobserver_waits(ledger_rows: Iterable, pid_to_element: Optional[dict] = None) -> dict:
    """UX-1517: per element, `waits` off its clients' `acquire` rows and `refill` off its relays' (a `subpool` row),
    each `{acquires, p50_s, p95_s, max_s, short, short_share}` or `None`, beside `unmeasured`, `unmapped` and
    `malformed` counts. A client's wait is the helper's first poll to its read or deadline, on CLOCK_MONOTONIC; a
    relay's is how long its pipe went dry before a parent token refilled it, whether or not make wanted one then.
    `short` counts acquires that read fewer tokens than they wanted (`got < want`). An `acquire` with no `wait_s`
    (a shell or older helper's) is `unmeasured`, one no element owns `unmapped`, one `_wait_row` refuses
    `malformed`. One streamed pass; its memory grows 8 bytes a measured acquire. UX-1641: a pass a `LedgerRows`
    could not read whole leaves no figure, `unreadable` naming it."""
    failed = _failures(ledger_rows)
    groups: dict = {}
    unmeasured = unmapped = malformed = 0
    for row in ledger_rows or ():
        if not isinstance(row, dict) or row.get("event") != "acquire":
            continue
        if row.get("pid") is None:
            continue  # no holder, as the hold reader reads it
        read = _wait_row(row) if _holder_row_ok(row) else ()
        if not read:
            unmeasured += read is None
            malformed += read == ()
            continue
        element = _row_element(row, pid_to_element)
        if not isinstance(element, str):
            unmapped += 1
            continue
        want, got, wait = read
        key = (element, "waits" if row.get("subpool") is None else "refill")
        group = groups.get(key) or groups.setdefault(key, {"seconds": array("d"), "short": 0})
        group["seconds"].append(wait)
        group["short"] += got < want
    if _failures(ledger_rows) != failed:
        return _unread_waits("waits")
    by_element: dict = {}
    for (element, kind), group in sorted(groups.items()):
        by_element.setdefault(element, {"waits": None, "refill": None})[kind] = _wait_stats(group)
    return {"by_element": by_element, "unmeasured": unmeasured, "unmapped": unmapped, "malformed": malformed}


def _wait_stats(group: dict) -> dict:
    seconds, n = group["seconds"], len(group["seconds"])
    median = _kth(seconds, n // 2) if n % 2 else (_kth(seconds, n // 2 - 1) + _kth(seconds, n // 2)) / 2
    return {
        "acquires": n,
        "p50_s": round(median, 6),
        "p95_s": round(_kth(seconds, math.ceil(0.95 * n) - 1), 6),
        "max_s": round(max(seconds), 6),
        "short": group["short"],
        "short_share": group["short"] / n,
    }


#: `UX-1524`: hold edges a peak sweep holds back to read slightly out-of-order rows in `t` order.
_PEAK_WINDOW = 16


class _Peak:
    """The most completed holds open at once, swept over `(t, 0 for an end, 1 for a start)` edges as they
    stream past in a `_PEAK_WINDOW` heap - exact while no row is that many edges out of `t` order."""

    __slots__ = ("heap", "live", "peak")

    def __init__(self) -> None:
        self.heap: list = []
        self.live = self.peak = 0

    def feed(self, edge: tuple) -> None:
        heapq.heappush(self.heap, edge)
        if len(self.heap) > _PEAK_WINDOW:
            self._apply(heapq.heappop(self.heap))

    def _apply(self, edge: tuple) -> None:
        self.live += 1 if edge[1] else -1
        self.peak = max(self.peak, self.live)

    def finish(self) -> int:
        while self.heap:
            self._apply(heapq.heappop(self.heap))
        return self.peak


def _book_hold(groups: dict, hold: tuple, end_event: Optional[str], end: float) -> int:
    """Books one hold under its tool and its element; `end_event` None is one still held at the ledger's
    last `t`, a lower bound. 1 when the hold completed, timed at both ends."""
    start = hold[0]
    timed = start > 0 and end > 0
    for kind, name in hold[1]:
        group = groups[kind].get(name) or groups[kind].setdefault(
            name, {"seconds": array("d"), "untimed": 0, "audited": 0, "audited_s": None, "open": 0, "open_s": None}
        )
        if end_event is None:
            group["open"] += 1
            if start > 0:
                group["open_s"] = max(group["open_s"] or 0.0, max(0.0, end - start))
        elif end_event != "release":
            group["audited"] += 1
            if timed:
                group["audited_s"] = max(group["audited_s"] or 0.0, max(0.0, end - start))
        elif not timed:
            group["untimed"] += 1
        else:
            group["seconds"].append(end - start)
    return int(end_event == "release" and timed)


def _median(counts: dict) -> Optional[float]:
    """`statistics.median` of a `{value: how many}` histogram."""
    n = sum(counts.values())
    if not n:
        return None
    low = high = None
    seen = 0
    for value in sorted(counts):
        seen += counts[value]
        if low is None and seen > (n - 1) // 2:
            low = value
        if seen > n // 2:
            high = value
            break
    return low if n % 2 or low is None or high is None else (low + high) / 2


def summarize_jobserver_tokens_by_element(
    ledger_rows: Iterable,
    pid_to_element: dict,
    tool_pids_by_element: Optional[dict] = None,
    element_end_us: Optional[dict] = None,
) -> tuple:
    """UX-847: `tokens_by_element`'s raw rows, reduced to what
    `analyze/v6`'s per-element table reads - `({element: {...}},
    unmapped)`, the shape `report["jobserver_tokens_by_element"]`
    publishes.

    `UX-892` adds the width series beside the two scalars, and the
    share of this element's token-holding tools that wrote the rows it
    is built from. Only wrapped tools write them: a real `make` reads
    the jobserver pipe itself and holds tokens nobody logs, so the
    series covers the wrapped share and says which - never a series
    that reads as the whole element.

    `tool_pids_by_element` is `{element: {pid, ...}}` over
    `JOBSERVER_TOOLS` (the denominator); `element_end_us` is
    `{element: t_us}` for closing a leaked interval. Both optional: the
    share is `None` without the first, which is the honest answer, not
    1.0.

    UX-1524: one streamed pass - per element a histogram of the tokens acquired, the wrapped pids among its
    tools, and a `_Width`; a second pass collects only a `disordered` element's rows. `ledger_rows` is
    re-iterable. UX-1641: `(None, None)` when a pass a `LedgerRows` could not read whole.
    """
    failed = _failures(ledger_rows)
    ledger_rows = _reiterable(ledger_rows)
    tool_pids = tool_pids_by_element or {}
    states, unmapped = _token_states(ledger_rows, pid_to_element, tool_pids)
    late: dict = {element: [] for element, state in states.items() if state[2].disordered}
    if late:
        for element, event, holder, t, tokens in _token_rows(ledger_rows, pid_to_element):
            if element in late:
                late[element].append((event, holder, t, tokens))
    if _failures(ledger_rows) != failed:
        return None, None
    by_element = {
        element: _token_record(
            states.get(element) or ({}, set(), _Width()),
            tool_pids.get(element),
            (element_end_us or {}).get(element),
            late.get(element),
        )
        for element in sorted(set(states) | set(tool_pids))
    }
    return by_element, unmapped


def _token_states(ledger_rows: Iterable, pid_to_element: Optional[dict], tool_pids: dict) -> tuple:
    """`({element: (wrapper tokens-held histogram, wrapped tool pids, _Width)}, unmapped)`, in one pass. A
    wrapper's hold is its `acquire`'s tokens; a relay's (UX-1553) its `_Width`'s `_RelayPeaks` book in `t` order."""
    states: dict = {}
    unmapped = 0
    for seq, (element, event, holder, t, tokens) in enumerate(_token_rows(ledger_rows, pid_to_element)):
        if element is None:
            unmapped += 1
            continue
        state = states.get(element) or states.setdefault(element, ({}, set(), _Width()))
        if event == "acquire" and len(holder) <= 3:
            state[0][tokens] = state[0].get(tokens, 0) + 1
        if event == "acquire" and holder[0] in (tool_pids.get(element) or ()):
            state[1].add(holder[0])
        t_us = _t_us(t)
        if t_us is not None:
            state[2].feed(t_us, seq, event, holder, tokens)
    return states, unmapped


def _token_record(state: tuple, tools: Optional[set], end_us: Optional[int], late: Optional[list]) -> dict:
    """One element's `jobserver_tokens_by_element` record; `late` holds a disordered element's rows."""
    acquired, wrapped, width = state
    if late is not None:
        relays = _RelayPeaks()
        whole, open_intervals = _width_series(late, end_us, relays)
        series, length = whole[:JOBSERVER_SERIES_CAP], len(whole)
    else:
        series, length, open_intervals = width.finish(end_us)
        relays = width.relays
    acquired = dict(acquired)
    for peak, holds in relays.close().items():
        acquired[peak] = acquired.get(peak, 0) + holds
    record: dict = {
        "tokens_held_p50": _median(acquired),
        "tokens_held_max": max(acquired) if acquired else None,
        # The wrapped share, as a number, the way `UX-891` publishes
        # `lb_cpu_coverage`. `None` where the tools are unknown.
        "tokens_series_coverage": (len(wrapped) / len(tools) if tools else None),
    }
    # Absent rather than empty: a zero-width series reads as an
    # element that held nothing, and a row with no `t` at all is a
    # row this series cannot be built from - the scalars above
    # still stand.
    if series:
        record["tokens_held_series"] = series
        record["tokens_series_truncated"] = length > JOBSERVER_SERIES_CAP
        record["tokens_series_open"] = open_intervals
    return record


def jobserver_auth_style(requested: str, make_version_output: Optional[str] = None) -> str:
    """`requested` is `fd`, `fifo`, or `auto`; returns `fd` or `fifo`.

    UX-876: `auto` is always `fd` - no host `make --version` probe. A
    mixed toolchain's recipe can invoke a sandbox-built make below 4.4
    by absolute path (`UX-876`'s cmake element), and there is no way to
    know that ahead of the build; `fd` is accepted by every GNU Make
    from 4.2 up. `fifo` stays available as an explicit opt-in for an
    operator whose whole sandbox toolchain is known to be >= 4.4
    (`bwrap_shim.style_for_make_version`, UX-874, narrows an explicit
    `fifo` to `fd` per element when the sandbox make is older).
    `make_version_output` is unused by `auto` now; kept so an explicit
    `fd`/`fifo` caller (and existing tests) can still pass it.
    UX-1862: the shim still hands a make/autotools element whose own make
    is >= 4.4 the FIFO's path under `auto` (`shim_policy.make_fifo_auth`).
    """
    if requested != "auto":
        return requested
    return "fd"


def summarize_jobserver_ledger(path: str, ceiling: int) -> tuple[int, int, int]:
    """`(moves, pool_min, pool_max)` from a `PoolController` ledger.

    `moves` counts only `add`/`withdraw` - `hold` and `withdraw_held`
    changed nothing. A ledger with no rows (the build was shorter than
    one tick) reports the pool it started at, `ceiling - 1`.

    A wrapper's own `acquire`/`release` rows (no `pool`) share the file and are skipped per row (UX-846).
    """
    moves, pool_min, pool_max = 0, ceiling - 1, ceiling - 1
    seen = False
    for row in iter_jsonl_rows(path):
        if not isinstance(row, dict) or not _count(row.get("pool")) or "action" not in row:
            continue
        pool, action = row["pool"], row["action"]
        pool_min = pool if not seen else min(pool_min, pool)
        pool_max = pool if not seen else max(pool_max, pool)
        seen = True
        if action in ("add", "withdraw"):
            moves += 1
    return moves, pool_min, pool_max


def summarize_jobserver_decisions(path: Optional[str]) -> dict:
    """UX-1515: the control rows by `(action, cause)`, and how often the pool reversed.

    A reversal is a move (`add`/`withdraw`) against the previous move's direction within
    `REVERSAL_TICKS` control rows; `hold` and `withdraw_held` move nothing and are not counted."""
    counts: dict = {}
    reversals, last_move = 0, None
    for index, row in enumerate(
        r
        for r in iter_jsonl_rows(path)
        if isinstance(r, dict) and isinstance(r.get("action"), str) and _count(r.get("pool"))
    ):
        action = row["action"]
        if isinstance(row.get("cause"), str):  # a cause of another type cannot be sorted beside the rest
            counts[(action, row["cause"])] = counts.get((action, row["cause"]), 0) + 1
        if action not in ("add", "withdraw"):
            continue
        if last_move and last_move[1] != action and index - last_move[0] <= REVERSAL_TICKS:
            reversals += 1
        last_move = (index, action)
    return {
        "by_cause": [{"action": a, "cause": c, "count": n} for (a, c), n in sorted(counts.items())],
        "reversals": reversals,
        "rule": f"a move against the previous move's direction within {REVERSAL_TICKS} control rows; hold and withdraw_held are not moves",
    }


def summarize_jobserver_leaks(path: str) -> tuple[int, int]:
    """`(leaks, tokens_refilled)` from a `PoolController` ledger's own
    `leaked` rows (UX-852) - the same skip-per-row tolerance as
    `summarize_jobserver_ledger` for the shapes this file shares. UX-1462
    review 2: a `repaid` row refills a leak already counted, never a new one."""
    leaks, tokens_refilled = 0, 0
    for row in iter_jsonl_rows(path):
        try:
            if row["event"] == "repaid" and isinstance(row["cause"], str) and row["cause"] != "drain_back":
                tokens_refilled += int(row["tokens"])
            if row["event"] != "leaked":
                continue
            tokens_refilled += int(row["tokens"])
        except (ValueError, KeyError, TypeError, OverflowError):
            continue
        leaks += 1
    return leaks, tokens_refilled


def count_rss_withheld(path: str) -> int:
    """UX-1134: `hold` rows the no-plan `MemoryGate` caused (`rss ...` reason)."""
    return sum(
        1
        for row in iter_jsonl_rows(path)
        if isinstance(row, dict) and row.get("action") == "hold" and str(row.get("reason", "")).startswith("rss ")
    )


#: UX-3040: a control row stands for the time to the next one, never more than this: a stopped host adds no memory time.
_ROW_STANDS_US = 1_000_000


def _whole(row: dict, key: str) -> int:
    """The row's count, or -1. A sandbox can write the ledger: a count is one a float holds, so no row ends the report."""
    value = row.get(key)
    return value if isinstance(value, int) and _count(value) and 0 <= value < 2**62 else -1


def _memorys(row: dict) -> bool:
    """Memory decided the row. At pool 0 its pressure has no token left to take, and the row says `pool_floor`."""
    psi = row.get("psi_mem10")
    pressed = isinstance(psi, (int, float)) and psi > JOBSERVER_POOL_MEMORY_PSI_BOUND
    return row["cause"] in MEMORY_CAUSES or (row["cause"] == "pool_floor" and pressed)


def _narrowing_rows(path: Optional[str]):
    """(action, pool, t_us, whether memory caused it, the element beside it or "", its job's bytes) per usable row."""
    for row in iter_jsonl_rows(path):
        if not (isinstance(row, dict) and isinstance(row.get("action"), str) and isinstance(row.get("cause"), str)):
            continue
        pool, t_us, size, element = (
            _whole(row, "pool"),
            _whole(row, "t_us"),
            _whole(row, "job_bytes"),
            row.get("beside"),
        )
        if pool >= 0 and t_us >= 0:
            named = element if isinstance(element, str) and size >= 0 else ""
            yield row["action"], pool, t_us, _memorys(row), named, size


def summarize_narrowed(path: Optional[str]) -> Optional[dict]:
    """UX-3040: how long memory kept the pool under the width it had before memory took a token, and beside which element.

    A spell opens at a `withdraw` with a memory cause and ends when the pool is that wide again; in it a row counts
    only when its own cause is memory's, so a build that wants no more counts nothing. The widths are the longest
    spell's: before it, and the lowest on a row that counts. `None` with no such withdraw."""
    spells: list = []  # [us, before, narrowest]
    beside: dict = {}  # element: [us, bytes]
    standing: list = []  # the spell and the element the last row's time goes to
    since, is_open = 0, False
    for action, pool, t_us, memory, element, size in _narrowing_rows(path):
        for held in standing:
            held[0] += max(0, min(t_us - since, _ROW_STANDS_US))
        standing, since = [], t_us
        if not is_open and memory and action == "withdraw":
            spells.append([0, pool + 1, pool])
            is_open = True
        is_open = is_open and pool < spells[-1][1]
        if is_open and memory:
            spells[-1][2] = min(spells[-1][2], pool)
            standing = [spells[-1]]
            if element:
                job = beside.setdefault(element, [0, 0])
                job[1] = max(job[1], size)
                standing.append(job)
    if not spells:
        return None
    _, before, narrowest = max(spells, key=lambda one: one[0])
    longest = sorted(beside.items(), key=lambda item: (-item[1][0], item[0]))[:5]
    return {
        "seconds": round(sum(one[0] for one in spells) / 1e6, 3),
        "before": before,
        "narrowest": narrowest,
        "beside": [{"element": e, "job_bytes": size, "seconds": round(us / 1e6, 3)} for e, (us, size) in longest],
    }


def narrowed_line(pool: Optional[dict]) -> Optional[str]:
    """The capture's one line on it; `None` where memory took no token, or held none for a second."""
    narrowed = ((pool or {}).get("memory") or {}).get("narrowed")
    if not narrowed or narrowed["seconds"] < 1:
        return None
    line = (
        f"bga: memory kept the pool narrow for {narrowed['seconds']:.0f} s: {narrowed['before']} tokens wide before the longest stretch, "
        f"{narrowed['narrowest']} at the lowest in it"
    )
    for most in narrowed["beside"][:1]:
        line += f"; the longest beside {most['element']} ({most['seconds']:.0f} s), whose largest job held "
        size = most["job_bytes"]
        line += f"{size / 2**30:.1f} GiB" if size >= 2**30 else f"{size / 2**20:.0f} MiB"
    return line


#: UX-1462: the `final` row's fields `jobserver_pool.conservation` publishes.
CONSERVATION_KEYS = (
    "balanced",
    "unknown",
    "ceiling",
    "pool",
    "vault",
    "lent",
    "debt",
    "holders",
    "outstanding",
    "surplus",
)


def summarize_jobserver_books(path: Optional[str]) -> dict:
    """UX-1462: the last `final` row (the broker's when one ran, it stops second) as
    `conservation` and `leaks_by_cause`; UX-1463's `token_seconds` beside them; all `None` with no row."""
    final, booked = None, None
    for row in iter_jsonl_rows(path):
        if isinstance(row, dict) and row.get("event") == "final":
            final = row
            booked = row.get("tickets_booked") if row.get("source") == "controller" else booked  # UX-2356
    farm = summarize_farm(path)
    more = {"farm": farm} if farm else {}  # UX-3182: no key without a farm
    if final is None:
        return {"conservation": None, "leaks_by_cause": None, "token_seconds": None, "tickets_booked": None, **more}
    return {
        **more,
        "tickets_booked": booked if isinstance(booked, int) and not isinstance(booked, bool) else None,
        "conservation": {key: final.get(key) for key in CONSERVATION_KEYS},
        "leaks_by_cause": final.get("refills"),
        "token_seconds": {
            "idle_token_s": final.get("idle_token_s"),
            "vault_empty_s": final.get("vault_empty_s"),
            "sampled_s": final.get("sampled_s"),
            "proxy_empty_s": final.get("proxy_empty_s"),
        },
    }


def summarize_farm(path: Optional[str]) -> Optional[dict]:
    """UX-3182: the lender's and the farm hooks' rows; `None` where `--jobserver-farm` was off or bst had no farm."""
    counts = dict.fromkeys(("lent", "returned", "forgiven", "owed", "farm_fault", "seat"), 0)
    most, waited, bad, final, whole = 0, 0.0, 0, None, {}
    here: dict = {}
    away: dict = {"lent": set(), "seat": set()}
    for row in iter_jsonl_rows(path):
        event = row.get("event") if isinstance(row, dict) else None
        element = row.get("element") if isinstance(event, str) else None
        if event == "final" and _count(row.get("loans")):
            final = row
        elif event == "farm_here" and isinstance(element, str):
            here.setdefault(element, set()).add(row.get("root"))
        elif event == "farm_whole" and isinstance(element, str):
            whole[element] = str(row.get("why"))
        elif event == "seat_end":
            bad += row.get("bad") is True
        elif isinstance(event, str) and event in counts:
            counts[event] += 1
            waited += _number(row.get("waited_s")) or 0.0
            most = max(most, row["out"]) if _count(row.get("out")) else most
            if event in away and isinstance(element, str):
                away[event].add(element)
    if final is None and not here and not whole and not any(counts.values()):
        return None
    nothing = {element for element, roots in here.items() if not roots & away["lent"]}
    sent = {element for element in nothing if here[element] & away["seat"]}
    return {
        **{key: counts[key] for key in ("lent", "returned", "forgiven", "owed")},
        "faults": counts["farm_fault"],
        # UX-3180: no key without one. `seats_alone`: a link sent a backend, and no compile lent
        **({"seats": counts["seat"], "seats_bad": bad, "seats_alone": sorted(sent)} if counts["seat"] else {}),
        "most_out": most,
        "waited_s": round(waited, 3),
        "loans_left": final and final["loans"],
        "extra_left": final and final.get("extra"),
        "gone_left": final and final.get("gone"),
        "whole": [{"element": element, "why": why} for element, why in sorted(whole.items())],
        "lent_nothing": sorted(nothing - sent),
    }


def farm_line(pool: Optional[dict]) -> Optional[str]:
    """The capture's one line on its farm, naming what went whole and what lent nothing; `None` without one."""
    farm = (pool or {}).get("farm")
    if not farm:
        return None
    line = f"bga: farm: {farm['lent']} compiles lent their token, {farm['most_out']} at most at once; {farm['forgiven']} loan(s) forgiven"
    if farm.get("seats"):
        line += f"; {farm['seats']} link backends were sent there and their elements' CPU here lacks them, {farm['seats_bad']} ran again here"
    if farm["owed"]:
        line += f", {farm['owed']} owed by clients that were ended"
    if farm["faults"]:
        line += f", {farm['faults']} failed by the farm"
    if farm["whole"]:
        line += "; built whole on the farm: " + ", ".join(f"{one['element']} ({one['why']})" for one in farm["whole"])
    return line + ("; built here and lent nothing: " + ", ".join(farm["lent_nothing"]) if farm["lent_nothing"] else "")


def say_pool(pool: Optional[dict]) -> None:
    for said in filter(None, (farm_line(pool), narrowed_line(pool))):
        # an element's name comes from a file a sandbox can write: nothing a terminal would act on
        print("".join(c if c.isprintable() else repr(c)[1:-1] for c in said), file=sys.stderr)


def _jobserver_pool_block(capture: dict) -> Optional[dict]:
    """`report_block`'s own `jobserver_pool` value, split out for the
    `PLR0915`'s statement count - `None` when the
    mode itself is off."""
    jobserver = capture["jobserver"]
    if not jobserver:
        return None
    jobserver_seed = capture["jobserver_seed"]
    jobserver_ledger_path = capture["jobserver_ledger_path"]
    jobserver_status_path = capture["jobserver_status_path"]
    plan_path = capture["plan_path"]
    broker_status_path = capture["broker_status_path"]
    psi_withdraw_counter = capture.get("psi_withdraw_counter")
    controller_stopped = True
    leaks, tokens_refilled = 0, 0
    psi_memory_withdraws, memory_withheld, rss_withheld = 0, 0, 0
    decisions = narrowed = None
    if capture["jobserver_pool_mode"] == "dynamic" and jobserver_ledger_path:
        moves, pool_min, pool_max = summarize_jobserver_ledger(jobserver_ledger_path, jobserver)
        if os.path.exists(jobserver_ledger_path):
            leaks, tokens_refilled = summarize_jobserver_leaks(jobserver_ledger_path)
            rss_withheld = count_rss_withheld(jobserver_ledger_path)
            decisions = summarize_jobserver_decisions(jobserver_ledger_path)
            narrowed = summarize_narrowed(jobserver_ledger_path)
        if psi_withdraw_counter:
            psi_memory_withdraws = psi_withdraw_counter(jobserver_ledger_path)
        if jobserver_status_path and os.path.exists(jobserver_status_path):
            with open(jobserver_status_path, encoding="utf-8") as handle:
                controller_stopped = json.load(handle)["controller_stopped"]
        else:
            controller_stopped = False
    else:
        moves, pool_min, pool_max = 0, jobserver_seed, jobserver_seed
    pool = {
        "mode": capture["jobserver_pool_mode"],
        "ceiling": jobserver,
        "seed": jobserver_seed,
        "capacity": capture["capacity"],
        "moves": moves,
        "pool_min": pool_min,
        "pool_max": pool_max,
        "psi_present": os.path.exists(_PSI_CPU_PATH),
        "controller_stopped": controller_stopped,
        "leaks": leaks,
        "tokens_refilled": tokens_refilled,
        "decisions": decisions,
        **summarize_jobserver_books(jobserver_ledger_path if capture["jobserver_pool_mode"] == "dynamic" else None),
    }
    lost = capture.get("lost") or frozenset()
    if jobserver_ledger_path in lost:
        pool.update(dict.fromkeys(("moves", "pool_min", "pool_max", "leaks", "tokens_refilled")))
        rss_withheld = psi_memory_withdraws = narrowed = None
    if jobserver_status_path in lost:
        pool["controller_stopped"] = None
    if broker_status_path in lost:
        memory_withheld = None
    if plan_path and broker_status_path and os.path.exists(broker_status_path):
        with open(broker_status_path, encoding="utf-8") as handle:
            broker_status = json.load(handle)
        memory_withheld = broker_status.get("memory_withheld", 0)
        pool["broker"] = {"plan": plan_path, **broker_status}
    pool["memory"] = {
        "withheld": memory_withheld,
        "psi_memory_present": os.path.exists(_PSI_MEMORY_PATH),
        "psi_memory_withdraws": psi_memory_withdraws,
        "rss_withheld": rss_withheld,
        "narrowed": narrowed,
    }
    return pool


def _rows_by_sandbox(decisions: list, sandboxes_of: dict, traced: set) -> dict:
    """`{sandbox: its decision row's element, or None}`. UX-3088: the n-th row of a pid that `sandboxes_of` counts is
    sandbox `PID.n`'s, when it has a row each: a shim writes its row before the pid can come round again. One that left
    no record, so is not in `traced`, may have held any name's tokens: then none of its pid is credited."""
    rows: dict = {}
    for row in decisions:
        if isinstance(row, dict):
            rows.setdefault(str(row.get("pid")), []).append(row.get("element"))
    keyed: dict = {}
    for pid, elements in rows.items():
        if pid in sandboxes_of:
            ids = {f"{pid}.{at}" for at in range(1, sandboxes_of[pid] + 1)}
            each = elements if len(elements) == sandboxes_of[pid] and ids <= traced else []
            keyed.update({f"{pid}.{at}": element for at, element in enumerate(each, 1)})
        else:
            keyed[pid] = elements[0] if len(elements) == 1 else None  # a reused pid names no one
    return keyed


def _credit_held(
    by_element: dict, invocations: dict, decisions: list, sandboxes_of: Optional[dict] = None
) -> tuple[dict, int]:
    """UX-2187: `by_element` re-keyed to the element its name's one invocation's decision row names. Withheld,
    and counted: a name two invocations carry, or one whose single invocation has no row or a null one, or that shares its element.
    UX-3431: the shims' rows count a name's sandboxes too, by the `dir_tag` the records take: one of them may have left none."""
    keyed = _rows_by_sandbox(decisions, sandboxes_of or {}, set().union(*invocations.values()))
    # with no `bst show` a row keeps the shim's own spelling in `element`
    tagged = Counter(row.get("dir_tag") or row.get("element") for row in decisions if isinstance(row, dict))
    targets = {}
    for name in by_element:
        ids = invocations.get(name) or []
        target = keyed.get(str(ids[0])) if ids else None if tagged[name] else name
        targets[name] = target if len(ids) < 2 and tagged[name] < 2 and isinstance(target, str) else None
    claims = Counter(target for target in targets.values() if target)
    kept = {targets[name]: held for name, held in by_element.items() if targets[name] and claims[targets[name]] == 1}
    return kept, len(by_element) - len(kept)  # two names on one element: neither, in either order


def _acquires_withheld(rows: Iterable, pid_to_element: Optional[dict], by_element: dict, kept: dict) -> int:
    """UX-3088: the acquires of the names `_credit_held` kept back: credited to no element, so unmapped."""
    credited = {id(held) for held in kept.values()}
    left = {name for name, held in by_element.items() if id(held) not in credited}
    return sum(event == "acquire" and name in left for name, event, *_ in _token_rows(rows, pid_to_element))


def _names_of(decisions: list) -> dict:
    """`{sandbox: its element}` by the shim's rows; a pid that two of them carry is no one sandbox's."""
    named = [(str(row.get("pid")), row.get("element")) for row in decisions]
    count = Counter(pid for pid, _element in named)
    return {pid: element for pid, element in named if element and count[pid] == 1}


def report_block(capture: dict) -> dict:
    """UX-901: the tracer's own `jobserver*` report keys (`analyze/v6`),
    formerly nine bare `report[...] =` lines at the capture's call site -
    `cache_key_set` and `project_max_jobs` are not `jobserver*` and stay
    there. One dict argument (`PLR0913`, the same `scratch`/`psi_paths`
    shape `Broker`/`PoolController` already take), keyed: `jobserver`,
    `jobserver_seed`, `jobserver_auth`, `jobserver_pool_mode`, `capacity`,
    `jobserver_ledger_path`, `jobserver_status_path`, `plan_path`,
    `broker_status_path`, `element_kinds_present`,
    `jobserver_decisions_path`, `jobserver_wrappers`, `pid_to_element`,
    `tool_pids`, `element_ends`, `psi_withdraw_counter` - the last four optional; UX-2187: `held_invocations`,
    UX-3088's `sandboxes_of` (a reused shim pid -> how many sandboxes had it), and
    UX-1827's `lost` (the paths whose copy failed) and UX-3940's `name_decisions` (the rows, each named by its
    sandbox), also optional. Everything this
    module cannot read itself (the wrapper probe, the raw log's pid/tool
    maps, the memory-PSI withdraw count) is passed in already read,
    since this module never reaches the tracer or `bga` for them."""
    jobserver = capture["jobserver"]
    jobserver_ledger_path = capture["jobserver_ledger_path"]
    lost = capture.get("lost") or frozenset()  # UX-1827: a book whose copy failed is no empty one
    shims = decisions = read_jobserver_decisions(capture["jobserver_decisions_path"])
    if name := capture.get("name_decisions"):
        decisions = name(shims)
    block = {
        "jobserver": jobserver,
        "jobserver_seed": capture["jobserver_seed"],
        "jobserver_auth": capture["jobserver_auth"],
        "jobserver_pool": _jobserver_pool_block(capture),
        "jobserver_admission_pool": None,  # UX-2611: the mode is gone; the key's "never ran" value
        "jobserver_kinds_read": (capture["element_kinds_present"] if jobserver else None),
        "jobserver_decisions": None if capture["jobserver_decisions_path"] in lost else decisions,
        "jobserver_wrappers": capture["jobserver_wrappers"],
    }
    if jobserver and jobserver_ledger_path in lost:
        block.update(jobserver_shares={}, jobserver_holds={}, jobserver_waits={})
        _blank_unread(block, "lost")
    elif jobserver and jobserver_ledger_path:
        # UX-1524: each reduction streams the file; the raw rows stay in the ledger, never in plane2.json.
        with LedgerRows(jobserver_ledger_path) as rows:
            block.update(ledger_reductions(rows, capture["capacity"]))
            by_element, unmapped = summarize_jobserver_tokens_by_element(
                rows,
                capture.get("pid_to_element") or {},
                capture.get("tool_pids"),
                capture.get("element_ends"),
            )
            if by_element is not None and capture.get("held_invocations") is not None:
                kept, withheld = _credit_held(
                    by_element, capture["held_invocations"], shims, capture.get("sandboxes_of")
                )
                unmapped += _acquires_withheld(rows, capture.get("pid_to_element"), by_element, kept) if withheld else 0
                by_element = kept
                block["jobserver_tokens_withheld"] = withheld
            block["jobserver_tokens_by_element"] = by_element
            block["jobserver_tokens_unmapped"] = unmapped
            block["jobserver_holds"] = summarize_jobserver_holds(rows, capture.get("pid_to_element"))
            block["jobserver_waits"] = summarize_jobserver_waits(rows, capture.get("pid_to_element"))
            block["jobserver_slots"] = summarize_jobserver_slots(rows, _names_of(decisions))
        if rows.failures:  # a later pass's failure says an earlier one may have read a file changing under it
            _blank_unread(block)
    return block
