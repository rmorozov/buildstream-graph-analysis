"""UX-1519: the wrapper-holder audit - the ledger tail of open `acquire` rows and whether a holder's
process is gone, read from `/proc` in its own pid namespace.
"""

import heapq
import itertools
import os
from collections import OrderedDict
from collections.abc import Iterable
from typing import Callable, Optional, Union

from ._io import _TAIL_MAX, _acquires_landed, _json_objects, _landed_rows
from ._jsonl import iter_jsonl_rows, regular_file

#: UX-1462 review 2: `_HolderTail` reads a backlog this much at a time, never whole.
_TAIL_CHUNK = 1 << 18


_ROW_KEEP = 8192  # token.c's ROW_MAX: a whole row, since a relay's rows share their last 64 bytes
_LINE_MAX = 1 << 20  # UX-1541: a newline-free run past this is one malformed line, dropped, never held


class _Open:
    """UX-1584: one key's open holds `(seq, tokens, tool, element, fifo)` by acquire `element`, each oldest first by
    `seq`, and their tokens summed - a row costs the holds it closes, never every hold nor every element."""

    __slots__ = ("_count", "_newest", "of", "tokens")

    def __init__(self) -> None:
        self.of: dict[str, OrderedDict] = {}
        self.tokens = self._count = 0
        self._newest: list = []  # `(-seq, element)` of every hold added, a dropped one's popped when it is on top

    def add(self, hold: tuple, oldest: bool = False) -> None:
        held = self.of.setdefault(hold[3], OrderedDict())
        held[hold[0]] = hold
        if oldest:
            held.move_to_end(hold[0], last=False)
        self.tokens, self._count = self.tokens + hold[1], self._count + 1
        heapq.heappush(self._newest, (-hold[0], hold[3]))
        if len(self._newest) > 2 * self._count + 64:  # dropped holds' entries past half: rebuilt, O(1) amortized
            self._newest = [(-seq, element) for element, holds in self.of.items() for seq in holds]
            heapq.heapify(self._newest)

    def drop(self, hold: tuple) -> None:
        """`hold` itself, never another of its `seq` - a stale copy of a hold a relay release shrank drops nothing."""
        held = self.of.get(hold[3])
        if held is None or held.get(hold[0]) != hold:
            return
        del held[hold[0]]
        self.tokens, self._count = self.tokens - hold[1], self._count - 1
        if not held:
            del self.of[hold[3]]

    def newest(self) -> tuple:
        while (hold := self.of.get(self._newest[0][1], {}).get(-self._newest[0][0])) is None:
            heapq.heappop(self._newest)
        return hold

    def oldest(self, of: Optional[str] = None) -> Iterable[tuple]:
        """`of`'s holds oldest first, or every element's merged by `seq`."""
        if of is not None:
            return iter(self.of.get(of, {}).values())
        return heapq.merge(*(held.values() for held in self.of.values()))

    def holds(self) -> list:
        return list(self.oldest())


_LET_GO_KEEP = 256


