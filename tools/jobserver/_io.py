"""UX-1519: the pool's I/O under its actors - the FIFO, token reads and writes, ledger rows, the
plan/PSI/meminfo readers and the worker-loop guard. Stdlib and its siblings only.
"""

import _signal
import array
import bisect
import contextlib
import dataclasses
import errno
import fcntl
import hashlib
import itertools
import json
import os
import re
import select
import signal
import termios
import threading
import time
import weakref
from stat import S_ISREG
from typing import Optional, Union

from ._jsonl import line_rows, regular_file

_PSI_CPU_PATH = "/proc/pressure/cpu"


_PSI_MEMORY_PATH = "/proc/pressure/memory"


_PSI_SOME_AVG10_RE = re.compile(r"avg10=([\d.]+)")


#: UX-850: `/proc/meminfo`'s own path, parameterised so a guard scripts
#: it away from the host's own.
_MEMINFO_PATH = "/proc/meminfo"


# UX-1282: the cgroup mount and this process's own membership, scripted the same way.
_CGROUP_ROOT = "/sys/fs/cgroup"


_SELF_CGROUP = "/proc/self/cgroup"


#: UX-849: 100ms - an order of magnitude faster than `PoolController`'s
#: own 250ms tick, since a proxy grant only has to beat the sandbox that
#: is about to ask its own `make` to wait on it.
JOBSERVER_BROKER_INTERVAL_S = 0.1


#: UX-1458: an `error` row's text is cut here, so one error cannot grow the ledger by its message.
_ERROR_TEXT_MAX = 200


_TAIL_MAX = 1 << 30  # UX-1528 review: one refresh reads at most this, and never past the size it opened


#: UX-1457: how long one token write waits on a full FIFO before handing back the count that landed.
_PUT_WAIT_S = 0.5


_STOP_GRACE_S = 1.0  # past a worker's own interval, before stop() stops waiting for it


#: UX-1462 review 3: the counts a final row withholds when a worker thread outlived its join.
_UNREAD = dict.fromkeys(("pool", "vault", "lent", "debt", "holders", "outstanding", "refills"))


_OUTLIVED = "a worker thread outlived stop()'s join and may still move tokens"


_UNCOUNTED = "a pool FIFO could not be read at stop: the tokens in it are uncounted"


_UNTAILED = "the ledger could not be read at stop: its holders are uncounted"


_FORGOTTEN = "the ledger was truncated or replaced under the audit: its holders are uncounted"


_ERASED = "the ledger lost acquire rows its writers counted: its holders are uncounted"


#: UX-2236: a False verdict read null under a bst keeper latch that did not read `D`.
_UNARMED = "bst never armed the keeper's C pipe: whether its tree ended clean is unknown"


_UNSEEN = "a bst tree that did not end clean held pool tokens no ledger row names: lost unseen"


#: UX-2654: a signal ended an unpatched build, whose clients write no row for what they held.
_CUT_SHORT = "a signal ended the build: tokens its clients still held are named by no ledger row"


_UNCOUNTABLE = "the vault could not be counted around a bst-scheduler refund: whether it landed is unknown"


#: UX-1643: one byte per landed `acquire` row beside the ledger, so a truncate that erases an unread row is counted.
_ACQUIRES = ".acquires"


def _count_acquire(ledger: str) -> None:
    """UX-1643: after an `acquire` row landed; a byte refused costs the count, never the row (a count low is safe)."""
    try:
        with open(ledger + _ACQUIRES, "ab", buffering=0, opener=regular_file) as handle:
            handle.write(b".")
    except OSError:
        pass


def _acquires_landed(ledger: str) -> int:
    """UX-1643: the `acquire` rows writers counted; 0 for no count. Read before the tail, so every count is a row."""
    try:
        info = os.lstat(ledger + _ACQUIRES)  # a link a sandbox planted is no count; its writers refuse it too
    except OSError:
        return 0
    return max(info.st_size, 1) if S_ISREG(info.st_mode) else 0  # made by a counted row's byte: one at least


