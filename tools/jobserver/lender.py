r"""UX-3182: the lender. A compile that waits on a build farm lends its make token to the pool, and bga owns the loan.

It exists with `--jobserver-farm N` alone, and until the patch's one byte on `consent` says that bst's configuration has
both an execution-service and an action-cache-service it opens no socket and starts no thread. A client holds one
connection for one compile, a message a packet: `L<element>\t<invocation>` asks, `R` hands back and waits for one byte,
`F...` says the farm failed that compile, once. `a` is "heard", `n` is "no loan", with no descriptor left too. `T...` asks for a
seat instead (UX-3180), for a link's backend: no token goes with one, `g` or `n` comes at once, and it lasts as long as its
connection; `B` says that what the farm gave back was no good.

A loan is out from its `lent` row to its `returned`, `forgiven` or `owed` row. vault + held = pool + loans out + `extra` +
`gone`, under `lock` for this thread's moves, the controller's surplus and its final row.

A: an ask while a finished loan waits pays it; the new loan takes its token over and nothing passes through the pool.
B: `tick` forgives one waiting loan once so many ticks in a row found the vault empty and no loan was paid; how many follows
from the host's state and the `extra` out, and no state forbids it. It books `extra`, and the next token it finds unread with
no loan waiting is taken back. It unlocks clients that hold what they wait for.
C: a client that leaves with its loan out waits for nothing: the loan is `owed` and closed at once, its token `gone`. One
is taken for it only from a vault that holds more than the pool and every claim on it: never from a survivor.
"""

import contextlib
import errno
import os
import select
import socket
import threading
import time
from typing import Callable, Optional

from ._io import _append_row, _count_tokens, _error_text, _put_tokens, _quiet_start, _read_tokens, _thread_exits
from .fdlimit import room_for

SOCKET = "lend.sock"  # beside the pool's FIFO, in the directory a sandbox has; the shim and bst_farm.py look for it
POLL_MS = 100
MESSAGE_MAX = 4096
#: ticks with no loan paid before one is let go: the first, and each with an `extra` out, one more job than the pool's width
CALM_TICKS = (2, 16)
STRAINED_TICKS = 16  # doubled by each `extra` out, twice at most on an idle host with no memory to spare


class Loan:
    __slots__ = ("fd", "handed", "number", "who")

    def __init__(self, number: int, fd: int, who: dict):
        self.number, self.who = number, who
        self.fd: Optional[int] = fd  # None once its client left
        self.handed: Optional[float] = None  # when it was handed back, or its client left