class _HolderTail:
    """UX-852: `outstanding` is `{(pid, inv, pidns[, start]): (tool, tokens, element)}`
    for every wrapper `acquire` row not yet closed by a `release`, `leaked`
    or `closed` row; other rows are skipped. UX-1451: a pid is only unique
    within its sandbox's pid namespace, so the key carries both; `element`
    is the sandbox's own `BST_TRACE_ELEMENT`, empty on a host wrapper.
    UX-1459: `refresh` reads only the complete rows past `offset`, carrying
    the state, and starts over on a file that is not the one it read.
    UX-1528: a read that fails answers None, never the tail it read last.
    UX-1533: `holds` keeps each key's open acquires oldest first by `seq`, the
    ledger's acquire rows read through it; a `leaked` or `closed` row closes only
    those its `seq` reaches, never an acquire read after the audit judged it.
    UX-1584: kept per key as an `_Open`, `holds` the lists it reads as."""

    def __init__(self, path: str):
        self.path = path
        self.offset = 0
        self.inode: Optional[int] = None
        self.seen = False  # UX-1528: the path existed at some open, read or not
        self.last_line = b""  # the last row read, up to `_ROW_KEEP` bytes of it, ending at `last_end`
        self.last_end = 0
        self.outstanding: dict[tuple, tuple[str, int, str]] = {}
        self._open: dict[tuple, _Open] = {}
        self.acquires = 0
        self.malformed = 0  # UX-1541: lines lost, a run past `_LINE_MAX` among them
        self._dropping = False  # inside a line past `_LINE_MAX`, read up to its newline and dropped
        self.forgotten: dict[tuple, dict] = {}  # UX-1642: per holder, open when a replaced ledger restarted the tail
        self.torn = False  # UX-1536 review: the last read ended inside a line, which a stop's own row would glue
        self.restarts = 0  # UX-1642 review: every start over - a row landed after the last read is lost with it
        self.acquire_rows = 0  # UX-1643: every `acquire` row parsed since the last start, against its writers' count
        self.unread = False  # UX-1723: the last refresh read no ledger it could book
        self.counted = 0  # UX-1665: the most `<ledger>.acquires` ever read, each read before the ledger's
        self.acquired: dict[tuple, int] = {}  # UX-1663: per acquire `(element, fifo)` (UX-1721), since the last start,
        self.released: dict[tuple, int] = {}  # the tokens its acquire rows took and its holds released
        self.let_go: dict[tuple, dict] = {}  # UX-2083: `released`, per key of this pid namespace: its bytes follow it
        self._let_go_max = _LET_GO_KEEP
        #: UX-2730: (which file, a size of it) -> the last acquire `seq` whose row ends by it
        self.marks: dict[tuple[int, int], int] = {}  # a size below 0: unknown, no later row's
        self._row_end = 0  # the byte the row being applied ends at

    def mark(self) -> tuple[int, int]:
        """UX-2730: the ledger's size now, for `marks` once a refresh reads that far; -1, unknown, covers the rows read
        already."""
        try:
            at = (self.restarts, os.stat(self.path).st_size)
        except OSError:
            at = (self.restarts, -1 - self.acquires)
        self.marks.setdefault(at, self.acquires)
        return at

    def refresh(self) -> Optional[dict[tuple, tuple[str, int, str]]]:
        self.counted = max(self.counted, _acquires_landed(self.path))
        self.unread = True
        try:
            with open(self.path, "rb", opener=regular_file) as handle:
                stat = os.fstat(handle.fileno())  # UX-1646: one look, the identity checked is the one recorded
                if not self._same_file(handle, stat):
                    self._restart()
                check, before = (self.last_end, self.last_line), self._state()
                left = self._read(handle, stat)
                if check[1] and os.pread(handle.fileno(), len(check[1]), check[0] - len(check[1])) != check[1]:
                    self._restore(before)  # UX-1646 review: replaced between the check and the read - read it whole
                    self._restart()
                    left = self._read(handle, os.fstat(handle.fileno()))
                if left > _TAIL_MAX:  # UX-1528 review: the rest is read by the next refresh; this one is unread
                    self.seen = True
                    return None
        except FileNotFoundError:
            self.unread = self.seen
            return None if self.seen else self.outstanding  # a ledger never written holds no acquire
        except OSError:
            self.seen = True  # a path that failed to open exists: deleted later, it is not a never-written one
            return None
        self.seen, self.unread = True, False
        return self.outstanding

    def _read(self, handle, stat: os.stat_result) -> int:
        """Apply the rows from `offset` to the size `stat` gave; the bytes left past `offset` then."""
        self.inode, left = stat.st_ino, stat.st_size - self.offset
        handle.seek(self.offset)
        carry: list[bytes] = []
        budget = min(left, _TAIL_MAX)
        while budget > 0 and (chunk := handle.read(min(_TAIL_CHUNK, budget))):  # UX-1462 review 2: bounded
            budget -= len(chunk)
            self._take(carry, chunk)
        if last := _landed_rows(b"".join(carry)):  # UX-1512 review 2: landed through its `}`
            self._apply_line(b"".join(carry), self.offset)
            self._advance(b"".join(carry))
        self.torn = any(carry) and not last
        return left

    def _gave_back(self, key: tuple) -> dict:
        """`let_go[key]`; the dead are dropped each time the living double, so a long ledger is not kept whole."""
        if key not in self.let_go and len(self.let_go) >= self._let_go_max:
            self.let_go = {k: gave for k, gave in self.let_go.items() if not _holder_is_gone(*k[:3])}
            self._let_go_max = max(_LET_GO_KEEP, 2 * len(self.let_go))
        return self.let_go.setdefault(key, {})

    def _restart(self) -> None:
        self._forget()
        self.offset, self.last_line, self.last_end, self.outstanding, self._open = 0, b"", 0, {}, {}
        self.acquires, self.acquire_rows, self._dropping = 0, 0, False
        self.marks = {}  # UX-2730: sizes of a file that is gone cover none of this one's
        self.acquired, self.released, self.let_go = {}, {}, {}  # UX-1663: counted again from the file read now

    @property
    def holds(self) -> dict[tuple, list[tuple[int, int, str, str]]]:
        """Each key's open `(seq, tokens, tool, element, fifo)`, oldest first."""
        return {key: opened.holds() for key, opened in self._open.items()}

    def _state(self) -> tuple:
        """What a `_restart` after `_restore` keeps: the holders it forgets, the lines lost (UX-1584: the holds it
        drops are never copied)."""
        return dict(self.outstanding), self.malformed, dict(self.acquired), dict(self.released)

    def _restore(self, state: tuple) -> None:
        self.outstanding, self.malformed, self.acquired, self.released = state

    def _take(self, carry: list[bytes], chunk: bytes) -> None:
        """Apply the complete rows of `carry` and `chunk`; a half-written last row waits for its newline in `carry`.
        UX-1541: only `chunk` is searched, and `carry` joined once a line completes, so a refresh is linear."""
        if self._dropping:
            end = chunk.find(b"\n") + 1
            self._advance(chunk[: end or len(chunk)])
            if not end:
                return
            self._dropping, chunk = False, chunk[end:]
        complete = chunk.rfind(b"\n") + 1
        if not complete:
            if sum(map(len, carry)) + len(chunk) > _LINE_MAX:  # the run is one malformed line: dropped, counted once
                self.malformed, self._dropping = self.malformed + 1, True
                for piece in carry + [chunk]:
                    self._advance(piece)
                carry.clear()
            else:
                carry.append(chunk)
            return
        read = b"".join(carry + [chunk[:complete]])
        start = self.offset
        for line in read.splitlines(keepends=True):
            self._apply_line(line, start)
            start += len(line)
        self._advance(read)
        carry[:] = [chunk[complete:]] if complete < len(chunk) else []

    def _apply_line(self, line: bytes, start: int) -> None:
        """Each row of a line that starts at `start`; one is down once its `}` is, its newline may be a later write's."""
        ends: Optional[list] = [] if self.marks else None
        for at, row in enumerate(_json_objects(line, ends)):
            self.malformed += row is None  # UX-1536: named at stop; a malformed line is never resynced
            if ends and row is not None:
                self._row_end = start + ends[at]
            self._apply(row)

    @property
    def lost(self) -> int:
        """UX-1536: ledger lines lost - the malformed ones, and a torn last line, read as one at stop."""
        return self.malformed + self.torn

    def _forget(self) -> None:
        """UX-1642: a replaced ledger's rows are not the ones read; the holders read are named, never refilled."""
        self.restarts += 1
        for key, (tool, tokens, element) in self.outstanding.items():
            self.forgotten[key] = {
                "pid": key[0],
                **_holder_fields(key),
                "tool": tool,
                "tokens": tokens,
                "element": element,
            }

    def _advance(self, read: bytes) -> None:
        self.offset += len(read)
        text = read.rstrip(b"\n")
        if text:  # blank lines are framing: the last row read stays the check
            self.last_line, self.last_end = (
                text.rsplit(b"\n", 1)[-1][-_ROW_KEEP:],
                self.offset - (len(read) - len(text)),
            )

    def _same_file(self, handle, stat: os.stat_result) -> bool:
        """The inode read before, at least `offset` long, still holding the last row read where it was."""
        if (self.inode is not None and stat.st_ino != self.inode) or stat.st_size < self.offset:
            return False
        if not self.last_line:
            return True
        handle.seek(self.last_end - len(self.last_line))
        return handle.read(len(self.last_line)) == self.last_line

    def _apply(self, row: Optional[dict]) -> None:
        if row is None:  # a malformed row moves no holder
            return
        try:
            event = row["event"]
            self.acquire_rows += event == "acquire"
            key = _row_key(row)
            relay = "subpool" in row or row.get("tool") == "dtlto"  # UX-1651: one token a row
            tokens = int(row["tokens"]) if event == "acquire" or relay and event == "release" else 0
            opened = self._open.get(key)
            if event == "acquire":
                fifo = str(row.get("fifo") or "")  # UX-1721: the FIFO it read, which places an untagged hold
                hold = (self.acquires + 1, tokens, row["tool"], str(row.get("element") or ""), fifo)
                self.acquires += 1
                self.marks |= {at: self.acquires for at in self.marks if self._row_end <= at[1]}
                self.acquired[hold[3:5]] = self.acquired.get(hold[3:5], 0) + tokens
                (opened or self._open.setdefault(key, _Open())).add(hold)  # UX-1552: a reused key keeps its earlier
            elif event == "release" and opened:  # a release closes the newest acquire alone
                newest = opened.newest()
                taken = _less_newest(opened, tokens) if relay else [(newest, newest[1])]  # UX-1543: one token each
                if not relay:
                    opened.drop(newest)
                gone = {} if _namespace_unsure(key) else self._gave_back(key)
                for hold, held in taken:  # UX-1663: what each element's holds gave back, by the FIFO read (UX-1721)
                    for counts in (self.released, gone):
                        counts[hold[3:5]] = counts.get(hold[3:5], 0) + held
            elif event in ("leaked", "closed") and opened:
                if not _closing(opened, row, event):
                    return
            else:
                return
            self._sync(key)
        except (ValueError, KeyError, TypeError, AttributeError):  # UX-1455: a sandbox-exit row has `pid: null`
            return

    def _sync(self, key: tuple) -> None:
        """`outstanding[key]` from its holds: the newest's tool and element, every open one's tokens."""
        opened = self._open.get(key)
        if not opened or not opened.of:
            self._open.pop(key, None)
            self.outstanding.pop(key, None)
            return
        newest = opened.newest()
        self.outstanding[key] = (newest[2], opened.tokens, newest[3])

    def scopes(self, key: tuple) -> list:
        """UX-1552: the key's holds by acquire `element`, the newest's first - each refunded apart, so one
        sandbox's never rides another's refund (F1), and every dead one is settled (breaker 2)."""
        opened = self._open.get(key)
        groups = sorted(opened.of.values(), key=lambda held: -next(reversed(held))) if opened else []
        return [list(held.values()) for held in groups]

    def close(self, key: tuple, holds: list) -> dict:
        """UX-1552: exactly `holds` of `key`, one `element`, closed whether or not their row lands; the row's
        `seq` and `of` - every hold of that element through `seq`, so each reader closes the same ones."""
        opened = self._open.get(key)
        if opened is not None:
            for hold in holds:
                opened.drop(hold)
        self._sync(key)
        return {"seq": holds[-1][0], "of": holds[-1][3]}

    def settle(self, key: tuple, tool: str, owed: int, landed: int, of: Optional[str] = None) -> dict:
        """A refill closes the key's holds of `of` (the newest's, by default) at once, or leaves them owed the rest,
        whether or not its row lands; the row's `seq` names the newest acquire it closes (UX-1533), `of` (UX-1552)."""
        mine = next((group for group in self.scopes(key) if of is None or group[-1][3] == of), [])
        return self.settle_run(key, tool, owed, landed, mine)

    def settle_run(self, key: tuple, tool: str, owed: int, landed: int, mine: list) -> dict:
        """`settle` for exactly the holds `mine` (UX-1832: a run of one source, not the whole scope)."""
        if not mine:
            self._open.pop(key, None)
            if landed < owed:
                self._open.setdefault(key, _Open()).add((0, owed - landed, tool, "", ""))
            self._sync(key)
            return {}
        closes = self.close(key, mine)
        if landed < owed:  # the element's every hold closed: the rest owed is its only one
            rest = _real_last(mine)
            self._open.setdefault(key, _Open()).add((rest[0], owed - landed, tool, *rest[3:]), oldest=True)
            self._sync(key)
        return closes