#: UX-1462 review 5: a failing FIFO read is tried this many times before it is a failure, never an empty FIFO.
_READ_TRIES = 3


def open_jobserver(n: int, scratch: str, seed: Optional[int] = None) -> tuple[str, int, int]:
    """UX-841: make a FIFO under `scratch`, seed it with `+` tokens, and
    confirm the seed landed by reading the FIFO's own readable byte count
    back (`FIONREAD`) rather than trusting the write call. Returns the
    path, a host-side fd kept open for the FIFO's whole life (UX-679:
    its buffer is discarded once every fd on it closes), and the token
    count written. Cleans up after itself and raises on a mismatch.

    `seed` (UX-858): `n - 1` when omitted, `open_jobserver`'s own prior
    behaviour - `n` is the pool's ceiling (its capacity), not
    necessarily what it should open holding. Clamped at `n - 1`
    (never the full ceiling) so a hand-typed `--jobserver-seed` cannot
    fill the FIFO past what `PoolController` is willing to track.
    """
    path = os.path.join(scratch, "jobserver")
    os.mkfifo(path)
    fd = os.open(path, os.O_RDWR)
    tokens = n - 1 if seed is None else min(seed, n - 1)
    room = _fit_pipe(fd, n - 1)  # the pool may grow to n - 1 whatever the seed (UX-1453 review)
    if n - 1 > room:
        os.close(fd)
        os.remove(path)
        raise ValueError(
            f"a jobserver of width {n} needs {n - 1} bytes of FIFO; this kernel gives {room}"
            " (/proc/sys/fs/pipe-max-size, pipe-user-pages-soft)"
        )
    seeded = _put_tokens(fd, tokens)
    readable = array.array("i", [0])
    fcntl.ioctl(fd, termios.FIONREAD, readable, True)
    if seeded.unsent or readable[0] != tokens:
        os.close(fd)
        os.remove(path)
        raise RuntimeError(f"jobserver FIFO {path} holds {readable[0]} readable bytes after seeding {tokens}")
    return path, fd, tokens


@dataclasses.dataclass(frozen=True)
class Put:
    """UX-1462 review 3: what a token write did - never raised, never a bare count. A caller books
    `landed` and keeps `unsent`; testing it for truth is the misuse this type refuses."""

    owed: int
    landed: int
    error: Optional[OSError] = None

    @property
    def unsent(self) -> int:
        return self.owed - self.landed

    def __bool__(self):
        raise TypeError("a Put is not a count: book .landed, keep .unsent")


def _put_tokens(fd: int, n: int, owner=None) -> Put:
    """UX-1457: write `n` tokens, resuming after a short write, EINTR or EAGAIN; what landed, and the OSError
    that stopped it - returned, never raised. UX-1650: an interrupt still raises; `owner.unsent` is booked per write."""
    data = memoryview(b"+" * n)
    written = 0
    deadline = time.monotonic() + _PUT_WAIT_S
    while written < n:
        try:
            landed = os.write(fd, data[written:])
        except InterruptedError:
            continue
        except BlockingIOError:
            landed = 0
        except OSError as exc:
            return Put(n, written, exc)
        written += landed
        if owner is not None:
            owner.unsent -= landed  # UX-1650: booked before the next write can raise
        if landed == 0 and written < n:
            left = deadline - time.monotonic()
            if left <= 0:
                break
            poller = select.poll()
            poller.register(fd, select.POLLOUT)
            poller.poll(left * 1000)
    return Put(n, written)


_DRAIN_CHUNK = 65536  # a pipe's default capacity: one read takes what a full pool holds


def _read_tokens(fd: int, n: int) -> bytes:
    """UX-1462 review 5: `b""` only for an empty FIFO (EAGAIN) or EOF; any other failure is tried again,
    `_READ_TRIES` in all, then raised."""
    tries = 1
    while True:
        try:
            return os.read(fd, n)
        except BlockingIOError:
            return b""
        except OSError:
            if tries >= _READ_TRIES:
                raise
            tries += 1