class Lender:
    """`farm` tokens of its own; `width` only sizes how many connections it keeps. `fds`: the vault, and the consent."""

    def __init__(self, fds: tuple, farm: int, width: int, directory: str, ledger_path: Optional[str]):
        (self.vault, self.consent), self.ledger_path = fds, ledger_path
        self.farm, self.width, self.directory = farm, width, directory
        self.lock = threading.RLock()
        self.thread: Optional[threading.Thread] = None
        self.extra = 0
        self.gone = 0  # tokens lent to clients that left: perhaps with a make that was killed, perhaps in another
        self.unread: Optional[str] = None  # why the books cannot be trusted
        self.failed = False
        self.stopping = threading.Event()  # the controller's own, once it has one
        self._out: dict[int, Loan] = {}  # by number
        self._back: list[Loan] = []  # whose clients wait for a token, the oldest first
        self._want: list[tuple[int, dict, float]] = []
        self._by_fd: dict[int, Loan] = {}
        self._conns: dict[int, socket.socket] = {}
        self._seats: dict[int, tuple[dict, float]] = {}  # by connection: whose, and since when
        self._faulted: set[int] = set()  # the connections that said `F`: a row each, and no more
        self._server: Optional[socket.socket] = None
        self._reserve: Optional[int] = None  # a descriptor to give up, so an ask can be refused with none left
        self._made = self._unpaid = self.room = 0

    @property
    def live(self) -> bool:
        """Whether the farm was consented to."""
        return self.thread is not None or self.failed

    def beyond(self) -> int:
        """The tokens in the pool past the controller's own count. Under `lock`."""
        return len(self._out) + self.extra + self.gone

    def counts(self) -> dict:
        return {"loans": len(self._out), "extra": self.extra, "gone": self.gone}

    # The controller's side

    def tick(self, busy_cores: Optional[float], sizes: tuple[int, int], scarce: Callable[[], bool]) -> None:
        """`sizes`: the host's cores, and the pool. `scarce`: whether memory has no room for one more job; asked only where
        a loan has waited long enough on a calm host."""
        capacity, pool = sizes
        if not self.live:
            if self._consented():
                self._start()
            return
        if self.failed:
            return
        with self.lock:
            unread = _count_tokens(self.vault)
            if self.extra and unread and not self._back and _read_tokens(self.vault, 1):
                self.extra -= 1
            self._collect(pool)
            if self._back and unread == 0:
                self._unpaid += 1
                works = max(1, min(capacity - 1, pool))  # as many busy cores as when the pool's own jobs run
                idle = busy_cores is not None and busy_cores < works  # so nothing here will pay
                strained = STRAINED_TICKS << (min(self.extra, 2) if idle else self.extra)
                calm = idle and self._unpaid >= CALM_TICKS[self.extra > 0]
                if self._unpaid >= strained or (calm and not scarce()):
                    self.extra += 1
                    self._finish(self._back[0], {"event": "forgiven"})

    def _collect(self, pool: int) -> None:
        """Tokens of the gone, where the vault alone proves they live on. Under `lock`."""
        over = (_count_tokens(self.vault) or 0) - pool - len(self._out) - self.extra
        if self.gone and over > 0:
            self.gone -= len(_read_tokens(self.vault, min(over, self.gone)))

    def ended(self, timeout: float) -> bool:
        """Whether its thread is over within `timeout` of `stopping`'s set: it lends no more."""
        if self.thread is None:
            return True
        self.thread.join(timeout)
        return not self.thread.is_alive()

    def settle(self, pool: int) -> None:
        """At the pool's stop, every client gone: what the vault holds past `pool` pays the loans still out, `extra`, `gone`."""
        if self.failed:
            return
        with self.lock:
            over = max((_count_tokens(self.vault) or 0) - pool, 0)
            got = len(_read_tokens(self.vault, min(over, self.beyond()))) if over else 0
            for loan in list(self._out.values())[:got]:
                self._finish(loan)
                got -= 1
            taken = min(got, self.extra)
            self.extra, self.gone = self.extra - taken, self.gone - (got - taken)

    # The thread

    def _consented(self) -> bool:
        try:
            return bool(os.read(self.consent, 1))
        except OSError:
            return False

    def _start(self) -> None:
        self.room = room_for(self.farm + 2 * self.width + 64)
        server = None
        try:
            server = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            self._reserve = os.open(self.directory, os.O_PATH | os.O_CLOEXEC)
            server.setblocking(False)
            server.bind(f"/proc/self/fd/{self._reserve}/{SOCKET}.new")  # a unix path stops at 107 bytes
            server.listen(self.room + 1)
            os.replace(self._path(".new"), self._path())  # who sees it can connect
        except OSError as error:
            if server is not None:
                server.close()
            with contextlib.suppress(OSError):
                os.unlink(self._path(".new"))
            self._release()
            self._fail(error)
            return
        self._server = server
        self.thread = threading.Thread(target=self._run, args=(server,), daemon=True, name="bga-lender")
        try:
            _quiet_start(self.thread)
        except (RuntimeError, MemoryError) as error:  # UX-3779: a client that connects would wait for ever
            self.thread = None
            self._hang_up()
            self._fail(error)

    def _fail(self, error: BaseException) -> None:
        self.failed = True
        self.unread = f"the lender failed ({_error_text(error)}): {len(self._out)} loan(s) were out"
        row = {"event": "error", "loop": "lender", "error": _error_text(error), "t": time.time()}
        _append_row(self.ledger_path, row)

    def _run(self, server: socket.socket) -> None:
        try:
            self._serve(server)
        except BaseException as error:
            with self.lock:
                self._fail(error)
        finally:
            with self.lock:
                self._hang_up()
            _thread_exits()

    def _hang_up(self) -> None:
        """Every client reads end of file and goes on; its loan stays out until `settle`."""
        for conn in [*self._conns.values(), *([self._server] if self._server else [])]:
            with contextlib.suppress(OSError):
                conn.close()
        self._release()
        self._conns, self._by_fd, self._want, self._server, self._seats = {}, {}, [], None, {}
        for loan in self._out.values():
            loan.fd = None
        with contextlib.suppress(OSError):
            os.unlink(self._path())

    def _path(self, more: str = "") -> str:
        return os.path.join(self.directory, SOCKET + more)

    def _release(self) -> None:
        if self._reserve is not None:
            os.close(self._reserve)
            self._reserve = None

    def _serve(self, server: socket.socket) -> None:
        poller = select.poll()  # not select: a descriptor may be past 1,023
        watched = False
        poller.register(server, select.POLLIN)
        while not self.stopping.is_set():
            if watched != bool(self._back):
                watched = bool(self._back)
                poller.register(self.vault, select.POLLIN) if watched else poller.unregister(self.vault)
            ready = poller.poll(POLL_MS)
            with self.lock:
                for fd, _ in ready:
                    if fd == server.fileno():
                        self._accept(server, poller)
                    elif fd != self.vault:
                        self._hear(fd, poller)
                self._grant()
                self._pay()

    def _accept(self, server: socket.socket, poller) -> None:
        try:
            conn, _ = server.accept()
        except BlockingIOError:
            return
        except OSError as error:
            self._refuse(server, error)
            return
        conn.setblocking(False)
        if len(self._conns) >= self.room:
            self._say(conn, b"n")
            conn.close()
            return
        self._conns[conn.fileno()] = conn
        self._say(conn, b"a")  # a client that reads none gives its loan up rather than wait for ever
        poller.register(conn, select.POLLIN)

    def _refuse(self, server: socket.socket, error: OSError) -> None:
        """No descriptor for a client that waits: the reserve is its, for the one byte that says no."""
        if error.errno in (errno.EMFILE, errno.ENFILE):
            self._release()
            with contextlib.suppress(OSError):
                conn, _ = server.accept()
                self._say(conn, b"n")
                conn.close()
            with contextlib.suppress(OSError):
                self._reserve = os.open(self.directory, os.O_PATH | os.O_CLOEXEC)
        if self._reserve is None or error.errno not in (errno.EMFILE, errno.ENFILE):
            self.stopping.wait(POLL_MS / 1000)  # nothing to give up: a tick rather than a spin

    def _hear(self, fd: int, poller) -> None:
        """One message of one client; any error on its connection ends that connection alone."""
        try:
            said = self._conns[fd].recv(MESSAGE_MAX)
        except BlockingIOError:
            return
        except OSError:
            said = b""
        loan = self._by_fd.get(fd)
        if not said:
            poller.unregister(fd)
            self._ended(fd, loan)
        elif said[:1] in (b"T", b"B"):
            self._seat(fd, said)
        elif said[:1] == b"L" and loan is None and all(ask[0] != fd for ask in self._want):
            self._want.append((fd, _who(said), time.monotonic()))
        elif said[:1] == b"F" and fd not in self._faulted:
            self._faulted.add(fd)
            _append_row(self.ledger_path, {"event": "farm_fault", **_who(said), "t": time.time()})
        elif said[:1] == b"R":
            if loan is None:
                self._want = [ask for ask in self._want if ask[0] != fd]
                self._answer(fd, b"r")
            elif loan.handed is None:
                loan.handed = time.monotonic()
                self._back.append(loan)

    def _away(self) -> int:
        """What is out of the farm's N: the loans whose compile is not back, and the seats."""
        return len(self._out) - len(self._back) + len(self._seats)

    def _seat(self, fd: int, said: bytes) -> None:
        """A compile that waits for the farm goes first: it holds a job's slot, and the link has others to start here."""
        if said[:1] == b"B":
            if fd in self._seats:
                self._seats[fd][0]["bad"] = True
            return
        who = _who(said)
        free = not self._want and fd not in self._seats and fd not in self._by_fd and self._away() < self.farm
        row = {"event": "seat", "out": len(self._out) + len(self._seats) + 1, **who, "t": time.time()}
        if free and _append_row(self.ledger_path, row):
            self._seats[fd] = (who, time.monotonic())
            self._answer(fd, b"g")
        else:
            self._answer(fd, b"n")

    def _ended(self, fd: int, loan: Optional[Loan]) -> None:
        self._conns.pop(fd).close()
        self._faulted.discard(fd)
        self._want = [ask for ask in self._want if ask[0] != fd]
        if loan is not None:
            self._left(loan)
        if fd in self._seats:
            who, since = self._seats.pop(fd)
            row = {"event": "seat_end", "out": len(self._out) + len(self._seats), **who}
            _append_row(self.ledger_path, row | {"away_s": round(time.monotonic() - since, 3), "t": time.time()})

    def _left(self, loan: Loan) -> None:
        """A client left with its loan out: closed at once, and nobody pays for it."""
        self._by_fd.pop(loan.fd or 0, None)
        loan.fd, self.gone = None, self.gone + 1
        self._finish(loan, {"event": "owed"})

    def _grant(self) -> None:
        while self._want and self._away() < self.farm:
            fd, who, asked = self._want.pop(0)
            if self._hung_up(fd):
                continue  # `_hear` closes it
            loan = Loan(self._made + 1, fd, who)
            row = {"event": "lent", "loan": loan.number, "out": len(self._out) + len(self._seats) + 1, **who}
            row["queued_s"] = round(time.monotonic() - asked, 3)
            if not _append_row(self.ledger_path, row | {"t": time.time()}):
                self._answer(fd, b"n")  # no row, no loan
                continue
            self._made += 1
            self._out[loan.number] = self._by_fd[fd] = loan
            if self._back:
                self._finish(self._back[0], paid_by=loan.number)
            elif _put_tokens(self.vault, 1).unsent:
                self._finish(loan, refused=True)

    def _hung_up(self, fd: int) -> bool:
        poller = select.poll()
        if fd in self._conns:
            poller.register(fd, 0)
        return bool(poller.poll(0))

    def _pay(self) -> None:
        while self._back and _read_tokens(self.vault, 1):
            self._finish(self._back[0])

    def _finish(self, loan: Loan, row=None, **more) -> None:
        """The loan's last row, then its client's answer."""
        del self._out[loan.number]
        row = (row or {"event": "returned"}) | {"loan": loan.number, "out": len(self._out), **more}
        paid = loan in self._back and row["event"] != "owed"
        self._back = [waits for waits in self._back if waits is not loan]
        if paid or not self._back:
            self._unpaid = 0
        if loan.handed is not None:
            row["waited_s"] = round(time.monotonic() - loan.handed, 3)
        if not _append_row(self.ledger_path, row | {"t": time.time()}):
            self.unread = "the ledger refused a loan's last row"
        if loan.fd is not None:
            self._by_fd.pop(loan.fd, None)
            self._answer(loan.fd, b"r")

    def _answer(self, fd: int, byte: bytes) -> None:
        if fd in self._conns:
            self._say(self._conns[fd], byte)

    @staticmethod
    def _say(conn: socket.socket, byte: bytes) -> None:
        with contextlib.suppress(OSError):  # it left as it was answered; its close is read next
            conn.send(byte, socket.MSG_NOSIGNAL)


def _who(said: bytes) -> dict:
    """The element and the invocation a sandbox says it is: cut, and only ever a row's text."""
    element, _, inv = said[1:].decode("utf-8", "replace").partition("\t")
    return {"element": element[:512], "inv": inv[:64]}