def _closing(opened: _Open, row: dict, event: str) -> bool:
    """Close the holds a `leaked` or `closed` row names; False when it closes none. UX-1552: those of its `of`
    element (any, on a row without one), oldest first through its `seq`, as many as its `tokens` cover, at
    least one - `ledger._Pairing`'s rule; a `shortfall` closes them all and leaves that much owed (UX-1457)."""
    bound = row.get("seq")
    reach = bound if isinstance(bound, int) and not isinstance(bound, bool) else opened.newest()[0]
    scope = opened.oldest(str(row.get("of") or "") if "of" in row else None)
    short = row.get("shortfall") if event == "leaked" else None
    short = short if isinstance(short, int) and short > 0 else 0
    closed = (
        list(itertools.takewhile(lambda h: h[0] <= reach, scope))
        if short
        else _covered(scope, reach, row.get("tokens"))
    )
    for hold in closed:
        opened.drop(hold)
    if closed and short:  # older than every hold its scope keeps: first among its element's
        rest = _real_last(closed)
        opened.add((rest[0], short, *rest[2:]), oldest=True)
    return bool(closed)


def _real_last(holds: list) -> tuple:
    """UX-1907: the hold a partial refund's unpaid rest takes its FIFO from - the last non-zero one, its tokens
    having left that pool; a zero-token hold names no pool it took from."""
    real = [hold for hold in holds if hold[1]]
    return real[-1] if real else holds[-1]