def _drain_vault(owner) -> int:
    """UX-1462 review 3: read the vault dry, each token `owner.unsent` the moment it is read - a failing
    read, or anything later in the tick that raises, leaves it on the books for `_send_home`.
    UX-1485: in bulk reads, so the cost is constant in the tokens held."""
    moved = 0
    while True:
        try:
            got = len(_read_tokens(owner.global_fd, _DRAIN_CHUNK))
        except OSError:  # failing past its tries: what was read is booked, the rest stays in the vault
            break
        if not got:
            break
        owner.unsent += got
        moved += got
    return moved


def _count_tokens(fd: int) -> Optional[int]:
    """UX-1462 review 5: `FIONREAD` for a final row - `None` when the FIFO cannot be counted, never 0."""
    readable = array.array("i", [0])
    try:
        fcntl.ioctl(fd, termios.FIONREAD, readable, True)
    except OSError:
        return None
    return readable[0]


# the signals a Python handler turns into raises; QUIT only has one under UX-2273's model
_HELD = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT)


def capture_owner():
    """UX-1931: the capture's live signal owner, known by the handler it installed; None for any other caller.
    Read by attribute: this package imports nothing of `tools`."""
    if threading.current_thread() is not threading.main_thread():
        return None
    found = [getattr(signal.getsignal(sig), "__self__", None) for sig in _HELD]
    return next((owner for owner in found if getattr(owner, "owns_the_capture", False)), None)


class _Held:
    """UX-1700: one `_signals_held` block's signals, recorded until `closed`; then each goes to the handler it
    replaced, so a restore a raise cut short leaves no handler that swallows one."""

    def __init__(self):
        self.held: list = []
        self.saved: dict = {}
        self.closed = False

    def _on(self, signum, frame):
        if self.closed:
            self.saved[signum](signum, frame)
            return
        self.held.append(signum)


def _handlers_back(saved: dict) -> None:
    """UX-2287: every handler back in one C call, so no check point finds some back and some not. Only a signal another
    thread took can cut the call, at a `signal()` inside it: it runs again, twice at most, and the first raise goes on."""
    try:
        tuple(map(_signal.signal, saved, saved.values()))
    except BaseException:
        try:
            tuple(map(_signal.signal, saved, saved.values()))
        finally:
            tuple(map(_signal.signal, saved, saved.values()))
        raise


def _handlers_to(handler, saved: dict) -> None:
    """UX-2287: `handler` on each signal of `saved` in one C call; a cut one raises, and its block's end puts all back."""
    tuple(map(_signal.signal, saved, itertools.repeat(handler)))


@contextlib.contextmanager
def _signals_held():
    """UX-1650 breaker: on the main thread, a signal's handler runs after the block, not at the end of the `os.write`
    it landed in - a raise there loses what the write moved. Elsewhere no handler runs, so nothing is swapped."""
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    owner = capture_owner()
    if owner is not None:  # UX-1931: the capture's owner records it
        with owner.held():
            yield
        return
    block = _Held()
    before = signal.pthread_sigmask(signal.SIG_BLOCK, [])
    try:
        try:
            _signal.pthread_sigmask(signal.SIG_BLOCK, _HELD)
            block.saved = {sig: handler for sig in _HELD if callable(handler := signal.getsignal(sig))}
            _handlers_to(block._on, block.saved)
        finally:
            _signal.pthread_sigmask(signal.SIG_SETMASK, before)  # UX-1649: a C call, no check point before it
        yield
    finally:
        try:
            _signal.pthread_sigmask(signal.SIG_BLOCK, _HELD)
        finally:  # a second signal another thread took may raise in the call above
            try:
                tuple(map(_signal.signal, block.saved, block.saved.values()))
            except BaseException:
                _handlers_back(block.saved)
                raise
            finally:
                block.closed = True
                try:
                    _signal.pthread_sigmask(signal.SIG_SETMASK, before)  # one pending runs here, on the caller's
                finally:
                    if block.held:
                        signal.raise_signal(signal.SIGTERM if signal.SIGTERM in block.held else block.held[0])


