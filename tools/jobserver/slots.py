"""UX-3742: who held the job pool's slots and who waited for one, as each client wrote it, and what rested.

make and ninja: `jsgate.so` counts, in the client itself, the tokens it read and the time in its wait for one; a `client`
row at its first touch of the pool, a `client_end` row as it leaves. bga's own clients (a wrapped linker or an old
ninja, the relay of a make with its own width) write `acquire` and `release`. A client that never wrote its end is counted
in `unread`, its figures unknown and never zero. The controller's rows count the vault at each tick, so `held_us` is what
left it, named here or not. Pure over the ledger's rows.
"""

import bisect
import heapq
import statistics
from array import array
from collections.abc import Iterable, Iterator
from typing import Optional, TypeGuard, Union

#: Two ticks further apart than this say nothing of the time between them: a stopped or a starved controller.
GAP_S = 5.0
_LIMIT = 1 << 62  # ns: past it no clock reads
_FIGURES = ("at_ns", "end_ns", "held_ns", "held_max")
#: `bst_scheduler.TOOL`
_SCHEDULER = "bst-scheduler"
#: A broker's: the tokens that left the vault may rest in an element's proxy, held by no one.
_BROKERED = ("grant", "drain", "memory_withheld")


def _whole(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value < _LIMIT


def _seconds(value: object) -> TypeGuard[Union[int, float]]:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < _LIMIT / 1e9


class _Holder:
    """One tool that wrote `acquire` and `release`: its tokens now, and what it held so far in token-seconds."""

    __slots__ = ("who", "at", "last", "now", "held", "most", "wait")

    def __init__(self, who: tuple, t: float) -> None:
        self.who, self.at, self.last = who, t, t
        self.now = self.most = 0
        self.held = 0.0
        self.wait: Optional[float] = 0.0

    def move(self, t: float, tokens: int) -> int:
        was = self.now
        self.held += self.now * max(0.0, t - self.last)
        self.last = max(self.last, t)
        self.now = max(0, self.now + tokens)
        self.most = max(self.most, self.now)
        return self.now - was


class Slots:
    """The clients, the makes that lost their pool and the vault's ticks, taken from the rows as they pass."""

    def __init__(self) -> None:
        self.sums: dict = {}  # (sandbox, the shim's name) -> its row
        self.open: dict = {}  # a make or ninja that wrote no end yet -> who
        self.holders: dict = {}
        self.own: dict = {}  # the scheduler's holds: an element's free slot, taken from the patched pool
        self.steps: list = []  # (wall clock, tokens more) of them all
        self.alone: dict = {}  # UX-3923: (sandbox, image) -> who
        self.metered, self.booked = _Spans(), _Spans()  # the time one that ended was alive: CLOCK_MONOTONIC, wall clock
        self.at, self.free, self.lent = array("d"), array("q"), array("q")
        self.offsets = array("d")  # wall less monotonic: a sample is taken as the row before it is written
        self.wall: Optional[float] = None  # the last tick's
        self.brokered = False

    def take(self, row: object) -> None:
        if not isinstance(row, dict):
            return
        if "action" in row:
            self._tick(row)
            return
        event, sandbox = row.get("event"), row.get("inv")
        self.brokered |= event in _BROKERED or (event == "final" and row.get("source") == "broker")
        if not isinstance(sandbox, str):
            return
        who = (sandbox, row["element"] if isinstance(row.get("element"), str) else "")
        if event in ("acquire", "release", "closed", "leaked"):
            self._booked(event, who, row)
        elif event in ("client", "client_end", "alone"):
            image = str(row.get("make") or "").split(":")[:3]
            if len(image) == 3:
                self._metered(event, (sandbox, *image), who, row)

    def _tick(self, row: dict) -> None:
        wall, self.wall = self.wall, row["t_us"] / 1e6 if _whole(row.get("t_us")) else None
        at, free, out = row.get("mono_s"), row.get("vault"), row.get("out")
        if not _seconds(at) or not (free is None or _whole(free)):
            return
        self.at.append(at)
        self.free.append(-1 if free is None else free)
        self.lent.append(max(0, out) if type(out) is int and out < _LIMIT else -1)  # a loan paid back early is below 0
        if wall is not None:
            self.offsets.append(wall - at)

    def _metered(self, event: str, key: tuple, who: tuple, row: dict) -> None:
        if event == "alone":
            self.alone[key] = who
        elif event == "client":
            self.open[key] = who
        elif all(_whole(row.get(name)) for name in _FIGURES) and row["at_ns"] <= row["end_ns"]:
            self.open.pop(key, None)
            self.metered.add(row["at_ns"] / 1e9, row["end_ns"] / 1e9)
            wait = row["wait_ns"] // 1000 if _whole(row.get("wait_ns")) else None
            _count(
                self.sums.get(who) or self.sums.setdefault(who, _row()), row["held_max"], row["held_ns"] // 1000, wait
            )
        else:
            self.open[key] = who

    def _booked(self, event: str, who: tuple, row: dict) -> None:
        tokens, t, pid = row.get("tokens"), row.get("t"), row.get("pid")
        mine = row.get("tool") == _SCHEDULER
        if not _whole(tokens) or not _whole(pid) or not _seconds(t):
            return
        holders, key = self.own if mine else self.holders, (who[0], str(row.get("pidns")), pid, str(row.get("start")))
        holder = holders.get(key)
        if event == "acquire":
            holder = holder or holders.setdefault(key, _Holder(who, t))
            moved = holder.move(t, tokens)
            if row.get("subpool") is not None or not _seconds(row.get("wait_s")):
                holder.wait = None  # a relay's pipe went dry, whether or not its make wanted one
            elif holder.wait is not None:
                holder.wait += row["wait_s"]
        elif holder is not None and (mine or event == "release"):
            moved = holder.move(t, -tokens)  # a relay gives back in other lots than it took
            if not mine and not holder.now:
                self._ended(who, (holder.at, t), holder.most, round(holder.held * 1e6), holder.wait)
                del holders[key]  # a relay that borrows again opens another
        else:
            return
        if mine:
            self.steps.append((t, moved))

    def _ended(self, who: tuple, wall: tuple, most: int, held_us: int, wait: Optional[float]) -> None:
        self.booked.add(*wall)
        wait_us = None if wait is None else round(wait * 1e6)
        _count(self.sums.get(who) or self.sums.setdefault(who, _row()), most, held_us, wait_us)

    def read(self, named: Optional[dict] = None) -> dict:
        """`{by_element, unnamed, idle}`: each client under the element `named` gives its sandbox, else the shim's name."""
        names, rows, unnamed = named or {}, {}, 0

        def of(who: tuple) -> dict:
            name = names.get(who[0]) or who[1]
            return rows.setdefault(name, _row()) if name else _row()

        def nameless(who: tuple) -> bool:
            return not (names.get(who[0]) or who[1])

        for who, found in self.sums.items():
            row = of(who)
            for key, value in found.items():
                row[key] = max(row[key] or 0, value) if key == "slots_peak" else _add(row[key], value)
            unnamed += found["clients"] * nameless(who)
        for holder in self.holders.values():
            of(holder.who)["unread"] += 1
            unnamed += nameless(holder.who)
        for who in self.open.values():
            of(who)["unread"] += 1
            unnamed += nameless(who)
        for who in self.alone.values():
            of(who)["lone_makes"] += 1
        return {"by_element": dict(sorted(rows.items())), "unnamed": unnamed, "idle": self._idle()}

    def _idle(self) -> Optional[dict]:
        """`unused_us`, token-time in the vault, split by whether a client that had touched the pool was alive (None
        where one never wrote its end); `held_us`, what was out of it, less the scheduler's; both the mean of a tick's
        two ends, so they add up to the pool. `counted_us`, how much of the build the ticks speak for, `gap_us` the
        rest, `tick_us` the mean time between two ticks, a long one weighing by its length, and `held_error_us` one
        standard deviation of `held_us`, by how what was out differs from tick to tick. None when no two near ticks counted the vault, or a broker dealt its tokens to the elements."""
        if self.brokered:
            return None
        offset = statistics.median(self.offsets) if self.offsets else 0.0  # a lost row makes one of them wrong
        live = _Spans(heapq.merge(self.metered.shifted(0.0), self.booked.shifted(offset)))
        beside = unused = counted = held = squared = varied = 0.0
        mine = _Level((t - offset, more) for t, more in self.steps)
        for a, b, tokens, out, moved in self._ticks():
            counted += b - a
            squared += (b - a) ** 2
            varied += ((b - a) * moved) ** 2 / 2
            held += out * (b - a) - mine.within(a, b)
            unused += tokens * (b - a)
            beside += tokens * live.within(a, b) if tokens else 0.0
        if not counted:
            return None
        figures = {"beside_client_us": beside, "no_client_us": unused - beside}
        if self.open or self.holders:
            figures = dict.fromkeys(figures)
        figures |= {"unused_us": unused, "held_us": max(0.0, held), "counted_us": counted}
        figures["gap_us"] = max(self.at) - min(self.at) - counted
        figures |= {"tick_us": squared / counted, "held_error_us": varied**0.5}
        return {name: None if value is None else round(value * 1e6) for name, value in figures.items()}

    def _ticks(self) -> Iterator[tuple]:
        ticks = sorted(zip(self.at, self.free, self.lent))
        for (a, was, out), (b, now, then) in zip(ticks, ticks[1:]):
            if min(was, now, out, then) >= 0 and 0 < b - a <= GAP_S:
                yield a, b, (was + now) / 2, (out + then) / 2, then - out


def _row() -> dict:
    return {
        "clients": 0,
        "slots_peak": None,
        "slot_time_us": None,
        "wait_us": None,
        "unread": 0,
        "wait_unread": 0,
        "lone_makes": 0,
    }


def _add(have: Optional[int], more: Optional[int]) -> Optional[int]:
    return have if more is None else (have or 0) + more


def _count(row: dict, most: int, held_us: int, wait_us: Optional[int]) -> None:
    row["clients"] += 1
    row["slots_peak"] = max(row["slots_peak"] or 0, most)
    row["slot_time_us"] = _add(row["slot_time_us"], held_us)
    row["wait_us"] = _add(row["wait_us"], wait_us)
    row["wait_unread"] += wait_us is None


class _Spans:
    """A union of spans, kept merged as they come, and how much of another span it covers."""

    def __init__(self, spans: Iterable = ()) -> None:
        self.starts, self.ends = array("d"), array("d")
        for a, b in spans:
            self.add(a, b)

    def add(self, a: float, b: float) -> None:
        first, past = bisect.bisect_left(self.ends, a), bisect.bisect_right(self.starts, b)
        if first < past:
            a, b = min(a, self.starts[first]), max(b, self.ends[past - 1])
        self.starts[first:past], self.ends[first:past] = array("d", (a,)), array("d", (b,))

    def shifted(self, by: float) -> Iterator[tuple]:
        return ((a - by, b - by) for a, b in zip(self.starts, self.ends))

    def within(self, a: float, b: float) -> float:
        total, i = 0.0, bisect.bisect_right(self.ends, a)
        while i < len(self.starts) and self.starts[i] < b:
            total += min(b, self.ends[i]) - max(a, self.starts[i])
            i += 1
        return total


class _Level:
    """Tokens held, from its steps, and their integral over a span."""

    def __init__(self, steps: Iterable) -> None:
        self.times, self.levels, self.sums = array("d"), array("q"), array("d")
        for t, more in sorted(steps):
            last = (t - self.times[-1]) * self.levels[-1] + self.sums[-1] if self.times else 0.0
            self.levels.append((self.levels[-1] if self.levels else 0) + more)
            self.times.append(t)
            self.sums.append(last)

    def _until(self, t: float) -> float:
        i = bisect.bisect_right(self.times, t) - 1
        return self.sums[i] + self.levels[i] * (t - self.times[i]) if i >= 0 else 0.0

    def within(self, a: float, b: float) -> float:
        return self._until(b) - self._until(a)


def summarize_jobserver_slots(rows: Iterable, named: Optional[dict] = None) -> Optional[dict]:
    """The ledger's `jobserver_slots`, or None where no row carries a client, a lone make or a counted tick."""
    slots = Slots()
    for row in rows or ():
        slots.take(row)
    seen = slots.sums or slots.open or slots.holders or slots.alone or len(slots.at)
    return slots.read(named) if seen else None