def _row_key(row: dict) -> tuple:
    """`(pid, inv, pidns)`, and UX-1534's `start` when the row carries one: a reused pid is another holder."""
    key = (int(row["pid"]), str(row.get("inv") or ""), str(row.get("pidns") or ""))
    start = row.get("start")
    return (*key, start) if isinstance(start, int) and not isinstance(start, bool) and start > 0 else key


def _covered(holds: Iterable, reach: int, tokens: object) -> list:
    """UX-1552: the holds a closing row's `tokens` cover, oldest first through `reach`, at least one -
    `ledger._Pairing`'s rule, so the two readers agree; the rest stay open."""
    left = tokens if isinstance(tokens, int) and not isinstance(tokens, bool) and tokens > 0 else 0
    taken: list = []
    for hold in holds:
        if hold[0] > reach or taken and hold[1] > left:
            break
        taken.append(hold)
        left -= hold[1]
    return taken


def _less_newest(opened: _Open, tokens: int) -> list:
    """`tokens` taken from `opened`'s newest holds first; each hold touched, with what it gave."""
    taken = []
    while opened.of and tokens > 0:
        seq, held, *rest = newest = opened.newest()
        opened.drop(newest)
        if held > tokens:
            opened.add((seq, held - tokens, *rest))  # its element's newest: back at the end
        taken.append((newest, min(held, tokens)))
        tokens -= held
    return taken


def _outstanding_wrapper_holders(ledger_path: str) -> dict[tuple, tuple[str, int, str]]:
    """`_HolderTail`'s holders, read once from the start of `ledger_path`."""
    return _HolderTail(ledger_path).refresh() or {}


def _erased(holders: _HolderTail, landed: int) -> dict:
    """UX-1643: `erased`, the `acquire` rows its writers counted (`landed`, read before the tail) that it never
    parsed - a truncate to the size it had read erases a row and leaves no trace in the file."""
    erased = max(landed, holders.counted) - holders.acquire_rows  # UX-1665: a count cut keeps its last reading
    return {"erased": erased} if erased > 0 and not holders.restarts else {}


def _forgotten_fields(holders: _HolderTail) -> dict:
    """UX-1642: a final row's `restarted` and `forgotten` once the tail started over, else nothing."""
    if not holders.restarts:
        return {}
    return {"restarted": holders.restarts, "forgotten": list(holders.forgotten.values())}


