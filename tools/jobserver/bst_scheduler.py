"""UX-2213: under `--bst-patch jobserver`, a BuildQueue builder past bst's first holds one vault token.

`install(vault_fd, ledger, audited, tickets)` wraps `BuildQueue.__init__` so each build queue's `_resources` is a
`TokenResources` over the scheduler's stock `Resources`: a reservation past bst's one floating implicit slot
spends a token it already holds, else reads one vault byte non-blocking, else arms `loop.add_reader` and refuses
(a failed read refuses unarmed: `running` is at least 1 there, so a build's end harvests again).
A release keeps its token for the same iteration's harvest; `settle`, queued by `call_soon` behind that harvest,
writes the excess home; a release that leaves no build running settles at once. UX-2221: with a withdraw ticket
waiting (`tickets`, the controller's FIFO), a release gives up its kept token at once; every token going home reads a
ticket first, after its release row, and one read is a token destroyed. UX-2670: with `floor` builds running a release
sends its token home before the harvest, and a reservation reads only once the vault stayed readable for `GRACE_S`.
`release` and `settle` never raise: an error is one line through `say`. Rows are `acquire` / `release`, tool
`bst-scheduler`, keyed `(pid, "", "", start)`, framed as every ledger writer's.
`selftest()` is check mode's: install on a stub queue, then rows on a scratch ledger over a private FIFO.
UX-2236: `install` also wraps `Job.terminate` and `utils._kill_process_tree` to set `ended` first (a live pid only).

Stdlib only, Python 3.10: bst's own interpreter loads this file by path (`bst_patch.py`). The module body is
imports and definitions.
"""

import contextlib
import errno
import fcntl
import functools
import importlib
import json
import os
import stat
import sys
import tempfile
import termios
import threading
import time
import weakref

TOOL = "bst-scheduler"
ACQUIRES = ".acquires"
GRACE_S = 0.05  # UX-2670: what a running make has to take a token before a ready build past the floor may
_EVERY = weakref.WeakSet()  # UX-2220: every TokenResources this bst made; one freed holds nothing a loop moves


def say(text):
    """One stderr line; never raises (bga gone leaves stderr a closed pipe: EPIPE)."""
    with contextlib.suppress(Exception):  # the one line must not become the error it reports
        sys.stderr.write(f"bga: bst-scheduler: {text}\n")
        sys.stderr.flush()


def _regular(path, flags):
    fd = os.open(path, flags | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, 0o666)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise OSError(errno.EINVAL, "not a regular file", path)
    return fd


def _append_row(path, row):
    r"""`\n{row}\n` in one write; landed iff it got through its `}`."""
    if not path:
        return False
    data = b"\n" + json.dumps(row, separators=(",", ":")).encode("utf-8") + b"\n"
    try:
        with open(path, "ab", buffering=0, opener=_regular) as handle:
            written = handle.write(data) or 0
    except OSError:
        return False
    return written >= len(data) - 1


def _count_acquire(path):
    """`<ledger>.acquires`' byte after a landed acquire; refused, the count reads low."""
    try:
        with open(path + ACQUIRES, "ab", buffering=0, opener=_regular) as handle:
            handle.write(b".")
    except OSError:
        pass


