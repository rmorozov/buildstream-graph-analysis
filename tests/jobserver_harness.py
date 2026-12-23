"""UX-1510: the pool's real actors - `PoolController` (tick, audit), `Broker`, `AdmissionBroker` and
`PoolShutdown` - on their own threads, one at a time, each parked before every os.read, os.write,
FIONREAD, open, ledger append, listdir, kill, /proc status and `ns` link, poll, Event.wait and Thread.join it
reaches. A seeded `Random` or a script picks the next actor and the fault at its site; a model of
`_common.sh`'s client (take, acquire row, release row, give back - killable between any two, a row
torn until its write returns) and of a sandbox (admission, a zombie until reaped, exit marker) is the
rest of the world; a reaped pid or namespace is handed out again, and a virtual /proc the scan reads.
0 production lines: `monkeypatch` on each `ACTORS` module's globals and `_jsonl.open`. Time is virtual; a 5 s wall
watchdog per handoff names the site. UX-1640: a SIGINT on the thread running stop or close (UX-1644: or after a read
or write returned); the ledger, decisions or requests file truncated, regrown or rotated at its reader's open; the
holds report on a thread of its own beside the tail.

V vault, P proxies (FIONREAD outside the seam), H held by live clients and sandboxes, U unsent, D
drained debt, O dead clients' tokens no refund has landed for yet, X dead clients' tokens no
acquire row or proxy covers, M - S client-minted tokens not yet caught as surplus. Checked:
  every step   V <= pool <= ceiling - 1;  V + P + H <= pool + M - S;  S <= M;  per unit, refunds <=
               losses, each into its holder's own proxy or the vault
  quiescent    V + P + H + U + D + O + X == pool + M - S;  each proxy within its grant
  final row    balanced -> V == pool;  False -> pool - V <= debt + lent + outstanding + X;  a dead
               holder's unpaid refund is debt, never outstanding;  None -> a reason;  after one that
               counts no token moves;  no I/O on a closed fd
  liveness     a holder whose pid answered kill(0), or whose status the scan read, as a zombie is judged
               gone;  no live sandbox holder is refunded
  readers      no complete decisions row goes unread;  the report and the tail agree per holder key;  the report
               reads as one file its passes opened;  stop ends in a verdict or a reason;  close ends every thread;
               at the end, the auditing tail, a fresh tail and the summary name the same open holds (UX-1585)
"""

import builtins
import collections
import contextlib
import errno
import fcntl
import functools
import io
import json
import os
import pathlib
import random
import re
import select
import signal
import sys
import tempfile
import termios
import threading
import time
import types

import pytest

from tools.jobserver import _io, _jsonl
from tools.jobserver import admission as _admission
from tools.jobserver import audit as _audit
from tools.jobserver import broker as _broker
from tools.jobserver import bst_scheduler as _bst_scheduler
from tools.jobserver import controller as _controller
from tools.jobserver import ledger as _ledger
from tools.jobserver import memory as _memory
from tools.jobserver import shutdown as _shutdown

#: UX-1519: every module an actor runs in; a seam is patched in each module that binds its name.
ACTORS = (_io, _audit, _controller, _broker, _admission, _shutdown)
ACTOR_FILES = frozenset(module.__file__ for module in ACTORS)


def mount_id(path):
    """UX-1581: the id of the mount `path` is on, read as the scan reads it - from an O_PATH handle's fdinfo."""
    fd = os.open(path, os.O_PATH | os.O_DIRECTORY)
    try:
        info = pathlib.Path(f"/proc/self/fdinfo/{fd}").read_text().split()
    finally:
        os.close(fd)
    return info[info.index("mnt_id:") + 1]


def pipe_room(fd):
    """The pipe's bytes: 16 pages, or its own size once the user's `pipe-user-pages-soft` is spent (UX-1670)."""
    try:
        return fcntl.fcntl(fd, fcntl.F_SETPIPE_SZ, 65536)
    except PermissionError:
        return fcntl.fcntl(fd, fcntl.F_GETPIPE_SZ)


def pipe_grows_to(size):
    """Whether this kernel gives a fresh pipe `size` bytes now (UX-2653)."""
    ends = os.pipe()
    try:
        return fcntl.fcntl(ends[0], fcntl.F_SETPIPE_SZ, size) >= size
    except OSError:
        return False
    finally:
        for end in ends:
            os.close(end)


def patch_actors(mp, name, value):
    """`name` replaced in every actor module that binds it - each from-import is a binding of its own - or,
    bound in none (a builtin such as `open`), shadowed in each."""
    bound = [module for module in ACTORS if hasattr(module, name)]
    for module in bound or ACTORS:
        mp.setattr(module, name, value, raising=False)


HOST_NS = "pid:[4026531836]"
WATCHDOG_S = 5.0
FAULT_P, JOIN_TIMEOUT_P = 0.05, 0.1
RARE_P = {
    ("_boottime_ticks", "open"): 0.5,
    ("_vouched", "open"): 0.5,
}  # reached 6 times in the tier's 100 seeds: FAULT_P lands at none
INTERRUPT_P, FILE_P, REPORT_FILE_P, REPORT_P, CLOSE_INTERRUPT_P = 0.03, 0.01, 0.2, 0.5, 0.3  # UX-1640's faults
WORLD_FILE_P, CREATE_P, STOP_INTERRUPTS, SECOND_INTERRUPT_P = (
    0.015,
    0.3,
    2,
    0.3,
)  # a file fault between reads; the rotated path made again
#: truncate: length 0, the same inode; regrow: rows past a reader's offset; rotate: renamed away, the path missing
FILE_FAULTS = ("truncate", "regrow", "rotate")
AFTER, AFTER_P, REQUESTS_P = "interrupt-after", 0.5, 1 / 3  # UX-1644: a SIGINT after a read or write returned
HELD = ("_send_home", "Broker._repay")  # what writes and books under `_signals_held`
VIA_KEY = 0x1DD3F  # the first key from 0x1828 that leaves every walk seed a test names with its host draws off
HOSTS_P, HOST_P, FOREIGN_P, TAGGED_P, STALE_P, SURVIVE_P, SIBLING_P = 0.25, 0.25, 0.15, 0.25, 0.3, 0.5, 0.4
VAULT_P = 0.25  # of the non-solo host clients: one on the vault, the first hold of a process that later takes a proxy's  # UX-1828: the second stream's
REAP_P, REUSE_P, TORN_P, RERUN_P = 0.3, 0.5, 0.1, 0.1
PSI_P, REVERSAL = (
    0.2,
    _controller.REVERSAL_TICKS,
)  # UX-2140: a tick redraws PSI; own_demand's shortest quiet window  # a world event's odds; REUSE_P a reaped pid's
DRAIN_POLLS = _broker._UNREAD_POLLS + 3  # a gone sandbox's drain: its row may be read that late, then one poll on
FAULTS = {
    "write": ("EIO", "ENOSPC", "short", "EAGAIN", "EINTR"),
    "read": ("EIO", "short"),  # EAGAIN on a read says empty: never injected over bytes still there
    "ioctl": ("EIO",),
    "append": ("ENOSPC",),
    "open": ("EIO",),
    "listdir": ("EIO",),
    "kill": ("EPERM",),
    "status": ("EIO", "nspid"),  # nspid: a status with no NSpid line
    "readlink": ("EACCES",),  # a process's /proc/<pid>/ns/pid
    # nondumpable: each running sandbox's pid 1 drops privilege, its `ns` unreadable; foreign: one running
    # sandbox's processes run as another euid, every `ns` link of it refused
    "proc": ("EIO", "nondumpable", "foreign"),
}
_ERRORS = {
    "EIO": (OSError, errno.EIO),
    "ENOSPC": (OSError, errno.ENOSPC),
    "EFBIG": (OSError, errno.EFBIG),
    "EAGAIN": (BlockingIOError, errno.EAGAIN),
    "EINTR": (InterruptedError, errno.EINTR),
    "EPERM": (PermissionError, errno.EPERM),
    "EACCES": (PermissionError, errno.EACCES),
}
#: The actor modules' call each parking kind stands for: the key `test_the_walk_reaches_every_syscall_site` reads.
CALLS = {
    "read": "os.read",
    "write": "os.write",
    "ioctl": "fcntl.ioctl",
    "append": "open",
    "open": "open",
    "kill": "os.kill",
    "poll": "select.poll",
    "listdir": "os.listdir",
    "proc": "os.listdir",
    "status": "open",
    "readlink": "os.readlink",
}
_PROC_STAT = re.compile(r"/proc/(\d+)/stat")
_PROC_STATUS, _PROC_NS = re.compile(r"/proc/(\d+|self)/status"), re.compile(r"/proc/(\d+)/ns/pid")
_PROC_TIME, HOST_TIME = re.compile(r"/proc/(\d+)/ns/time"), "time:[4026531834]"  # UX-1534: a time namespace
UID, OTHER_UID = 1000, 1001
_WAKES = {"controller": 4, "audit": 1}  # ticks a second; the brokers' 10 is the default
_QUIET = ("start", "wait", "join")  # sites between steps: no token is in a local variable there
_BLOCKS = (*_QUIET, "poll")  # sites a real thread sleeps at: the scheduler moves on from them
_WAITING = ("admitting", "withdrawing", "fallback")  # a shim waiting on its admission token
_NAMES = {
    "PoolController._run": "controller",
    "PoolController._run_audit": "audit",
    "AdmissionBroker._run": "admission",
}


RUN_OUT = 2000  # steps a thread past close may take to exit
REPORT_EVERY = 10  # quiescent judgements per report check: each reads the whole ledger


def _peaks(summary):
    return {
        name: group["peak_holders"]
        for kind in ("by_tool", "by_element")
        for name, group in (summary.get(kind) or {}).items()
        if isinstance(group, dict)
    }


def _withholds_or_agrees(report, alone, failed=False):
    """Every figure `report` gives equals `alone`'s; a None one is withheld; a group it drops, only under `unknown`,
    or under `unreadable` when a pass did fail to read (`failed`)."""
    for key in (set(report) | set(alone)) - {"unknown", "unreadable"}:  # a reason is no figure
        if key in ("by_tool", "by_element"):
            mine, theirs = report.get(key), alone.get(key) or {}
            for name in set(mine or {}) | set(theirs) if mine is not None else ():
                group, other = mine.get(name), theirs.get(name) or {}
                if group is None and not (report.get("unknown") or (failed and report.get("unreadable"))):
                    return False
                if any(value is not None and other.get(field) != value for field, value in (group or {}).items()):
                    return False
        elif key in alone and report.get(key) is not None and report[key] != alone[key]:
            return False
    return True


class Stall(AssertionError):
    pass


class Violation(AssertionError):
    pass


def _read_nonblocking(fd, n):
    try:
        return os.read(fd, n)
    except BlockingIOError:
        return b""


def _raise(fault):
    kind, code = _ERRORS[fault]
    raise kind(code, f"injected {fault}")


def _interrupt(frame, default):
    """A SIGINT landing at `frame`: a handler the code under test installed takes it, else KeyboardInterrupt."""
    handler = signal.getsignal(signal.SIGINT)
    if callable(handler) and handler is not default:
        handler(signal.SIGINT, frame)
        return
    raise KeyboardInterrupt("injected interrupt")


def _outside_the_step(frame):
    """Whether `frame` runs in `PoolShutdown._step` past its `interrupts.step()`: the error row its handler writes."""
    stopping = False
    while frame is not None:
        if frame.f_code.co_qualname == "PoolShutdown._step":
            return not stopping
        stopping, frame = stopping or frame.f_code.co_name == "stop", frame.f_back
    return False


class _Module(types.ModuleType):
    def __init__(self, real, **over):
        super().__init__(real.__name__)
        self.__dict__.update(over)
        self._real = real

    def __getattr__(self, name):
        return getattr(self._real, name)


class Actor:
    def __init__(self, name):
        self.name, self.site, self.where, self.info = name, None, "", {}
        self.fault, self.done, self.started = None, False, False
        self.key, self.parked_at, self.zombie_kills, self.judged = None, 0, [], {}
        self.zombies_read = set()  # holder keys whose status this scan read as `Z`
        self.frame = None  # where it is parked: `inside` reads its callers
        self.go = threading.Event()

    def inside(self, qualname, **local):
        """Whether a caller of its parked frame is `qualname`, its locals holding `local`."""
        frame = self.frame
        while frame is not None:
            if frame.f_code.co_qualname == qualname and all(frame.f_locals.get(k) == v for k, v in local.items()):
                return True
            frame = frame.f_back
        return False