def _closed_empty(holders: "_HolderTail", key: tuple, tool: str, own: str) -> dict:
    """UX-1657: a dead holder owing no token closes with a zero-token `closed` row - no refund, so no `leaked`."""
    group = next((group for group in holders.scopes(key) if group[-1][3] == own), [])
    closes = holders.close(key, group) if group else {}
    return (
        {"event": "closed", "tool": tool, "pid": key[0], "tokens": 0, "cause": "dead_holder"}
        | _holder_fields(key)
        | closes
    )


def _holder_fields(key: tuple) -> dict:
    """UX-1451: the `inv`/`pidns` (and UX-1534's `start`) a `leaked` row repeats so it
    closes the same key; absent on rows from a wrapper that ran on the host."""
    fields = (("inv", key[1]), ("pidns", key[2]), ("start", key[3] if len(key) > 3 else None))
    return {name: value for name, value in fields if value}


def _status_fields(path: str, last: str = "") -> dict[str, str]:
    """A `/proc/<pid>/status`, `{field: value}`, its lines up to `last` when it is given; UX-1720: a comm not UTF-8
    (`PR_SET_NAME` takes any byte) escaped."""
    fields = {}
    with open(path, encoding="utf-8", errors="surrogateescape") as status:
        for line in status:
            name, colon, value = line.partition(":")
            if colon:
                fields[name] = value
            if name == last:
                break
    return fields


def _nspid(fields: dict[str, str]) -> tuple[list[int], Optional[int]]:
    """A process's pids, outermost namespace first, and its PPid (None if absent); `[]` for a zombie, which
    holds no fd and so no token."""
    ppid = int(fields["PPid"]) if fields.get("PPid", "").strip().isdigit() else None
    if fields.get("State", "").strip().startswith("Z"):
        return [], ppid
    return [int(field) for field in fields["NSpid"].split()], ppid


#: UX-1582: `{pid: (st_dev, st_ino, st_ctime_ns, depth)}` of a /proc entry a scan found at that depth or above, or
#: a zombie; a process's pid namespace is fixed for its life, and a pid reused is a new inode
_SHALLOW: dict[int, tuple] = {}
_ABOVE = ()  # `_read_entry`'s answer for a process at this depth or above, or a zombie: no member, ever


def _identity(info: Optional[os.stat_result], depth: int) -> Optional[tuple]:
    ino = getattr(info, "st_ino", None)
    return None if ino is None else (getattr(info, "st_dev", None), ino, getattr(info, "st_ctime_ns", None), depth)


def _scan_one(proc: str, pid: int, scan: tuple, shallow: dict) -> Optional[tuple]:
    """One /proc entry for `_pid_namespace_members`, whatever its euid (UX-1547), `scan` its `(host ns, depth,
    fsuid)`: `_read_entry`'s answer, `None` for one above. UX-1582: an entry whose stat identity a scan found
    above is not read again."""
    host, depth, me = scan
    try:
        info: Optional[os.stat_result] = os.stat(f"{proc}/{pid}")
    except (FileNotFoundError, ProcessLookupError):
        return None
    except OSError:
        info = None
    identity = _identity(info, depth)
    if identity is not None and _SHALLOW.get(pid) == identity:
        shallow[pid] = identity
        return None
    seen = _read_entry(proc, pid, host, depth, info is not None and info.st_uid != me)
    if seen == _ABOVE and identity is not None:
        shallow[pid] = identity
    return seen or None


def _read_entry(proc: str, pid: int, host: str, depth: int, other: bool) -> Optional[tuple]:
    """`(ns, NSpid, PPid, start)` for a process below this namespace, `ns` None when its link is refused;
    `(ns or "*", None)` when it cannot be inventoried; `_ABOVE`, or `None` when it vanished. `start` is read
    first: a later read of the same start proves the pid was this process throughout. UX-1582: an `other`
    euid's entry, its link refused, is read for its depth first - one status read where it is above."""
    entry = f"{proc}/{pid}"
    if other and _depth_at_most(entry, depth):
        return _ABOVE
    start = _start_time(pid, proc)
    try:
        ns: Optional[str] = os.readlink(f"{entry}/ns/pid")
    except (FileNotFoundError, ProcessLookupError):
        return None
    except OSError:
        ns = None
    if ns == host:
        return _ABOVE
    try:
        nspid, ppid = _nspid(_status_fields(f"{entry}/status"))
    except (FileNotFoundError, ProcessLookupError):
        return None
    except (OSError, KeyError):  # UX-1523: a status without NSpid vouches for no namespace either
        return (ns or "*", None)
    if not nspid or len(nspid) <= depth:
        return _ABOVE
    return (ns, nspid, ppid, start)


def _depth_at_most(entry: str, depth: int) -> bool:
    """UX-1582: a process at this depth or above, or a zombie, by one status read; False when it is deeper or
    its status cannot tell - the full read decides."""
    try:
        return len(_nspid(_status_fields(f"{entry}/status", "NSpid"))[0]) <= depth
    except (OSError, KeyError):
        return False


