"""UX-901: the token pool - the FIFO, `PoolController`, `Broker`, and
the proxy/plan/PSI readers they act on. Imports stdlib and the shim
only, never the tracer or `bga` (the import boundary this package is
for): `cpu_sampler`/`pid_to_element_reader` below are the tracer's own
`/proc` and raw-log readers, bound here by the tracer at import time
rather than imported, so the pool never reaches back for them.
"""

import array
import collections
import contextlib
import dataclasses
import errno
import fcntl
import json
import os
import re
import select
import statistics
import termios
import threading
import time
import weakref
from typing import Callable, Optional, Union

from ._jsonl import iter_jsonl_rows, line_rows, regular_file
from .decisions import JOBSERVER_PINNED
from .memory import MemoryGate, read_build_memory

#: Bound by `bst_native_build_tracer` right after it defines its own
#: `/proc/stat` reader - `None` until then, which only matters to a
#: caller that never sets it (a guard scripts `_sample_busy_cores`
#: directly instead, the same way it always has).
cpu_sampler = None

#: Bound by `bst_native_build_tracer` right after it defines its own
#: raw-log pid map reader - same reach-back as `cpu_sampler` above, for
#: `Broker`'s live refresh (`_maybe_refresh_pid_to_element`).
pid_to_element_reader = None

_PSI_CPU_PATH = "/proc/pressure/cpu"
_PSI_MEMORY_PATH = "/proc/pressure/memory"
_PSI_SOME_AVG10_RE = re.compile(r"avg10=([\d.]+)")

#: UX-850: `/proc/meminfo`'s own path, parameterised so a guard scripts
#: it away from the host's own.
_MEMINFO_PATH = "/proc/meminfo"
# UX-1282: the cgroup mount and this process's own membership, scripted the same way.
_CGROUP_ROOT = "/sys/fs/cgroup"
_SELF_CGROUP = "/proc/self/cgroup"

#: UX-1515: the closed set of `cause` values a control row carries, one per reason the controller has.
CONTROLLER_CAUSES = (
    "no_sample",
    "in_band",
    "pool_floor",
    "streak",
    "tokens_idle",
    "rss_unsettled",
    "rss_over",
    "vault_full",
    "vault_refused",
    "underload",
    "memory_psi",
    "cpu_psi",
    "busy_over",
    "rss_over_width",
)

#: UX-1543: the causes that are the memory gate's own; any of them, or the gate withholding, writes the gate file red.
MEMORY_CAUSES = frozenset({"rss_unsettled", "rss_over", "rss_over_width", "memory_psi"})

#: UX-1515: a move against the previous move's direction within this many control rows (1 s) is a reversal.
REVERSAL_TICKS = 4

#: UX-845 / Direction 20 argument 2: how often the pool is reconsidered -
#: an order of magnitude faster than `make -l`'s one-minute EMA, read
#: only at job start.
JOBSERVER_POOL_INTERVAL_S = 0.25

#: `some avg10` above this is "the machine is suffering", not just busy.
JOBSERVER_POOL_PSI_BOUND = 10.0

#: UX-850: memory's own bound, same reading, same threshold - a second
#: axis the CPU one says nothing about.
JOBSERVER_POOL_MEMORY_PSI_BOUND = 10.0

#: UX-852: how often outstanding wrapper tokens are audited against the
#: process table - decoupled from the pool's own 250ms cadence, since a
#: `kill(pid, 0)` sweep is a different concern at a different price.
JOBSERVER_AUDIT_INTERVAL_S = 1.0

#: UX-849: 100ms - an order of magnitude faster than `PoolController`'s
#: own 250ms tick, since a proxy grant only has to beat the sandbox that
#: is about to ask its own `make` to wait on it.
JOBSERVER_BROKER_INTERVAL_S = 0.1

#: UX-1458: an `error` row's text is cut here, so one error cannot grow the ledger by its message.
_ERROR_TEXT_MAX = 200

#: UX-1462 review 2: `_HolderTail` reads a backlog this much at a time, never whole.
_TAIL_CHUNK = 1 << 18
_ROW_KEEP = 8192  # token.c's ROW_MAX: a whole row, since a relay's rows share their last 64 bytes
_TAIL_MAX = 1 << 30  # UX-1528 review: one refresh reads at most this, and never past the size it opened

#: UX-1457: how long one token write waits on a full FIFO before handing back the count that landed.
_PUT_WAIT_S = 0.5
_CLAIM_READS = 1  # UX-1530 review: a sandbox's row is written before it runs - the first read after a drain has it
_UNREAD_POLLS = 10  # UX-1529 review: a decisions file unreadable this long no longer holds its markers' exits
_STOP_GRACE_S = 1.0  # past a worker's own interval, before stop() stops waiting for it
#: UX-1462 review 3: the counts a final row withholds when a worker thread outlived its join.
_UNREAD = dict.fromkeys(("pool", "vault", "lent", "debt", "holders", "outstanding", "refills"))
_OUTLIVED = "a worker thread outlived stop()'s join and may still move tokens"
_STOP_RAISED = "a pool worker's stop() raised: what it moved after its last row is unread"
_UNCOUNTED = "a pool FIFO could not be read at stop: the tokens in it are uncounted"
_UNTAILED = "the ledger could not be read at stop: its holders are uncounted"
#: UX-1462 review 5: a failing FIFO read is tried this many times before it is a failure, never an empty FIFO.
_READ_TRIES = 3
#: UX-1462 review 3: a null verdict always names why.
_BROKERS_VERDICT = "a broker owns the audit: its final row carries the verdict"
_NO_POOL = "no controller final row: no pool to read the vault against"

try:
    _TICKS_PER_S = float(os.sysconf("SC_CLK_TCK"))
except (ValueError, OSError, AttributeError):  # pragma: no cover
    _TICKS_PER_S = 100.0

#: The shortest interval over which "cores busy" is a reading rather
#: than noise: one tick, the same derivation `read_cpu_sample`'s own
#: caller uses (`bst_native_build_tracer._CPU_MIN_INTERVAL_S`) -
#: computed again here from the same `os.sysconf` call rather than
#: imported, since this module never reaches the tracer.
_CPU_MIN_INTERVAL_S = 1.0 / _TICKS_PER_S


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


def _put_tokens(fd: int, n: int) -> Put:
    """UX-1457: write `n` tokens, resuming after a short write, EINTR or EAGAIN; what landed, and the error
    that stopped it - returned, never raised, so no caller loses a count to an exception."""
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


def _drain_into_unsent(owner, fd: int) -> None:
    """UX-1462 review 4: read `fd` dry, each byte `owner.unsent` the moment it is read; a read failing
    past its tries raises (review 5) - what was read is already booked."""
    while read := len(_read_tokens(fd, 65536)):
        owner.unsent += read


def _count_tokens(fd: int) -> Optional[int]:
    """UX-1462 review 5: `FIONREAD` for a final row - `None` when the FIFO cannot be counted, never 0."""
    readable = array.array("i", [0])
    try:
        fcntl.ioctl(fd, termios.FIONREAD, readable, True)
    except OSError:
        return None
    return readable[0]


def _send_home(owner, carried: Optional[int] = None) -> None:
    """UX-1462 review 3: what a broker read off the vault and did not hand out goes back; what the vault
    refuses stays `owner.unsent`, sent again next call. A `shortfall` row names only what is refused past
    `carried`, the debt the tick began with."""
    if not owner.unsent:
        return
    carried = owner.unsent if carried is None else carried
    put = _put_tokens(owner.global_fd, owner.unsent)
    owner.unsent = put.unsent
    if put.unsent > carried:
        owner._log({"event": "shortfall", "tokens": put.unsent - carried, "t": time.time()})


def _dead_and_live(holders: dict, dead_unpaid: dict) -> tuple[int, int]:
    """UX-1462 review 4: the holders' tokens split - a holder the last audit verified dead but could not
    refund is owed (`debt`); only the rest is a live holder's `outstanding`."""
    dead = sum(min(owed, holders[key][1]) for key, owed in dead_unpaid.items() if key in holders)
    return dead, sum(tokens for _tool, tokens, _element in holders.values()) - dead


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