def _send_home(owner, carried: Optional[int] = None) -> None:
    """UX-1462 review 3: what a broker read off the vault and did not hand out goes back; what the vault
    refuses stays `owner.unsent`, sent again next call. A `shortfall` row names only what is refused past
    `carried`, the debt the tick began with."""
    if not owner.unsent:
        return
    carried = owner.unsent if carried is None else carried
    with _signals_held():  # the write and its booking are one step
        put = _put_tokens(owner.global_fd, owner.unsent, owner)
    if put.unsent > carried:
        owner._log({"event": "shortfall", "tokens": put.unsent - carried, "t": time.time()})


def _dead_and_live(holders: dict, dead_unpaid: dict) -> tuple[int, int]:
    """UX-1462 review 4: the holders' tokens split - a holder the last audit verified dead but could not
    refund is owed (`debt`); only the rest is a live holder's `outstanding`."""
    dead = sum(min(owed, holders[key][1]) for key, owed in dead_unpaid.items() if key in holders)
    return dead, sum(tokens for _tool, tokens, _element in holders.values()) - dead


def _cut_short(row: dict) -> dict:
    """UX-2654: a final row short of tokens after a signal ended the build: null, the loss `unseen`. A surplus, a debt
    or a token still lent is the pool's own, and stays false."""
    if row["balanced"] is not False or row["surplus"] or row["debt"] or row["lent"]:
        return {}
    unseen = (
        row["pool"] + row.get("loans", 0) + row.get("extra", 0) + row.get("gone", 0) - row["vault"] - row["outstanding"]
    )
    return {"balanced": None, "unknown": _CUT_SHORT, "unseen": unseen} if unseen > 0 else {}


def _shortfall(owed: int, landed: int) -> dict:
    """UX-1457: the tokens a refill could not land, named on its row so none vanishes unrecorded."""
    return {"shortfall": owed - landed} if landed < owed else {}


def _ledger_frame(row: dict) -> bytes:
    """UX-1512 review 2: one row as every writer frames it, a newline, the object, a newline - the leading one isolates a torn
    row before it, so nothing is read before a write and nothing glues."""
    return b"\n" + json.dumps(row, separators=(",", ":")).encode("utf-8") + b"\n"


def _landed(written: int, framed: int) -> bool:
    """A row landed iff its write got through its `}`; anything shorter is a prefix no reader parses."""
    return written >= framed - 1


def _json_objects(line: bytes, ends: Optional[list] = None) -> list:
    """`line_rows`, each a JSON object or None; `[]` for a blank line."""
    return [row if isinstance(row, dict) else None for row in line_rows(line, ends)]


def _landed_rows(rest: bytes) -> list:
    """A last line with no newline: its objects when every one parses (it landed through its `}`), else `[]`."""
    rows = _json_objects(rest)
    return rows if rows and None not in rows else []


def _append_row(path: Optional[str], row: dict) -> bool:
    """UX-1458: one ledger append; a disk that refuses it (ENOSPC) costs the row, never the tick.
    UX-1512 review 2: `_ledger_frame` in one write, landed iff it got through its `}`."""
    if not path:
        return False
    data = _ledger_frame(row)
    try:
        with open(path, "ab", buffering=0, opener=regular_file) as handle:
            written = handle.write(data) or 0
    except OSError:
        return False
    if not _landed(written, len(data)):
        return False
    if row.get("event") == "acquire":
        _count_acquire(path)
    return True


def _fd_identity(fd: int) -> Optional[tuple[int, int]]:
    """The file `fd` names, `None` once it is closed."""
    try:
        stat = os.fstat(fd)
    except OSError:
        return None
    return stat.st_dev, stat.st_ino


@dataclasses.dataclass(frozen=True)
class _Cursor:
    """UX-1545: where a shim-file reader stopped - the byte after its last row, the file's `(st_dev, st_ino)`,
    and the last bytes it read, so a replaced or truncated file is read again from 0, as `memory.py` does.
    UX-1545 review: `lines` holds the lines applied, kept across a restart, so none is applied twice."""

    offset: int = 0
    file: Optional[tuple[int, int]] = None
    last: bytes = b""
    lines: Optional["_Applied"] = dataclasses.field(default=None, compare=False)
    restarts: int = dataclasses.field(default=0, compare=False)  # UX-1656: each start over, whose unread rows are lost