def _pid_namespace_members(proc: str = "/proc") -> tuple[dict[str, set[int]], set]:
    """UX-1451: `{ns/pid link: innermost pids}` for the processes in a pid
    namespace below this one's, and what that inventory cannot vouch for: a
    namespace holding a process whose status was unreadable, `*` when a
    process's namespace and depth were both unreadable, and `(ns, pid)` when
    a process whose `ns` link was refused may be `pid` of `ns` (UX-1547), and
    `*` when the mount hides another euid's process (UX-1581). A process
    that vanished mid-scan, at this one's depth or above, or a zombie, is
    no member of a sandbox of ours."""
    try:
        me = _status_fields(f"{proc}/self/status")
    except OSError:
        me = {}
    try:
        depth = len(_nspid(me)[0])
    except KeyError:
        depth = 1
    unknown: set = {"*"} if _proc_hides(proc, me) else set()
    uid, shallow, procs = me.get("Uid", "").split()[3:4], {}, {}
    scan = (_host_pid_namespace(), depth, int(uid[0]) if uid else None)
    for entry in filter(str.isdigit, os.listdir(proc)):
        seen = _scan_one(proc, int(entry), scan, shallow)
        if seen is None:
            continue
        if seen[1] is None:
            unknown.add(seen[0])
        else:
            procs[int(entry)] = seen
    _SHALLOW.clear()
    _SHALLOW.update(shallow)
    members: dict[str, set[int]] = {}
    depths: dict[str, int] = {}
    for ns, nspid, _ppid, _start in procs.values():
        if ns:
            members.setdefault(ns, set()).add(nspid[-1])
            depths[ns] = len(nspid)
    for pid, (ns, *_rest) in procs.items():
        if not ns:
            _place_blind(pid, procs, (members, depths, unknown), proc)
    return members, unknown


_CAP_SYS_PTRACE = 19
_SHOWS = ("0", "off")  # hidepid values that hide nothing; 1/noaccess, 2/invisible, 4/ptraceable hide
_INITIAL = ["0", "0", "4294967295"]  # an id map's one line in the initial user namespace


def _proc_hides(proc: str, me: dict[str, str]) -> bool:
    """UX-1581: whether `proc`'s mount may hide or refuse another euid's process to this one: its `hidepid`,
    unless CAP_SYS_PTRACE or (for 1 and 2) its `gid=` exempts us - each only in the initial user namespace,
    where the cap reaches every process and `gid=` is our gid. Any read that fails: it may."""
    try:
        options = _mount_options(proc)
        if options is None:
            return True
        hidepid = options.get("hidepid", "0")
        if hidepid in _SHOWS:
            return False
        if int(me.get("CapEff", "0").strip() or "0", 16) >> _CAP_SYS_PTRACE & 1 and _initial(proc, "uid_map"):
            return False
        groups = [*me.get("Gid", "").split()[3:4], *me.get("Groups", "").split()]
        gid = hidepid not in ("4", "ptraceable") and options.get("gid") in groups
        return not (gid and _initial(proc, "gid_map"))
    except (OSError, ValueError):
        return True


def _mount_options(proc: str) -> Optional[dict[str, str]]:
    """UX-1581: the super options of the mount `proc` is, its mountinfo line found by its mount id; None when
    either is not read."""
    fd = os.open(proc, os.O_PATH | os.O_DIRECTORY)
    try:
        info = _proc_text(f"{proc}/self/fdinfo/{fd}").split()
    finally:
        os.close(fd)
    mnt_id = info[info.index("mnt_id:") + 1] if "mnt_id:" in info[:-1] else None
    for line in _proc_text(f"{proc}/self/mountinfo").splitlines():
        if mnt_id is not None and line.split(" ", 1)[0] == mnt_id:
            options = (line.partition(" - ")[2].split() or [""])[-1]  # the last field: a source may be empty
            return {name: value for name, _eq, value in (o.partition("=") for o in options.split(","))}
    return None


def _initial(proc: str, name: str) -> bool:
    """Whether `{proc}/self/<name>` (`uid_map`, `gid_map`) is the initial user namespace's identity map."""
    return [line.split() for line in _proc_text(f"{proc}/self/{name}").splitlines()] == [_INITIAL]


def _proc_text(path: str) -> str:
    """A /proc file's text, a byte that is not UTF-8 escaped, never raised."""
    with open(path, encoding="utf-8", errors="surrogateescape") as handle:
        return handle.read()


def _same_depth_parent(pid: int, procs: dict, proc: str) -> tuple[Optional[int], bool]:
    """`(its parent, True)` when that parent is at its depth and provably the process the scan read - started no
    later than it, and still the start the scan read; `(None, True)` at a shallower or absent parent;
    `(None, False)` when it cannot be proved."""
    _ns, nspid, ppid, start = procs[pid]
    parent = procs.get(ppid)
    if parent is None or len(parent[1]) != len(nspid):
        return None, True
    if start is None or parent[3] is None or parent[3] > start or _start_time(ppid, proc) != parent[3]:
        return None, False  # its pid reused between the two reads, or no start to tell by
    return ppid, True