def _json_objects(line: bytes) -> list:
    """`line_rows`, each a JSON object or None; `[]` for a blank line."""
    return [row if isinstance(row, dict) else None for row in line_rows(line)]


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
    return _landed(written, len(data))


def _fd_identity(fd: int) -> Optional[tuple[int, int]]:
    """The file `fd` names, `None` once it is closed."""
    try:
        stat = os.fstat(fd)
    except OSError:
        return None
    return stat.st_dev, stat.st_ino


def _complete_rows(path: str, offset: int) -> tuple[list, int]:
    """UX-1531: one entry per row from byte `offset` (its JSON object, else None) and the offset after the last
    row read; blank lines are framing. A last row with no newline is read once it parses (UX-1512 review 2: it
    landed through its `}`); a torn one is left for the next poll. An unreadable file reads as nothing new."""
    return _read_rows(path, offset) or ([], offset)


def _read_rows(path: str, offset: int) -> Optional[tuple[list, int]]:
    """`_complete_rows`, None for an unreadable file (UX-1529: the broker defers exits it listed)."""
    try:
        with open(path, "rb", opener=regular_file) as handle:
            handle.seek(offset)
            data = handle.read(min(max(os.fstat(handle.fileno()).st_size - offset, 0), _TAIL_MAX))
    except FileNotFoundError:
        return [], offset  # UX-1529 review: no file yet is no row yet
    except OSError:
        return None
    end = data.rfind(b"\n") + 1
    lines = data[:end].splitlines()
    if last := _landed_rows(data[end:]):
        return [row for line in lines for row in _json_objects(line)] + last, offset + len(data)
    return [row for line in lines for row in _json_objects(line)], offset + end


_MARKER = re.compile(r"(.+)\.([0-9a-f]{16})\.done", re.DOTALL)


def _done_marker(name: str) -> Optional[tuple[str, str]]:
    """UX-1530: `<element, `%` and `/` escaped>.<the shim's nonce>.done` -> (element, nonce); else None."""
    match = _MARKER.fullmatch(name)
    if match is None:
        return None
    return re.sub("%(25|2F)", lambda code: "%" if code[1] == "25" else "/", match[1]), match[2]


def _log_malformed(owner, file: str, rows: list) -> None:
    """UX-1531: a complete line that is no JSON object - a short write's remnant joined to the next row - is
    lost; a `malformed_rows` row names how many, so the loss is never silent."""
    if lost := rows.count(None):
        owner._log({"event": "malformed_rows", "file": file, "rows": lost, "t": time.time()})


def _error_text(exc: Exception) -> str:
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
    """Tokens in the FIFO no client has read (`FIONREAD`), `0` when unreadable."""
    readable = array.array("i", [0])
    try:
        fcntl.ioctl(fd, termios.FIONREAD, readable, True)
    except OSError:
        return 0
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


class _HolderTail:
    """UX-852: `outstanding` is `{(pid, inv, pidns): (tool, tokens, element)}`
    for every wrapper `acquire` row not yet closed by a `release`, `leaked`
    or `closed` row; other rows are skipped. UX-1451: a pid is only unique
    within its sandbox's pid namespace, so the key carries both; `element`
    is the sandbox's own `BST_TRACE_ELEMENT`, empty on a host wrapper.
    UX-1459: `refresh` reads only the complete rows past `offset`, carrying
    the state, and starts over on a file that is not the one it read.
    UX-1528: a read that fails answers None, never the tail it read last."""

    def __init__(self, path: str):
        self.path = path
        self.offset = 0
        self.inode: Optional[int] = None
        self.seen = False  # UX-1528: the path existed at some open, read or not
        self.last_line = b""  # the last row read, up to `_ROW_KEEP` bytes of it, ending at `last_end`
        self.last_end = 0
        self.outstanding: dict[tuple, tuple[str, int, str]] = {}
        self._prior: dict[tuple, int] = {}  # UX-1532: a reused key's tokens its earlier, unclosed holders owe

    def refresh(self) -> Optional[dict[tuple, tuple[str, int, str]]]:
        try:
            with open(self.path, "rb", opener=regular_file) as handle:
                if not self._same_file(handle):
                    self.offset, self.last_line, self.last_end, self.outstanding, self._prior = 0, b"", 0, {}, {}
                stat = os.fstat(handle.fileno())
                self.inode, left = stat.st_ino, stat.st_size - self.offset
                handle.seek(self.offset)
                carry, budget = b"", min(left, _TAIL_MAX)
                while budget > 0 and (chunk := handle.read(min(_TAIL_CHUNK, budget))):  # UX-1462 review 2: bounded
                    budget -= len(chunk)
                    carry = self._take(carry + chunk)
                if last := _landed_rows(carry):  # UX-1512 review 2: landed through its `}`
                    for row in last:
                        self._apply(row)
                    self._advance(carry)
                if left > _TAIL_MAX:  # UX-1528 review: the rest is read by the next refresh; this one is unread
                    self.seen = True
                    return None
        except FileNotFoundError:
            return None if self.seen else self.outstanding  # a ledger never written holds no acquire
        except OSError:
            self.seen = True  # a path that failed to open exists: deleted later, it is not a never-written one
            return None
        self.seen = True
        return self.outstanding

    def _take(self, chunk: bytes) -> bytes:
        """Apply `chunk`'s complete rows; a half-written last row waits for its newline, returned."""
        complete = chunk.rfind(b"\n") + 1
        for line in chunk[:complete].splitlines():
            for row in _json_objects(line):
                self._apply(row)
        self._advance(chunk[:complete])
        return chunk[complete:]

    def _advance(self, read: bytes) -> None:
        self.offset += len(read)
        text = read.rstrip(b"\n")
        if text:  # blank lines are framing: the last row read stays the check
            self.last_line, self.last_end = (
                text.rsplit(b"\n", 1)[-1][-_ROW_KEEP:],
                self.offset - (len(read) - len(text)),
            )

    def _same_file(self, handle) -> bool:
        """The inode read before, at least `offset` long, still holding the last row read where it was."""
        stat = os.fstat(handle.fileno())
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
            key = (int(row["pid"]), str(row.get("inv") or ""), str(row.get("pidns") or ""))
            if "subpool" in row and event in ("acquire", "release"):  # UX-1543: a relay's rows are one token each
                held = self.outstanding.pop(key, None)
                tokens = (held[1] if held else 0) + (1 if event == "acquire" else -1) * int(row["tokens"])
                if tokens > 0:
                    self.outstanding[key] = (row["tool"], tokens, str(row.get("element") or ""))
            elif event == "acquire":
                earlier = None if key[1] else self.outstanding.get(key)  # a sandbox's exit refund repays its own
                self._prior[key] = earlier[1] if earlier else 0  # UX-1532: a reused host pid's dead holder still owes
                tokens = int(row["tokens"]) + self._prior[key]
                self.outstanding[key] = (row["tool"], tokens, str(row.get("element") or ""))
            elif event in ("release", "leaked", "closed"):
                held, prior = self.outstanding.pop(key, None), self._prior.pop(key, 0)
                if held and prior and event == "release":  # a release closes the newest acquire alone
                    self.outstanding[key] = (held[0], prior, held[2])
                short = row.get("shortfall") if event == "leaked" else None
                if held and isinstance(short, int) and short > 0:  # UX-1457: a partial refill still owes the rest
                    self.outstanding[key] = (held[0], short, held[2])
        except (ValueError, KeyError, TypeError, AttributeError):  # UX-1455: a sandbox-exit row has `pid: null`
            return

    def settle(self, key: tuple, tool: str, owed: int, landed: int) -> None:
        """A refill closes its key at once, or leaves it owed the rest, whether or not its row lands."""
        held = self.outstanding.pop(key, None)
        if landed < owed:
            self.outstanding[key] = (tool, owed - landed, held[2] if held else "")


def _outstanding_wrapper_holders(ledger_path: str) -> dict[tuple, tuple[str, int, str]]:
    """`_HolderTail`'s holders, read once from the start of `ledger_path`."""
    return _HolderTail(ledger_path).refresh() or {}


def _holder_fields(key: tuple) -> dict:
    """UX-1451: the `inv`/`pidns` a `leaked` row repeats so it closes the
    same key; absent on rows from a wrapper that ran on the host."""
    _, inv, pidns = key
    return {name: value for name, value in (("inv", inv), ("pidns", pidns)) if value}