class _Applied:
    """UX-1545 review 3: a 64-bit digest per line applied, about 9 bytes a row. `before` the earlier files' lines,
    sorted, each re-read copy taking one (`taken`); `since` this file's new lines. An identical line past the
    copies applied is new, so two identical torn lines count twice and a re-read copy never. A run of equal
    digests is taken from its front: `next` holds the next untaken copy of a run part-taken, so a lookup is a bisect."""

    def __init__(self, before: Optional[array.array] = None):
        self.before = before if before is not None else array.array("Q")
        self.taken = bytearray(len(self.before))
        self.since = array.array("Q")
        self.next: dict[int, int] = {}

    def restarted(self) -> "_Applied":
        return _Applied(array.array("Q", sorted(self.before + self.since)))

    def fresh(self, line: bytes) -> bool:
        """`line` not applied before, now marked applied; a blank line is framing, always passed."""
        text = line.strip()
        if not text:
            return True
        digest = int.from_bytes(hashlib.blake2b(text, digest_size=8).digest(), "little")
        i = self.next.pop(digest, None)
        i = bisect.bisect_left(self.before, digest) if i is None else i
        if i < len(self.before) and self.before[i] == digest and not self.taken[i]:
            self.taken[i] = 1
            if i + 1 < len(self.before) and self.before[i + 1] == digest:
                self.next[digest] = i + 1
            return False
        self.since.append(digest)
        return True


_START = _Cursor()
_ROW_CHECK = 64  # the last bytes read, re-read to tell the same file from one truncated and regrown


def _complete_rows(path: str, cursor: _Cursor) -> tuple[list, _Cursor]:
    """UX-1531: one entry per row past `cursor` (its JSON object, else None) and the cursor after the last
    row read; blank lines are framing. A last row with no newline is read once it parses (UX-1512 review 2: it
    landed through its `}`); a torn one is left for the next poll. An unreadable file reads as nothing new."""
    return _read_rows(path, cursor) or ([], cursor)


def _same_rows(handle, stat: os.stat_result, cursor: _Cursor) -> bool:
    """The file `cursor` read, at least `offset` long, still holding the bytes it read last where they were."""
    if (cursor.file is not None and cursor.file != (stat.st_dev, stat.st_ino)) or stat.st_size < cursor.offset:
        return False
    if not cursor.last:
        return True
    handle.seek(cursor.offset - len(cursor.last))
    return handle.read(len(cursor.last)) == cursor.last


def _read_rows(path: str, cursor: _Cursor) -> Optional[tuple[list, _Cursor]]:
    """`_complete_rows`, None for an unreadable file (UX-1529: the broker defers exits it listed)."""
    try:
        with open(path, "rb", opener=regular_file) as handle:
            stat = os.fstat(handle.fileno())
            if not _same_rows(handle, stat, cursor):  # UX-1545: replaced, or truncated and maybe regrown
                cursor = _Cursor(lines=cursor.lines.restarted() if cursor.lines else None, restarts=cursor.restarts + 1)
            handle.seek(cursor.offset)
            data = handle.read(min(max(stat.st_size - cursor.offset, 0), _TAIL_MAX))
    except FileNotFoundError:
        return [], cursor  # UX-1529 review: no file yet is no row yet
    except OSError:
        return None
    end = data.rfind(b"\n") + 1
    lines = cursor.lines if cursor.lines is not None else _Applied()
    rows = [row for line in data[:end].splitlines() if lines.fresh(line) for row in _json_objects(line)]
    last = _landed_rows(data[end:])
    read = data if last else data[:end]
    rows += last if last and lines.fresh(data[end:]) else []
    tail = (cursor.last + read[-_ROW_CHECK:])[-_ROW_CHECK:]
    return rows, _Cursor(cursor.offset + len(read), (stat.st_dev, stat.st_ino), tail, lines, cursor.restarts)


_MARKER = re.compile(r"(.+)\.([0-9a-f]{16})\.done", re.DOTALL)