def _place_blind(pid: int, procs: dict, books: tuple, proc: str) -> None:
    """UX-1547: a parent at a process's own depth shares its namespace; else its topmost same-depth ancestor,
    a pid 1, is its namespace's - so it may be only a namespace of its depth whose pid 1 is not seen."""
    members, depths, unknown = books
    nspid = procs[pid][1]
    top, seen, proved = pid, {pid}, True
    while True:
        if procs[top][0]:
            members[procs[top][0]].add(nspid[-1])
            return
        parent, proved = _same_depth_parent(top, procs, proc)
        if parent is None or parent in seen:
            break
        top = parent
        seen.add(top)
    root = proved and procs[top][1][-1] == 1
    for ns, ns_depth in depths.items():
        if ns_depth == len(nspid) and not (root and 1 in members[ns]):
            unknown.add((ns, nspid[-1]))


def _host_pid_namespace() -> str:
    try:
        return os.readlink("/proc/self/ns/pid")
    except OSError:
        return ""


def _holder_is_gone(
    pid: int, inv: str = "", pidns: str = "", members: Union[Callable[[], tuple], tuple, None] = None
) -> bool:
    """UX-852: `kill(pid, 0)` raising `ProcessLookupError` is the
    liveness test - any other outcome (alive, or a signal this process
    may not send) is treated as "cannot tell", not as gone.
    UX-1451: a holder in another pid namespace (`--unshare-pid`) names
    a pid the host cannot signal: it is gone when its sandbox
    invocation is, or when its namespace was fully inventoried with
    members and none of them is that pid; otherwise "cannot tell". A
    sandbox with no `readlink` records no namespace: its invocation
    alone decides."""
    host_ns = _host_pid_namespace() or pidns
    sandbox_gone = inv.isdigit() and _holder_is_gone(int(inv))
    if pidns and pidns != host_ns:
        if sandbox_gone:
            return True
        walked = members() if callable(members) else members or _pid_namespace_members()  # UX-1459: walked on need
        table, unknown = walked
        if pidns in unknown or "*" in unknown or (pidns, pid) in unknown:
            return False
        in_ns = table.get(pidns)
        return bool(in_ns) and pid not in in_ns
    if inv.isdigit() and not pidns:
        return sandbox_gone
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except OSError:
        return False
    return _is_zombie(pid)


def _is_zombie(pid: int) -> bool:
    """UX-1462 review 4: a killed, unreaped holder (state `Z`) still answers `kill(pid, 0)` - it is gone. UX-1821: a
    stat gone since that answer is a reap when the pid no longer answers; a `/proc` not this process's vouches nothing."""
    try:
        if os.readlink("/proc/self") != str(os.getpid()):
            return False
        with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as handle:
            stat = handle.read()
    except FileNotFoundError:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        except OSError:
            return False
        return False
    except OSError:
        return False
    return stat.rpartition(")")[2].split()[:1] == ["Z"]


def _start_time(pid: int, proc: str = "/proc") -> Optional[int]:
    """UX-1530 review: `/proc/<pid>/stat`'s starttime (field 22); None when unreadable."""
    try:
        with open(f"{proc}/{pid}/stat", encoding="utf-8", errors="replace") as handle:
            return int(handle.read().rpartition(")")[2].split()[19])
    except (OSError, IndexError, ValueError):
        return None


def _shim_is_gone(pid: int, start: Optional[int]) -> bool:
    """UX-1530 review: `_holder_is_gone`, or a pid started since it was first seen - another process's now."""
    return _holder_is_gone(pid) or start is not None and _start_time(pid) not in (start, None)


_RELAY = "make-relay"  # token.c's `g_tool` for a relay, attached or not, and its hand-off's holder


def _tokens_are_free(key: tuple, tool: str, members: Callable[[], tuple]) -> bool:
    """Whether a holder's tokens are nobody's: its process gone. UX-2043: a relay's tokens run on as copies in the pool
    it fed, past its own death, so they are free only once its sandbox invocation is gone; with none recorded, as any."""
    if tool == _RELAY and key[1].isdecimal():
        return _holder_is_gone(int(key[1])) and not _holder_lives(key)
    return _holder_is_gone(key[0], key[1], key[2], members) or _restarted(key)


def _holder_lives(key: tuple) -> bool:
    """UX-2083: a holder judged by a pid of this namespace, and not gone: one that may outlive a sandbox's exit."""
    return not (_namespace_unsure(key) or _holder_is_gone(*key[:3]) or _restarted(key))


def _gone_holders(holders: _HolderTail) -> list[tuple[tuple, str, int, str]]:
    """UX-1451: the outstanding holders judged gone, as `(key, tool, tokens,
    element)`, with at most one /proc scan shared by every namespaced
    holder of this audit. UX-1451 review: only an acquire the tail still
    holds, unchanged, after the liveness test is returned."""
    walked: list[tuple] = []

    def members() -> tuple:
        if not walked:
            walked.append(_pid_namespace_members())
        return walked[0]

    judged, tail = [], holders.refresh()
    for key, held in list((tail or {}).items()):
        if _tokens_are_free(key, held[0], members):
            judged.append((key, held))
    if not judged or holders.refresh() is None:  # a dead process wrote its last row before it died
        return []
    if holders.restarts:  # UX-1642 review 3: after a restart the books are unknown; a refund on them can mint
        return []
    owed = [(key, held) for key, held in judged if holders.outstanding.get(key) is held]
    return [
        (key, group[-1][2], sum(hold[1] for hold in group), group[-1][3])
        for key, _held in owed
        for group in holders.scopes(key)
    ]