def _nspid(path: str) -> list[int]:
    """A process's pids, outermost namespace first; `[]` for a zombie, which holds no fd and so no token."""
    with open(path, encoding="utf-8") as status:
        fields = dict(line.split(":", 1) for line in status if ":" in line)
    if fields.get("State", "").strip().startswith("Z"):
        return []
    return [int(field) for field in fields["NSpid"].split()]


def _scan_one(entry: str, uid: int, host: str, depth: int) -> Optional[tuple[str, Optional[int]]]:
    """One /proc entry for `_pid_namespace_members`: `(ns, innermost pid)` for a member, `(ns or "*", None)`
    when it cannot be inventoried, `None` when it is no sandbox member of ours."""
    try:
        if uid != 0 and os.stat(entry).st_uid != uid:
            return None
        ns: Optional[str] = os.readlink(f"{entry}/ns/pid")
    except (FileNotFoundError, ProcessLookupError):
        return None
    except OSError:
        ns = None
    if ns == host:
        return None
    try:
        nspid = _nspid(f"{entry}/status")
    except (FileNotFoundError, ProcessLookupError):
        return None
    except (OSError, KeyError):  # UX-1523: a status without NSpid vouches for no namespace either
        return (ns or "*", None)
    if not nspid or len(nspid) <= depth:
        return None
    return (ns, nspid[-1]) if ns else ("*", None)


def _pid_namespace_members(proc: str = "/proc") -> tuple[dict[str, set[int]], set[str]]:
    """UX-1451: `{ns/pid link: innermost pids}` for the processes in a pid
    namespace below this one's, and the namespaces that inventory cannot
    vouch for: one holding a process whose status was unreadable, or `*`
    when a process's namespace and depth were both unreadable. A process
    that vanished mid-scan, at this one's depth or above, of another uid
    (when not root), or a zombie, is no member of a sandbox of ours."""
    members: dict[str, set[int]] = {}
    unknown: set[str] = set()
    try:
        depth = len(_nspid(f"{proc}/self/status"))
    except (OSError, KeyError):
        depth = 1
    uid, host = os.getuid(), _host_pid_namespace()
    for entry in filter(str.isdigit, os.listdir(proc)):
        seen = _scan_one(f"{proc}/{entry}", uid, host, depth)
        if seen is None:
            continue
        if seen[1] is None:
            unknown.add(seen[0])
        else:
            members.setdefault(seen[0], set()).add(seen[1])
    return members, unknown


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
        if pidns in unknown or "*" in unknown:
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
    """UX-1462 review 4: a killed, unreaped holder (state `Z`) still answers `kill(pid, 0)` - it is gone."""
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as handle:
            stat = handle.read()
    except OSError:
        return False
    return stat.rpartition(")")[2].split()[:1] == ["Z"]


def _start_time(pid: int) -> Optional[int]:
    """UX-1530 review: `/proc/<pid>/stat`'s starttime (field 22); None when unreadable."""
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as handle:
            return int(handle.read().rpartition(")")[2].split()[19])
    except (OSError, IndexError, ValueError):
        return None


def _shim_is_gone(pid: int, start: Optional[int]) -> bool:
    """UX-1530 review: `_holder_is_gone`, or a pid started since it was first seen - another process's now."""
    return _holder_is_gone(pid) or start is not None and _start_time(pid) not in (start, None)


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
        if _holder_is_gone(key[0], key[1], key[2], members):
            judged.append((key, held))
    if not judged or holders.refresh() is None:  # a dead process wrote its last row before it died
        return []
    return [(key, *held) for key, held in judged if holders.outstanding.get(key) is held]


def _namespace_unsure(key: tuple) -> bool:
    """UX-1451 review: a holder whose pid may be another namespace's - a foreign
    `pidns`, or an invocation that recorded none - cannot be joined on the pid."""
    _, inv, pidns = key
    return bool(pidns and pidns != _host_pid_namespace()) or bool(inv and not pidns)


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