def _done_marker(name: str) -> Optional[tuple[str, str]]:
    """UX-1530: `<element, `%` and `/` escaped>.<the shim's nonce>.done` -> (element, nonce); else None."""
    match = _MARKER.fullmatch(name)
    if match is None:
        return None
    return re.sub("%(25|2F)", lambda code: "%" if code[1] == "25" else "/", match[1]), match[2]


def _log_malformed(owner, file: str, rows: Union[list, int]) -> None:
    """UX-1531: a complete line that is no JSON object - a short write's remnant joined to the next row - is
    lost; a `malformed_rows` row names how many, so the loss is never silent. UX-1536: `rows` a count as is."""
    if lost := rows if isinstance(rows, int) else rows.count(None):
        owner._log({"event": "malformed_rows", "file": file, "rows": lost, "t": time.time()})


def _error_text(exc: BaseException) -> str:
    try:
        return f"{type(exc).__name__}: {exc}"[:_ERROR_TEXT_MAX]
    except Exception:  # an unprintable exception still names its type
        return type(exc).__name__


#: UX-1462 review 4: fds teardown handed to pool threads still alive - each closed by the last to exit.
_HANDOFF_LOCK = threading.Lock()


_HANDED: list[tuple[int, set]] = []


_EXITED: "weakref.WeakSet[threading.Thread]" = weakref.WeakSet()


def _thread_exits() -> None:
    """A pool thread's last act: close every fd teardown handed it that no other live thread still holds."""
    me = threading.current_thread()
    with _HANDOFF_LOCK:
        _EXITED.add(me)
        for fd, holders in list(_HANDED):
            holders.discard(me)
            if not holders:
                _HANDED.remove((fd, holders))
                with contextlib.suppress(OSError):
                    os.close(fd)


def _quiet_start(thread: threading.Thread) -> None:
    """UX-2964: as `tools.process_tree.quiet_start`, which this package cannot reach."""
    before = signal.pthread_sigmask(signal.SIG_BLOCK, _HELD)
    try:
        thread.start()
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, before)


#: What a host answers that has no more to give, keeps a file from this user, or has no FIFO on this filesystem.
_REFUSALS = "EACCES EAGAIN EDQUOT EFBIG EIO EMFILE ENFILE ENOBUFS ENOMEM ENOSPC ENOSYS EOPNOTSUPP EPERM EROFS"
_REFUSED = frozenset(getattr(errno, name) for name in _REFUSALS.split())


def host_refused(error: BaseException) -> bool:
    """UX-3779: whether the host refused a thread or a file; any other error is a fault of bga's own."""
    if isinstance(error, OSError):
        return error.errno in _REFUSED
    return isinstance(error, MemoryError) or isinstance(error, RuntimeError) and "can't start new thread" in str(error)


def _run_guarded(owner, step, interval_s: float, loop: str) -> None:
    """UX-1458: one exception boundary per loop - a failing step writes an `error` row and the thread runs on.
    The error last written, raised again, is only counted: one `repeats` row when it changes or the loop stops."""
    last, repeats = "", 0

    def row(text: str, **extra) -> None:
        _append_row(owner.ledger_path, {"event": "error", "loop": loop, "error": text, "t": time.time(), **extra})

    while not owner._stop.is_set():
        try:
            step()
        except Exception as exc:
            text = _error_text(exc)
            if text == last:
                repeats += 1
            else:
                if repeats:
                    row(last, repeats=repeats)
                row(text)
                last, repeats = text, 0
        owner._stop.wait(interval_s)
    if repeats:
        row(last, repeats=repeats)


def _fit_pipe(fd: int, tokens: int) -> int:
    """UX-1453: every token sits unread in the FIFO at once, so its buffer must hold them all or the seed write blocks forever."""
    room = fcntl.fcntl(fd, fcntl.F_GETPIPE_SZ)
    if tokens > room:
        with contextlib.suppress(OSError):
            room = fcntl.fcntl(fd, fcntl.F_SETPIPE_SZ, tokens)
    return room


