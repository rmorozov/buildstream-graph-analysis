"""UX-1511: the pool from its first open to its last close - the vault, the workers, the proxies, their fds.

`with Pool(spec) as pool:` opens the vault, starts the controller, creates the proxies and starts the
broker; a raise part way closes what was opened. `pool.env()` is the sandbox's variables, `None` for
one to unset. `Pool(spec, optional=True)` is off too, and says why in `refused`, when the host refuses it a thread or a
file (UX-3779) or has too few left for the build beside it (UX-3961). `pool.stop()` stops the workers once, in `PoolShutdown`'s order, and returns a frozen
`PoolStopped`. `__exit__` runs any step no stop began, closes each fd once through `PoolShutdown.close` - a
worker past its join keeps its own and closes them as it exits - and unlinks the vault FIFO. A close
error under an in-flight one is a note on it, never its replacement. `Pool(None)` is the pool off. UX-2221: a
`patched` spec with a controller adds the withdraw-ticket FIFO, in a 0700 directory of its own outside the bind.
"""

import dataclasses
import errno
import os
import tempfile
import threading
from typing import Optional

from ._io import _quiet_start, create_jobserver_proxies, host_refused, open_jobserver
from .audit import AUDITED_ENV, wrapper_audit_owned
from .broker import Broker
from .controller import PoolController
from .lender import Lender
from .shutdown import PoolShutdown, _teardown_signals


def _create(elements: dict, directory: str, into: dict) -> None:
    for element, kind in elements.items():  # one at a time: a raise leaks none opened
        into.update(create_jobserver_proxies(directory, {element: kind}))


@dataclasses.dataclass(frozen=True)
class PoolSpec:
    """`width` tokens in a FIFO under `scratch`; one proxy per `elements` entry only with a `plan`."""

    width: int
    scratch: str
    seed: Optional[int] = None
    dynamic: bool = True
    capacity: Optional[int] = None
    ledger_path: Optional[str] = None
    controller_paths: dict = dataclasses.field(default_factory=dict)
    elements: Optional[dict] = None
    plan: Optional[dict] = None
    broker_scratch: dict = dataclasses.field(default_factory=dict)
    patched: bool = False  # UX-2221: bst runs under `--bst-patch jobserver`
    farm: Optional[int] = None  # UX-3182: `--jobserver-farm`'s tokens, a patched pool's alone


@dataclasses.dataclass(frozen=True)
class BrokerCounts:
    grants: int
    drains: int
    elements_in_plan: int
    elements_median_slack: float
    memory_withheld: int
    leaks: int
    tokens_refilled: int


@dataclasses.dataclass(frozen=True)
class PoolStopped:
    """The workers at stop; `None` for one that never ran."""

    controller_stopped: Optional[bool] = None
    broker: Optional[BrokerCounts] = None


#: The threads or processes, and the files, that a pool leaves the build at the least: BuildStream alone takes about as many.
ROOM = 64


def _leave_room(fd: int) -> None:
    """UX-3961: raises as the host does where a limit leaves fewer than `ROOM` threads or files beside the pool: a build that
    started and then found none cannot be started again. Tried, not read: a limit is a user's, a cgroup's or the kernel's."""
    copies: list = []
    try:
        for _ in range(ROOM):
            copies.append(os.dup(fd))
    except OSError as error:
        raise OSError(error.errno, f"fewer than {ROOM} more files can be open beside it") from error
    finally:
        for copy in copies:
            os.close(copy)
    go, tried, stack = threading.Event(), [], threading.stack_size(1 << 18)
    try:
        for _ in range(ROOM):
            thread = threading.Thread(target=go.wait, daemon=True)
            _quiet_start(thread)
            tried.append(thread)
    except (RuntimeError, MemoryError) as error:
        if not host_refused(error):
            raise
        raise OSError(errno.EAGAIN, f"fewer than {ROOM} more processes or threads can start beside it") from error
    finally:
        threading.stack_size(stack)
        go.set()
        for thread in tried:
            thread.join()