#: UX-1822: a final row's `unknown` when its liveness read could not vouch for a holder it books.
_UNVOUCHED = "a holder the final read could not judge alive or gone: its tokens are unaccounted"


def _judged_at_read(outstanding: dict, withheld: frozenset = frozenset()) -> tuple[dict, bool]:
    """UX-1822: each holder of a tail already read, judged now, after the count that row closes on - `({key: tokens}
    gone, unsure)`, `_gone_holders`' predicate and one namespace scan for them all; unsure when one cannot be judged.
    UX-2220: a holder whose tool is `withheld` is booked alive and unvouched."""
    walked: list[tuple] = []

    def members() -> tuple:
        if not walked:
            walked.append(_pid_namespace_members())
        return walked[0]

    gone, unsure = {}, False
    for key, (tool, tokens, _element) in outstanding.items():
        if tool in withheld:
            unsure = True
        elif _tokens_are_free(key, tool, members):
            gone[key] = tokens
        else:
            unsure = unsure or not _vouched(key, members)
    return gone, unsure


def _vouched(key: tuple, members: Callable[[], tuple]) -> bool:
    """A holder seen alive itself: a member of its namespace's scan, or a host pid this process's own /proc shows
    running - never on an invocation standing for it, nor on a kill a zombie answers."""
    pid, inv, pidns = key[:3]
    if pidns and pidns != (_host_pid_namespace() or pidns):
        table, unknown = members()
        return not ({pidns, "*", (pidns, pid)} & unknown) and pid in table.get(pidns, ())
    if inv and not pidns:
        return False  # only its invocation was looked at
    try:
        if os.readlink("/proc/self") != str(os.getpid()):
            return False
        with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as handle:
            state = handle.read().rpartition(")")[2].split()[:1]
    except OSError:
        return False
    return bool(state) and state != ["Z"]


def _namespace_unsure(key: tuple) -> bool:
    """UX-1451 review: a holder whose pid may be another namespace's - a foreign
    `pidns`, or an invocation that recorded none - cannot be joined on the pid."""
    inv, pidns = key[1], key[2]
    return bool(pidns and pidns != _host_pid_namespace()) or bool(inv and not pidns)


def _restarted(key: tuple) -> bool:
    """UX-1534: a host holder whose pid answers with another start time, both on the initial time namespace's
    clock, is another process's now."""
    if len(key) <= 3 or _namespace_unsure(key):
        return False
    start, offset = _start_time(key[0]), _boottime_ticks()
    return start is not None and offset is not None and start - offset != key[3]


#: `/proc/<pid>/stat`'s clock ticks a second (USER_HZ).
CLK_TCK = os.sysconf("SC_CLK_TCK")


def _boottime_ticks() -> Optional[int]:
    """UX-1534 breaker: `/proc` reads a starttime on its reader's time namespace's clock - this process's boottime
    offset, in ticks; 0 on a kernel with no time namespaces, None when unreadable or not whole ticks (the
    kernel rounds the offset start, not the start alone)."""
    try:
        with open("/proc/self/timens_offsets", encoding="utf-8") as handle:
            for line in handle:
                name, seconds, nanoseconds = line.split()
                if name == "boottime":
                    tick = 10**9 // CLK_TCK
                    return None if int(nanoseconds) % tick else int(seconds) * CLK_TCK + int(nanoseconds) // tick
    except FileNotFoundError:
        return 0
    except (OSError, ValueError):
        return None
    return 0


#: UX-1460 review 2: set in the sandbox only when an audit refunds wrapper holders - the wrapper's
#: refused `release` withholds its tokens for that refund, and pays them back itself with none.
AUDITED_ENV = "BST_TRACE_JOBSERVER_AUDITED"


def wrapper_audit_owned(controller, broker) -> bool:
    """Whether a wrapper holder's open `acquire` will be audited: a broker, or a controller auditing itself."""
    return broker is not None or (controller is not None and not controller.broker_owns_audit)


def _refills_by_cause(path: str) -> tuple[dict, dict]:
    """UX-1462: tokens written back, by what returned them; `surplus` is a mint, never a refill.
    Beside them the last `final` row, `{}` with none - one streamed pass (UX-1462 review)."""
    causes = {"sandbox_exit": 0, "wrapper_audit": 0, "drain_back": 0}
    final: dict = {}
    for row in iter_jsonl_rows(path):
        if not isinstance(row, dict):
            continue
        if row.get("event") == "final":
            final = row
        tokens = row.get("tokens")
        if not isinstance(tokens, int):
            continue
        if row.get("event") == "drain":
            causes["drain_back"] += tokens
        elif row.get("event") == "repaid" and str(row.get("cause")) in causes:  # UX-1462 review 2: a late refill
            causes[str(row["cause"])] += tokens
        elif row.get("event") == "leaked":
            causes["sandbox_exit" if row.get("pid") is None else "wrapper_audit"] += tokens
    return causes, final