class HarnessThread(threading.Thread):
    def __init__(self, *args, harness, name=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.harness = harness
        target = kwargs.get("target")
        qual = getattr(target, "__qualname__", "") if target else ""
        self.actor = harness._new_actor(name or _NAMES.get(qual) or qual.split(".")[0].lower())

    def start(self):
        self.harness._back.clear()
        super().start()
        self.harness._wait_back(self.actor)

    def run(self):
        harness = self.harness
        harness._by_ident[threading.get_ident()] = self.actor
        self.actor.started = True
        harness._park("start", sys._getframe(0))
        try:
            super().run()
        except KeyboardInterrupt as exc:  # the injected one goes on to the caller, as the tracer's would
            if not harness.interrupts:
                harness.violations.append(f"{self.actor.name} raised {exc!r}")
            harness.raised.append((self.actor.name, exc))
        except BaseException as exc:  # a harness defect: reported, never swallowed
            harness.violations.append(f"{self.actor.name} raised {exc!r}")
        finally:
            self.actor.done, self.actor.site = True, None
            harness._back.set()

    def join(self, timeout=None):
        if self.harness._me() is None:
            return super().join(timeout)
        self.harness._park("join", sys._getframe(1), target=self.actor)
        return None

    def is_alive(self):
        return self.actor.started and not self.actor.done


class VirtualEvent:
    def __init__(self, harness):
        self.harness, self.flag = harness, False

    def set(self):
        actor = self.harness._me()
        if actor is not None and actor.name.startswith("shutdown"):  # a stop sets a worker's `_stop`: a SIGINT first
            self.harness._park("set", sys._getframe(1))
        self.flag = True

    def is_set(self):
        return self.flag

    def wait(self, timeout=None):
        self.harness._park("wait", sys._getframe(1))
        self.harness.clock += timeout or 0.0
        return self.flag


class Client:
    def __init__(self, cid, pid, inv, pidns, element, sandbox, fifo, unit):
        self.id, self.pid, self.inv, self.pidns, self.element = cid, pid, inv, pidns, element
        self.sandbox, self.fifo, self.unit = sandbox, fifo, unit
        self.state, self.held, self.acquired, self.released, self.zombie = "new", 0, 0, False, False
        self.gen = 0  # the ledger generation its acquire row went to
        self.erased = None  # its acquire's erasure: a tail read it (1642), none had and truncated (1643), or "rotated"
        self.row_end = None  # the ledger byte its acquire row ends at
        self.byte_at = 0  # UX-1820: the size of `<ledger>.acquires` once its acquire's byte landed
        self.host = pid  # its /proc entry: a sandbox's process has a host pid besides its own
        self.start = None  # UX-1534: its /proc/self/stat starttime, on its rows when the harness is `stamped`
        self.hosted = False  # UX-1828: the second stream moves it, never `_next_move`'s draws
        self.pooled = True  # False: a make's own FIFO, no token of the pool's
        self.paid = 0  # tokens its element's exit refunded while it held them
        self.lost = 0  # UX-2731: tokens it died with
        self.unrowed = False  # that exit's broker had read no row naming it
        self.family = [self]  # the holds of one process: it dies with all of them
        self.booked = 0  # tokens its acquire row names
        self.row_no = 0  # the order its acquire row was written in, among every client's

    @property
    def key(self):
        return (self.pid, self.inv, self.pidns) + ((self.start,) if self.start else ())

    @property
    def alive(self):
        return self.state != "dead"


class Sandbox:
    def __init__(self, element, twin=False):
        self.element, self.twin, self.inv, self.ns, self.runs = element, twin, None, None, 0
        self.shim, self.nonce = None, None  # the decision row's pid, alive until its marker; its nonce
        self.init = None  # its pid 1's host pid, a /proc entry while it runs
        self.foreign, self.nested = False, False  # every process of it another euid's; one pid namespace deeper
        self.state, self.token, self.next_pid, self.tries = "idle", 0, 5, 0
        self.reaped = []  # this run's pids its pid namespace has freed: `spawn` hands one out again (UX-1640)
        self.withdrawals, self.unwithdrawn = [], 0  # its withdraw rows' texts; requests no withdraw row closes


# -- UX-2213: bst's scheduler under `--bst-patch jobserver`, the real `TokenResources` inside it --------------------

PROCESS, CACHE = 2, 0  # `ResourceType`'s; a BuildQueue reserves both
BST_P, BST_ELEMENTS, BST_RESTART_P = 0.35, 60, 0.3  # a bst move's odds a step; elements one bst enqueues; a new bst
BST_DEATH_P = {"wait": 0.003, "read": 0.05, "write": 0.15, "append": 0.06, "open": 0.4, "call_soon": 0.03}  # by site
BST_FAULT_P = 0.03
BST_FAULTS = {"read": ("EIO",), "write": ("EIO", "EAGAIN", "short"), "append": ("ENOSPC", "EFBIG"), "open": ("EIO",)}
BST_FAULTS["call_soon"] = ("raise",)  # a closing loop's RuntimeError, inside release or settle
#: UX-2220: a keeper's moves a step: an orphan ends, D lands, the keeper is SIGKILLed, it gives up on an orphan
ORPHAN_END_P, KEEPER_D_P, KEEPER_KILLED_P, KEEPER_GIVE_UP_P = 0.15, 0.2, 0.001, 0.01
#: UX-2236: an orphan's plain make takes vault bytes rowless; the vault loses or mints a byte of a scheduler refund
ROWLESS_P, ROWLESS_MAX, SCHED_REFUND_FAULT_P = 0.6, 2, 0.5
BST_FLOORS, TIMER_P, SCARCE_P = (
    (None, 1, 2, 3),
    0.5,
    0.1,
)  # UX-2670: the builds guaranteed; odds a turn: a timer, a flip


class StockResources:
    """2.8.2's `Resources` counter for a queue reserving PROCESS and CACHE (CACHE uncapped); `raises` job releases
    raise."""

    def __init__(self, builders):
        self.used, self.builders, self.raises = 0, builders, 0

    def reserve(self, resources, exclusive=None, *, peek=False):
        if self.used >= self.builders:
            return False
        self.used += 0 if peek else 1
        return True

    def release(self, resources):
        assert self.used > 0, "Scheduler resource imbalance"
        self.used -= 1
        if self.raises and sys._getframe(1).f_code.co_name == "release":  # a job's release, not reserve's undo
            self.raises -= 1
            raise RuntimeError("injected raise in Resources.release")


class BstJob:
    def __init__(self, n):
        self.n, self.terminating, self.completing = n, False, False


class MiniBst:
    """2.8.2's `Scheduler._sched`, `job_completed`, `terminate`, `_interrupt_event`, `Queue.harvest_jobs`, `_job_done`
    and `Job._parent_child_completed`'s tail over the real `TokenResources`, as they read where a token moves; any
    loop with `call_soon`, `call_later`, `add_reader`, `remove_reader` and `stop` (asyncio's, or `VirtualLoop`)."""

    def __init__(
        self, loop, builders, vault, ledger=None, audited=True, identity=None, stock=None, tickets=None, floor=None
    ):
        self.loop, self._sched_handle, self.terminated, self._active_jobs = loop, None, False, []
        self.ready, self.started, self.stopped_with = 0, 0, []  # elements left ready when a loop stopped unterminated
        self.resources = stock or StockResources(builders)
        books = _bst_scheduler.Vault(vault, ledger, audited, identity, tickets)
        books.floor = floor
        self.tokens = _bst_scheduler.TokenResources(self.resources, self, books)

    def _sched(self):
        def real_schedule():
            self._sched_handle = None
            if not self.terminated:
                for job in self.harvest_jobs():
                    self._active_jobs.append(job)
            if not self._active_jobs:
                if self.ready and not self.terminated:
                    self.stopped_with.append(self.ready)
                self.loop.stop()

        if self._sched_handle is None:
            self._sched_handle = self.loop.call_soon(real_schedule)

    def enqueue(self, n):
        self.ready += n
        self._sched()

    def job_completed(self, job, status):
        self._active_jobs.remove(job)
        self._sched()

    def interrupt(self):  # `_interrupt_event`, non-interactive: `App._interrupt_handler` -> `stream.terminate()`
        if not self.terminated:
            self.terminate()

    def terminate(self):
        self.terminated = True
        self.loop.call_soon(self._terminate_jobs_real)

    def _terminate_jobs_real(self):
        for job in self._active_jobs:
            job.terminating = True

    def harvest_jobs(self):
        ready = []
        while self.ready:
            if not self.tokens.reserve([PROCESS, CACHE]):
                break
            self.ready, self.started = self.ready - 1, self.started + 1
            ready.append(BstJob(self.started))
        return ready

    def _job_done(self, job, status):
        self.tokens.release([PROCESS, CACHE])

    def completed(self, job, status):
        """`Job._parent_child_completed` past its retry: `parent_complete` (`Queue._job_done`), then `job_completed`."""
        self._job_done(job, status)
        self.job_completed(job, status)


class VirtualLoop:
    """asyncio's `_run_once` on bst's loop thread: an iteration's batch is what is ready at its start, a readable
    reader's callback among it; `stop` ends the run after the batch; a raising callback goes to the handler,
    a task's stays in its task, unreported (`Job._task` keeps it)."""

    def __init__(self, harness, handler):
        self.harness, self.handler, self.ready, self.readers = harness, handler, collections.deque(), {}
        self.batch, self.stopping, self.closed, self.timers = 0, False, False, []

    def call_soon(self, callback, *args):
        if self.harness._park("call_soon", sys._getframe(1)) == "raise":
            raise RuntimeError("injected: call_soon on a closing loop")
        self.ready.append((callback, args, False))
        return types.SimpleNamespace(callback=callback)

    def post(self, callback, *args, task=False):
        """`call_soon_threadsafe`: a job thread's end, a signal."""
        self.ready.append((callback, args, task))

    def call_later(self, _delay, callback, *args):
        """UX-2670: a timer the walk fires at some idle turn, whatever its delay; a cancelled one never."""
        timer = types.SimpleNamespace(callback=callback, args=args)
        timer.cancel = lambda: self.timers.remove(timer) if timer in self.timers else None
        self.timers.append(timer)
        return timer

    def add_reader(self, fd, callback):
        self.readers[fd] = callback

    def remove_reader(self, fd):
        return self.readers.pop(fd, None) is not None

    def stop(self):
        self.stopping = True

    def turn(self):
        if self.closed:
            return
        if not self.batch:
            if self.stopping:
                self.closed = True  # `run_forever` returns, `close` drops what is still queued
                return
            self.ready.extend((cb, (), False) for fd, cb in list(self.readers.items()) if self.harness.count(fd))
            if self.timers and self.harness.floor_rng.random() < TIMER_P:
                self.harness.landed["bst timer fired"] += 1
                timer = self.timers.pop(0)
                self.ready.append((timer.callback, timer.args, False))
            self.batch = len(self.ready)
            if not self.batch:
                return
        callback, args, task = self.ready.popleft()
        self.batch -= 1
        try:
            callback(*args)
        except Exception as error:
            if task:
                self.harness.bst_swallowed.append(error)
            else:
                self.handler(error)


class Keeper:
    """UX-2220: bst's keeper, as the controller sees it: the write end of its latch, and the builds bst left running
    (`orphans`) as sandboxes it drains after its reap; `state` running, reaped, done, killed or gave up. UX-2236:
    `byte` D once bst exited by code idle and ended no job (`AC`), else K."""

    def __init__(self, write_end):
        self.w, self.orphans, self.state, self.byte = write_end, 0, "running", b"K"
        self.cut_unrefunded = False  # a ledger cut while its dead bst's refund waited: for D, then for an audit

    def end(self, state):
        os.close(self.w)
        self.state = state


class BstHolder(Client):
    """bst's pid as a host holder: its tokens are what its runs' `TokenResources` hold."""

    def __init__(self, cid, pid, start, harness):
        super().__init__(cid, pid, "", "", "", None, harness.vault, ("c", cid))
        self.start, self.harness, self.tokens = start, harness, []

    @property
    def held(self):
        return sum(tokens.held + tokens.kept for tokens in self.tokens) if self.alive else 0

    @held.setter
    def held(self, value):
        pass


class Harness:
    def __init__(
        self,
        tmp_path,
        monkeypatch,
        seed=None,
        solo=False,
        elements=None,
        ceiling=10,
        admission=True,
        unproxied=(),
        twins=(),
        nested=(),
        stamped=True,
        scheduler=False,
        rule=False,
    ):
        self.rng = random.Random(seed) if seed is not None else None
        # UX-2213: bst under the patch - its rng, process, loop thread, a SIGSTOP's steps left, its end
        self.scheduler, self.bst_rng = scheduler, random.Random(f"bst-{seed}") if scheduler else None
        self.floor_rng = random.Random(f"floor-{seed}")  # UX-2670: a stream of its own, so bst's draws stand
        self.scarce_rng = random.Random(f"scarce-{seed}")  # UX-2670: the turns at which "memory binds" flips
        self.bst, self.bst_client, self.bst_actor, self.bst_suspended, self.bst_ending = None, None, None, 0, False
        self.bst_swallowed, self.bst_enqueued, self.bst_stderr, self.bst_deaf = [], 0, None, False
        self.keepers, self.latch_fds, self.keeper_rng = [], [], random.Random(f"keeper-{seed}")  # UX-2220
        self.stamped = stamped  # UX-1534: the client writes its start time, as `token.c` does
        self.cpu_rng = random.Random(f"cpu-{seed}")
        self.added_rng = random.Random(f"added-{seed}")  # UX-1644's draws: a seed none of them lands in replays
        # UX-1828: every draw for a host client on a proxy; a seed it is off in replays its main stream whole
        self.via_rng = random.Random(seed ^ VIA_KEY) if seed is not None else None
        self.hosts = self.via_rng is not None and self.via_rng.random() < HOSTS_P
        self.drawn, self.foreign_fds, self.rows = collections.Counter(), [], 0
        self.tmp, self.solo, self.ceiling = tmp_path, solo, ceiling
        self.elements = tuple(elements or tuple(f"{name}.bst" for name in "abcdefghijklmnop"))
        self.proxied = [e for e in self.elements if e not in unproxied]  # the rest bind the vault itself
        self.clock, self.trace, self.judged = 1000.0, [], {"quiescent": 0, "final": 0}
        self._back, self._by_ident, self.actors = threading.Event(), {}, {}
        self.violations, self.sites, self.closed, self.final, self.after_close = [], {}, set(), None, False
        self.loss, self.refund, self.x_lost, self.minted, self.minted_in = {}, {}, 0, 0, {}
        self.surplus_in = collections.Counter()  # element -> surplus the broker named there
        self.late = collections.Counter()  # UX-2083: tokens given back to a unit's proxy after its sandbox exited
        self.sched_lost, self.sched_minted, self.wrap_minted = 0, 0, 0  # UX-2236: the vault's faults on a refund
        self.wrap_mint = False  # UX-2236's residual cell: a wrapper's refund at the final audit mints one
        self.clients, self.acquirer, self.next_host, self.pid_map = [], {}, 3000, {}
        self.acquirers = {}  # key -> every client that wrote an acquire under it, a reused key's included
        self.free_pids, self.free_ns, self.next_ns, self.torn, self.seq = [], [], 4026532000, None, 0
        self.nonces, self.starts, self.born = 0, {}, 0  # starts: host pid -> its start time, a reused one's later
        self.complete = {}  # path -> rows whose write returned: a reader counting more read a torn one
        self.lost_withdraws = 0  # a withdraw row the disk refused: its proxy may strand one token until stop
        self.attempts = {"controller": {}, "broker": {}}  # this audit pass's refunds: key -> [owed, landed]
        self.sandboxes = {e: Sandbox(e) for e in self.elements}
        # a twin: the element's second sandbox (`<element>#2`), concurrent with the first: no clients of its own
        self.sandboxes |= {f"{e}#2": Sandbox(e, twin=True) for e in twins}
        for element in nested:
            self.sandboxes[element].nested = True  # NSpid: host, its parent sandbox's, its own
        self.busy, self.total, self.cpu_script = 0, 0, []  # busy cores / capacity, one per tick
        # UX-2140 (`rule`): the decisions and /proc reads beside the pool, PSI redrawn; off, a pinned walk's schedule
        self.rule, self.psi_rng = rule, random.Random(f"psi-{seed}") if rule and seed is not None else None
        self.last_pool, self.last_memory = None, -REVERSAL  # UX-2140: the last control row's pool; a memory event's row
        self.control_rows = 0
        self.scarce_fd = None
        self.tickets_fd, self.spent, self.posts, self.ticket_rows = None, 0, 0, 0  # UX-2221, rule and scheduler
        self.inner, self.next_inner = {}, 100000  # host pid -> the sandbox process it is
        self.timens = {}  # host pid -> its time namespace, when not the host's (UX-1534)
        self.boottime = 0  # the auditors' own boottime offset, seconds: /proc reads starts on their clock
        self.foreign, self.nondumpable = set(), set()  # host pids of another euid; whose `ns` link is root's
        self.parents = {}  # host pid -> the PPid its status reads, where a test sets one
        self.mount, self.hidden = "rw", set()  # UX-1581: /proc's super options; host pids it does not list
        self.idmaps = {"uid_map": "0 0 4294967295", "gid_map": "0 0 4294967295"}  # the auditors' user namespace
        self.me = {"Uid": f"{UID}\t" * 4, "Gid": f"{UID}\t" * 4, "Groups": "", "CapEff": "0" * 16}  # auditors'
        self.polls, self.gone_at = 0, {}  # broker polls completed; element -> the count when its last shim died
        self.interrupts, self.raised, self._sigint = [], [], signal.getsignal(signal.SIGINT)  # UX-1640
        self.attempted, self.read_rows, self.rotated, self.fillers = [], set(), 0, 0  # rows actors wrote; rows read
        self.unlanded = []  # (a refused closing row, its writer's tail, the tail's restarts then)
        self.closing, self.close_sites, self.close_interrupts = False, 0, set()
        self.report, self.snapshots, self.reported = None, [], False  # snapshots: (bytes or None, generation)
        self.gen, self.row_gen, self.interrupted_loops = {}, {}, set()  # path -> truncates and rotates; row -> its gen
        self.quiet = collections.Counter()  # UX-2731: units with a dead holder's loss, by the residual that excuses it
        self.stops, self.landed, self.shutdown, self.stopper = {}, collections.Counter(), None, None
        self._patch(monkeypatch)
        self._build(admission and not solo)
        if scheduler:
            self._start_bst()

    # -- the seam -------------------------------------------------------------------------------

    def _patch(self, mp):
        thread = functools.partial(HarnessThread, harness=self)
        seams = {
            "os": _Module(
                os,
                read=self._read,
                write=self._write,
                close=self._close,
                kill=self._kill,
                readlink=self._readlink,
                listdir=self._listdir,
                stat=self._stat,
                getuid=lambda: UID,
            ),
            "fcntl": _Module(fcntl, ioctl=self._ioctl),
            "threading": _Module(threading, Thread=thread, Event=lambda: VirtualEvent(self)),
            "time": _Module(time, monotonic=lambda: self.clock, time=lambda: self.clock),
            "select": _Module(select, poll=lambda: types.SimpleNamespace(register=lambda *_: None, poll=self._poll)),
            "cpu_sampler": self._cpu,
            "pid_to_element_reader": lambda _path: dict(self.pid_map),
            "_holder_is_gone": self._is_gone,
            "_gone_holders": self._gone,
            "_read_rows": self._read_rows,
            "_fd_identity": self._fd_identity,
        }
        self._real_is_gone, self._real_gone = _audit._holder_is_gone, _audit._gone_holders
        self._real_read_rows, self._real_fd_identity = _io._read_rows, _io._fd_identity
        for name, seam in {**seams, "open": self._open}.items():
            patch_actors(mp, name, seam)
        if self.rule:
            mp.setattr(_memory, "os", seams["os"])
            mp.setattr(_memory, "open", self._open, raising=False)
        mp.setattr(_jsonl, "open", self._open, raising=False)
        mp.setattr(_ledger, "regular_file", self._open_regular, raising=False)  # UX-1555: the report's one open
        real_tail_read = _audit._HolderTail._read

        def tail_read(tail, handle, stat):  # UX-1647 review: the ledger generation a tail's offset is into
            tail.harness_gen = self.gen.get(self.ledger, 0)
            return real_tail_read(tail, handle, stat)

        mp.setattr(_audit._HolderTail, "_read", tail_read)
        if self.scheduler:  # bst's stderr is a pipe bga stopped reading: every line through `say` meets EPIPE
            gone, end = os.pipe()
            os.close(gone)
            self.bst_stderr = builtins.open(end, "w", buffering=1)
            bst = {
                "os": _Module(os, read=self._bst_read, write=self._bst_write, close=self._close),
                "fcntl": _Module(fcntl, ioctl=self._ioctl),
                "time": _Module(time, time=lambda: self.clock),
                "sys": _Module(sys, stderr=self.bst_stderr),
                "open": self._open,
            }
            for name, seam in bst.items():
                mp.setattr(_bst_scheduler, name, seam, raising=False)

    def _me(self):
        return self._by_ident.get(threading.get_ident())

    def _park(self, kind, frame, **info):
        actor = self._me()
        if actor is None:
            return None
        actor.site, actor.where, actor.info = kind, f"{frame.f_code.co_name}:{frame.f_lineno}", info
        actor.frame = frame
        in_pool = kind in CALLS and frame.f_code.co_filename in ACTOR_FILES
        actor.key, actor.parked_at = (frame.f_code.co_qualname, CALLS[kind]) if in_pool else None, self.seq
        if actor.key is not None:
            self.sites.setdefault(actor.key, set()).add("reached")
        self._back.set()
        actor.go.wait()
        actor.go.clear()
        fault, actor.fault, actor.frame = actor.fault, None, None
        if fault in ("interrupt", AFTER):
            self.interrupts.append((actor.name, (frame.f_code.co_qualname, kind)))
            self.landed["stop interrupt after" if fault == AFTER else "stop interrupt"] += 1
            caller = frame
            while caller is not None and caller.f_code.co_qualname != "PoolShutdown._step":
                caller = caller.f_back
            if caller is not None:
                self.interrupted_loops.add(caller.f_locals.get("loop"))
            if fault == AFTER:  # the caller's read or write lands first, then delivers it
                return fault
            return _interrupt(frame, self._sigint)
        return fault

    def _wait_back(self, actor):
        if not self._back.wait(WATCHDOG_S):
            raise Stall(f"{actor.name} stalled after {actor.site} at {actor.where}: {self.trace[-12:]}")

    def _io(self, fd, op, frame):
        if fd in self.closed:
            self.violations.append(f"{op} on fd {fd} after close, at {frame.f_code.co_name}:{frame.f_lineno}")

    def _moved(self, fd, n, frame):
        if self.final is not None and fd in self.pool_fds:
            self.violations.append(
                f"{n} token(s) moved on fd {fd} after the final row, at {frame.f_code.co_name}:{frame.f_lineno}"
            )

    def _read(self, fd, n):
        frame = sys._getframe(1)
        fault = self._park("read", frame, fd=fd)
        self._io(fd, "read", frame)
        if fault == "short":
            n = min(n, 1)  # never more than asked
        elif fault and fault != AFTER:
            _raise(fault)
        try:
            data = os.read(fd, n)
            if data:
                self._moved(fd, len(data), frame)
            return data
        finally:
            if fault == AFTER:  # the bytes consumed, the result lost: CPython's raise at the next bytecode
                _interrupt(frame, self._sigint)

    def _write(self, fd, data):
        if fd == self.tickets_fd and fd is not None:
            self._posting(sys._getframe(1))
        frame = sys._getframe(1)
        attempt = self._attempt(frame.f_back)
        fault = self._park("write", frame, fd=fd)
        self._io(fd, "write", frame)
        if fault == "short":
            data = data[: max(1, len(data) // 2)]
        elif fault and fault != AFTER:
            _raise(fault)
        vault_fault = self._vault_fault(frame.f_back, fd) if fault is None else None
        if vault_fault == "lose":  # the vault says landed and keeps nothing: the token is gone, unbooked
            self.sched_lost += len(data)
            self.landed["vault lost a scheduler refund"] += 1
            return len(data)
        try:
            landed = os.write(fd, data)
            if vault_fault in ("mint", "wrap-mint") and landed == len(data) and os.write(fd, b"+"):
                self.minted += 1  # one byte more than the refund reports
                self.landed[f"vault minted a {'scheduler' if vault_fault == 'mint' else 'wrapper'} refund"] += 1
                self.sched_minted += vault_fault == "mint"
                self.wrap_minted += vault_fault == "wrap-mint"
            self.posts += bool(landed) and fd == self.tickets_fd
            if landed:
                self._moved(fd, landed, frame)
                self._refunded(frame.f_back, fd, landed)
                if attempt is not None:
                    attempt[1] += landed
            return landed
        finally:
            if fault == AFTER:  # the bytes written, the count lost
                _interrupt(frame, self._sigint)

    def _attempt(self, caller):
        """An audit's refund write: `[owed, landed]` for its key this pass - the debt its final row must name."""
        source = {"audit_leaks": "controller", "_audit_wrapper_leaks": "broker"}.get(caller.f_code.co_name)
        if source is None:
            return None
        return self.attempts[source].setdefault(caller.f_locals["key"], [caller.f_locals["tokens"], 0])

    def _refunded(self, caller, fd, landed):
        """A landed write whose caller re-mints a dead client's tokens, booked to that client's unit."""
        name, local = caller.f_code.co_name, caller.f_locals
        if name in ("audit_leaks", "_audit_wrapper_leaks"):
            key, actor = local.get("key"), self._me()
            client = (actor.judged.get(key) if actor else None) or self.acquirer.get(key)
            if client is None:
                self.violations.append(f"{name} refunded {landed} to {key}, a key no client wrote")
                return
            if client.alive and client.sandbox is not None:
                self.violations.append(f"{name} refunded {key} in {client.sandbox}: a live holder")
            waiting = [keeper.state for keeper in self.keepers if keeper.state != "done"]
            if isinstance(client, BstHolder) and waiting:  # UX-2220: only once every keeper so far wrote D
                self.violations.append(f"{name} refunded bst's {key} with a keeper {waiting[0]}, no D")
            if isinstance(client, BstHolder) and name == "audit_leaks" and not local.get("final"):
                self.violations.append(f"audit_leaks refunded bst's {key} outside stop()'s final audit")  # UX-2236
            shares, left, into = [], landed, self.proxy_of.get(fd)
            owners = list(dict.fromkeys((client, *self.acquirers.get(key, ()))))  # a reused host pid's dead holders
            owners.sort(key=lambda owner: owner.fifo != fd)  # the holds that read this FIFO are paid first
            for owner in owners:
                share = min(left, max(0, self._room(owner.unit)))
                shares, left = shares + [(owner, share)] * (share > 0), left - share
            shares += [(client, left)] * (left > 0)
            for owner, _share in shares:
                if into is not None and owner.fifo != fd:
                    self.violations.append(f"{name} refunded {owner.key} of {owner.sandbox} into {into}'s proxy")
            shares = [(owner.unit, share) for owner, share in shares]
        elif name == "_repay" and local.get("cause") == "sandbox_exit":
            shares = [(("E", local["element"]), landed)]
            self._pay_unknown(("E", local["element"]), landed)
        else:
            return
        for unit, share in shares:
            self.refund[unit] = self.refund.get(unit, 0) + share
            if self.refund[unit] > self.loss.get(unit, 0):
                self.violations.append(
                    f"{name} refunded {self.refund[unit]} for {unit}, which lost {self.loss.get(unit, 0)}"
                )

    def _pay_unknown(self, unit, landed):
        """UX-2083: an exit refund past the unit's losses pays a live host holder's token: one no row names, or, at the
        stop, any (`_pays`)."""
        for client in self.clients:
            short = landed - self._room(unit)
            if short <= 0:
                return
            if client.hosted and client.alive and client.pooled and client.unit == unit and client.held > client.paid:
                share = min(short, client.held - client.paid)
                client.paid += share
                client.unrowed = client.unrowed or client.key not in self.broker._holders.holds
                self.loss[unit] = self.loss.get(unit, 0) + share
                self.drawn["an unknown host holder paid at its element's exit"] += 1

    def _room(self, unit):
        return self.loss.get(unit, 0) - self.refund.get(unit, 0)

    def _close(self, fd):
        self._close_site(sys._getframe(1), "os.close")
        if fd in self.pool_fds:
            if fd in self.closed:
                self.violations.append(f"fd {fd} closed twice")
            self.closed.add(fd)
        return os.close(fd)

    def _ioctl(self, fd, request, *args):
        if request != termios.FIONREAD:
            return fcntl.ioctl(fd, request, *args)
        frame = sys._getframe(1)
        fault = self._park("ioctl", frame, fd=fd)
        self._io(fd, "FIONREAD", frame)
        if fault:
            _raise(fault)
        return fcntl.ioctl(fd, request, *args)

    def _kill(self, pid, sig):
        if self._park("kill", sys._getframe(1), pid=pid):
            _raise("EPERM")
        if sig != 0 or pid not in self._host_pids():
            raise ProcessLookupError(errno.ESRCH, "no such process")
        actor = self._me()
        if actor is not None and pid in self._zombie_pids():
            actor.zombie_kills.append(pid)

    def _is_gone(self, pid, inv="", pidns="", members=None):
        """The real liveness test; a holder it calls alive after a zombie answered its kill, or after the scan read
        its status `Z` in a namespace it vouched for, is a violation."""
        actor = self._me()
        mark = len(actor.zombie_kills) if actor else 0
        gone = self._real_is_gone(pid, inv, pidns, members)
        if actor is not None and not gone:
            zombies = [p for p in actor.zombie_kills[mark:] if p in self._zombie_pids()]
            if zombies:
                self.violations.append(f"holder {(pid, inv, pidns)} judged alive; pid {zombies[0]} is a zombie")
            if (pid, inv, pidns) in actor.zombies_read and pidns not in ("", HOST_NS) and members is not None:
                table, unknown = members() if callable(members) else members
                if table.get(pidns) and not {pidns, "*", (pidns, pid)} & unknown:
                    self.violations.append(f"holder {(pid, inv, pidns)} judged alive; its status read `Z`")
        return gone

    def _gone(self, holders):
        """The real `_gone_holders`; each key it returns is booked to the client whose acquire it judged."""
        source = "broker" if self.broker is not None and holders is self.broker._holders else "controller"
        self.attempts[source] = {}
        gone = self._real_gone(holders) if source == "broker" or not self.keepers else self._gone_d_between(holders)
        actor = self._me()
        if actor is not None:
            actor.judged = {key: self.acquirer.get(key) for key, *_ in gone}
        if source == "broker":
            self._met_deferred(gone)
        return gone

    def _gone_d_between(self, holders):
        """UX-2220: a drained keeper's D may land between `_gone_holders`' two refreshes."""
        calls = []

        def refresh():
            calls.append(None)
            if len(calls) == 2:
                self._keeper_d("between the tail's refreshes", 1.0)
            return type(holders).refresh(holders)

        holders.refresh = refresh
        try:
            return self._real_gone(holders)
        finally:
            del holders.refresh

    def _keeper_d(self, where, odds=None):
        for keeper in self.keepers:
            if keeper.state == "reaped" and not keeper.orphans and self.keeper_rng.random() < (odds or KEEPER_D_P):
                os.write(keeper.w, keeper.byte)
                keeper.end("done")
                self.landed[f"keeper {keeper.byte.decode()} {where}"] += 1

    def _keeper_step(self):
        """UX-2220: each keeper's world - its orphans end, its D, its death or give-up - on a stream of its own."""
        rng = self.keeper_rng
        for keeper in self.keepers:
            if keeper.state in ("done", "killed", "gave up"):
                keeper.orphans -= keeper.orphans > 0 and rng.random() < ORPHAN_END_P  # init reaps them
            elif rng.random() < KEEPER_KILLED_P:
                keeper.end("killed")
                self.landed["keeper killed: EOF"] += 1
            elif keeper.state == "reaped" and keeper.orphans and rng.random() < KEEPER_GIVE_UP_P:
                keeper.end("gave up")
                self.landed["keeper gave up on an orphan"] += 1
            elif keeper.orphans and keeper.state == "reaped" and rng.random() < ORPHAN_END_P:
                self._rowless_take(keeper)
                keeper.orphans -= 1
        self._keeper_d("at a step")

    def _rowless_take(self, keeper):
        """UX-2236: an orphan's plain make reads vault bytes with no ledger row and dies with them at the drain (X)."""
        if keeper.byte == b"K" and self.keeper_rng.random() < ROWLESS_P:
            taken = len(_read_nonblocking(self.vault, self.keeper_rng.randint(1, ROWLESS_MAX)))
            self.x_lost += taken
            self.landed["an orphan took vault bytes rowless"] += bool(taken)

    def _met_deferred(self, gone):
        """UX-1828: an audit meets a dead untagged host holder of a proxy whose element's exit is deferred."""
        for key, *_ in gone:
            client = self.acquirer.get(key)
            element = self.proxy_of.get(client.fifo) if client is not None and client.hosted else None
            if element in self.broker._deferred and not client.element:
                self.drawn["an audit met a dead untagged host holder of a deferred exit"] += 1

    def _readlink(self, path, *args, **kwargs):
        if path == "/proc/self/ns/pid":
            return HOST_NS
        if path == "/proc/self/ns/time":
            return HOST_TIME
        clock = _PROC_TIME.fullmatch(path)
        if clock is not None:
            if self._park("readlink", sys._getframe(1), path=path):
                _raise("EACCES")
            if int(clock[1]) not in self._host_pids():
                raise FileNotFoundError(errno.ENOENT, "no such process in the virtual table", path)
            if int(clock[1]) in self.nondumpable or self._stat(f"/proc/{clock[1]}").st_uid != UID:
                _raise("EACCES")  # ptrace access refused, as for its `ns/pid`
            return self.timens.get(int(clock[1]), HOST_TIME)
        ns = _PROC_NS.fullmatch(path)
        if ns is None:
            return os.readlink(path, *args, **kwargs)
        if self._park("readlink", sys._getframe(1), path=path) or int(ns[1]) in self.nondumpable:
            _raise("EACCES")  # ptrace access refused: a non-dumpable process's
        if self._stat(f"/proc/{ns[1]}").st_uid != UID:
            _raise("EACCES")  # UX-1547: and another euid's, to an auditor that is not root
        return self._ns_of(int(ns[1]), path)[0]

    def _listdir(self, path="."):
        if path == "/proc":
            fault, actor = self._park("proc", sys._getframe(1), path=path), self._me()
            if actor is not None:
                actor.zombies_read = set()
            if fault == "EIO":
                _raise("EIO")
            running = [b for _key, b in sorted(self.sandboxes.items()) if b.state == "running"]
            if fault == "nondumpable":  # bwrap's pid 1 after its privilege drop: dir ours, `ns` root's
                self.nondumpable |= {b.init for b in running}
            if fault == "foreign" and running:
                running[0].foreign = True  # for this run: the namespace has no member the scan sees
            return ["self", *sorted(map(str, (self._host_pids() | self._inner_pids()) - self.hidden))]
        if self._park("listdir", sys._getframe(1), path=path):
            _raise("EIO")
        return sorted(os.listdir(path))

    def _stat(self, path, *args, **kwargs):
        entry = re.fullmatch(r"/proc/(\d+)", str(path))
        if entry is None:
            return os.stat(path, *args, **kwargs)
        self._ns_of(int(entry[1]), path)
        owner = self.inner.get(int(entry[1]))
        box = self.sandboxes[owner.sandbox] if isinstance(owner, Client) else owner
        foreign = int(entry[1]) in self.foreign or box is not None and box.foreign
        return types.SimpleNamespace(st_uid=OTHER_UID if foreign else UID)  # a non-dumpable one's dir stays its own

    def _read_rows(self, path, cursor):
        """The real `_read_rows`; after a good read of the decisions file, no complete row in it went unread."""
        read = self._real_read_rows(path, cursor)
        if read is not None and path == getattr(self, "requests", None):  # UX-1644: a withdraw row read, by its text
            self.read_rows.update(json.dumps(row, sort_keys=True) for row in read[0] if row is not None)
        if read is not None and path == self.decisions and self._me() is not None and os.path.exists(path):
            self.read_rows.update(json.dumps(row, sort_keys=True) for row in read[0] if row is not None)
            with builtins.open(path, "rb") as handle:
                rows = [row for line in handle if line.endswith(b"\n") for row in _jsonl.line_rows(line) if row]
            skipped = [row for row in rows if json.dumps(row, sort_keys=True) not in self.read_rows]
            if "UX-1545" in self.kept_out:  # its signature: a row written after the file was truncated or rotated
                skipped = [row for row in skipped if not self.row_gen.get(json.dumps(row, sort_keys=True), 0)]
            if skipped:
                self.violations.append(
                    f"the broker's decisions read at offset {cursor.offset} skipped {len(skipped)} complete row(s), the"
                    f" first {skipped[0].get('element')}'s: its offset outlived a truncate"
                )
        return read

    def _fd_identity(self, fd):
        self._close_site(sys._getframe(1), "_fd_identity")
        return self._real_fd_identity(fd)

    def _close_site(self, frame, call):
        """One site of `PoolShutdown.close` on the test's thread: an interrupt the schedule placed lands here."""
        if not self.closing or self._me() is not None:
            return
        self.close_sites += 1
        if self.close_sites - 1 in self.close_interrupts:
            self.interrupts.append(("close", (frame.f_code.co_qualname, call)))
            self.landed["close interrupt"] += 1
            _interrupt(frame, self._sigint)

    def _inner_pids(self):
        """The host pids of every process inside a running sandbox: its pid 1, and its live or zombie clients."""
        boxes = [b for b in self.sandboxes.values() if b.state == "running"]
        clients = {c.host for c in self.clients if (c.alive or c.zombie) and c.sandbox is not None}
        return {b.init for b in boxes} | clients

    def _ns_of(self, host, path):
        """`(ns link, its NSpid)` for a /proc entry, `ENOENT` for a process that is gone."""
        if host in self._host_pids():
            return HOST_NS, [host]
        owner = self.inner.get(host)
        box = self.sandboxes[owner.sandbox] if isinstance(owner, Client) else owner
        mid = [host + 1_000_000] if box is not None and box.nested else []  # its pid in the middle namespace
        if isinstance(owner, Client) and (owner.alive or owner.zombie):
            return box.ns, [host, *mid, owner.pid]
        if isinstance(owner, Sandbox) and owner.state == "running" and owner.init == host:
            return owner.ns, [host, *mid, 1]
        raise FileNotFoundError(errno.ENOENT, "no such process in the virtual table", path)

    def _unlanded(self, frame, row):
        """UX-1585: a closing row refused or interrupted - its writer's tail closed its holds all the same (UX-1459)."""
        if row.get("event") in ("closed", "leaked") and row.get("pid") is not None:
            holders = _writer_holders(frame)
            self.unlanded.append((row, holders, holders.restarts if holders else None))

    def _poll(self, timeout_ms=None):
        self._park("poll", sys._getframe(1))
        self.clock += (timeout_ms or 0) / 1000
        return []

    def _open(self, path, mode="r", *args, **kwargs):
        frame = sys._getframe(1)
        if "a" in mode and frame.f_code.co_name == "_append_row":
            row = frame.f_locals.get("row") or {}
            try:
                refused = self._park("append", frame, event=row.get("event"), source=row.get("source"))
            except BaseException:  # an interrupt at the write: the row never lands
                self._unlanded(frame, row)
                raise
            self.attempted.append(row)
            if "action" in row:
                self._control_check(row)
            if row.get("event") == "final":
                self._judge_final(row, landed=not refused)  # a refused row's verdict was still computed: judged
            if refused:
                self._unlanded(frame, row)
                _raise(refused if refused == "EFBIG" else "ENOSPC")
        elif _PROC_STATUS.fullmatch(str(path)):
            fault = self._park("status", frame, path=str(path))
            if fault == "EIO":
                _raise("EIO")
            return self._status(str(path), nspid=fault != "nspid")
        elif fault := self._park("open", frame, path=str(path)):
            if fault in FILE_FAULTS:
                self.file_fault(str(path), fault)
            else:
                proc = _PROC_STAT.fullmatch(str(path))
                if proc:  # an unreadable stat proves nothing: the zombie its kill saw is excused
                    kills = self._me().zombie_kills
                    kills[:] = [None if pid == int(proc[1]) else pid for pid in kills]
                if self._me().name == "report":
                    self.snapshots.append((None, self.gen.get(self.ledger, 0)))  # this pass could not open it
                _raise("EIO")
        if self._me() is not None and self._me().name == "report" and str(path) == self.ledger:
            data = pathlib.Path(path).read_bytes() if os.path.exists(path) else b""
            self.snapshots.append((data, self.gen.get(self.ledger, 0)))
        if str(path).startswith("/proc/"):
            return self._proc(str(path))
        if "a" in mode:
            self._complete_torn(str(path))  # O_APPEND: an append waits for the row already being written
        return builtins.open(path, mode, *args, **kwargs)

    def _open_regular(self, path, flags):
        """`LedgerRows`' one open (UX-1555): a site like `_open`'s; the report's snapshot is the fd's bytes up to
        the size it pins, read at the open - every pass reads those bytes or counts a failure."""
        frame = sys._getframe(1)
        report = self._me() is not None and self._me().name == "report" and str(path) == self.ledger
        if fault := self._park("open", frame, path=str(path)):
            if fault in FILE_FAULTS:
                self.file_fault(str(path), fault)
            else:
                if report:
                    self.snapshots.append((None, self.gen.get(self.ledger, 0)))
                _raise("EIO")
        try:
            fd = _jsonl.regular_file(path, flags)
        except FileNotFoundError:
            if report:  # no file: a pass that reads nothing, as `LedgerRows` reads it
                self.snapshots.append((b"", self.gen.get(self.ledger, 0)))
            raise
        except OSError:
            if report:  # EINVAL, ELOOP: a pass that could not read it
                self.snapshots.append((None, self.gen.get(self.ledger, 0)))
            raise
        if report:
            self.snapshots.append((os.pread(fd, os.fstat(fd).st_size, 0), self.gen.get(self.ledger, 0)))
        return fd

    def file_fault(self, path, kind):
        """`truncate` to 0 (same inode); `rotate`, renamed away - the path missing until `create` or a writer's
        append makes it again; or `regrow`: rows no reader acts on, appended past every reader's offset into it."""
        self._complete_torn(path)  # a write in flight lands before the file changes under it
        self.landed[f"{kind} {pathlib.Path(path).stem}"] += 1
        if kind in ("truncate", "rotate") and os.path.exists(path):
            if path == self.ledger:
                self._erase(self.gen.get(path, 0), kind)
                for c in self.clients:  # UX-2220: a dead bst's rows wait for D and an audit; a cut may erase them
                    if isinstance(c, BstHolder) and not c.alive and self._room(c.unit) > 0:
                        c.keeper.cut_unrefunded = True
            self.gen[path] = self.gen.get(path, 0) + 1
        if kind == "truncate" and os.path.exists(path):
            os.truncate(path, 0)
        elif kind == "rotate" and os.path.exists(path):
            self.rotated += 1
            os.rename(path, f"{path}.{self.rotated}")
        elif kind == "create" and not os.path.exists(path):
            builtins.open(path, "w").close()
        elif kind == "regrow":
            readers = [self.broker._decisions_at.offset] if path == self.decisions and self.broker else []
            readers += [self.admission._requests_at.offset] if path == getattr(self, "requests", None) else []
            tails = [w._holders for w in (self.controller, self.broker) if w is not None and w._holders is not None]
            readers += [tail.offset for tail in tails] if path == self.ledger else []
            while True:
                self.fillers += 1
                filler = (
                    {"element": "regrown", "decision": "pinned"} if path == self.decisions else {"event": "regrown"}
                )
                self._append(path, filler | {"filler": self.fillers, "t": self.clock})
                if os.path.getsize(path) > max(readers, default=0):
                    break

    def _erase(self, gen, kind):
        """Each acquire row in ledger generation `gen` is erased: one a tail read is dropped by its restart (UX-1642);
        one no tail had read yet is gone before any could - unseen when truncated (UX-1643), a restart when rotated.
        Read is judged by the tail's offset in this file, never its key: a reused unstamped pid shares one (UX-1647).
        In a walk, at p=0.5 the count beside it goes too: truncated or unlinked (UX-1665); cut past what the
        controller's tail had read of it, the erasure has no witness (UX-1820)."""
        tails = [w._holders for w in (self.controller, self.broker) if w is not None and w._holders is not None]
        inode = os.stat(self.ledger).st_ino

        def read_past(tail, end):
            return tail.inode == inode and getattr(tail, "harness_gen", None) == gen and tail.offset >= end

        for c in self.clients:
            if c.acquired == 1 and c.gen == gen and c.erased is None:
                held = any(read_past(tail, c.row_end) for tail in tails)
                c.erased = "UX-1642" if held else "UX-1643" if kind == "truncate" else "rotated"
        if self.rng is None:
            return
        count, cut, unlink = self.ledger + _io._ACQUIRES, self.rng.random() < 0.5, self.rng.random() < 0.5
        if cut and os.path.exists(count):  # both drawn first: the stream never depends on the disk
            self.landed["cut acquires"] += 1
            for c in self.clients:  # UX-1820: its own byte never read by the controller's tail - no witness
                unread = c.byte_at > self.controller._holders.counted
                c.erased = "UX-1820" if c.gen == gen and c.erased == "UX-1643" and unread else c.erased
            if unlink:
                os.unlink(count)
            else:
                os.truncate(count, 0)

    def _proc(self, path):
        """`/proc/<pid>/stat` from the virtual process table: `Z` for a zombie, `S` for a live pid."""
        if path == "/proc/self/timens_offsets":
            return io.StringIO(f"monotonic           0         0\nboottime  {self.boottime:>18}         0\n")
        if path == "/proc/self/mountinfo":
            return io.StringIO(f"22 27 0:21 / /proc rw,relatime - proc proc {self.mount}\n")
        if re.fullmatch(r"/proc/self/fdinfo/\d+", path):  # the mount /proc is: mountinfo's 22
            return io.StringIO("pos:\t0\nflags:\t012200000\nmnt_id:\t22\nino:\t1\n")
        if path.removeprefix("/proc/self/") in self.idmaps:
            return io.StringIO(self.idmaps[path.removeprefix("/proc/self/")] + "\n")
        proc = _PROC_STAT.fullmatch(path)
        pid = int(proc[1]) if proc else None
        start = self.starts.get(pid, 0) + 100 * self.boottime  # field 22, on the reader's clock
        tail = f"1 1 0 0 0 0 0 0 0 0 0 0 0 0 20 0 1 0 {start} 0 0"  # starttime, vsize, rss
        if pid in self._zombie_pids():
            return io.StringIO(f"{pid} (sh) Z {tail}")
        if pid in self._host_pids():
            return io.StringIO(f"{pid} (sh) S {tail}")
        if pid in self._inner_pids():  # UX-1547: a sandbox process's start, read by the scan
            owner = self.inner[pid]
            return io.StringIO(f"{pid} (sh) {'Z' if getattr(owner, 'zombie', False) else 'S'} {tail}")
        raise FileNotFoundError(errno.ENOENT, "no such process in the virtual table", path)

    def _status(self, path, nspid=True):
        """`/proc/<pid>/status`: its state, and - unless `nspid` is False - its pids, outermost first."""
        entry = _PROC_STATUS.fullmatch(path)[1]
        pids = [1] if entry == "self" else self._ns_of(int(entry), path)[1]
        owner = None if entry == "self" else self.inner.get(int(entry))
        zombie = isinstance(owner, Client) and owner.zombie
        if zombie and nspid and self._me() is not None:
            self._me().zombies_read.add(owner.key[:3])
        state = "Z" if zombie or entry != "self" and int(entry) in self._zombie_pids() else "S"
        box = self.sandboxes[owner.sandbox] if isinstance(owner, Client) else owner
        ppid = 0 if entry == "self" else box.init if isinstance(owner, Client) else box.inv if box else 1
        ppid = self.parents.get(None if entry == "self" else int(entry), ppid)  # a test's own process tree
        head = f"Name:\tsh\nState:\t{state}\nPPid:\t{ppid}\n"
        head += "".join(f"{field}:\t{value}\n" for field, value in self.me.items()) if entry == "self" else ""
        return io.StringIO(head + ("NSpid:\t" + "\t".join(map(str, pids)) + "\n") * nspid)

    def _cpu(self):
        if (
            self.psi_rng is not None and self.psi_rng.random() < PSI_P
        ):  # UX-2140: memory PSI at, under or over its bound
            cpu, memory = self.psi_rng.choice((0.0, 24.0)), self.psi_rng.choice((0.0, 0.0, 10.0, 24.0))
            for path, value in ((self.psi_cpu, cpu), (self.psi_memory, memory)):
                pathlib.Path(path).write_text(f"some avg10={value:.2f} avg60=0.00 avg300=0.00 total=0\n")
        self.busy += int(100 * self.cpu_script.pop(0) if self.cpu_script else 130 * self.cpu_rng.random())
        self.total += 100
        return {"cpu_busy_jiffies": self.busy, "cpu_total_jiffies": self.total, "cores": self.ceiling}

    def _new_actor(self, name):
        while name in self.actors:
            name += "'"
        self.actors[name] = actor = Actor(name)
        return actor

    def _host_pids(self):
        """Every host pid `kill(pid, 0)` answers: shims and sandboxes, host wrappers, alive or zombie."""
        live = [b for b in self.sandboxes.values() if b.state in (*_WAITING, "running", "zombie")]
        boxes = {b.inv for b in live} | {b.shim for b in live}
        return boxes | {c.pid for c in self.clients if c.sandbox is None and (c.alive or c.zombie)}

    def _zombie_pids(self):
        boxes = {b.inv for b in self.sandboxes.values() if b.state == "zombie"}
        return boxes | {c.pid for c in self.clients if c.sandbox is None and c.zombie}

    def _alloc_pid(self, rng=None, avoid=()):
        """A host pid: `REUSE_P` of the time one a reaped process freed, else the next new one - never one of `avoid`."""
        rng = rng or self.rng
        if self.free_pids and rng is not None and rng.random() < REUSE_P and set(self.free_pids) - set(avoid):
            pid = rng.choice(sorted(set(self.free_pids) - set(avoid)))
            self.free_pids.remove(pid)
        else:
            self.next_host += 1
            pid = self.next_host
        return self._born(pid)

    def _born(self, pid):
        self.born += 1
        self.starts[pid] = self.born  # later than any start so far
        return pid

    def _alloc_ns(self):
        """A pid namespace's inode: nsfs recycles a freed one as `_alloc_pid` does a pid."""
        if self.free_ns and self.rng is not None and self.rng.random() < REUSE_P:
            ns = self.rng.choice(sorted(self.free_ns))
            self.free_ns.remove(ns)
            return ns
        self.next_ns += 1
        return f"pid:[{self.next_ns}]"

    # -- the pool -------------------------------------------------------------------------------

    def _build(self, admission):
        tmp, elements = self.tmp, self.elements
        _path, self.vault, _ = _io.open_jobserver(self.ceiling, str(tmp))
        self.psi_cpu, self.psi_memory = str(tmp / "psi"), str(tmp / "psi-memory")
        for psi in (self.psi_cpu, self.psi_memory):
            pathlib.Path(psi).write_text("some avg10=0.00 avg60=0.00 avg300=0.00 total=0\n")
        self.ledger, self.decisions = str(tmp / "ledger.jsonl"), str(tmp / "decisions.jsonl")
        plan = {e: 10 * i for i, e in enumerate(elements)}
        self.proxies, self.adm, self.broker, self.admission = {}, {}, None, None
        paths = {"cpu": self.psi_cpu, "memory": self.psi_memory, "broker_owns_audit": not self.solo}
        if self.rule:  # UX-2140: own and target from the live decision rows, through memory.py's seams
            paths["decisions"] = self.decisions
        if self.scheduler:
            self.scarce_fd = os.open(tmp / "scarce", os.O_RDWR | os.O_CREAT)
        capacity = self.ceiling
        if self.rule and self.scheduler:  # UX-2221: patched, tickets on; some seeds' ceiling past the capacity
            os.mkfifo(tmp / "tickets")
            self.tickets_fd = os.open(tmp / "tickets", os.O_RDWR | os.O_NONBLOCK)
            paths |= {"patched": True, "tickets": self.tickets_fd}
            capacity -= 2 * (self.psi_rng.random() < 0.5)
        self.controller = _controller.PoolController(self.vault, self.ceiling, capacity, self.ledger, paths)
        if self.tickets_fd is not None or (self.rule and self.solo):  # own_demand's gate, passing; no Broker
            self.controller.memory_gate = types.SimpleNamespace(withhold=lambda pool: None, over=lambda pool: False)
        if not self.solo:
            self.proxies = _io.create_jobserver_proxies(str(tmp / "px"), dict.fromkeys(self.proxied, "make"))
            scratch = {"decisions": self.decisions, "proxies_dir": str(tmp / "px"), "raw_log_path": "virtual"}
            self.broker = _broker.Broker(self.vault, self.proxies, plan, self.ledger, scratch)
            self.broker.poll = functools.partial(self._counted_poll, self.broker.poll)
            self.broker._pay_gone = functools.partial(self._pays, self.broker._pay_gone)
            self.broker._note_surplus_of = functools.partial(self._named, self.broker._note_surplus_of)
        if admission:
            self.adm = _io.create_jobserver_proxies(str(tmp / "adm"), dict.fromkeys(self.proxied, "make"))
            self.requests = str(tmp / "adm" / "requests.jsonl")
            self.admission = _admission.AdmissionBroker(self.vault, self.adm, plan, self.requests, self.ledger)
        self.proxy_of = {fd: e for e, fd in self.proxies.items()}
        self.pool_fds = {self.vault, *self.proxies.values(), *self.adm.values()}
        for worker in (self.controller, self.broker, self.admission):
            if worker is not None:
                worker.start()

    def _named(self, note, element, surplus):
        self.surplus_in[element] += surplus
        note(element, surplus)

    def _pays(self, pay, element, source, tokens):
        """UX-2083: before the stop, an exit pays no token the broker's own tail shows a live host holder with."""
        fifo = "{0.st_dev}:{0.st_ino}".format(os.fstat(self.proxies[element]))
        keys = {c.key for c in self.clients if c.hosted and c.alive and c.pooled and c.acquired == 1 and not c.released}
        holds = self.broker._holders.holds
        known = sum(hold[1] for key in keys for hold in holds.get(key, ()) if hold[4] == fifo)
        if tokens > max(0, self.broker.debt.get(element, {}).get(source, 0) - known) and not self.broker._stopping:
            self.violations.append(f"{element}'s exit pays {tokens}, a live holder's among them")
        pay(element, source, tokens)

    def _counted_poll(self, poll):
        poll()
        self.polls += 1

    # -- the scheduler --------------------------------------------------------------------------

    def resume(self, name, fault=None):
        actor = self.actors[name]
        if actor.done or actor.site is None:
            raise Stall(f"{name} is not parked")
        if actor.site == "join" and not actor.info["target"].done and fault not in ("timeout", "interrupt"):
            raise Stall(f"{name} joins {actor.info['target'].name}, still running, with no timeout")
        if fault in ("interrupt", AFTER) and (not name.startswith("shutdown") or actor.site == "start"):
            raise Stall(f"a SIGINT lands on the thread running stop or close, not {name} at {actor.site}")
        if fault == AFTER and actor.site not in ("read", "write"):
            raise Stall(f"an interrupt after the call lands at a read or a write, not {actor.site}")
        self.trace.append((name, actor.site, actor.where, fault))
        if actor.key is not None:
            marks = self.sites[actor.key]
            if self.seq != actor.parked_at:
                marks.add("interleaved")  # another actor or the world moved while it waited here
            if fault:
                marks.add("faulted")
        self.seq += 1
        self.clock += 0.001
        self._back.clear()
        actor.fault = fault
        actor.go.set()
        self._wait_back(actor)
        self.check()

    def run_to(self, name, site, where="", fault=None):
        """Resume `name` until it parks at `site` in a function starting `where`; `fault` lands there."""
        for _ in range(400):
            self.resume(name)
            actor = self.actors[name]
            if actor.done or (actor.site == site and actor.where.startswith(where)):
                break
        else:
            raise Stall(f"{name} never reached {site} {where}")
        if fault:
            self.resume(name, fault)

    def scan_to(self, name, site, process, fault):
        """Resume `name` to its `site` (`status` or `readlink`) for `process`'s /proc entry; `fault` lands there."""
        self.run_to(name, site)
        while not self.actors[name].info["path"].startswith(f"/proc/{process.host}/"):
            self.run_to(name, site)
        self.resume(name, fault)

    def tick(self, name):
        self.run_to(name, "wait")

    def finish(self, name):
        while not self.actors[name].done:
            actor = self.actors[name]
            if actor.site == "join" and not actor.info["target"].done:
                self.finish(actor.info["target"].name)
            else:
                self.resume(name)

    def _runnable(self):
        stopped = self.bst_actor if self.bst_suspended else None  # a SIGSTOPped bst runs nothing
        return [a for a in self.actors.values() if not a.done and a.site is not None and a.name != stopped]

    def step(self, world=True):
        """One seeded step: a world event, or the next site of an actor and its fault."""
        rng = self.rng
        if world and self.hosts:
            self._host_step()
        if world and self.bst_rng is not None:
            self._bst_step()
            self._keeper_step()
        if world and rng.random() < 0.4 and self._world_step():
            return
        if rng.random() < 0.1:
            return self.settle()
        last = self.actors.get(self.trace[-1][0]) if self.trace else None
        busy = last is not None and not last.done and last.site not in _BLOCKS and rng.random() < 0.6
        busy = busy and not (self.bst_suspended and last.name == self.bst_actor)
        runnable = self._runnable()
        weights = [_WAKES.get(a.name, 10) if a.site == "wait" else 10 for a in runnable]
        actor = last if busy else rng.choices(runnable, weights)[0]  # a tick mid-way mostly runs on
        if actor.site == "join" and not actor.info["target"].done:
            if rng.random() >= JOIN_TIMEOUT_P:
                actor = actor.info["target"]
                while actor.site == "join" and not actor.info["target"].done:
                    actor = actor.info["target"]
            else:
                return self.resume(actor.name, "timeout")
        if not world and self.hosts:
            self._dies_at_the_vouch(actor)
        self.resume(actor.name, self._fault(actor))

    def _dies_at_the_vouch(self, actor):
        """UX-1828: the survivor the stop's final read is vouching for dies there - a zombie, or gone - on `via_rng`."""
        proc = _PROC_STAT.fullmatch(str(actor.info.get("path", ""))) if actor.key == ("_vouched", "open") else None
        holders = [c for c in self.clients if proc and c.alive and c.sandbox is None and c.pid == int(proc[1])]
        if holders and self.via_rng.random() < 0.5:
            self.kill(holders[0])
            self.seq += 1
            self.drawn["a survivor dies at the final read's vouch"] += 1

    def settle(self):
        """Every actor mid-tick runs on, under the same faults, to a quiet site: the sum is checked there."""
        for actor in sorted(self.actors.values(), key=lambda a: a.name):
            for _ in range(400):
                if actor.done or actor.site in _QUIET:
                    break
                self.resume(actor.name, self._fault(actor))

    #: Sites the walk pauses at but never faults, each a defect its own test replays.
    unfaulted: frozenset = frozenset()

    #: UX-1640: a new fault that replays a still-open row, kept out of the walk by that row's id until it is fixed.
    kept_out: frozenset = frozenset({"UX-1880", "UX-1881"})
    kept_out |= {"UX-1820"}  # a count cut before any tail read it: no witness left

    def _fault(self, actor):
        if actor.name == self.bst_actor:
            return self._bst_fault(actor)
        rng = self.rng
        if (
            actor.name.startswith("shutdown")
            and actor.site != "start"
            and self._stop_interrupts() < STOP_INTERRUPTS  # a double Ctrl-C at most
            and rng.random() < (SECOND_INTERRUPT_P if self._stop_interrupts() else INTERRUPT_P)  # Ctrl-C twice
            and self._interruptible(actor)
        ):
            return self._placed(actor)
        path = actor.info.get("path") if actor.site == "open" else None
        if path in (self.ledger, self.decisions) and rng.random() < (
            REPORT_FILE_P if actor.name == "report" else FILE_P
        ):
            return rng.choice(FILE_FAULTS)
        if path is not None and path == getattr(self, "requests", None) and self.added_rng.random() < FILE_P:
            return self.added_rng.choice(FILE_FAULTS)
        kinds = () if actor.key in self.unfaulted else FAULTS.get(actor.site)
        return rng.choice(kinds) if kinds and rng.random() < RARE_P.get(actor.key, FAULT_P) else None

    def _stop_interrupts(self):
        return self.landed["stop interrupt"] + self.landed["stop interrupt after"]

    def _placed(self, actor):
        """UX-1644: at a read or write, `AFTER_P` of interrupts land once the call returned - unless
        `_signals_held` defers a real one past the booking (`HELD`, UX-1650). Kept out by its row's
        signature: one after a stop's drain read that took bytes, never booked - admission's (`UX-1880`), the
        broker's (`UX-1881`)."""
        if actor.site not in ("read", "write") or self.added_rng.random() >= AFTER_P or any(map(actor.inside, HELD)):
            return "interrupt"
        drains = {"UX-1880": "_drain_into_unsent", "UX-1881": "Broker._drain_proxy"}
        kept = any(row in self.kept_out and actor.inside(drain) for row, drain in drains.items())
        return "interrupt" if kept and actor.site == "read" and self._readable_bytes(actor.info["fd"]) else AFTER

    def _readable_bytes(self, fd):
        try:
            return self.count(fd)
        except OSError:  # closed: the read's own check names it
            return 0

    def _interruptible(self, actor):
        """Kept out by its row's signature: a second interrupt while the first is handled (`UX-1535`) - in the
        step it landed in, or at the handler's set - else a first one in the last worker's step (`UX-1558`)."""
        handler = actor.site == "set" and actor.frame.f_code.co_qualname == "_completed"
        if _outside_the_step(actor.frame):  # a real SIGINT there waits for the teardown's end (`_Interrupts._on`)
            return False
        if handler or any(actor.inside("PoolShutdown._step", loop=loop) for loop in self.interrupted_loops):
            return "UX-1535" not in self.kept_out
        owner = "broker" if self.broker is not None else "pool"
        return "UX-1558" not in self.kept_out or not actor.inside("PoolShutdown._step", loop=owner)

    # -- the invariant --------------------------------------------------------------------------

    def count(self, fd):
        buf = bytearray(4)
        fcntl.ioctl(fd, termios.FIONREAD, buf, True)
        return int.from_bytes(buf, sys.byteorder)

    def held(self):
        pooled = sum(c.held - c.paid for c in self.clients if c.alive and c.pooled)  # a paid token is the exit's
        return pooled + sum(b.token for b in self.sandboxes.values())

    def quiescent(self):
        return all(a.done or a.site in _QUIET for a in self.actors.values())

    def check(self):
        self._judge_ends()
        self._bst_check()
        if self.violations:
            raise Violation(f"{self.violations[0]}; last steps {self.trace[-12:]}")
        for worker, attr, path in (
            (self.broker, "_decisions_read", "decisions"),
            (self.admission, "_requests_read", "requests"),
        ):
            stale = "UX-1545" in self.kept_out and self.gen.get(
                getattr(self, path, None)
            )  # its offset reads a fragment
            if worker is not None and not stale and getattr(worker, attr) > self.complete.get(getattr(self, path), 0):
                raise Violation(f"{attr} {getattr(worker, attr)} counts a torn row; last steps {self.trace[-12:]}")
        if self.after_close:
            return
        self._check_drained()
        self._swallowed()
        books = self.books()
        v, total, pool_n, mints = books["V"], books["V"] + books["P"] + books["H"], self.controller.pool, books["MS"]
        if not v <= pool_n <= self.ceiling - 1:
            raise Violation(f"V {v}, pool {pool_n}, ceiling {self.ceiling}; last steps {self.trace[-12:]}")
        if total > pool_n + mints:
            raise Violation(f"V + P + H = {total} > pool {pool_n} + {mints} minted; last steps {self.trace[-12:]}")
        orphaned = sum(max(keeper.orphans - 1, 0) for keeper in self.keepers)  # UX-2220: each past bst's own slot
        if total + orphaned > pool_n + mints:
            raise Violation(
                f"V + P + H = {total} beside {orphaned} orphaned builds > pool {pool_n}; {self.trace[-12:]}"
            )
        if mints < 0:
            raise Violation(
                f"surplus {self.minted - mints} > the {self.minted} clients minted; last {self.trace[-12:]}"
            )
        if not self.quiescent():
            return
        self.judged["quiescent"] += 1
        if self.judged["quiescent"] % REPORT_EVERY == 0:
            self.report_check()
        whole = total + books["U"] + books["D"] + books["O"] + books["X"] + books["W"]
        if whole != pool_n + mints:
            raise Violation(f"books {books} sum to {whole}, pool {pool_n}; last steps {self.trace[-12:]}")
        for element, fd in self.proxies.items():
            owed = self.broker.debt.get(element, {})
            lent = self.broker.granted[element] + sum(owed.get(cause, 0) for cause in ("undrained", "unclaimed"))
            out = self.count(fd) + sum(c.held - c.paid for c in self.clients if c.alive and c.fifo == fd)
            if out > lent + self.minted_in.get(element, 0):
                raise Violation(f"{element}'s proxy and holders have {out}, lent {lent}; last {self.trace[-12:]}")
        for element, fd in self.adm.items():
            if self.count(fd) > self._readable(element):
                raise Violation(f"{element}'s admission proxy holds a token no shim will read; last {self.trace[-12:]}")

    def _posting(self, frame):
        """UX-2221, at the controller's ticket write: none outstanding, pool >= 1, a CPU cause only past target."""
        pc, cause = self.controller, frame.f_locals.get("cause")
        if pc._posted is not None or pc.pool < 1:
            self.violations.append(f"a ticket posted with {pc._posted} outstanding, pool {pc.pool}")
        if cause != "memory_psi" and (pc.own is None or pc.own <= pc.target):
            self.violations.append(f"a {cause} ticket posted at own {pc.own}, target {pc.target}")

    def _control_check(self, row):
        """UX-2140, per control row: the pool moved at most one; a CPU withdraw had own > target or own unknown;
        outside_load had own <= target; an own_demand add had own < target and no memory event within the window."""
        own, target, cause, action = row.get("own"), row.get("target"), row.get("cause"), row.get("action")
        memory_over = (row.get("psi_mem10") or 0) > self.controller.memory_psi_bound
        if self.last_pool is not None and abs(row["pool"] - self.last_pool) > 1:
            self.violations.append(f"the pool moved {self.last_pool} -> {row['pool']} in one control row")
        if row.get("from") == "ticket":  # UX-2221: each booking follows a post whose rule held, checked there
            self.ticket_rows += 1
            if self.ticket_rows > self.posts:
                self.violations.append(f"booking {self.ticket_rows} of a ticket, {self.posts} posted")
        elif cause in ("cpu_psi", "busy_over") and own is not None and own <= target:
            self.violations.append(f"a {cause} {action} at own {own} <= target {target}")
        if cause == "outside_load" and (own is None or own > target):
            self.violations.append(f"outside_load held at own {own}, target {target}")
        if cause == "own_demand" and (own is None or own >= target or self.control_rows - self.last_memory <= REVERSAL):
            self.violations.append(f"own_demand added at own {own}, target {target}, {self.control_rows} rows")
        if memory_over or (action == "withdraw" and cause in _controller.MEMORY_CAUSES):
            self.last_memory = self.control_rows
        self.last_pool, self.control_rows = row["pool"], self.control_rows + 1

    def _judge_books(self):
        """After stop: the last worker in the order wrote its final row or its stop's error row - the verdict, or the
        reason there is none - and a reason naming another row names one written."""
        twice = sorted(name for name, calls in self.stops.items() if calls > 1)
        if twice:  # UX-1526: a stop run again after an interrupt runs only the steps never begun
            self.violations.append(f"{twice[0]} told to stop {self.stops[twice[0]]} times")
        owner, loop = ("broker", "broker-stop") if self.broker is not None else ("controller", "pool-stop")
        finals = [row for row in self.attempted if row.get("event") == "final"]
        if [row for row in self.attempted if row.get("event") == "error" and row.get("loop") == loop]:
            return
        if [row for row in finals if row.get("source") == owner]:
            return
        if [row for row in finals if row.get("unknown") == _controller._BROKERS_VERDICT]:
            self.violations.append(
                "a controller final row defers its verdict to the broker's final row, which never comes:"
                " no broker final row, no broker-stop error row"
            )
        else:
            self.violations.append(
                f"the books end with no verdict and no reason: no {owner} final row, no {loop} error row"
            )

    def _judge_ends(self):
        """Once the report returns, each figure it gives is one a file its passes opened gives alone; a figure it
        withholds (None) is no claim. Kept out by signature: passes over two generations of the ledger (`UX-1555`),
        a pass that could not open it (`UX-1641`)."""
        report = self.actors.get("report")
        if report is None or not report.done or self.reported:
            return
        self.reported = True
        self.landed["report"] += 1
        alone, failed = [], any(data is None for data, _gen in self.snapshots)
        for i, (data, _gen) in enumerate(self.snapshots):  # a pass that could not open it read nothing
            snapshot = self.tmp / f"report-pass-{i}.jsonl"
            snapshot.write_bytes(data or b"")
            alone.append(_ledger.summarize_jobserver_holds(_ledger.LedgerRows(str(snapshot))))
        if self.report is None or any(_withholds_or_agrees(self.report, summary, failed) for summary in alone):
            return
        if "UX-1555" in self.kept_out and len({gen for _data, gen in self.snapshots}) > 1:
            return
        if "UX-1641" in self.kept_out and any(data is None for data, _gen in self.snapshots):
            return
        self.violations.append(
            f"the holds report reads as no file its passes opened: peak_holders {_peaks(self.report)}, each"
            f" pass's file alone {[_peaks(summary) for summary in alone]}"
        )

    def readers_check(self):
        """UX-1585: the auditing actor's `_HolderTail`, a fresh one and `_paired_holds`' end name the same open holds
        per key, each by the acquire row it opened on, with its tokens. A final row whose vault and outstanding pass
        its pool never reads balanced (UX-1586), nor passes the ceiling past the mints no surplus caught (UX-1721)."""
        self._complete_torn()
        if not os.path.exists(self.ledger):  # rotated away at the end: no reader reads it
            return
        unread = sum(row.get("tokens") or 0 for row, _holders, _restarts in self.unlanded)  # no reader can close
        uncaught = max(0, self.minted - (self.broker.surplus if self.broker else 0))  # in the vault, as tokens
        uncaught += sum(c.booked for c in self.clients if not c.pooled)  # a make's own FIFO's: no pool's tokens
        for row in self.final_rows():
            books, pool = (row.get("vault") or 0) + (row.get("outstanding") or 0), row.get("pool")
            if isinstance(pool, int) and not isinstance(pool, bool) and books > pool and row.get("balanced") is True:
                raise Violation(
                    f"a {row['source']} final row reads balanced, vault + outstanding {books} > pool {pool}"
                )
            if "UX-1721" not in self.kept_out and books > self.ceiling + unread + uncaught:
                raise Violation(f"a {row['source']} final row: vault + outstanding {books} > ceiling {self.ceiling}")
        self._scheduler_join_check()
        owner = self.broker if self.broker is not None else self.controller
        auditing = owner._holders
        if auditing is None or auditing.refresh() is None:
            return
        fresh, opened_on = _audit._HolderTail(self.ledger), {}

        def apply(row, real=fresh._apply):
            count = fresh.acquires
            real(row)
            if fresh.acquires > count:
                opened_on[fresh.acquires] = row

        fresh._apply = apply
        if fresh.refresh() is None:
            return
        held = (read[1] for read in map(_ledger._hold_row, _ledger.LedgerRows(self.ledger)) if read)
        tail_ids, pair_ids = (
            _identities(opened_on.items()),
            _identities(enumerate(row for row in held if row["event"] == "acquire")),
        )
        *_, end = _ledger._paired_holds(_ledger.LedgerRows(self.ledger), None)
        _readers_agree({"fresh tail": _tail_open(fresh, tail_ids), "summary": _summary_open(end[4], pair_ids)})
        beside = collections.Counter(  # UX-2084: a key holding twice - the replayed row cannot take its place
            _audit._row_key(row) for row in _jsonl.iter_jsonl_rows(self.ledger) if row.get("event") == "acquire"
        )
        unplaced = set()
        for row, holders, restarts in self.unlanded:  # the auditing tail closed them though no reader reads the row
            if holders is auditing and restarts == auditing.restarts:
                fresh._apply(row)
                unplaced |= {key for key in [_audit._row_key(row)] if beside[key] > 1}
        both = {"auditing tail": _tail_open(auditing, tail_ids), "fresh tail": _tail_open(fresh, tail_ids)}
        _readers_agree({name: {k: v for k, v in held.items() if k not in unplaced} for name, held in both.items()})

    def _scheduler_join_check(self):
        """UX-2222: a pid map naming bst's host pid for an element still credits it no hold or token. A pid a later
        host client reused is no collision with bst's: that client's rows join the map as they should."""
        rows = [r for r in _jsonl.iter_jsonl_rows(self.ledger) if isinstance(r, dict) and isinstance(r.get("pid"), int)]
        pids = {r["pid"] for r in rows if r.get("tool") == _bst_scheduler.TOOL}
        pids -= {r["pid"] for r in rows if r.get("tool") != _bst_scheduler.TOOL}
        if not pids:
            return
        name, pid_map = "collides.bst", {**self.pid_map, **dict.fromkeys(pids, "collides.bst")}
        self.landed["bst pid mapped to an element"] += 1
        read = _ledger.LedgerRows(self.ledger)
        credited = {
            "tokens_by_element": _ledger.tokens_by_element(read, pid_map)[0],
            "holds": _ledger.summarize_jobserver_holds(read, pid_map)["by_element"],
        }
        if named := [reader for reader, by_element in credited.items() if name in by_element]:
            raise Violation(f"bst's host pid, mapped to {name}, was credited a scheduler row by {named}")

    def report_check(self):
        """The holds report and `_HolderTail`, over the ledger as it is, agree per holder key; neither reads a live
        holder's closed."""
        self.landed["report check"] += 1
        tail = _audit._HolderTail(self.ledger).refresh()
        if tail is None:
            return
        rows = {}
        for row in _jsonl.iter_jsonl_rows(self.ledger):
            if isinstance(row, dict) and row.get("event") in ("acquire", "release", "leaked", "closed"):
                try:
                    key = _audit._row_key(row)  # UX-1534: a stamped row's key carries its start
                except (KeyError, TypeError, ValueError):
                    continue
                rows.setdefault(key, []).append(row)
        torn = self.torn[2] if self.torn is not None else None
        now = self.gen.get(self.ledger, 0)  # a live holder whose acquire a truncate or rotate took is in no reader
        live = {
            c.key
            for c in self.clients
            if c.alive and c.acquired == 1 and not c.released and c.held > c.paid and c is not torn and c.gen == now
        }
        for key, held in rows.items():
            summary = _ledger.summarize_jobserver_holds(held)
            opened = sum(group["open"] for group in summary["by_tool"].values())
            if (opened > 0) != (key in tail):
                self.violations.append(
                    f"holder key {key} reads {'open' if key in tail else 'closed'} in the holder tail and"
                    f" {opened} open in the holds summary"
                )
            if key in live and not (opened and key in tail):
                self.violations.append(f"holder key {key} is a live holder's, read closed by the holds report or tail")
        if self.violations:
            raise Violation(f"{self.violations[0]}; last steps {self.trace[-12:]}")

    def start_report(self):
        """`summarize_jobserver_holds` over the ledger, on a thread of its own: each pass's open is a site."""

        def run():
            self.report = _ledger.summarize_jobserver_holds(_ledger.LedgerRows(self.ledger))

        HarnessThread(target=run, harness=self, name="report", daemon=True).start()

    def _check_drained(self):
        """An element whose every shim is gone is drained within `DRAIN_POLLS` broker polls: its proxy no longer
        lent, nor the element running - however its shims died, marker or none, and whoever holds their pids now."""
        for element in self.proxies if self.broker is not None else ():
            if any(
                b.element == element and b.state in (*_WAITING, "running", "zombie") for b in self.sandboxes.values()
            ):
                self.gone_at.pop(element, None)
                continue
            since = self.polls - self.gone_at.setdefault(element, self.polls)
            if since >= DRAIN_POLLS and (self.broker.granted[element] or element in self.broker.running):
                self.violations.append(
                    f"{element}'s shims all gone {since} polls ago, its proxy still lent"
                    f" ({self.broker.granted[element]}) or the element running"
                )

    def _readable(self, element):
        """Tokens its admission proxy may hold: one per shim whose request is open, one per withdraw row
        the broker has yet to read or drain for - one a truncate or rotate took is never read - one per request
        whose shim left no withdraw row."""
        admission, boxes = self.admission, [b for b in self.sandboxes.values() if b.element == element]
        unread = sum(row not in self.read_rows for box in boxes for row in box.withdrawals)
        undrained = sum(e == element for e, _pid in admission._withdrawn)
        return sum((b.state in ("admitting", "withdrawing")) + b.unwithdrawn for b in boxes) + unread + undrained

    def _swallowed(self):
        """UX-1663: once the broker's tail started over its counts place no byte: an honest late give-back is booked
        surplus, the token it stood for lost until the exit's refund."""
        if self.broker is None or not self.broker._holders.restarts:
            return
        for unit in self.late:
            named = self.surplus_in[unit[1]] - self.minted_in.get(unit[1], 0)
            tokens = min(self.late[unit], named)
            if tokens > 0:
                self.late[unit] -= tokens
                self.minted += tokens
                self.minted_in[unit[1]] = self.minted_in.get(unit[1], 0) + tokens
                self.loss[unit] = self.loss.get(unit, 0) + tokens
                self.drawn["a late give-back swallowed after a tail restart"] += 1

    def books(self):
        workers = [w for w in (self.broker, self.admission) if w is not None]
        owed = sum(self.loss.values()) - sum(self.refund.values())
        surplus = self.broker.surplus if self.broker else 0
        debts = self.broker.debt.values() if self.broker else ()
        drained = sum(d.get("drain_back", 0) + d.get("undecided", 0) for d in debts)  # UX-1831: bytes in hand
        return {
            "V": self.count(self.vault),
            "P": sum(self.count(fd) for fd in (*self.proxies.values(), *self.adm.values())),
            "H": self.held(),
            "U": sum(w.unsent for w in workers),
            "D": drained,
            "O": owed,
            "X": self.x_lost,
            "MS": self.minted - surplus,
            "W": self.spent - self.controller.tickets_booked,  # UX-2221: tickets spent, not yet booked
        }

    def _judge_final(self, row, landed=True):
        """At the append: the row's verdict against the real vault and the controller's real pool."""
        vault, pool_n, verdict = self.count(self.vault), self.controller.pool, row.get("balanced")
        named = sum(row.get(k) or 0 for k in ("debt", "lent", "outstanding"))
        self.judged["final"] += 1
        live = sum(
            c.held - c.paid for c in self.clients if c.alive and c.pooled and c.acquired == 1 and not c.released
        )  # a live holder's tokens, booked outstanding
        unbooked = self.spent - self.controller.tickets_booked  # UX-2221: W
        allowed = named + self.x_lost + self._replaced() + unbooked + self.sched_lost
        if verdict is True and vault + live != pool_n:
            self.violations.append(f"a {row['source']} final row says balanced, vault {vault}, pool {pool_n}")
        elif verdict is False and pool_n - vault > allowed:
            self.violations.append(f"a {row['source']} final row names {named} of a {pool_n - vault} shortfall")
        elif verdict is None and not row.get("unknown"):
            self.violations.append(f"a {row['source']} final row withholds its verdict and names no reason")
        if row["source"] == "controller":
            self._judge_unseen(row, vault, live, unbooked)
        if (
            row.get("vault") is not None and row.get("outstanding") is not None
        ):  # a broker's controller row may not read
            self._judge_dead(row)
        if verdict is not None and landed:
            self.final = row

    def _judge_unseen(self, row, vault, live, unbooked):
        """UX-2236: under a latch not drained a loss reads null, its `unseen` the harness's own rowless count X + W;
        a refund the vault lost or minted reads False `unwitnessed`, and nothing else does."""
        states = {latch[1] for latch in self.controller._latches}
        faulted = self.sched_lost + self.sched_minted
        oracle = self.x_lost + unbooked + self._replaced()
        excused = row.get("unknown") in (_io._UNSEEN, _io._UNARMED)
        if row.get("unwitnessed") and not faulted:
            self.violations.append(f"final row reads unwitnessed {row['unwitnessed']}: no refund was faulted")
        if faulted and row.get("balanced") is not None and not row.get("unwitnessed"):
            self.violations.append(f"the vault lost {self.sched_lost}, minted {self.sched_minted}: not unwitnessed")
        if excused and (not states - {"drained"} or row.get("surplus") or row.get("debt") or row.get("unwitnessed")):
            self.violations.append(f"final row excuses unseen {row.get('unseen')} beside {states}, {row}")
        elif excused and vault + live > self.controller.pool:
            self.violations.append(f"final row excuses unseen with vault {vault} + live {live} past the pool")
        elif excused and row.get("unseen") != oracle:
            self.violations.append(f"final row reads unseen {row.get('unseen')}, its rowless loss X + W is {oracle}")
        short = None if row.get("outstanding") is None else self.controller.pool - vault - row["outstanding"]
        quiet = not (row.get("surplus") or row.get("debt") or row.get("unwitnessed"))
        if row.get("balanced") is False and states - {"drained"} and short and short > 0 and quiet:
            self.violations.append(f"a loss of {short} under a latch {states - {'drained'}} reads False")

    def _vault_fault(self, caller, fd):
        """UX-2236: the stop's final refund of a dead bst's key loses or mints a byte (`wrap_mint`: a wrapper's)."""
        if (
            fd != getattr(self, "vault", None)
            or caller.f_code.co_name != "audit_leaks"
            or not caller.f_locals.get("final")
        ):
            return None
        client = self.acquirer.get(caller.f_locals.get("key"))
        if self.wrap_mint and not isinstance(client, BstHolder) and not self.wrap_minted:
            return "wrap-mint"
        if not isinstance(client, BstHolder) or self.wrap_mint or self.bst_rng is None:
            return None
        if self.bst_rng.random() < SCHED_REFUND_FAULT_P and not (self.sched_lost or self.sched_minted):
            return self.bst_rng.choice(("lose", "mint"))
        return None

    def _replaced(self):
        """Tokens dead vault-bound holders still owe, kept out by their row's signature: an acquire row a truncate or
        rotate erased (`Client.erased`: `UX-1642`, `UX-1643`)."""
        now, owed = self.gen.get(self.ledger, 0), 0
        for c in self.clients:
            if isinstance(c, BstHolder) and c.keeper.cut_unrefunded and "UX-1820" in self.kept_out:
                owed += max(
                    0, self._room(c.unit)
                )  # UX-2220: bst's rows are the real writer's; one cut may be unwitnessed
                continue
            if c.alive or c.unit[0] != "c" or c.acquired != 1 or c.released:
                continue
            if c.gen < now and c.erased in self.kept_out:
                owed += max(0, self._room(c.unit))
        return owed

    def _judge_dead(self, row):
        """A holder its last audit found dead and could not repay is `debt`, never a live one's `outstanding`."""
        worker = self.broker if row["source"] == "broker" else self.controller
        tail = worker._holders.outstanding
        dead = sum(
            min(owed - landed, tail[key][1])
            for key, (owed, landed) in self.attempts[row["source"]].items()
            if landed < owed and key in tail
        )
        live = sum(tokens for _tool, tokens, _element in tail.values()) - dead
        if row["outstanding"] > live or row["debt"] < dead:
            self.violations.append(
                f"a {row['source']} final row says debt {row['debt']}, outstanding {row['outstanding']}:"
                f" {dead} of its holders' tokens are owed by holders its audit found dead"
            )

    # -- the world: sandboxes and `_common.sh`'s client -----------------------------------------

    def _append(self, path, row, torn=False, by=None):
        """One shim or wrapper row; `torn`, a reader sees its first half until `by`'s write returns."""
        self._complete_torn(path)
        torn = torn and self.torn is None  # one write in flight at a time
        index = self.complete.setdefault(path, 0)
        self.complete[path] += 0 if torn else 1
        line = json.dumps(row) + "\n"
        self.row_gen[json.dumps(row, sort_keys=True)] = self.gen.get(path, 0)
        if isinstance(by, Client) and row.get("event") == "acquire":  # UX-1647: the byte a tail must pass to read it
            by.row_end = (os.path.getsize(path) if os.path.exists(path) else 0) + len(line.encode())
        cut = len(line) // 2 if torn else len(line)
        with builtins.open(path, "a", encoding="utf-8") as handle:
            handle.write(line[:cut])
        if cut < len(line):
            self.torn = (path, line[cut:], by, row.get("event"))
        else:
            self._counted(path, row.get("event"), by)
        return index

    def _complete_torn(self, path=None):
        if self.torn is not None and path in (None, self.torn[0]):
            (torn_path, rest, by, event), self.torn = self.torn, None
            with builtins.open(torn_path, "a", encoding="utf-8") as handle:
                handle.write(rest)
            self.complete[torn_path] += 1
            self._counted(torn_path, event, by)

    def _counted(self, path, event, by=None):
        """UX-1643: `bga-token`'s byte beside the ledger once its `acquire` row landed."""
        if path == self.ledger and event == "acquire":
            with builtins.open(path + _io._ACQUIRES, "a", encoding="utf-8") as handle:
                handle.write(".")
            if isinstance(by, Client):
                by.byte_at = os.path.getsize(path + _io._ACQUIRES)

    def _torn(self, torn):
        """A shim row torn as given, else at `TORN_P` in a walk."""
        return torn if torn is not None else self.rng is not None and self.rng.random() < TORN_P

    def start_sandbox(self, key, torn=None):
        """A shim starts it: a host pid and a pid namespace, either one perhaps a reaped one's."""
        box = self.sandboxes[key]
        box.state, box.inv, box.ns, box.next_pid, box.tries = "admitting", self._alloc_pid(), self._alloc_ns(), 5, 0
        box.reaped = []
        box.shim, box.nonce, self.nonces = self._alloc_pid(), f"{self.nonces:016x}", self.nonces + 1
        box.init, box.foreign = self._inner(box), False
        box.runs += 1
        if box.element in self.adm:  # the shim asks only through a FIFO the tracer made
            row = {"element": box.element, "pid": box.inv, "t": self.clock}
            self._append(self.requests, row, self._torn(torn), box)

    def admit(self, key, via="proxy", max_jobs=None, torn=None):
        """Its admission token from its own proxy or the vault - or, `via=None`, a sandbox with no admission pool."""
        box = self.sandboxes[key]
        if via is not None:
            if not self._take(self.adm[box.element] if via == "proxy" else self.vault, 1):
                return False
            box.token = 1
        box.state = "running"
        if self.broker is not None or self.rule:  # UX-2140: the rule reads the rows with no Broker too
            max_jobs = max_jobs or (self.ceiling if self.rule else 4)  # UX-2140: one joined sandbox fills the target
            row = {"element": box.element, "decision": "jobserver", "max_jobs": max_jobs, "pid": box.shim}
            row["nonce"], row["start"] = box.nonce, self.starts[box.shim]  # the shim's own, read at its write
            self._append(self.decisions, row, self._torn(torn), box)
        return True

    def give_up(self, key):
        """The shim's grant wait times out: its one non-blocking read admits it, else its withdraw row is due."""
        if not self.admit(key):
            self.sandboxes[key].state = "withdrawing"

    def withdraw(self, key, lost=False, torn=None):
        """Its withdraw row (`lost`: the disk refused it), after its last read; it blocks on the vault."""
        box = self.sandboxes[key]
        if lost:
            box.unwithdrawn, self.lost_withdraws = box.unwithdrawn + 1, self.lost_withdraws + 1
        else:
            row = {"event": "withdraw", "element": box.element, "pid": box.inv, "t": self.clock}
            self._append(self.requests, row, self._torn(torn), box)
            box.withdrawals.append(json.dumps(row, sort_keys=True))
        box.state = "fallback"

    def spawn(
        self, element=None, tagged=True, nspid=True, pid=None, via=None, foreign=False, hosted=False, parent=None
    ):
        """A wrapper process: in `element`'s sandbox (its own pid namespace) or, with None, on the host - as
        `pid` when given, a reaped one's. UX-1828: `via` a host process on that element's proxy, `foreign` on a FIFO
        of its own; both draw from the second stream and are moved by `_host_step`."""
        if via is not None or foreign or hosted:
            if parent is None:
                unlanded = {
                    row.get("pid") for row, *_ in self.unlanded
                }  # the readers replay no row beside a later hold
                pid = self._born(pid) if pid else self._alloc_pid(self.via_rng, unlanded)
            else:
                pid = parent.pid  # one process, another hold
            inv, pidns, tag = "", HOST_NS, via if tagged and via is not None else ""
            fifo = self._foreign_fifo() if foreign else self.vault if hosted else self.proxies[via]
        elif element is None:
            pid, inv, pidns, tag, fifo = self._born(pid) if pid else self._alloc_pid(), "", HOST_NS, "", self.vault
        else:
            box = self.sandboxes[element]
            if box.reaped and self.rng is not None and self.rng.random() < REUSE_P:
                pid = self.rng.choice(sorted(box.reaped))
                box.reaped.remove(pid)
            else:
                pid, box.next_pid = box.next_pid, box.next_pid + 1
            inv, pidns, tag = str(box.inv), box.ns if nspid else "", element if tagged else ""
            if any(
                c.pid == pid and c.inv == inv and c.sandbox == element and (c.alive or c.zombie) for c in self.clients
            ):
                raise Stall(
                    f"pid {pid} is still held in {element}'s pid namespace: a kernel hands out a reaped one only"
                )
            fifo = self.proxies.get(element, self.vault)  # a sandbox binds its proxy, or the vault with none
            self.pid_map[pid] = element  # the trace's map keeps the latest sandbox with this pid
        cid = len(self.clients)
        unit = ("E", element if via is None else via) if fifo in self.proxy_of else ("c", cid)
        client = Client(cid, pid, inv, pidns, tag, element, fifo, unit)
        client.hosted, client.pooled = via is not None or foreign or hosted, not foreign
        if element is not None:
            client.host = self._inner(client)
            self._born(client.host)
        client.start = self.starts[client.host] if self.stamped else None
        if parent is not None:
            client.start, client.family = parent.start, parent.family
            client.family.append(client)
        self.clients.append(client)
        return client

    def _inner(self, process):
        """A host pid for a process inside a sandbox: new each time, so no seed's other draws move."""
        self.next_inner += 1
        self.inner[self.next_inner] = process
        return self._born(self.next_inner)

    def _take(self, fd, cap):
        try:
            return len(os.read(fd, cap))
        except BlockingIOError:
            return 0

    def take(self, client, cap=3):
        client.held = self._take(client.fifo, cap)
        if not client.held:
            self._die(client)
        else:
            client.state = "took"

    def acquire(self, client, refuse=False, torn=False):
        client.acquired = 2 if refuse else 1
        client.gen = self.gen.get(self.ledger, 0)  # the ledger generation its acquire row is written in
        if not refuse:
            client.booked, self.rows = client.held, self.rows + 1
            client.row_no = self.rows
            self.acquirer[client.key] = client
            self.acquirers.setdefault(client.key, []).append(client)
            self._append(self.ledger, self._row(client, "acquire"), torn, client)
        client.state = "acquired"

    def release(self, client, refuse=False, torn=False):
        """`bga_release`: the row first; a refused row leaves the tokens to the audit, never returned."""
        if client.acquired == 1:
            client.released = not refuse
            if refuse:
                return self._die(client)
            self._append(self.ledger, self._row(client, "release"), torn, client)
        client.state = "released"

    def give_back(self, client, fail=False, mint=False):
        if fail:
            return self._die(client)
        extra = 1 if mint else 0
        os.write(client.fifo, b"+" * (client.held + extra))
        if extra:
            self.minted += 1
            if client.unit[0] == "E":
                self.minted_in[client.unit[1]] = self.minted_in.get(client.unit[1], 0) + 1
        client.held = 0
        self._die(client)

    def kill(self, client):
        self._die(client)

    def _die(self, client):
        """It exits or is killed; a host process stays a zombie until `reap`, holding its pid."""
        if self.torn is not None and self.torn[2] is client:
            self._complete_torn()  # a signal waits for the write in flight
        owed = client.held - client.paid  # a paid token was lost to the books when its element exited
        if owed and client.pooled:
            covered = client.unit[0] == "E" or (client.acquired == 1 and not client.released)
            if covered:
                self.loss[client.unit] = self.loss.get(client.unit, 0) + owed
            else:
                self.x_lost += owed
        client.zombie = client.zombie or client.alive  # a sandbox's until its parent reaps it, or the sandbox ends
        client.lost += owed if client.pooled else 0
        client.held, client.paid, client.state = 0, 0, "dead"
        for other in client.family:
            if other.alive:
                self._die(other)  # one process: its other holds go with it

    def reap(self, client):
        """Its parent waits for it: the pid is free for `_alloc_pid` to hand out again."""
        keeper = getattr(client, "keeper", None)
        if keeper is not None and keeper.state == "running":
            keeper.state = "reaped"  # bst's parent is its keeper: the drain starts
        for member in client.family:
            member.zombie = False  # a process is reaped whole
        if client.sandbox is None:
            self.free_pids.append(client.pid)
        elif client.inv == str(self.sandboxes[client.sandbox].inv):
            self.sandboxes[client.sandbox].reaped.append(client.pid)  # its pid namespace frees it too

    def _row(self, client, event):
        return {
            "event": event,
            "tool": "make",
            "pid": client.pid,
            "tokens": client.held,
            "t": self.clock,
            "inv": client.inv,
            "pidns": client.pidns,
            "element": client.element,
            "fifo": "{0.st_dev}:{0.st_ino}".format(os.fstat(client.fifo)),  # UX-1721: `token.c`'s, the FIFO it read
        } | ({"start": client.start} if client.start else {})

    def exit_sandbox(self, key, reap=True):
        """Its processes die with it; the sandbox is a zombie until its shim reaps it (`reap_sandbox`)."""
        box = self.sandboxes[key]
        for client in self.clients:
            if client.sandbox == box.element and not box.twin:
                self._die(client)
            elif (
                client.hosted and client.alive and client.pooled and client.unit == ("E", box.element) and not box.twin
            ):
                self.drawn["host holder at its element's exit"] += bool(client.held)
        for client in self.clients:
            client.zombie = client.zombie and not (client.sandbox == box.element and not box.twin)  # pid 1 is gone
        box.state = "zombie"
        if reap:
            self.reap_sandbox(key)

    def reap_sandbox(self, key):
        """The shim reaps it: its admission token home, its pid and namespace free, then its `.done` marker."""
        box = self.sandboxes[key]
        if box.token:
            os.write(self.vault, b"+")
        box.state, box.token = "exited", 0
        self.free_pids.append(box.inv)
        self.free_ns.append(box.ns)
        if box.element in self.proxies:
            flat = box.element.replace("%", "%25").replace("/", "%2F")
            (self.tmp / "px" / f"{flat}.{box.nonce}.done").touch()
        self.free_pids.append(box.shim)  # the shim exits after its marker

    def kill_shim(self, key):
        """Its shim dies before its marker (killed, or the write refused): the sandbox with it, no `.done`, and
        the admission token it held lost (X)."""
        box = self.sandboxes[key]
        if box.state == "running":
            self.exit_sandbox(key, reap=False)
        self.x_lost += box.token
        box.state, box.token = "exited", 0
        self.free_pids += [box.inv, box.shim]
        self.free_ns.append(box.ns)

    def rerun(self, key):
        """The element's sandbox runs again: a new shim, a new or recycled pid and namespace, pids from 5."""
        self.sandboxes[key].state = "idle"

    def _world_step(self):
        rng, events = self.rng, []
        files = (self.ledger, self.decisions, *([self.requests] if self.admission is not None else []))
        missing = [path for path in files if self.gen.get(path) and not os.path.exists(path)]
        if missing and rng.random() < CREATE_P:  # whoever rotated it makes the path again
            return self._file_step(missing[0], "create")
        if rng.random() < WORLD_FILE_P:  # between any two reads, not only at one
            path = rng.choice((self.ledger, self.decisions))
            if self.admission is not None and self.added_rng.random() < REQUESTS_P:
                path = self.requests
            return self._file_step(path, rng.choice(FILE_FAULTS))
        running = [b for b in self.sandboxes.values() if b.state in (*_WAITING, "running")]
        for key, box in self.sandboxes.items():
            if self.torn is not None and self.torn[2] is box:
                events.append((self._complete_torn,))  # the shim's write returns before it does anything else
            elif box.state == "idle" and len(running) < 4:
                events.append((self.start_sandbox, key))
            elif box.state == "admitting":
                box.tries += 1  # the shim's 5 s grant wait is 50 broker ticks: a give-up is rare
                if box.element not in self.adm:
                    events.append((self.admit, key, "vault"))
                elif box.tries > 4 and rng.random() < 0.2:
                    events.append((self.give_up, key))
                else:
                    events.append((self.admit, key, "proxy"))
            elif box.state == "withdrawing":
                events.append((self.withdraw, key, rng.random() < FAULT_P))
            elif box.state == "fallback":
                events.append((self.admit, key, "vault"))
            elif box.state == "running":
                if not box.twin:
                    events.append((self._spawn_random, box.element))
                if (box.twin or box.next_pid > 5) and rng.random() < 0.35:
                    events.append((self.exit_sandbox, key, rng.random() < 0.5))
                if rng.random() < FAULT_P:
                    events.append((self.kill_shim, key))
            elif box.state == "zombie" and rng.random() < REAP_P:
                events.append((self.reap_sandbox if rng.random() >= FAULT_P else self.kill_shim, key))
            elif box.state == "exited" and rng.random() < RERUN_P:
                events.append((self.rerun, key))
        if self.solo:
            events.append((self._spawn_random, None))
        for client in self.clients:
            if client.hosted or isinstance(client, BstHolder):
                continue  # `_host_step`'s, on the second stream; bst's own moves are `_bst_step`'s
            if self.torn is not None and self.torn[2] is client:
                events.append((self._complete_torn,))  # its write returns before it does anything else
            elif client.alive:
                events.append(self._next_move(client))
                if rng.random() < 0.15:
                    events.append((self.kill, client))
            elif client.zombie and rng.random() < REAP_P:
                events.append((self.reap, client))
        if not events:
            return False
        call, *args = rng.choice(events)
        call(*args)
        self.seq += 1
        self.check()
        return True

    def _file_step(self, path, kind):
        self.file_fault(path, kind)
        self.seq += 1
        self.check()
        return True

    def _spawn_random(self, element):
        live = [c for c in self.clients if c.alive and c.sandbox == element and not c.hosted]
        if len(live) < 2:
            rng = self.rng
            self.spawn(element, tagged=rng.random() > 0.25, nspid=rng.random() > 0.1)

    def _next_move(self, client):
        rng = self.rng
        refuse, torn = rng.random() < FAULT_P, rng.random() < TORN_P
        if client.state == "new":
            return (self.take, client, rng.randint(1, 3))
        if client.state == "took":
            return (self.acquire, client, refuse, torn)
        mint = client.fifo in self.proxy_of and rng.random() < 0.4
        if client.state == "acquired":
            return (self.release, client, refuse, torn) if rng.random() < 0.5 else (self.finish_client, client, mint)
        return (self.give_back, client, rng.random() < 0.02, mint)

    # -- the host's clients on a proxy or a FIFO of their own (UX-1828): every draw is the second stream's ----------

    def _foreign_fifo(self):
        """A make's own FIFO, three tokens in it: no pool's, its holders' rows name it."""
        path = str(self.tmp / f"make-own-{len(self.foreign_fds)}")
        os.mkfifo(path)
        fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        os.write(fd, b"+++")
        self.foreign_fds.append(fd)
        return fd

    def drop_foreign(self):
        while self.foreign_fds:
            os.close(self.foreign_fds.pop())
        for keeper in self.keepers:
            if keeper.state in ("running", "reaped"):
                keeper.end("running at the end")
        while self.latch_fds:
            os.close(self.latch_fds.pop())
        if self.bst_stderr is not None:
            with contextlib.suppress(OSError):  # its last line meets EPIPE once more
                self.bst_stderr.close()

    # -- UX-2213: bst, patched: the real `TokenResources` on a loop thread of its own ----------------------------

    def _start_bst(self):
        """A bst process: a host pid of its own (a new start), its loop thread parked at `start`."""
        self.next_host += 1
        pid = self._born(self.next_host)
        holder = BstHolder(len(self.clients), pid, self.starts[pid] if self.stamped else None, self)
        holder.gen = self.gen.get(self.ledger, 0)  # its rows' first ledger generation
        if any(keeper.state == "reaped" for keeper in self.keepers):
            self.landed["bst restarted before the last keeper's D"] += 1
        read_end, write_end = os.pipe()  # UX-2220: the latch exists before bst does
        self.latch_fds.append(read_end)
        self.controller.hold_scheduler(read_end)
        holder.keeper = Keeper(write_end)
        self.keepers.append(holder.keeper)
        self.clients.append(holder)
        self.acquirer[holder.key] = holder
        self.acquirers.setdefault(holder.key, []).append(holder)
        self.bst, self.bst_client, self.bst_enqueued, self.bst_suspended = None, holder, 0, 0
        thread = HarnessThread(target=self._bst_main, args=(holder,), harness=self, name="bst", daemon=True)
        self.bst_actor = thread.actor.name
        thread.start()

    def _bst_main(self, holder):
        """bst's main thread: a `Scheduler.run` per batch of elements, each on a fresh loop, until it exits."""
        loop = VirtualLoop(self, self._bst_bug)
        loop.closed = True  # no run yet
        builders = self.bst_rng.randint(2, 6)
        identity = (holder.pid, holder.start)
        floor = self.floor_rng.choice(BST_FLOORS)
        bst = self.bst = MiniBst(
            loop, builders, self.vault, self.ledger, True, identity, tickets=self.tickets_fd, floor=floor
        )
        books = _bst_scheduler.Vault(self.vault, self.ledger, True, identity, self.tickets_fd)
        books.floor = floor
        books.scarce = bst.tokens.scarce = self.scarce_fd
        holder.tokens.append(bst.tokens)
        while True:
            self._park("wait", sys._getframe(0))
            if not bst.loop.closed:
                if self.scarce_rng.random() < SCARCE_P:
                    os.pwrite(self.scarce_fd, self.scarce_rng.choice((b"0", b"1")), 0)
                    self.landed["bst's floor set or lifted"] += 1
                bst.loop.turn()
            elif bst.terminated or (self.bst_ending and not bst.ready):
                break
            elif bst.ready:  # a new `Scheduler.run`: a new BuildQueue, its own `TokenResources` over the stock
                bst.loop = VirtualLoop(self, self._bst_bug)
                bst.tokens = _bst_scheduler.TokenResources(bst.resources, bst, books)
                holder.tokens.append(bst.tokens)
                bst._sched()
        self._bst_gone(holder, "exit")

    def _bst_bug(self, error):
        """`Scheduler._handle_exception`: `App._global_exception_handler` reports a BUG and `stream.terminate()`s."""
        self.landed["bst BUG, terminated"] += 1
        self.bst.interrupt()

    def _bst_read(self, fd, n):
        data = self._read(fd, n)
        if fd == self.tickets_fd and data:  # UX-2221: a ticket read is a token destroyed, W until it is booked
            self.spent += len(data)
        return data

    def _bst_write(self, fd, data):
        try:
            return self._write(fd, data)
        except OSError:
            self.x_lost += len(data)  # a failed write home is a lost token
            raise

    def _bst_fault(self, actor):
        kinds = BST_FAULTS.get(actor.site)
        if actor.site == "call_soon" and actor.frame.f_code.co_filename != _bst_scheduler.__file__:
            kinds = None  # bst's own `_sched` and `terminate` do not raise there
        fault = self.bst_rng.choice(kinds) if kinds and self.bst_rng.random() < BST_FAULT_P else None
        self.bst_deaf = self.bst_deaf or (fault == "EIO" and actor.site == "read")  # a failed read arms nothing
        return fault

    def _bst_gone(self, holder, how, in_flight=False):
        """bst's process ends: booked tokens the audit's (O until it refunds), the rest lost (X); a zombie until reaped."""
        for tokens in holder.tokens if holder.alive else ():
            if how == "exit" and tokens.held:  # its last release, to no build running, settles at once
                self.violations.append(f"bst exits holding {tokens.held} token(s) no settle sent home")
            self.loss[holder.unit] = self.loss.get(holder.unit, 0) + tokens.booked + tokens.kept
            self.x_lost += tokens.held - tokens.booked
        if holder.alive:
            self.x_lost += in_flight
            holder.keeper.orphans = sum(tokens.running for tokens in holder.tokens)  # its builds outlive it
            terminated = self.bst is not None and self.bst.terminated  # `Job.terminate` ran: `ended`, no C
            idle = all(tokens.held == 0 and tokens.kept == 0 for tokens in holder.tokens)
            holder.keeper.byte = b"D" if how == "exit" and not terminated and idle else b"K"
        holder.state, holder.zombie = "dead", True
        self.landed[f"bst {how}"] += 1

    def bst_die(self, how):
        """`terminator_handler`'s `os._exit`, or kill -9, at the site its loop thread is parked at: nothing runs on."""
        actor = self.actors[self.bst_actor]
        self.landed[f"bst {how} at {actor.site}"] += 1
        ticket = actor.site == "read" and actor.info.get("fd") == self.tickets_fd  # the token is on its way home
        self._bst_gone(self.bst_client, "died", in_flight=actor.site == "write" or ticket)
        actor.done, actor.site = True, None

    def _bst_step(self):
        """With `BST_P`, one move of bst's world on its own stream: elements ready, a job's end, SIGINT, SIGTSTP, a
        raise in the stock release, its death at its parked site, a reap, the next bst."""
        rng = self.bst_rng
        self.bst_suspended = max(0, self.bst_suspended - 1)
        if rng.random() >= BST_P:
            return
        holder, bst, actor = self.bst_client, self.bst, self.actors.get(self.bst_actor)
        events, draw = [], rng.random()
        if holder.alive and bst is not None and not actor.done:
            idle = [job for job in bst._active_jobs if not job.completing]
            if rng.random() < BST_DEATH_P.get(actor.site, 0):
                events = [(self.bst_die, rng.choice(("os._exit", "kill -9")))]
            elif draw < 0.35:
                events = [(self._bst_enqueue, rng.randint(1, 4))] if self.bst_enqueued < BST_ELEMENTS else []
            elif draw < 0.8:
                events = [(self._bst_complete, rng.choice(idle))] if idle else []
            elif draw < 0.82:
                events = [(self._bst_interrupt,)] if not bst.loop.closed and not bst.terminated else []
            elif draw < 0.86:
                events = [(self._bst_suspend,)]
            elif draw < 0.92:
                events = [(self._bst_raise,)]
        elif holder.zombie and draw < REAP_P:
            events.append((self.reap, holder))
        elif not holder.alive and not holder.zombie and draw < BST_RESTART_P:
            events.append((self._start_bst,))
        if not events:
            return
        call, *args = rng.choice(events)
        call(*args)
        self.seq += 1
        self.check()

    def _bst_enqueue(self, n):
        bst = self.bst
        self.bst_enqueued += n
        if bst.loop.closed:
            bst.ready += n  # the next `Scheduler.run` takes them
        else:  # another queue's job ended: its `job_completed` runs `_sched`, which moves them into the BuildQueue
            bst.loop.post(self._bst_arrive, bst, n)

    def _bst_arrive(self, bst, n):
        if bst.loop.stopping:  # no job runs once the loop stops: none can end and call `_sched`
            bst.ready += n
        else:
            bst.enqueue(n)

    def _bst_complete(self, job):
        """A job thread ends: OK, FAIL, SKIPPED, TERMINATED once terminated; a retry (`Job.start` again) keeps it."""
        status = "TERMINATED" if job.terminating else self.bst_rng.choice(("OK", "FAIL", "SKIPPED", "RETRY"))
        self.landed[f"bst job {status}"] += 1
        if status != "RETRY":
            job.completing = True
            self.bst.loop.post(self.bst.completed, job, status, task=True)

    def _bst_interrupt(self):
        self.bst.loop.post(self.bst.interrupt)
        self.landed["bst SIGINT"] += 1

    def _bst_suspend(self):
        self.bst_suspended = self.bst_rng.randint(2, 8)
        self.landed["bst SIGTSTP"] += 1

    def _bst_raise(self):
        self.bst.resources.raises += 1
        self.landed["bst raise in release"] += 1

    def _finish_bst(self):
        """The build's end: bst's jobs end, its loops run out, it exits - or it hangs, a violation."""
        holder = self.bst_client
        if holder is None or not holder.alive:
            return
        self.bst_ending, self.bst_suspended = True, 0
        actor = self.actors[self.bst_actor]
        for _ in range(RUN_OUT):
            if actor.done:
                return
            for job in self.bst._active_jobs if self.bst is not None else ():
                if not job.completing:
                    job.completing = True
                    status = "TERMINATED" if job.terminating else "OK"
                    self.landed[f"bst job {status}"] += 1
                    self.bst.loop.post(self.bst.completed, job, status, task=True)
            self.resume(actor.name, self._fault(actor))
        bst = self.bst
        self.violations.append(f"bst never exits: {len(bst._active_jobs)} jobs active, {bst.ready} ready")

    def _bst_check(self):
        bst, holder = self.bst, self.bst_client
        if bst is None or not holder.alive:
            return
        if self.bst_swallowed:
            self.violations.append(f"a job's completion raised {self.bst_swallowed[0]!r}: job_completed skipped")
        if bst.stopped_with:
            self.violations.append(f"bst's loop stopped with {bst.stopped_with[0]} element(s) ready, none running")
        tokens, actor = bst.tokens, self.actors[self.bst_actor]
        if actor.site != "wait":
            return
        need, jobs = max(tokens.running - 1, 0), len(bst._active_jobs)
        if tokens.held < need or (tokens.held > need and not tokens._pending):  # past need only until its settle
            self.violations.append(f"bst holds {tokens.held} tokens for {tokens.running} builds, no settle queued")
        if (bst.resources.used, tokens.running) != (jobs, jobs):
            self.violations.append(f"bst's stock counts {bst.resources.used}, its tokens {tokens.running}: {jobs} jobs")
        waking = tokens._armed is bst.loop or (tokens._look is not None and tokens._look[0] is bst.loop)
        self.bst_deaf = self.bst_deaf and not waking
        idle = not (bst.loop.closed or bst.loop.stopping or bst.loop.ready or bst._sched_handle or bst.terminated)
        if idle and bst.ready and 0 < jobs < bst.resources.builders and not (waking or self.bst_deaf):  # UX-2670
            self.violations.append(
                f"bst refused {bst.ready} ready element(s) with no reader and no timer: nothing wakes"
            )

    def _host_step(self):
        """With `HOST_P`, one move of a host client: a new one on a running element's proxy or a FIFO of its own, a
        take, a row, a give-back, a kill, a reap - none of it a draw `step`'s stream makes."""
        rng = self.via_rng
        if rng.random() >= HOST_P:
            return
        mine = [c for c in self.clients if c.hosted]
        live = [c for c in mine if c.alive]
        events = []
        running = [e for e, b in self.sandboxes.items() if b.state == "running" and not b.twin and e in self.proxies]
        if len(live) < 4:  # a process holds up to four; a new one only while fewer than two live
            events.append((self._spawn_host, running, len(live) < 2))
        for client in live:
            events.append(self._host_move(client))
            if rng.random() < 0.15:
                events.append((self.kill, client))
        events += [
            (self.reap, c) for c in mine if c.zombie and not c.alive and c.family[0] is c and rng.random() < REAP_P
        ]
        if not events:
            return
        call, *args = rng.choice(events)
        call(*args)
        self.seq += 1
        self.check()

    def _spawn_host(self, running, fresh):
        rng = self.via_rng
        if self.solo:  # no proxy to draw on: a host process on the vault, that the stop may meet alive
            if fresh:
                self.spawn(None, tagged=rng.random() < TAGGED_P, hosted=True)
                self.drawn["host client on the vault, solo"] += 1
            return
        owners = [c for c in self.clients if c.hosted and c.alive and c.pooled and c.family[0] is c]
        if owners and (
            not fresh or rng.random() < SIBLING_P
        ):  # a process already holding one takes a second, elsewhere
            parent = rng.choice(owners)
            via = None if rng.random() < 0.5 or not running else rng.choice(running)
            self.spawn(None, tagged=rng.random() < TAGGED_P, via=via, hosted=via is None, parent=parent)
            self.drawn["a second hold of one host process"] += 1
            return
        if not fresh:
            return
        foreign = not running or rng.random() < FOREIGN_P
        vault = not foreign and rng.random() < VAULT_P
        via = None if foreign or vault else rng.choice(running)
        before = {c.pid: c.fifo for c in self.clients if c.sandbox is None}
        client = self.spawn(None, tagged=rng.random() < TAGGED_P, via=via, foreign=foreign, hosted=vault)
        kind = "a foreign fifo" if foreign else "the vault" if vault else "a proxy"
        self.drawn[f"host client on {kind}"] += 1
        if client.pid in before and before[client.pid] != client.fifo:
            self.drawn["a reused host pid on another fifo"] += 1
        if via is not None and rng.random() < STALE_P:
            others = [e for e in self.elements if e != via]
            self.pid_map[client.pid] = rng.choice(others)
            self.drawn["a stale host pid mapped to another element"] += 1

    def _host_move(self, client):
        rng = self.via_rng
        refuse, torn = rng.random() < FAULT_P, rng.random() < TORN_P
        box = self.sandboxes.get(client.unit[1]) if client.unit[0] == "E" else None
        if client.state == "new":
            if box is not None and box.state != "running":
                return (self.kill, client)  # a tenure over: nothing it takes is in a proxy this exit has not paid
            return (self.take, client, rng.randint(1, 3))
        if client.state == "took":
            return (self.acquire, client, refuse, torn)
        mint = client.fifo in self.proxy_of and rng.random() < 0.4
        if client.state == "acquired":
            move = (self.release, client, refuse, torn) if rng.random() < 0.5 else (self.finish_client, client, mint)
        else:
            move = (self.give_back, client, rng.random() < 0.02, mint)
        if move[0] in (self.release, self.finish_client) and any(
            other.alive and other.acquired == 1 and not other.released and other.row_no > client.row_no
            for other in client.family
        ):
            return (self.kill, client)  # a release closes the newest hold (UX-1583): a process nests its holds
        if client.unrowed and move[0] != self.release:
            return (self.kill, client)  # the exit had no row of it to read: its give-back is a second copy (UX-2083)
        if client.acquired == 2 and box is not None and box.state != "running":
            return (self.kill, client)  # its acquire row was refused, so the exit paid what no row names (UX-2083)
        if box is not None and box.state != "running" and move[0] != self.release:
            self.drawn["a host holder gives back after its element's exit"] += 1
            self.late[client.unit] += client.held
        return move

    def finish_client(self, client, mint=False):
        """`bga_release` whole: the release row, then the bytes back, nothing between them."""
        self.release(client)
        if client.alive:
            self.give_back(client, mint=mint)

    def quiet_check(self, rounds=15):
        """UX-2731: nothing failing and nobody moving, each dead holder's token comes home but by a named residual."""
        self._complete_torn()
        for path in (self.ledger, self.decisions, getattr(self, "requests", None)):
            if self.gen.get(path) and not os.path.exists(path):
                self.file_fault(path, "create")  # the writer's next open
        for client in self.clients:
            if client.zombie and not client.alive:
                self.reap(client)
        for key, box in self.sandboxes.items():
            if box.state == "zombie":
                self.reap_sandbox(key)
        for _ in range(rounds):
            self.clock += 1.5  # past every worker's interval and the pid map's refresh
            for name in sorted(self.actors):
                if not self.actors[name].done and name != "report":
                    self.tick(name)
        for unit, lost in self.loss.items():
            unpaid = lost - self.refund.get(unit, 0)
            if unit[0] == "E":  # a minted byte in its proxy stood in for a lost one
                unpaid -= max(0, self.minted_in.get(unit[1], 0) - self.surplus_in[unit[1]])
            waits = self._residuals(unit)
            self.quiet.update(waits or {"owed": lost})
            if unpaid > sum(waits.values()):
                raise Violation(
                    f"at quiet {unpaid} of {lost} tokens {unit}'s dead held never came home; {waits} may wait"
                )

    def _residuals(self, unit):
        """`{why: tokens}` of a unit's dead holders that may wait for the stop, each a documented reason."""
        clients, host = [c for c in self.clients if c.unit == unit], {str(pid) for pid in self._host_pids()}
        boxes = [b for b in self.sandboxes.values() if unit == ("E", b.element)]
        reused = [c for c in clients if {c.inv, "" if c.start or c.pidns != HOST_NS else str(c.pid)} & host]
        waits = collections.Counter()
        if (
            boxes
            and not any(c.hosted for c in reused)
            and not self.broker._decisions_at.restarts  # UX-1656: a live sandbox's row may be lost
            and not any(b.state in ("running", "fallback") for b in boxes)
        ):
            return waits  # every process of it is gone: its proxy's drain names what is missing, row or no row
        if (self.broker or self.controller)._holders.restarts:
            return {"UX-1642: the ledger started over": self.loss[unit]}
        for client in clients:
            if client in reused:
                waits["UX-1451: its pid is another process's"] += client.lost
            elif client.erased or client.released or client.acquired != 1:
                waits["UX-2083: no row names it"] += client.lost
        return +waits

    def end_build(self):
        """bst exits: every sandbox exits and is reaped, a host wrapper finishes or dies (a zombie stays one)."""
        self._complete_torn()  # the write in flight returns first
        self._finish_bst()
        if self.bst_client is not None and self.bst_client.zombie:
            self.reap(self.bst_client)  # UX-2220: its keeper reaps it
        for keeper in self.keepers:  # every orphan ends; a keeper whose bst it reaped writes D or K
            if keeper.orphans and keeper.state == "reaped":
                self._rowless_take(keeper)
            keeper.orphans = 0
            if keeper.state == "reaped":
                os.write(keeper.w, keeper.byte)
                keeper.end("done")
        for key, box in self.sandboxes.items():
            if box.state == "running":
                self.exit_sandbox(key)
            elif box.state == "zombie":
                self.reap_sandbox(key)
            elif box.state in _WAITING:
                box.unwithdrawn += box.state != "fallback"  # killed with its request open: no withdraw row
                box.state = "gave up"
        for client in self.clients:
            if client.alive and not self._survives(client):
                self._die(client)
        self.check()

    def _survives(self, client):
        """UX-1828: a solo walk's stop meets a host holder still alive, its acquire row open."""
        if not (self.solo and self.hosts):
            return False
        survives = self.via_rng.random() < SURVIVE_P
        if survives and client.state in ("new", "took"):
            if client.state == "new":
                self.take(client, self.via_rng.randint(1, 3))
            if client.alive:
                self.acquire(client)
        survives = survives and client.alive and client.state == "acquired" and client.acquired == 1
        self.drawn["live holder at stop"] += survives
        return survives

    # -- shutdown -------------------------------------------------------------------------------

    def begin_shutdown(self):
        """`PoolShutdown.stop` on a thread; called again - as `Pool._close` does after a stop that raised - on the
        same `PoolShutdown`, which runs only the steps never begun."""
        if self.shutdown is None:
            self.shutdown = _shutdown.PoolShutdown(self.controller, self.broker, self.admission)
            for name, worker in (
                ("admission", self.admission),
                ("controller", self.controller),
                ("broker", self.broker),
            ):
                if worker is not None:
                    worker.stop = self._counted_stop(name, worker.stop)
        else:
            self.landed["stop again"] += 1
        thread = HarnessThread(target=self.shutdown.stop, harness=self, name="shutdown", daemon=True)
        self.stopper = thread.actor.name
        thread.start()

    def _counted_stop(self, name, stop):
        def counted(**peers):
            self.stops[name] = self.stops.get(name, 0) + 1
            return stop(**peers)

        return counted

    def stopped_raising(self):
        """Whether the last stop raised its interrupt on to its caller."""
        return any(name == self.stopper for name, _exc in self.raised)

    def stop(self, timeouts=(), fault=lambda actor: None):
        """`PoolShutdown.stop` scripted: a join on a worker in `timeouts` times out, `fault(actor)` lands at its sites."""
        self.begin_shutdown()
        shutdown = self.actors[self.stopper]
        while not shutdown.done:
            if shutdown.site == "join" and not shutdown.info["target"].done:
                if shutdown.info["target"].name in timeouts:
                    self.resume(shutdown.name, "timeout")
                    continue
                self.finish(shutdown.info["target"].name)
            self.resume(shutdown.name, fault(shutdown))

    def final_rows(self):
        self._complete_torn()
        with builtins.open(self.ledger, encoding="utf-8") as handle:
            return [row for row in map(json.loads, filter(str.strip, handle)) if row.get("event") == "final"]

    def close(self, interrupts=()):
        """The tracer's teardown on this thread - a SIGINT lands at each of its `interrupts`, ordinals of its
        `_fd_identity` and `os.close` calls - then every thread that outlived it runs to its exit."""
        self.check()
        self.after_close = True
        self.closing, self.close_interrupts = True, set(interrupts)
        try:
            self.shutdown.close(self.vault, *self.proxies.values(), *self.adm.values())
        except KeyboardInterrupt as exc:
            self.raised.append(("close", exc))
        finally:
            self.closing = False
        running = []
        for actor in list(self.actors.values()):
            for _ in range(RUN_OUT):
                if actor.done:
                    break
                if actor.site == "join" and not actor.info["target"].done:
                    self.finish(actor.info["target"].name)
                else:
                    self.resume(actor.name)
            else:
                running.append(actor.name)
        if running:  # each told to stop now, so its handed fds close as it exits; the run is red either way
            for worker in (self.controller, self.broker, self.admission):
                if worker is not None:
                    worker._stop.flag = True
            for name in running:
                self.finish(name)
            raise Violation(f"{running[0]} runs on {RUN_OUT} steps after close: no stop reached it")
        self._judge_books()
        self.check()
        if self.pool_fds - self.closed:
            left = sorted(self.pool_fds - self.closed)
            for fd in left:  # closed here, so no later test's fd of the same number is closed under it
                os.close(fd)
            self.closed |= set(left)
            raise Violation(f"fds {left} never closed")


def _writer_holders(frame):
    """The `_HolderTail` of the worker whose call stack `frame` is on."""
    while frame is not None:
        holders = getattr(frame.f_locals.get("self"), "_holders", None)
        if isinstance(holders, _audit._HolderTail):
            return holders
        frame = frame.f_back
    return None


def _identities(acquires):
    """`{index: (the row, its occurrence among rows alike)}` - one acquire row's identity whichever reader counted it."""
    seen, named = collections.Counter(), {}
    for index, row in acquires:
        text = json.dumps(row, sort_keys=True)
        named[index], seen[text] = (text, seen[text]), seen[text] + 1
    return named


def _readers_agree(readers):
    for key in sorted(set().union(*readers.values()), key=repr):
        named = {reader: sorted(held.get(key, ()), key=repr) for reader, held in readers.items()}
        if len({repr(holds) for holds in named.values()}) > 1:
            raise Violation(f"the readers name key {key}'s open holds apart: {named}")


def _tail_open(tail, ids):
    """`{key: [(acquire identity, tokens)]}` a `_HolderTail` holds open; a zero-token hold opens none in the summary."""
    return {
        key: [(ids.get(seq, ("seq", seq)), tokens) for seq, tokens, *_ in holds if tokens]
        for key, holds in tail.holds.items()
        if any(hold[1] for hold in holds)
    }


def _summary_open(holds, ids):
    """`_tail_open`'s for `_paired_holds`' end: each hold's key is its acquire's index, its row's key the holder's."""
    named = {}
    for _start, _names, index, tokens in holds:
        text, _seen = ids[index]
        named.setdefault(_audit._row_key(json.loads(text)), []).append((ids[index], tokens))
    return named


def walk(tmp_path, monkeypatch, seed, steps=300, scheduler=False, rule=False, wrap_mint=False, quiet=False):
    """One seed: `steps` seeded steps, the build's end, stop under faults, close; checked throughout. UX-2213:
    `scheduler`, bst patched beside them - solo, as `--bst-patch` refuses `--plan` and admission. UX-2140: `rule`.
    UX-2236: `wrap_mint`, a wrapper's refund at the final audit mints one byte."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    harness = Harness(
        tmp_path,
        monkeypatch,
        seed=seed,
        solo=scheduler or seed % 5 == 4 or (rule and seed % 2 == 1),  # UX-2140: half the rule walks own_demand
        scheduler=scheduler,
        unproxied=("h.bst", "p.bst"),
        twins=("a.bst", "b.bst"),
        nested=("c.bst", "h.bst"),
        stamped=seed % 2 == 0,  # UX-1534: odd seeds' clients write no start time, as a helper with no /proc
        rule=rule,
    )
    harness.wrap_mint = wrap_mint
    report_at = harness.rng.randrange(steps) if harness.rng.random() < REPORT_P else None
    try:
        for step in range(steps):
            if step == report_at:
                harness.start_report()
            harness.step()
        if quiet:  # UX-2731: before the build's end, which pays every dead holder
            harness.quiet_check()
        harness.end_build()
        for _ in range(harness.rng.randint(0, 20)):
            harness.step(world=False)
        for _again in range(2):  # a stop that raised is run once more, by `Pool._close`
            harness.begin_shutdown()
            for _ in range(3000):
                if harness.actors[harness.stopper].done:
                    break
                harness.step(world=False)
            else:
                raise Stall(f"shutdown never finished: {harness.trace[-12:]}")
            if not harness.stopped_raising():
                break
        interrupt = harness.rng.random() < CLOSE_INTERRUPT_P  # one: a second, in its `finally`, is UX-1535's
        harness.close(interrupts=[harness.rng.randrange(2 * len(harness.pool_fds))] if interrupt else [])
        harness.report_check()
        harness.check()
        harness.readers_check()
    except AssertionError as exc:
        for fd in harness.pool_fds - harness.closed:  # a red walk's parked threads never close them: a sweep runs out
            os.close(fd)
        exc.harness = harness
        raise
    finally:
        harness.drop_foreign()
        if harness.tickets_fd is not None:
            os.close(harness.tickets_fd)
        if harness.scarce_fd is not None:
            os.close(harness.scarce_fd)
    return harness


def sweep(first, last, landed=None, **how):
    """`walk` over seeds `first` to `last - 1`: `(seed, the error)` for each one red; each fault landed, counted."""
    red, landed = [], collections.Counter() if landed is None else landed
    for seed in range(first, last):
        with tempfile.TemporaryDirectory() as tmp, pytest.MonkeyPatch.context() as patch:
            try:
                landed.update(walk(pathlib.Path(tmp), patch, seed, **how).landed)
            except AssertionError as exc:
                landed.update(getattr(getattr(exc, "harness", None), "landed", {}))
                red.append((seed, f"{type(exc).__name__}: {str(exc).split('; last')[0]}"))
    return red


def main(argv):
    """`FIRST LAST [--release UX-NNNN]... [--landed] [--quiet]`: the red seeds, and the rows kept out by name; 1 on any red."""
    first, last, *flags = argv
    for i, flag in enumerate(flags):
        if flag == "--release":
            Harness.kept_out = Harness.kept_out - {flags[i + 1]}
    counts = collections.Counter()
    found = sweep(int(first), int(last), counts, **({"quiet": True} if "--quiet" in flags else {}))
    print(f"{len(found)} red of {int(last) - int(first)}")
    for seed, error in found:
        print(seed, error)
    print("kept out by signature:", ", ".join(sorted(Harness.kept_out)) or "none")  # UX-1539: the walk's exclusion
    if "--landed" in flags:
        print(", ".join(f"{kind}={n}" for kind, n in sorted(counts.items())))
    return 1 if found else 0


if __name__ == "__main__":  # python3 -m tests.jobserver_harness FIRST LAST [--release UX-NNNN]... [--landed] [--quiet]
    sys.exit(main(sys.argv[1:]))