def opening_seed(
    seed: Optional[int], project_max_jobs: Optional[int], mode: str, planned: bool, typed: bool = False
) -> Optional[int]:
    """UX-1283: under `auto` with no plan, the FIFO opens at bst's own
    `off` width for one element (`project_max_jobs - 1` tokens beside the
    implicit one) rather than a cores-sized seed; every token past it
    passes `MemoryGate`. Unchanged for `n`, a plan, a typed seed, or no
    max-jobs read."""
    if seed is None or mode != "auto" or planned or typed or project_max_jobs is None:
        return seed
    return min(seed, max(0, project_max_jobs - 1))


def capped_width(project_max_jobs: Optional[int], share: float) -> Optional[int]:
    """UX-1339: `floor(max_jobs x share)`, `share` = cgroup limit / MemTotal; `opening_seed` then takes one off."""
    return None if project_max_jobs is None else int(project_max_jobs * min(1.0, share))


def _readable_tokens(fd: int) -> int:
    """Tokens in the FIFO no client has read (`FIONREAD`); raises when unreadable - `_count_tokens` may fail."""
    readable = array.array("i", [0])
    fcntl.ioctl(fd, termios.FIONREAD, readable, True)
    return readable[0]


def close_jobserver(path: Optional[str], fd: Optional[int]) -> None:
    """UX-841: `open_jobserver`'s pair - close the fd, then remove the FIFO."""
    if fd is not None:
        os.close(fd)
    if path is not None:
        os.remove(path)


def read_plan_slack(path: Optional[str]) -> dict:
    """UX-849: `--plan`'s `analyze.json`, reduced to `{element: slack_us}`
    - `report["elements"]["slack"]`, the per-element key `bga analyze`
    already publishes. `{}` on any failure (missing file, bad JSON, no
    `elements`/`slack` key) - the caller then runs with an empty plan,
    same as no `--plan` for every element's ordering."""
    if not path:
        return {}
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    slack = data.get("elements", {}).get("slack", {})
    return dict(slack) if isinstance(slack, dict) else {}


def read_plan_peak_rss(path: Optional[str]) -> dict:
    """UX-850: the same `analyze.json` `read_plan_slack` reads, this time
    `{element: peak_rss_bytes}` from `elements.peak_rss_bytes`. `{}` on
    any failure or absence - the caller then withholds nothing, same
    posture as `read_plan_slack`."""
    if not path:
        return {}
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    peak = data.get("elements", {}).get("peak_rss_bytes", {})
    return dict(peak) if isinstance(peak, dict) else {}


def read_mem_available_bytes(path: str = _MEMINFO_PATH) -> Optional[int]:
    """`MemAvailable` from `/proc/meminfo`, in bytes so it compares
    directly against `peak_rss_bytes`. `None` on any failure (missing
    file, unreadable, no `MemAvailable` line) - the caller then
    withholds nothing rather than guess."""
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        return None
    return None


def read_psi_some_avg10(path: str = _PSI_CPU_PATH) -> Optional[float]:
    """The `some` line's `avg10` field from `/proc/pressure/cpu`, or
    `None` where the file is absent (kernel < 4.20) or unreadable."""
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("some "):
                    match = _PSI_SOME_AVG10_RE.search(line)
                    if match:
                        return float(match.group(1))
    except OSError:
        return None
    return None


def create_jobserver_proxies(proxies_dir: str, elements: dict) -> dict:
    """UX-849: one FIFO per element named in `elements` (the kinds map -
    every element `bst show` resolved), under `proxies_dir`. Returns
    `{element: fd}`, each opened read-write and non-blocking so a
    withdrawal from an empty proxy never stalls the broker. Mirrors
    `open_jobserver`'s own O_RDWR-self-holding-fd shape, one FIFO
    per element instead of one FIFO for the whole build."""
    os.makedirs(proxies_dir, exist_ok=True)
    fds = {}
    for element in elements:
        path = os.path.join(proxies_dir, f"{element}.fifo")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        os.mkfifo(path)
        fd = os.open(path, os.O_RDWR)
        os.set_blocking(fd, False)
        fds[element] = fd
    return fds