def _boottime_ticks():
    """This process's time-namespace boottime offset in ticks; 0 without timens, None unreadable."""
    try:
        with open("/proc/self/timens_offsets", encoding="utf-8") as handle:
            for line in handle:
                name, seconds, nanoseconds = line.split()
                if name == "boottime":
                    tick = 10**9 // os.sysconf("SC_CLK_TCK")
                    return (
                        None if int(nanoseconds) % tick else int(seconds) * (10**9 // tick) + int(nanoseconds) // tick
                    )
    except FileNotFoundError:
        return 0
    except (OSError, ValueError):
        return None
    return 0


def start_time():
    """`/proc/self/stat`'s starttime on the initial time namespace's clock; None unreadable."""
    try:
        with open("/proc/self/stat", encoding="utf-8", errors="replace") as handle:
            start = int(handle.read().rpartition(")")[2].split()[19])
    except (OSError, IndexError, ValueError):
        return None
    offset = _boottime_ticks()
    return None if offset is None else start - offset


def _put(fd, n):
    """The module's one token write."""
    return os.write(fd, b"+" * n)


def _readable(fd):
    buf = bytearray(4)
    fcntl.ioctl(fd, termios.FIONREAD, buf, True)
    return int.from_bytes(buf, sys.byteorder)


class Vault:
    """The vault's fd, fstat'd once, and the books its tokens go to: the ledger, whether an audit refunds a refused
    release, and the holder `(pid, start)` its rows name."""

    floor = None  # UX-2670: the builds that take a token without waiting for the makes; None, all of them
    scarce = None  # UX-2670: the fd of the controller's one byte: `0`, the floor holds; else memory binds, no floor
    waits = None  # UX-2760: the fd of the byte the relays read: `1` while a ready build under the floor has no token

    def __init__(self, fd, ledger=None, audited=False, identity=None, tickets=None):
        self.fd, self.ledger, self.audited, self.tickets = fd, ledger, audited, tickets
        self.pid, self.start = identity if identity is not None else (os.getpid(), start_time())
        info = os.fstat(fd)
        self.fifo = f"{info.st_dev}:{info.st_ino}"


class TokenResources:
    """A BuildQueue's `Resources`: the stock counter first, then one vault token per build past the first."""

    def __init__(self, stock, scheduler, vault):
        self._stock, self._scheduler, self.fd = stock, scheduler, vault.fd
        self.tickets = getattr(vault, "tickets", None)  # UX-2221
        self.floor = self._kept = getattr(vault, "floor", None) or sys.maxsize
        self.scarce = getattr(vault, "scarce", None)
        self.waits, self._waiting, self._said, self._telling = getattr(vault, "waits", None), False, False, False
        self.ledger, self.audited, self.pid, self.start, self.fifo = (
            vault.ledger,
            vault.audited,
            vault.pid,
            vault.start,
            vault.fifo,
        )
        self.running = 0  # this queue's builds in flight
        self.held = 0  # tokens read and not home; spendable
        self.booked = 0  # of `held`, those whose acquire row landed
        self.kept = 0  # booked tokens whose release row was refused: the audit's (token.c's rule)
        self._armed = None  # the loop whose reader is ours
        self._look = None  # UX-2670: (its loop, the timer) while a readable vault is given GRACE_S to the makes
        self._idle = 0  # builds past the floor that may read now: the tokens in the vault at both ends of the grace
        self._ticket, self._pending, self._deferred = 0, False, False
        self._thread = threading.get_ident()
        _EVERY.add(self)

    def _read_floor(self):
        """UX-2670: once a `reserve` or `release`. No floor while memory binds the pool, or its byte cannot be read: a token
        then starts a build and never widens a make whose jobs may not fit."""
        if self.scarce is None:
            return
        self.floor = sys.maxsize
        with contextlib.suppress(OSError):
            if os.pread(self.scarce, 1, 0) == b"0":
                self.floor = self._kept

    def _wait(self, waiting):
        """UX-2760: told behind the harvest that is running, so a build it refuses keeps the byte up. Never raises."""
        self._waiting = waiting
        if self.waits is not None and (waiting or self._said) and not self._telling:
            with contextlib.suppress(Exception):
                self._scheduler.loop.call_soon(self._tell)
                self._telling = True

    def _tell(self):
        self._telling = False
        if self.waits is not None and (self._waiting or self._said):  # each refusal: a relay may have lowered it
            with contextlib.suppress(OSError):  # the next one says it again; a relay bounds a stale byte
                os.pwrite(self.waits, b"1" if self._waiting else b"0", 0)
                self._said = self._waiting

    def _need(self):
        return max(self.running - 1, 0)

    def _row(self, row):
        row.update(tool=TOOL, pid=self.pid, tokens=1, t=time.time(), inv="", pidns="", fifo=self.fifo, element="")
        if self.start is not None:
            row["start"] = self.start
        return _append_row(self.ledger, row)

    def _on_loop(self, what):
        if threading.get_ident() == self._thread:
            return True
        say(f"{what} called off bst's loop thread; no token moved")
        return False

    def reserve(self, resources, exclusive=None, *, peek=False):
        if not self._stock.reserve(resources, exclusive, peek=peek):
            if not peek:
                self._wait(False)  # another queue's job has the slot: no token would start this build
            return False
        self._read_floor()
        if peek:
            may_read = self.running < self.floor or self._idle > 0
            return self.running == 0 or self.held > self._need() or (may_read and _readable(self.fd) > 0)
        if not self._on_loop("reserve"):
            return True
        if self.running == 0:  # bst's own implicit slot
            self.running = 1
            self._wait(False)
            return True
        if self.held > self._need():  # a token a release kept for this harvest
            self.running += 1
            self._wait(False)
            return True
        try:
            data = None if self._makes_first() else os.read(self.fd, 1)
        except BlockingIOError:
            data = None
        except OSError as error:  # a raise here loses what this harvest popped, and bst hangs with none running
            self._stock.release(resources)
            say(f"reserve: the vault read failed ({error}); one build fewer until the next harvest")
            return False
        if not data:
            self._stock.release(resources)
            self._arm()
            self._wait(self.running < self._kept)
            return False
        self.held += 1
        if self._row({"event": "acquire"}):
            self.booked += 1
            _count_acquire(self.ledger)
        self.running += 1
        self._wait(False)
        return True

    def _makes_first(self):
        """UX-2670: past the floor with no token left over by a grace; one that was is this build's."""
        if self.running < self.floor:
            return False
        self._idle -= 1
        if self._idle >= 0:
            return False
        self._idle = 0
        return True

    def release(self, resources):
        try:
            self._stock.release(resources)
        except Exception as error:  # a raise here skips job_completed and bst hangs
            say(f"release: {type(error).__name__}: {error}")
        try:
            if not self._on_loop("release"):
                return
            self._read_floor()
            self.running = max(self.running - 1, 0)
            if self.running == 0:
                self.settle()
                self._waiting = False
                self._tell()  # now: the loop may be stopping
                return
            # UX-2221: a pending withdraw before the harvest; UX-2670: past the floor, the makes before it
            if self.held > self._need() and (self.running >= self.floor or self._ticket_waiting()):
                self._home_one()
            if not self._pending:
                self._queue(deferred=False)
        except Exception as error:
            say(f"release: {type(error).__name__}: {error}")

    def _queue(self, deferred):
        self._ticket += 1
        self._pending, self._deferred = True, deferred
        self._scheduler.loop.call_soon(self.settle, self._ticket)

    def settle(self, ticket=None):
        """Every token past `max(running - 1, 0)` home; queued (`ticket`), once more behind a pending harvest. Called
        directly (a release to no build running) it never defers: the loop's last batch would drop it. Never raises."""
        try:
            if ticket is not None:
                if ticket != self._ticket:
                    return  # superseded by a later queueing
                self._pending = False
                if self._scheduler._sched_handle is not None and not self._deferred:
                    self._queue(deferred=True)
                    return
            self._deferred = False
            while self.held > self._need():
                self._home_one()
        except Exception as error:
            say(f"settle: {type(error).__name__}: {error}")

    def _home_one(self):
        if self.held > self.booked:  # its acquire was refused: no row to close
            self.held -= 1
            self._put_token()
        elif self._row({"event": "release"}) or not self.audited:
            self.held, self.booked = self.held - 1, self.booked - 1
            self._put_token()
        else:  # a refused release row under an audit: the token waits for it
            self.held, self.booked, self.kept = self.held - 1, self.booked - 1, self.kept + 1

    def _ticket_waiting(self):
        try:
            return self.tickets is not None and _readable(self.tickets) > 0
        except OSError:
            return False

    def _spend_ticket(self):
        try:
            return self.tickets is not None and bool(os.read(self.tickets, 1))
        except OSError:  # EAGAIN: none waiting, or the controller read it back first
            return False

    def _put_token(self):
        if self._spend_ticket():  # its release row already landed: destroyed, never also written home
            return
        try:
            _put(self.fd, 1)
        except OSError as error:  # a failed write is a lost token, never retried into a mint
            say(f"one token lost: {error}")

    def _arm(self):
        loop = self._scheduler.loop
        if self._armed is loop:
            return
        if self._look is not None and self._look[0] is loop:
            if self.running >= self.floor:
                return  # its timer looks again
            self._look[1].cancel()  # a build under the floor waits for no grace
        self._look = None
        loop.add_reader(self.fd, self._woken)
        self._armed = loop

    def _woken(self):
        loop, self._armed = self._armed, None
        if loop is not None:
            loop.remove_reader(self.fd)
            if self.running == 0:  # UX-2612: the loop may be stopping; bst's next run would keep the dead handle
                return
            if self.running >= self.floor:
                self._look = (loop, loop.call_later(GRACE_S, self._looked, _readable(self.fd)))
                return
        self._scheduler._sched()
        self._wait(False)

    def _looked(self, seen):
        """UX-2670: the grace is over; each token there at both ends starts one build in the harvest queued now, none
        re-arms the reader."""
        self._look = None
        if self.running == 0:  # its last release queued a harvest, or the loop is stopping
            return
        self._idle = min(seen, _readable(self.fd))
        if self.running >= self.floor and not self._idle:
            self._arm()
            return
        self._scheduler._sched()
        self._scheduler.loop.call_soon(self._forget)  # behind that harvest: the count is no later one's

    def _forget(self):
        self._idle = 0


ended = False


def _resolves(pid):
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True
    except (OSError, TypeError, ValueError, OverflowError):
        return False
    return True


def wrap_ended(owner, name, live_pid=False):
    """`owner.name` sets `ended` before calling through (with `live_pid`, only if its first argument's pid resolves)."""
    real = getattr(owner, name)

    @functools.wraps(real)
    def call(*args, **kwargs):
        global ended
        if not live_pid or (args and _resolves(args[0])):  # an already-reaped buildbox-run ended no tree
            ended = True
        return real(*args, **kwargs)

    setattr(owner, name, call)


def idle():
    """UX-2220: no TokenResources holds a token or keeps one for the audit."""
    return all(tokens.held == 0 and tokens.kept == 0 for tokens in list(_EVERY))


def wrap(build_queue, base, vault):
    """`build_queue.__init__` runs `base.__init__`, then puts a `TokenResources` over the stock resources."""

    def __init__(self, scheduler, *args, **kwargs):
        base.__init__(self, scheduler, *args, **kwargs)
        self._resources = TokenResources(self._resources, scheduler, vault)

    build_queue.__init__ = __init__


def install(vault_fd, ledger, audited, tickets=None, builds=(None, None, None)):
    """Wrap BuildStream's own BuildQueue over the vault `vault_fd`; `tickets` the withdraw-ticket FIFO or None;
    `builds` the number that keep today's hand-over (None: all of them), the fd of the byte that suspends it, and the
    fd of the byte that tells the relays a build under that number waits."""
    build = importlib.import_module("buildstream._scheduler.queues.buildqueue")  # bst's own, loaded already
    base = importlib.import_module("buildstream._scheduler.queues.queue")
    vault = Vault(vault_fd, ledger, audited, tickets=tickets)
    vault.floor, vault.scarce, vault.waits = builds
    wrap(build.BuildQueue, base.Queue, vault)
    wrap_ended(importlib.import_module("buildstream._scheduler.jobs.job").Job, "terminate")
    wrap_ended(importlib.import_module("buildstream.utils"), "_kill_process_tree", live_pid=True)


class _Stock:
    def __init__(self, builders):
        self.used, self.builders = 0, builders

    def reserve(self, resources, exclusive=None, *, peek=False):
        if self.used >= self.builders:
            return False
        self.used += 0 if peek else 1
        return True

    def release(self, resources):
        self.used -= 1


class _Scheduler:
    def __init__(self):
        self.resources, self.loop, self._sched_handle = _Stock(3), _Loop(), None


class _Loop:
    def __init__(self):
        self.soon, self.readers = [], {}

    def call_soon(self, callback, *args):
        self.soon.append((callback, args))

    def add_reader(self, fd, callback):
        self.readers[fd] = callback

    def remove_reader(self, fd):
        self.readers.pop(fd, None)


def selftest():
    """Install on a stub queue, then reserve x3, release x3 and settle on a private FIFO of 2 tokens."""

    class Base:
        def __init__(self, scheduler):
            self._resources = scheduler.resources

    class Stub(Base):
        pass

    with tempfile.TemporaryDirectory(prefix="bga-bst-selftest-") as scratch:
        ledger, fifo = os.path.join(scratch, "ledger.jsonl"), os.path.join(scratch, "vault")
        os.mkfifo(fifo)
        fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            _put(fd, 2)
            scheduler = _Scheduler()
            wrap(Stub, Base, Vault(fd, ledger))
            tokens = Stub(scheduler)._resources
            took = [tokens.reserve([2, 0]) for _ in range(3)]
            tokens.ledger = scratch  # a directory: the next row is refused, the token goes home bare
            tokens.release([2, 0])
            for callback, args in scheduler.loop.soon:
                callback(*args)
            tokens.ledger = ledger
            tokens.release([2, 0])
            tokens.release([2, 0])
            with open(ledger, "rb") as handle:
                rows = [json.loads(line) for line in handle if line.strip()]
            got = (took, [row["event"] for row in rows], os.path.getsize(ledger + ACQUIRES), _readable(fd))
            want = ([True, True, True], ["acquire", "acquire", "release"], 2, 2)
            if got != want or tokens.held or rows[0].get("start") != start_time() or rows[0]["tool"] != TOOL:
                raise RuntimeError(f"selftest read {got}, held {tokens.held}; wanted {want}, held 0")
            if "__init__" not in Stub.__dict__:
                raise RuntimeError("selftest: the stub queue was not wrapped")
        finally:
            os.close(fd)