class PoolController:
    """UX-845: the jobserver as a client of its own FIFO.

    Every `INTERVAL_S`, `tick()` samples `cpu_busy_cores` (the same
    `/proc/stat` jiffy delta `HostSampler._to_cores` computes, :883-904)
    and, where `/proc/pressure/cpu` exists, PSI's `some avg10`, and moves
    the pool by at most one token: two consecutive samples below
    `capacity - 1` write a `+`; a sample above `capacity`, or PSI above
    `JOBSERVER_POOL_PSI_BOUND`, reads one token back - non-blocking, so a
    tick where every token is held records `withdraw_held` and does
    nothing, and the pool shrinks on whichever later tick finds a token
    to read. `busy_cores`/`psi_some10` passed to `tick()` let a caller
    (the guard) script the series directly instead of reading `/proc`.

    UX-852: `start()` also runs `audit_leaks()` on its own
    `JOBSERVER_AUDIT_INTERVAL_S` cadence - a wrapper `SIGKILL`ed between
    its own `acquire` row and its trap's `release` never returns its
    tokens on its own; see `audit_leaks` for the liveness test.
    """

    surplus_max = 0  # UX-1454: the highest vault reading above the pool so far
    clock = staticmethod(time.monotonic)  # UX-1463: a guard scripts it
    idle_token_s = vault_empty_s = sampled_s = 0.0  # UX-1463: estimated from the vault's readable count
    _vault_at = None  # UX-1463: (clock, readable) at the last sample
    _peer_unknown: Optional[str] = None  # UX-1462 review 4: set by `stop`

    def __init__(
        self,
        fd: int,
        ceiling: int,
        capacity: Optional[int] = None,
        ledger_path: Optional[str] = None,
        psi_paths: Optional[dict] = None,
    ):
        """`psi_paths` (UX-850's own arg-count cap, `Broker`'s `scratch`
        one class up): `{"cpu": path, "memory": path}`, both optional -
        `None`/absent resolves to the real `/proc/pressure/*` file, so a
        guard scripts either or both away from the host's own.
        `trace_log`/`decisions` (UX-1134, with `meminfo`/`proc_root`/`cgroup_root`/`self_cgroup`
        optional) arm the no-plan `MemoryGate`.
        `psi_paths["broker_owns_audit"]` (UX-854's verifier, same cap):
        `True` when a `Broker` exists for this same ledger/FIFO - one
        auditor per capture, so `audit_leaks` is a no-op and `start`
        never spins its thread, rather than the two racing the same
        ledger unlocked. `psi_paths["seed"]` (UX-858, same cap): where
        the pool starts - `ceiling - 1` when absent, matching
        `open_jobserver`'s own default seed. `psi_paths["gate"]` (UX-1543):
        the file each tick writes `green` or `red` to, the memory gate a relay reads;
        `psi_paths["gate_rss"]` (`trace_log`, `decisions`, `peak_rss`) arms that file's own
        measured gate on a `--plan` build, the plan's peaks its finished ones."""
        psi_paths = psi_paths or {}
        self.broker_owns_audit = bool(psi_paths.get("broker_owns_audit"))
        self.fd = fd
        self.ceiling = ceiling
        self.capacity = capacity if capacity is not None else (os.cpu_count() or 1)
        # Resolved at call time so a guard can point it away from the
        # host's own file - CI's runner has PSI, this box does not.
        self.psi_path = psi_paths.get("cpu") or _PSI_CPU_PATH
        self.psi_present = os.path.exists(self.psi_path)
        self.psi_memory_path = psi_paths.get("memory") or _PSI_MEMORY_PATH
        self.psi_memory_present = os.path.exists(self.psi_memory_path)
        self.memory_psi_withdraws = 0
        self.memory_rss_withdraws = 0
        self.interval_s = JOBSERVER_POOL_INTERVAL_S
        self.psi_bound = JOBSERVER_POOL_PSI_BOUND
        self.memory_psi_bound = JOBSERVER_POOL_MEMORY_PSI_BOUND
        # Matches what `open_jobserver` already seeded, and this is that
        # same count kept host-side - never below zero, never above
        # `ceiling - 1` (UX-858: the seed, not necessarily `ceiling - 1`).
        seed = psi_paths.get("seed")
        # UX-858's verifier: clamped, not refused - a hand-typed
        # --jobserver-seed above the ceiling must not start the pool
        # past the invariant every other guard holds (pool < ceiling).
        self.pool = ceiling - 1 if seed is None else min(seed, ceiling - 1)
        # UX-1134: with no plan, measured RSS gates each `+` (`trace_log`/`decisions` given only then).
        meminfo = psi_paths.get("meminfo") or _MEMINFO_PATH
        cgroup = (psi_paths.get("cgroup_root") or _CGROUP_ROOT, psi_paths.get("self_cgroup") or _SELF_CGROUP)
        self.memory_gate = (
            MemoryGate(
                psi_paths["trace_log"],
                psi_paths["decisions"],
                lambda: read_build_memory(meminfo, *cgroup)[0],
                psi_paths.get("proc_root") or "/proc",
            )
            if psi_paths.get("trace_log") and psi_paths.get("decisions")
            else None
        )
        self.gate_path = psi_paths.get("gate")
        self.gate_memory = self.memory_gate
        planned = psi_paths.get("gate_rss")
        if self.gate_memory is None and planned:
            self.gate_memory = MemoryGate(
                planned["trace_log"],
                planned["decisions"],
                lambda: read_build_memory(meminfo, *cgroup)[0],
                psi_paths.get("proc_root") or "/proc",
            )
            self.gate_memory.finished_peak.update(planned.get("peak_rss") or {})
        self.moves = 0
        self._below_streak = 0
        self._cpu = None  # (busy, total, t) - own delta state
        self._stop = threading.Event()
        self._thread = None
        self._audit_thread = None
        # A controller that never `start()`s is trivially stopped -
        # `fixed` mode's report reads this without ever constructing one.
        self.stopped = True
        self.ledger_path = ledger_path
        self._holders = _HolderTail(ledger_path) if ledger_path else None
        self._dead_unpaid: dict = {}  # UX-1462 review 4: the last audit's verified-dead holders it could not refund
        if ledger_path:
            open(ledger_path, "w", encoding="utf-8").close()  # truncate/create
        os.set_blocking(fd, False)  # a withdrawal must never block on a client

    def _sample_busy_cores(self) -> Optional[float]:
        sample = cpu_sampler() if cpu_sampler else None
        if not sample or "cpu_busy_jiffies" not in sample:
            return None
        busy, total = sample["cpu_busy_jiffies"], sample["cpu_total_jiffies"]
        t = time.monotonic()
        was_busy, was_total, at = self._cpu or (None, None, None)
        self._cpu = (busy, total, t)
        elapsed = t - at if at is not None else 0.0
        window = total - was_total if was_total is not None else 0
        if was_busy is None or elapsed < _CPU_MIN_INTERVAL_S or window <= 0:
            return None
        return round((busy - was_busy) * sample.get("cores", self.capacity) / window, 3)

    def _try_withdraw(self) -> bool:
        try:
            return bool(os.read(self.fd, 1))
        except BlockingIOError:
            return False
        except OSError as exc:
            if exc.errno == errno.EAGAIN:
                return False
            raise

    def _handle_overload(
        self,
        busy_cores: float,
        psi_some10: Optional[float],
        psi_over: bool,
        psi_mem10: Optional[float] = None,
        psi_mem_over: bool = False,
    ) -> tuple[str, str, str]:
        """`busy_cores`/PSI is over the bound - withdraw one token, unless
        the pool is already empty (the verifier's floor edge: nothing to
        read, so no attempt is made and no move is counted). UX-850:
        memory PSI is checked first so its reason - `_handle_overload`'s
        `memory psi` text - survives even when CPU is also over."""
        self._below_streak = 0
        if self.pool == 0:
            return "hold", "pool_floor", "pool at floor"
        action = "withdraw_held"
        if self._try_withdraw():
            self.pool -= 1
            action = "withdraw"
        if psi_mem_over:
            return action, "memory_psi", f"memory psi {psi_mem10}>{self.memory_psi_bound}"
        if psi_over:
            return action, "cpu_psi", f"psi {psi_some10}>{self.psi_bound}"
        return action, "busy_over", f"busy {busy_cores}>capacity {self.capacity}"

    def _withdraw_over_width(self) -> bool:
        """UX-1339: the width already out does not fit the memory - read one unread token back."""
        if not (self.memory_gate and self.pool > 0 and self.memory_gate.over(self.pool)):
            return False
        if _readable_tokens(self.fd) > 0 and self._try_withdraw():
            self.pool -= 1
            self.memory_rss_withdraws += 1
            return True
        return False

    def _handle_underload(self, busy_cores: float) -> tuple[str, str, str]:
        """Below `capacity - 1` - the two-sample hysteresis before a
        `+` lands, gated by the ceiling."""
        self._below_streak += 1
        if self._below_streak >= 2 and self.pool < self.ceiling - 1:
            # UX-1134: a `+` while tokens sit unread widens the pool before the phase that will use it is measured.
            idle = _readable_tokens(self.fd) if self.memory_gate else 0
            if idle:
                return "hold", "tokens_idle", f"tokens idle {idle}"
            withheld = self.memory_gate.withhold(self.pool) if self.memory_gate else None
            if withheld:
                return "hold", withheld[0], withheld[1]
            put = _put_tokens(self.fd, 1)
            if put.unsent:
                if put.error is None:
                    return "hold", "vault_full", "vault full"
                return "hold", "vault_refused", f"vault refused: {put.error.strerror}"
            self.pool += 1
            return "add", "underload", f"busy {busy_cores}<capacity-1, streak 2"
        return "hold", "streak", f"busy {busy_cores}<capacity-1, streak {self._below_streak}"

    def tick(
        self, busy_cores: Optional[float] = None, psi_some10: Optional[float] = None, psi_mem10: Optional[float] = None
    ) -> dict:
        """One control step - the whole decision, callable directly by
        the guard with a scripted `(busy_cores, psi_some10, psi_mem10)`
        triple, or by `run()` with all three left `None` to read `/proc`."""
        if busy_cores is None:
            busy_cores = self._sample_busy_cores()
        if psi_some10 is None and self.psi_present:
            psi_some10 = read_psi_some_avg10(self.psi_path)
        if psi_mem10 is None and self.psi_memory_present:
            psi_mem10 = read_psi_some_avg10(self.psi_memory_path)
        action, cause, reason = "hold", "no_sample", "no sample yet"
        if busy_cores is not None:
            psi_over = psi_some10 is not None and psi_some10 > self.psi_bound
            psi_mem_over = psi_mem10 is not None and psi_mem10 > self.memory_psi_bound
            if busy_cores > self.capacity or psi_over or psi_mem_over:
                action, cause, reason = self._handle_overload(busy_cores, psi_some10, psi_over, psi_mem10, psi_mem_over)
            elif busy_cores < self.capacity - 1:
                action, cause, reason = self._handle_underload(busy_cores)
            else:
                self._below_streak = 0
                cause, reason = "in_band", f"busy {busy_cores} within band"
        if action == "hold" and self._withdraw_over_width():
            action, cause, reason = "withdraw", "rss_over_width", "rss over width"
        if action in ("add", "withdraw"):
            self.moves += 1
            self.memory_psi_withdraws += reason.startswith("memory psi") and action == "withdraw"
        row = {
            "t_us": int(time.time() * 1_000_000),
            "busy_cores": busy_cores,
            "psi_some10": psi_some10,
            "psi_mem10": psi_mem10,
            "pool": self.pool,
            "action": action,
            "cause": cause,
            "reason": reason,
        }
        _append_row(self.ledger_path, row)
        self._write_gate(cause, psi_mem10)
        self._sample_vault()
        self._note_surplus()
        return row

    def _write_gate(self, cause: str, psi_mem10: Optional[float]) -> None:
        """UX-1543: `red` when this tick's cause is the gate's, memory PSI is over, or one more job would not fit."""
        if not self.gate_path:
            return
        red = cause in MEMORY_CAUSES or (psi_mem10 is not None and psi_mem10 > self.memory_psi_bound)
        red = red or bool(self.gate_memory and self.gate_memory.withhold(self.pool))
        try:
            with open(f"{self.gate_path}.tmp", "w", encoding="utf-8", opener=regular_file) as handle:
                handle.write("red\n" if red else "green\n")
            os.replace(f"{self.gate_path}.tmp", self.gate_path)
        except OSError:
            pass

    def _sample_vault(self) -> None:
        """UX-1463: idle counts tokens unread at both ends of an interval, vault_empty one with none at either end.
        Endpoint estimates: the time between two samples is unobserved, so neither bounds the true figure."""
        now, readable = self.clock(), _readable_tokens(self.fd)
        if self._vault_at is not None:
            dt, was = now - self._vault_at[0], self._vault_at[1]
            idle = min(readable, was)
            self.idle_token_s += idle * dt
            self.vault_empty_s += dt if readable == 0 and was == 0 else 0.0
            self.sampled_s += dt
        self._vault_at = (now, readable)

    def _note_surplus(self) -> None:
        """UX-1454: the vault never holds more than the pool lent out; more was minted - named once per growth, never absorbed."""
        surplus = _readable_tokens(self.fd) - self.pool
        if surplus <= self.surplus_max:
            return
        self.surplus_max = surplus
        if self.ledger_path:
            _append_row(self.ledger_path, {"event": "surplus", "tokens": surplus, "pool": self.pool, "t": time.time()})

    def audit_leaks(self) -> list[dict]:
        """UX-852: outstanding wrapper tokens vs. the process table.

        A wrapper `acquire` row is outstanding until a `release` or a
        `leaked` row closes it; UX-1459: a refill closes it in
        `_HolderTail` at once, so a `leaked` row the disk refused never
        refills twice. `_holder_is_gone` is the liveness test. Returns the `leaked`
        rows this call wrote. A no-op when `broker_owns_audit` - the
        `Broker` this ledger also belongs to is the sole auditor.
        """
        holders = self._holders
        if holders is None or self.broker_owns_audit:
            return []
        leaked_rows, self._dead_unpaid = [], {}
        for key, tool, tokens, _element in _gone_holders(holders):
            pid = key[0]
            landed = _put_tokens(self.fd, tokens).landed
            if landed < tokens:
                self._dead_unpaid[key] = tokens - landed  # UX-1462 review 4: verified dead, owed the rest
            if not landed:
                continue
            holders.settle(key, tool, tokens, landed)
            row = {
                "event": "leaked",
                "tool": tool,
                "pid": pid,
                "tokens": landed,
                "t": time.time(),
                **_holder_fields(key),
                **_shortfall(tokens, landed),
            }
            _append_row(self.ledger_path, row)
            leaked_rows.append(row)
        return leaked_rows

    def _run(self) -> None:
        try:
            _run_guarded(self, self.tick, self.interval_s, "pool")
        finally:
            _thread_exits()

    def _run_audit(self) -> None:
        try:
            _run_guarded(self, self.audit_leaks, JOBSERVER_AUDIT_INTERVAL_S, "audit")
        finally:
            _thread_exits()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        if not self.broker_owns_audit:
            self._audit_thread = threading.Thread(target=self._run_audit, daemon=True)
            self._audit_thread.start()

    def stop(self, peer_unknown: Optional[str] = None) -> None:
        """`peer_unknown` (UX-1462 review 4): why another vault writer may still move tokens - no audit, no count."""
        self._peer_unknown = peer_unknown
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self.interval_s + _STOP_GRACE_S)
            if self._thread.is_alive():
                # UX-845's verifier: the first join can be outlived by a
                # tick already in flight - `close_jobserver` removing the
                # FIFO under it is the hazard, so wait once more rather
                # than trust the first timeout.
                self._thread.join(timeout=2 * _STOP_GRACE_S)
            self.stopped = not self._thread.is_alive()
        if self._audit_thread is not None:
            # UX-852's verifier: the audit writes the same fd, so it too
            # must be caught up before `close_jobserver` - two joins,
            # and its liveness folds into `stopped`.
            self._audit_thread.join(timeout=JOBSERVER_AUDIT_INTERVAL_S + 2.0)
            if self._audit_thread.is_alive():
                self._audit_thread.join(timeout=2.0)
            self.stopped = self.stopped and not self._audit_thread.is_alive()
        if self.stopped and not peer_unknown:  # UX-1462 review 3: a worker still running owns the tokens
            self.audit_leaks()  # UX-1462: a holder killed after the last audit is refilled before the books close
        self._write_final()

    def _write_final(self) -> None:
        """UX-1462: the books at stop, vault + outstanding == pool; a broker's later row balances what it lent."""
        self._sample_vault()
        if not self.ledger_path or self._holders is None:
            return
        vault = _count_tokens(self.fd) if self.stopped and not self._peer_unknown else None
        holders = None if vault is None else self._holders.refresh()  # a refill whose row was refused stays closed
        if vault is None or (holders is None and not self.broker_owns_audit):
            row = {"event": "final", "source": "controller", "ceiling": self.ceiling} | _UNREAD
            unknown = (self._peer_unknown or _UNCOUNTED) if self.stopped else _OUTLIVED
            unknown = _UNTAILED if vault is not None else unknown
            _append_row(self.ledger_path, row | {"balanced": None, "unknown": unknown, "t": time.time()})
            return
        # UX-1528 review: a broker owns the verdict and reads the ledger itself; its holders here are informational
        debt, outstanding = (None, None) if holders is None else _dead_and_live(holders, self._dead_unpaid)
        surplus = max(self.surplus_max, vault - self.pool)  # UX-1512 review: a vault read above the pool is a mint
        row = {
            "event": "final",
            "source": "controller",
            "ceiling": self.ceiling,
            "pool": self.pool,
            "vault": vault,
            "lent": 0,
            "debt": debt,
            "holders": None if holders is None else len(holders),
            "outstanding": outstanding,
            "refills": _refills_by_cause(self.ledger_path)[0],
            "surplus": surplus,
            "balanced": None
            if outstanding is None or self.broker_owns_audit
            else vault + outstanding == self.pool and not surplus,
            "unknown": _BROKERS_VERDICT if self.broker_owns_audit else None,
            "idle_token_s": round(self.idle_token_s, 3),
            "vault_empty_s": round(self.vault_empty_s, 3),
            "sampled_s": round(self.sampled_s, 3),
            "t": time.time(),
        }
        _append_row(self.ledger_path, row)