def builds_floor(ceiling: int) -> int:
    """UX-2670: the builds bst keeps its slots for; the rest start only on a token no running make takes."""
    return max(2, ceiling // 4)


class Pool:
    def __init__(self, spec: Optional[PoolSpec], optional: bool = False):
        self.spec, self.optional = spec, optional
        self.refused: Optional[BaseException] = None
        self.fifo: Optional[str] = None
        self._vault: Optional[int] = None
        self._proxies: dict = {}
        self._controller = self._broker = None
        self._teardown: Optional[PoolShutdown] = None  # one, so a re-entered stop runs only steps never begun
        self._stopped: Optional[PoolStopped] = None
        self._latches: list = []  # UX-2220: keepers' D pipes, closed with the pool's fds
        self._tickets: Optional[int] = None  # UX-2221: the withdraw-ticket FIFO's fd, and its path
        self.tickets_path: Optional[str] = None
        self._scarce: Optional[int] = None  # UX-2670: the fd of the byte that says memory binds, beside the tickets
        self._consent: Optional[int] = None  # UX-3182: the farm's own FIFO, beside the tickets too

    def __enter__(self) -> "Pool":
        try:
            self._open()
            if self.optional and self._vault is not None:
                _leave_room(self._vault)
        except BaseException as error:
            if not (self.optional and host_refused(error)):
                self._close(error)
                raise
            self.refuse(error)
        return self

    def refuse(self, error: BaseException) -> None:
        """Closed whole and off from here on; `refused` is `error`."""
        self._close(error)
        self.__init__(None)
        self.refused = error

    def __exit__(self, _kind, error, _trace) -> bool:
        early, began = None, []
        for _ in range(3):  # UX-1535: an interrupt before the guard is in place lets the close start again
            try:
                with _teardown_signals():  # no signal falls between the fds forgotten and the fds closed
                    began.append(True)
                    self._close(error)
                break
            except BaseException as raised:
                if began and early is not None and not isinstance(raised, KeyboardInterrupt):
                    raise early from raised  # the interrupt is the caller's, whatever the close raised
                if began:
                    raise
                early = early or raised
        if early is not None:
            raise early
        return False

    def _dir(self, name: str) -> str:
        return os.path.join(self.spec.scratch, name) if self.spec else ""

    def _open(self) -> None:
        if (spec := self.spec) is None:
            return
        self.fifo, self._vault, _tokens = open_jobserver(spec.width, spec.scratch, seed=spec.seed)
        ledger, brokered = spec.ledger_path, bool(spec.elements) and spec.plan is not None
        if spec.dynamic:  # UX-1523: the controller defers its audit only to a broker this pool starts
            paths = {**spec.controller_paths, "broker_owns_audit": brokered}
            if spec.patched:
                paths |= {"patched": True, "tickets": self._open_tickets(), "scarce": self._scarce}
                paths["lender"] = self._lend(spec, self._vault)
            self._controller = PoolController(self._vault, spec.width, spec.capacity, ledger, paths)
            self._controller.start()
        if not spec.elements or spec.plan is None:
            return
        _create(spec.elements, self._dir("proxies"), self._proxies)
        scratch = {**spec.broker_scratch, "proxies_dir": self._dir("proxies")}
        self._broker = Broker(self._vault, self._proxies, spec.plan, ledger_path=ledger, scratch=scratch)
        self._broker.start()

    def _open_tickets(self) -> int:
        self.tickets_path = os.path.join(tempfile.mkdtemp(prefix="bga-tickets-"), "tickets")  # never in the bind
        os.mkfifo(self.tickets_path, 0o600)
        self._tickets = os.open(self.tickets_path, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
        self._scarce = os.open(f"{self.tickets_path}.scarce", os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600)
        return self._tickets

    def _lend(self, spec: PoolSpec, vault: int) -> Optional[Lender]:
        if not spec.farm:
            return None
        os.mkfifo(f"{self.tickets_path}.farm", 0o600)  # outside the bind: a sandbox cannot consent
        self._consent = os.open(f"{self.tickets_path}.farm", os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
        return Lender((vault, self._consent), spec.farm, spec.width, spec.scratch, spec.ledger_path)

    def env(self) -> dict:
        return {
            "BST_TRACE_JOBSERVER": self.fifo,
            "BST_TRACE_PROXY_DIR": self._dir("proxies") if self._broker is not None else None,
            AUDITED_ENV: "1" if wrapper_audit_owned(self._controller, self._broker) else None,
            "BGA_BST_PATCH_FLOOR": str(builds_floor(self.spec.width)) if self.spec and self.spec.patched else None,
            "BGA_BST_PATCH_TICKETS": self.tickets_path if self._tickets is not None else None,
            "BGA_BST_PATCH_SCARCE": f"{self.tickets_path}.scarce" if self._scarce is not None else None,
            "BGA_BST_PATCH_FARM": f"{self.tickets_path}.farm" if self._consent is not None else None,
        }

    def hold_scheduler(self, fd: int) -> None:
        """UX-2220: a keeper's D pipe; its bst's refund waits for `D` on it and on every one before."""
        self._latches.append(fd)
        if self._controller is not None:
            self._controller.hold_scheduler(fd)

    def _shutdown(self) -> PoolShutdown:
        if self._teardown is None:
            self._teardown = PoolShutdown(self._controller, self._broker)
        return self._teardown

    def cut_short(self) -> None:
        """UX-2654: a signal ended the build: the final row may be short of tokens its clients still held."""
        for worker in (self._controller, self._broker):
            if worker is not None:
                worker.cut_short = True

    def stop(self) -> PoolStopped:
        try:
            self._shutdown().stop()
        finally:
            if self._stopped is None:  # UX-1537: an interrupted stop still leaves how the pool ended
                self._stopped = self._snapshot()
        return self._stopped

    @property
    def stopped(self) -> Optional[PoolStopped]:
        return self._stopped

    def _snapshot(self) -> PoolStopped:
        broker = self._broker
        counts = None
        if broker is not None:
            counts = BrokerCounts(
                broker.grants,
                broker.drains,
                len(broker.plan),
                broker.median_slack,
                broker.memory_withheld,
                broker.leaks,
                broker.tokens_refilled,
            )
        return PoolStopped(
            self._controller.stopped if self._controller is not None else None,
            counts,
        )

    def _close_fds(self) -> None:
        fds = [*self._proxies.values(), self._vault, *self._latches]
        fds += [fd for fd in (self._tickets, self._scarce, self._consent) if fd is not None]
        self._proxies, self._vault, self._latches = {}, None, []  # forgotten first
        self._tickets = self._scarce = self._consent = None
        self._shutdown().close(*fds)

    def _unlink(self) -> None:
        fifo, self.fifo = self.fifo, None
        tickets, self.tickets_path = self.tickets_path, None
        if tickets is not None:
            for remove, path in (
                (os.remove, tickets),
                (os.remove, f"{tickets}.scarce"),
                (os.remove, f"{tickets}.farm"),
                (os.rmdir, os.path.dirname(tickets)),
            ):
                if os.path.lexists(path):
                    remove(path)
        if fifo is not None:
            os.remove(fifo)

    def _close(self, error: Optional[BaseException]) -> None:
        failure = None
        for step in (self.stop, self._close_fds, self._unlink):
            try:
                step()
            except BaseException as raised:
                failure = failure or raised
        if failure is None:
            return
        if error is None:
            raise failure
        add_note = getattr(error, "add_note", None)  # pyright reads 3.9; every Python this runs on has it
        if add_note is not None:
            add_note(f"closing the jobserver pool also raised {failure!r}")