class Broker:
    """UX-849: `PoolController`'s sibling - it never resizes the global
    pool, it only moves tokens already in it into the proxy of whichever
    *running* element has the least slack (`plan`, `{element: slack_us}`
    from `--plan`'s `analyze.json`). An element `plan` does not name gets
    the plan's own median slack, so an unplanned element is treated as
    "average", neither starved nor favoured. A tie is broken by name -
    deterministic, not insertion order.

    `note_running`/`note_done` are the broker's view of which sandboxes
    are alive, fed by the caller from the shim's own decision rows and
    `.done` markers (never `/proc`). `tick()` is the distribution step,
    callable directly by a guard exactly like `PoolController.tick()`;
    `poll()` is what `_run()` calls, folding the decisions-file/`.done`
    scan in front of it for the real capture.
    """

    surplus = 0  # UX-1454: tokens clients returned beyond their grant, kept out of the vault
    _peer_unknown: Optional[str] = None  # UX-1462 review 4: set by `stop`
    _peer_unsent = 0
    clock = staticmethod(time.monotonic)  # UX-1517: a guard scripts it

    def __init__(
        self,
        global_fd: int,
        proxy_fds: dict,
        plan: dict,
        ledger_path: Optional[str] = None,
        scratch: Optional[dict] = None,
    ):
        """`scratch` (UX-849's own arg-count cap, the `kind_context`
        shape `_resolve_kind_and_probe` already uses one module over):
        `{"decisions": path, "proxies_dir": path, "peak_rss": {element:
        bytes}, "meminfo_path": path, "cgroup_root": path, "self_cgroup": path,
        "raw_log_path": path}` - UX-850
        added the peak-RSS pair, UX-854 the raw log path `poll()` rereads
        for `pid_to_element` once a second; all optional (`{}`/the real
        file) for a guard driving `tick()`/`note_running`/`note_done`
        directly."""
        scratch = scratch or {}
        self.global_fd = global_fd
        self.proxy_fds = dict(proxy_fds)
        self.plan = dict(plan)
        self.median_slack = statistics.median(self.plan.values()) if self.plan else 0
        self.element_max_jobs: dict = {}
        self.running: set = set()
        self.granted = dict.fromkeys(self.proxy_fds, 0)
        self.grants = 0
        self.drains = 0
        # UX-854: leaks refilled either at `note_done` (proxy remainder
        # to the global FIFO) or on `tick()` (a dead wrapper holder's
        # tokens back to the still-running element's proxy).
        self.leaks = 0
        self.tokens_refilled = 0
        self.debt: dict[str, dict[str, int]] = {}  # UX-1462 review: exit refunds unpaid, by cause
        self.unsent = 0  # UX-1462 review 3: read from the vault, refused on the way back
        self.ledger_path = ledger_path
        self._holders = _HolderTail(ledger_path) if ledger_path else None
        self._dead_unpaid: dict = {}  # UX-1462 review 4: the last audit's verified-dead holders it could not refund
        self._unclosed: set = set()  # UX-1528: exited sandboxes whose holders a failed read left open
        self.decisions_path = scratch.get("decisions")
        self.proxies_dir = scratch.get("proxies_dir")
        # UX-850: memory is a second resource the pool reads - withheld
        # when granting would push an element's held tokens past what
        # its own planned peak RSS leaves room for.
        self.peak_rss = dict(scratch.get("peak_rss") or {})
        self.meminfo_path = scratch.get("meminfo_path") or _MEMINFO_PATH
        self.cgroup_paths = (scratch.get("cgroup_root") or _CGROUP_ROOT, scratch.get("self_cgroup") or _SELF_CGROUP)
        self.memory_withheld = 0
        self.raw_log_path = scratch.get("raw_log_path")
        self.pid_to_element: dict = {}
        self._pid_map_interval_s = 1.0
        self._pid_map_read_at = 0.0
        self._decisions_read = self._decisions_offset = 0  # complete rows; the byte after the last
        self._done_seen: set = set()  # (element, nonce): a sandbox already exited
        self._live: dict[str, dict] = {}  # UX-1530: element -> {nonce: shim pid} of sandboxes not yet exited
        self._unread_polls = 0  # UX-1529 review: polls in a row the decisions file could not be read
        self._good_reads = 0  # UX-1530 review: decisions reads that succeeded
        self._unclaimed_at: dict[str, int] = {}  # element -> `_good_reads` when its unclaimed tokens were drained
        self._stopping = False
        self._done_lock = threading.Lock()
        self._booked: set = set()  # (element, cause): an exit debt's incident row already written
        self.interval_s = JOBSERVER_BROKER_INTERVAL_S
        self.proxy_empty_s: dict = {}  # UX-1517: per running element, estimated as the vault's `vault_empty_s`
        self._proxy_at: dict = {}  # element -> (clock, readable) after the last tick's grants
        self._stop = threading.Event()
        self._thread = None
        self.stopped = True
        os.set_blocking(global_fd, False)

    def slack_for(self, element: str):
        return self.plan.get(element, self.median_slack)

    def _peak_for(self, element: str, median_peak) -> int:
        """The element's own planned peak, or `median_peak` (the plan's
        median, over `self.peak_rss`'s own values) for one `note_running`
        named but `--plan` did not (UX-853)."""
        peak = self.peak_rss.get(element)
        return median_peak if peak is None else peak

    def _memory_gate(self, element: str, grant_n: int, mem_available: Optional[int]) -> int:
        """UX-850/853: `grant_n` if granting it still fits under
        `MemAvailable` once every *running* element's own peak RSS times
        its held tokens (`reserved`) is set aside first, else 0 and a
        ledger row carrying `reserved`. Whole-or-nothing per tick - a
        shrunk grant is still a decision this tick's later elements
        would have to re-derive room for. `reserved` is read fresh each
        call, so an element already granted earlier this tick counts at
        its new total, not its start-of-tick one."""
        if not self.peak_rss or mem_available is None:
            return grant_n
        median_peak = statistics.median(self.peak_rss.values())
        candidate_peak = self._peak_for(element, median_peak)
        reserved = sum(
            self._peak_for(running, median_peak) * (1 + self.granted[running]) for running in self.running
        )  # +1 each: implicit
        if mem_available - reserved - candidate_peak * grant_n >= 0:
            return grant_n
        self.memory_withheld += 1
        self._log(
            {
                "event": "memory_withheld",
                "element": element,
                "tokens": grant_n,
                "mem_available": mem_available,
                "peak_rss": candidate_peak,
                "reserved": reserved,
                "t": time.time(),
            }
        )
        return 0

    def _cap_for(self, element: str) -> Optional[int]:
        max_jobs = self.element_max_jobs.get(element)
        return None if max_jobs is None else max(0, max_jobs - 1)

    def _log(self, row: dict) -> None:
        _append_row(self.ledger_path, row)

    def note_running(self, element: str, max_jobs: Optional[int] = None) -> None:
        """A sandbox for `element` started (the shim's own decision row)."""
        if element not in self.proxy_fds:
            return  # no proxy was pre-created for it - nothing to grant
        self.running.add(element)
        if max_jobs is not None:
            self.element_max_jobs[element] = max_jobs

    def note_done(self, element: str) -> None:
        """`element`'s sandbox exited - drain its proxy back to the
        global FIFO, non-blocking, in bulk reads (UX-1485). UX-854:
        whatever `granted` still exceeds the drained bytes was held by a
        wrapper holder now gone with the sandbox - written back to the
        global FIFO too, as a `leaked` row (`pid: null`, the holders are
        gone or unknown) rather than left to shrink the pool."""
        self.running.discard(element)
        fd = self.proxy_fds.get(element)
        if fd is None:
            return
        # UX-1462 review 2: owed in full before any I/O; the drain re-tags only what it reads.
        owed, self.granted[element] = self.granted[element], 0
        self._owe(element, "undrained", owed)
        self._drain_proxy(element, fd)
        if element in self.debt:
            self._repay(element)
        self._close_holders_of(element)

    def _drain_proxy(self, element: str, fd: int) -> None:
        """UX-1462 review 2: each byte read retires one `undrained` token as `drain_back`; a clean empty
        proxy leaves the rest to a holder gone with the sandbox (`sandbox_exit`). A failing read keeps
        it `undrained`, re-read on the next tick and at stop - never refunded from nothing."""
        surplus = 0
        while True:
            try:
                got = len(os.read(fd, _DRAIN_CHUNK))  # UX-1485: bulk reads, not one per byte
            except BlockingIOError:
                break
            except OSError:
                self._note_surplus_of(element, surplus)
                return
            if not got:
                break
            back = min(got, self.debt.get(element, {}).get("undrained", 0))
            self._move(element, "undrained", "drain_back", back)
            surplus += got - back  # UX-1454: only what was granted goes home; more is a client minting tokens
        self._note_surplus_of(element, surplus)
        missing = self.debt.get(element, {}).get("undrained", 0)
        if missing and self.decisions_path and not self._stopping:  # UX-1530 review: a sibling may hold them
            self._move(element, "undrained", "unclaimed", missing)
            self._unclaimed_at[element] = self._good_reads
            return
        self._move(element, "undrained", "sandbox_exit", missing)

    def _move(self, element: str, source: str, cause: str, tokens: int = 1) -> None:
        if tokens > 0:
            owed = self.debt[element]
            owed[source] -= tokens
            if not owed[source]:
                del owed[source]
            self._owe(element, cause, tokens)

    def _note_surplus_of(self, element: str, surplus: int) -> None:
        if surplus:
            self.surplus += surplus
            self._log({"event": "surplus", "element": element, "tokens": surplus, "t": time.time()})

    def _owe(self, element: str, cause: str, tokens: int) -> None:
        """UX-1462 review 2: the refund `element`'s exit owes the vault, by cause - `drain_back` the
        proxy's own bytes, `sandbox_exit` those a holder gone with the sandbox took."""
        if tokens > 0:
            owed = self.debt.setdefault(element, {})
            owed[cause] = owed.get(cause, 0) + tokens

    def _repay(self, element: str) -> None:
        """UX-1462 review: an exited element's refund is a debt until the vault takes it, retried every tick.
        Review 2: a cause's first attempt is the incident - a `drain` row, and one `leaked` row for a
        holder's tokens; a later landing is a `repaid` row naming its cause, never a second incident.
        `undrained` tokens are still in the proxy: never refunded, only re-read (`_settle`)."""
        for cause, owed in sorted(self.debt.pop(element).items()):
            if cause in ("undrained", "unclaimed"):
                self._owe(element, cause, owed)
                continue
            first = (element, cause) not in self._booked
            self._booked.add((element, cause))
            landed = _put_tokens(self.global_fd, owed).landed
            if landed < owed:
                self._owe(element, cause, owed - landed)
            self.tokens_refilled += landed if cause == "sandbox_exit" else 0
            row = {"element": element, "tokens": landed, "t": time.time()}
            if first and cause == "drain_back":
                self.drains += 1
                self._log({"event": "drain"} | row | _shortfall(owed, landed))
            elif first:
                self.leaks += 1
                self._log({"event": "leaked", "pid": None} | row | _shortfall(owed, landed))
            elif landed:
                self._log({"event": "repaid", "cause": cause} | row)

    def _settle(self) -> None:
        """Every exit debt, each tick and at stop: a proxy a failing read left `undrained` is re-read first."""
        _send_home(self)
        for element in list(self.debt):
            if self.debt[element].get("undrained") and element not in self.running:
                self._drain_proxy(element, self.proxy_fds[element])
            self._repay(element)

    @staticmethod
    def _holder_element(key: tuple, element: str, pid_to_element: dict) -> Optional[str]:
        """UX-1451 review: the sandbox a holder belongs to - its own row's
        element, else the trace's pid map for a host pid only; a
        namespaced pid's map entry may be another sandbox's same number."""
        if element:
            return element
        return None if _namespace_unsure(key) else pid_to_element.get(key[0])

    def _close_holders_of(self, element: str) -> None:
        """UX-1455 review: the exit refund above already paid every token
        this sandbox's holders took, so their acquires close here with no
        refund - the audit must never pay them a second time. UX-1528: a failed
        read leaves `element` in `_unclosed`, closed by the next good read."""
        if self._holders is not None:
            self._unclosed.add(element)
            self._closed_tail()

    def _closed_tail(self) -> Optional[dict]:
        """UX-1528: the tail, read once, each `_unclosed` sandbox's holders closed from it; None on a failed read."""
        holders = self._holders
        tail = holders.refresh() if holders is not None else None
        if holders is None or tail is None:
            return None
        for key, (tool, tokens, own) in list(tail.items()):
            element = self._holder_element(key, own, self.pid_to_element)
            if element in self._unclosed:
                holders.outstanding.pop(key, None)  # closed whether or not its row lands (UX-1459)
                self._log(
                    {"event": "closed", "element": element, "tool": tool, "pid": key[0], "tokens": tokens}
                    | {"cause": "sandbox_exit", "t": time.time()}
                    | _holder_fields(key)
                )
        self._unclosed.clear()
        return tail

    def _audit_wrapper_leaks(self, pid_to_element: dict) -> None:
        """UX-854's verifier (point 1): when a `Broker` exists, it is the
        *sole* auditor of wrapper holders on this ledger -
        `PoolController.audit_leaks` stays off (`broker_owns_audit`), so
        the two never race the same file unlocked. A gone pid mapped to
        a *running* element goes back to that element's own proxy (it
        may take the tokens again); anything else - unmapped, or mapped
        to an element not running - goes back to the global FIFO with
        `PoolController.audit_leaks`'s own row shape plus `element:
        null`. A pid this call already closed with a `leaked` row does
        not resurface: the next read of `ledger_path` pops it."""
        holders = self._holders
        if holders is None or (self._unclosed and self._closed_tail() is None):  # UX-1528: closed before any audit
            return
        self._dead_unpaid = {}
        for key, tool, tokens, own in _gone_holders(holders):
            pid = key[0]
            element = self._holder_element(key, own, pid_to_element)
            if element is None and _namespace_unsure(key):
                continue  # ownership ambiguous: the sandbox's exit refund pays it (UX-1451 review)
            if element is not None and element in self.running and element in self.proxy_fds:
                landed = _put_tokens(self.proxy_fds[element], tokens).landed  # UX-1457: a full proxy owes the rest
                self._note_unpaid(key, tokens - landed)
                if not landed:
                    continue
                holders.settle(key, tool, tokens, landed)
                self.leaks += 1
                self.tokens_refilled += landed
                self._log(
                    {"event": "leaked", "element": element, "pid": pid, "tokens": landed, "t": time.time()}
                    | _holder_fields(key)
                    | _shortfall(tokens, landed)
                )
            else:
                landed = _put_tokens(self.global_fd, tokens).landed
                self._note_unpaid(key, tokens - landed)
                if not landed:
                    continue
                holders.settle(key, tool, tokens, landed)
                self.leaks += 1
                self.tokens_refilled += landed
                self._log(
                    {"event": "leaked", "tool": tool, "pid": pid, "tokens": landed, "element": None, "t": time.time()}
                    | _holder_fields(key)
                    | _shortfall(tokens, landed)
                )

    def _note_unpaid(self, key: tuple, owed: int) -> None:
        if owed > 0:
            self._dead_unpaid[key] = owed  # UX-1462 review 4: verified dead, owed the rest

    def tick(self, pid_to_element: Optional[dict] = None) -> None:
        """One control step: whatever is readable on the global FIFO
        right now is handed to the running element with the least slack
        first, filling it to its own cap before moving to the next -
        never round-robin, so the element that most needs a core gets
        every token it can use before the next one sees any. UX-854's
        wrapper-leak audit runs every call, independent of whether the
        global FIFO had anything to distribute this tick."""
        self._settle()
        self._audit_wrapper_leaks(pid_to_element or {})
        carried = self.unsent
        if not _drain_vault(self):
            self._sample_proxies()
            return
        order = sorted((self.running & self.proxy_fds.keys()), key=lambda element: (self.slack_for(element), element))
        # UX-850: read once per tick, not per element - `MemAvailable`
        # moves on the host's own clock, not the broker's ordering.
        mem_available = read_build_memory(self.meminfo_path, *self.cgroup_paths)[0] if self.peak_rss else None
        for element in order:
            if self.unsent <= 0:
                break
            cap = self._cap_for(element)
            room = self.unsent if cap is None else max(0, cap - self.granted[element])
            grant_n = min(self.unsent, room)
            if grant_n <= 0:
                continue
            grant_n = self._memory_gate(element, grant_n, mem_available)
            if grant_n > 0:
                grant_n = _put_tokens(self.proxy_fds[element], grant_n).landed
            if grant_n <= 0:
                continue
            self.granted[element] += grant_n
            self.unsent -= grant_n
            self.grants += 1
            self._log({"event": "grant", "element": element, "tokens": grant_n, "t": time.time()})
        # No running element in the plan could take the rest (every proxy at its cap, or nothing
        # running yet) - hand it back rather than let it sit lost in this tick's own read.
        _send_home(self, carried)
        self._sample_proxies()

    def _sample_proxies(self) -> None:
        """UX-1517: a running element's proxy empty after the grants at both ends of an interval counts it in
        `proxy_empty_s`. An endpoint estimate, as `vault_empty_s`: who waited is the client's `wait_s`."""
        now = self.clock()
        for element in sorted(self.running & self.proxy_fds.keys()):
            readable = _readable_tokens(self.proxy_fds[element])
            was_at, was = self._proxy_at.get(element, (now, None))
            empty = was == 0 and readable == 0
            self.proxy_empty_s[element] = self.proxy_empty_s.get(element, 0.0) + (now - was_at if empty else 0.0)
            self._proxy_at[element] = (now, readable)
        for element in self._proxy_at.keys() - self.running:
            del self._proxy_at[element]

    def _scan_decisions(self) -> bool:
        """False when the decisions file could not be read: a listed marker's row may be unread."""
        if not self.decisions_path:
            return True
        read = _read_rows(self.decisions_path, self._decisions_offset)
        if read is None:
            return False
        rows, self._decisions_offset = read
        self._good_reads += 1
        _log_malformed(self, "decisions", rows)
        for row in rows:
            element, decision = (row.get("element"), row.get("decision")) if row else (None, None)
            if element and decision and decision != JOBSERVER_PINNED:
                pid, start = row.get("pid"), row.get("start")
                if not isinstance(start, int) or isinstance(start, bool):  # an older shim's row: read it now
                    start = _start_time(pid) if isinstance(pid, int) else None
                with self._done_lock:  # UX-1530: a sandbox is its (element, nonce); the pid is for liveness
                    self._live.setdefault(element, {})[row.get("nonce")] = (pid, start)
                self.note_running(element, row.get("max_jobs"))
                self._claim(element)
        self._decisions_read += len(rows)
        return True

    def _claim(self, element: str) -> None:
        """UX-1530 review: tokens a drain found missing are lent again to the sandbox started since."""
        tokens = self.debt.get(element, {}).pop("unclaimed", 0)
        self._unclaimed_at.pop(element, None)
        if tokens:
            self.granted[element] += tokens
            self._log({"event": "claimed", "element": element, "tokens": tokens, "t": time.time()})
        if element in self.debt and not self.debt[element]:
            del self.debt[element]

    def _expire_unclaimed(self) -> None:
        """Unclaimed `_CLAIM_READS` reads after their drain, with no sandbox of the element live: a holder's, gone."""
        for element, mark in list(self._unclaimed_at.items()):
            if self._good_reads - mark >= _CLAIM_READS and not self._live.get(element):
                del self._unclaimed_at[element]
                self._move(element, "unclaimed", "sandbox_exit", self.debt.get(element, {}).get("unclaimed", 0))

    def _list_done(self) -> list:
        if not self.proxies_dir:
            return []
        try:
            names = os.listdir(self.proxies_dir)
        except OSError:
            return []
        return [marker for marker in map(_done_marker, names) if marker]

    def _scan_done(self, listed: Optional[list] = None) -> None:
        for element, nonce in self._list_done() if listed is None else listed:
            self._exit_once(element, nonce)

    def _exit_once(self, element: str, nonce: Optional[str]) -> None:
        """UX-1530: the proxy is shared by an element's sandboxes - drained once none of them is live."""
        with self._done_lock:  # UX-1462 review 2: a poll thread past its join and stop() scan at once
            if (element, nonce) in self._done_seen:
                return
            self._done_seen.add((element, nonce))
            live = self._live.get(element, {})
            live.pop(nonce, None)
            if live:
                return
        self.note_done(element)

    def _dead_shims(self) -> list:
        """UX-1530 review: sandboxes whose shim is gone, marker or not (killed, its write refused) - the audit's
        liveness test, taken before the decisions read so a sandbox started since is known when they exit."""
        return [
            (element, nonce)
            for element, live in list(self._live.items())
            for nonce, (pid, start) in list(live.items())
            if isinstance(pid, int) and _shim_is_gone(pid, start)
        ]

    def _exit_dead_shims(self, dead: list) -> None:
        for element, nonce in dead:
            live = self._live.get(element, {})
            with self._done_lock:  # its marker may have been applied before its row was read
                self._done_seen.add((element, nonce))
                if live.pop(nonce, False) is False or live:
                    continue
            self.note_done(element)

    def _maybe_refresh_pid_to_element(self) -> None:
        """UX-854: the tracer's own `read_pid_to_element` re-streams the
        whole raw log - once a second, not once a 100ms tick, is the cap
        the task set. Bound as `pid_to_element_reader` at import time
        (this module never reaches the tracer for it directly)."""
        if not self.raw_log_path or not pid_to_element_reader:
            return
        now = time.monotonic()
        if now - self._pid_map_read_at < self._pid_map_interval_s:
            return
        self._pid_map_read_at = now
        self.pid_to_element = pid_to_element_reader(self.raw_log_path)

    def poll(self) -> None:
        """`_run()`'s own step: learn who is running or done, then
        distribute. Split from `tick()` so a guard can drive the
        distribution directly against a scripted population instead of
        real decision/`.done` files."""
        done = self._list_done()  # UX-1529: listed first - a marker's decision row was written before it
        dead = self._dead_shims()
        self._unread_polls = 0 if self._scan_decisions() else self._unread_polls + 1
        if self._unread_polls == _UNREAD_POLLS:
            self._log({"event": "decisions_unread", "polls": _UNREAD_POLLS, "markers": len(done), "t": time.time()})
        if self._unread_polls == 0 or self._unread_polls >= _UNREAD_POLLS:
            self._scan_done(done)
        self._exit_dead_shims(dead)
        self._expire_unclaimed()
        self._maybe_refresh_pid_to_element()
        self.tick(self.pid_to_element)

    def _run(self) -> None:
        try:
            _run_guarded(self, self.poll, self.interval_s, "broker")
        finally:
            _thread_exits()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self, peer_unknown: Optional[str] = None, peer_unsent: int = 0) -> None:
        """UX-1462 review 4: `peer_unknown` why another vault writer may still move tokens; `peer_unsent`
        the admission broker's tokens the vault refused back - owed in this row, the last."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self.interval_s + _STOP_GRACE_S)
            if self._thread.is_alive():
                self._thread.join(timeout=2 * _STOP_GRACE_S)
            self.stopped = not self._thread.is_alive()
        self._peer_unknown, self._peer_unsent = peer_unknown, peer_unsent
        if not self.stopped or peer_unknown:  # UX-1462 review 3: a writer may be mid-move - touch nothing
            self._write_final()
            return
        self._stopping = True  # UX-1530 review: no sandbox runs after stop - nothing is left to claim
        self._scan_done()  # UX-1462 review 2: a sandbox that exited after the last poll drains before the books
        for element in [element for element, tokens in self.granted.items() if tokens]:
            self._live.pop(element, None)  # bst has exited by stop: a proxy still lent, its marker never written
            self.note_done(element)
        for element, fd in self.proxy_fds.items():  # UX-1462 review 3: a `+` after an exit refund is a second copy
            self._drain_proxy(element, fd)
        for element in list(self._unclaimed_at):
            self._move(element, "unclaimed", "sandbox_exit", self.debt.get(element, {}).get("unclaimed", 0))
        self._settle()
        self._audit_wrapper_leaks(self.pid_to_element)  # UX-1462: the same last audit, the broker's own
        self._write_final()

    def _write_final(self) -> None:
        """UX-1462: vault == the controller's pool, read once both stopped. An unpaid exit refund is `debt`
        (UX-1462 review), a token still lent at the final row `lent`: either one reads unbalanced (review 2)."""
        if not self.ledger_path or self._holders is None:
            return
        refills, controller = _refills_by_cause(self.ledger_path)
        peer = controller.get("unknown") if controller.get("vault") is None else None  # its counts withheld
        reason = self._peer_unknown or peer if self.stopped else _OUTLIVED
        vault = None if reason else _count_tokens(self.global_fd)
        holders = None if reason or vault is None else self._closed_tail()  # a refused refill row stays closed
        if holders is None:
            row = controller | {"event": "final", "source": "broker"} | _UNREAD | {"balanced": None}
            unknown = reason or (_UNCOUNTED if vault is None else _UNTAILED)
            row |= {"unknown": unknown, "proxy_empty_s": self._proxy_empty(), "t": time.time()}
            _append_row(self.ledger_path, row)
            return
        lent, pool = sum(self.granted.values()), controller.get("pool")
        dead, outstanding = _dead_and_live(holders, self._dead_unpaid)
        debt = sum(sum(owed.values()) for owed in self.debt.values()) + self.unsent + dead + self._peer_unsent
        surplus = controller.get("surplus", 0) + self.surplus  # UX-1462 review 3: a minted token never balances
        surplus = surplus if pool is None else max(surplus, vault - pool)  # UX-1512 review: what it read
        row = controller | {
            "event": "final",
            "source": "broker",
            "vault": vault,
            "lent": lent,
            "debt": debt,
            "holders": len(holders),
            "outstanding": outstanding,
            "refills": refills,
            "surplus": surplus,
            "balanced": None if pool is None else vault == pool and not lent and not debt and not surplus,
            "unknown": _NO_POOL if pool is None else None,
            "proxy_empty_s": self._proxy_empty(),
            "t": time.time(),
        }
        _append_row(self.ledger_path, row)

    def _proxy_empty(self) -> dict:
        return {element: round(seconds, 3) for element, seconds in sorted(self.proxy_empty_s.items())}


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
        self._requests_read = self._requests_offset = 0  # complete rows; the byte after the last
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
        rows, self._requests_offset = _complete_rows(self.requests_path, self._requests_offset)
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
