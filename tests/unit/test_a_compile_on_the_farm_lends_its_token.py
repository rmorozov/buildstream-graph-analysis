"""UX-3182: a compile that waits on a build farm lends its make token, and bga's lender owns the loan.

`bga-token lend` around a stand-in recc, over a real `Pool`, its controller and the lender's socket. The books at the
end are the assertion: vault + held = pool + loans out + extra, and every loan closed.
"""

import contextlib
import errno
import json
import os
import pathlib
import select
import signal
import socket
import subprocess
import sys
import threading
import time
import types

import pytest

from tests import token_fault
from tools.jobserver import Pool, PoolSpec, _io, controller, fdlimit, lender

REPO = pathlib.Path(__file__).resolve().parents[2]
WRAPPER = REPO / "tools" / "jobserver" / "client" / "farm" / "recc"
RECC = """#!{python} -SE
import os, signal, sys, time
def lends(end):  # its client is connected, so an ask is on its way, however loaded the host is
    fds = f"/proc/{{os.getppid()}}/fd/"
    while time.monotonic() < end:
        for fd in os.listdir(fds):
            try:
                if int(fd) > 2 and os.readlink(fds + fd).startswith("socket:"):
                    return
            except OSError:
                pass
        time.sleep(0.01)
def say(what):
    with open({log!r}, "a") as log:
        log.write(f"{{what}} {{os.getpid()}} {{time.monotonic()}}\\n")
if os.environ.get("ON_TERM"):
    signal.signal(signal.SIGTERM, lambda *_: (say("told"), os.environ["ON_TERM"] == "stay" or os._exit(130)))
say("start")
flags = os.environ.get("MAKEFLAGS", "")
if os.environ.get("RECC_USE_JOBSERVER") and "fifo:" in flags and "NO_EXECUTE" not in os.environ:
    path = flags.rpartition("fifo:")[2]
    r, w = os.open(path, os.O_RDONLY), os.open(path, os.O_WRONLY)  # as buildboxcommon_jobserver.cpp opens it
    os.write(w, b"+")
    if os.environ.get("FARM_S", "0") != "0":
        lends(time.monotonic() + 20)
        time.sleep(float(os.environ["FARM_S"]))
    os.read(r, 1)
say("end fallback=" + repr(os.environ.get("RECC_FALLBACK_TO_LOCAL")))
if os.environ.get("DIE"):
    os.kill(os.getpid(), int(os.environ["DIE"]))
sys.exit(int(os.environ.get("CODE", "0")))
"""
CC = """#!/bin/sh
echo "cc $$ $MAKEFLAGS" >>{log}
exit "${{CC_CODE:-0}}"
"""


@pytest.fixture(scope="module")
def token():
    helper = token_fault.build_helper()
    if helper is None:
        pytest.fail("this tree's token.c did not build")
    return helper


def until(what, seconds=30.0):
    end = time.monotonic() + seconds
    while not (got := what()) and time.monotonic() < end:
        time.sleep(0.01)
    return got


class Rig:
    """A pool of 4 (3 unread), a lender, and the stand-ins; `busy` is what the controller reads of the host."""

    def __init__(self, tmp, token, farm=24, consent=True, busy=None):
        self.tmp, self.token, self.log, self.ledger = tmp, token, tmp / "log", str(tmp / "ledger.jsonl")
        self.log.touch()
        self.busy, self.clients = busy, []
        for name, text in (("recc", RECC), ("cc", CC)):
            (tmp / "bin").mkdir(exist_ok=True)
            (tmp / "bin" / name).write_text(text.format(python=sys.executable, log=str(self.log)))
            (tmp / "bin" / name).chmod(0o755)
        spec = PoolSpec(4, str(tmp), capacity=4, ledger_path=self.ledger, patched=True, farm=farm)
        self.pool = Pool(spec)
        self.pool.__enter__()
        self.controller = self.pool._controller
        self.controller._sample_busy_cores = lambda: self.busy
        self.lender, self.vault = self.controller.lender, self.pool._vault
        self.socket = str(tmp / lender.SOCKET)
        if consent:
            with open(self.pool.env()["BGA_BST_PATCH_FARM"], "wb", buffering=0) as handle:
                handle.write(b"F")
            assert until(lambda: os.path.exists(self.socket)), "the lender never listened"

    def env(self, **more):
        env = {name: value for name, value in os.environ.items() if not name.startswith(("RECC_", "BGA_", "BST_"))}
        env |= {"PATH": f"{self.tmp}/bin:{env['PATH']}", "MAKEFLAGS": f"-j4 --jobserver-auth=fifo:{self.pool.fifo}"}
        env |= {"BGA_LEND": self.socket, "BGA_TOKEN": self.token, "BST_TRACE_ELEMENT": "a.bst", "HOME": str(self.tmp)}
        return {name: value for name, value in (env | more).items() if value is not None}

    def start(self, *argv, **env):
        argv = argv or (self.token, "lend", "--", f"{self.tmp}/bin/recc", f"{self.tmp}/bin/cc", "-c", "x.c")
        self.clients.append(subprocess.Popen(argv, env=self.env(**env), cwd=self.tmp, start_new_session=True))
        return self.clients[-1]

    def rows(self, *events):
        return [row for row in _rows(self.ledger) if row.get("event") in events]

    def said(self, what):
        return [line.split() for line in self.log.read_text().splitlines() if line.startswith(what)]

    def unread(self):
        return _io._count_tokens(self.vault)

    def take(self, n):
        got = []  # a loan's row is there before its token
        assert until(lambda: got.extend(_io._read_tokens(self.vault, n - len(got))) or len(got) == n), got

    def give(self, n):
        assert _io._put_tokens(self.vault, n).landed == n

    def lent(self, n=1):
        assert until(lambda: len(self.rows("lent")) >= n), self.rows("lent")

    def stop(self):
        for client in self.clients:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(client.pid, signal.SIGKILL)
            client.wait()
        self.pool.stop()
        self.pool.__exit__(None, None, None)
        return self.rows("final")[-1]


def _rows(path):
    with open(path) as handle:
        return [json.loads(line) for line in handle if line.strip()]


@pytest.fixture
def rig(tmp_path, token, monkeypatch):
    monkeypatch.setattr(controller, "JOBSERVER_POOL_INTERVAL_S", 0.05)
    made = []

    def make(**kwargs):
        if "busy" not in kwargs:  # a test that names no load is not about letting go, however long a loan waits in it
            monkeypatch.setattr(lender, "CALM_TICKS", (10**9,) * 2)
            monkeypatch.setattr(lender, "STRAINED_TICKS", 10**9)
        made.append(Rig(tmp_path, token, **kwargs))
        return made[-1]

    yield make
    for one in made:
        if one.pool.stopped is None:
            one.stop()


def balanced(final):
    got = {key: final.get(key) for key in ("balanced", "pool", "vault", "loans", "extra", "gone", "surplus")}
    want = {"balanced": True, "pool": 3, "vault": 3, "loans": 0, "extra": 0, "gone": 0, "surplus": 0}
    assert got == want, final
    return True


@pytest.mark.parametrize("fallback", ["", "1"])
@pytest.mark.parametrize("code", [0, 1, 101, 102, 130])
def test_a_compile_ends_as_recc_did_and_its_loan_is_closed(rig, code, fallback):
    r = rig()
    here = code in (101, 102) and fallback
    client = r.start(CODE=str(code), CC_CODE="7", FARM_S="0.05", RECC_FALLBACK_TO_LOCAL=fallback)
    assert client.wait(30) == (7 if here else code)
    assert len(r.rows("lent")) == len(r.rows("returned")) == 1
    assert "fallback=''" in r.said("end")[0] or not fallback, "recc's own is off"
    assert bool(r.said("cc")) is bool(here), "it compiles here only where the project sets the fallback"
    if here:
        assert r.pool.fifo in " ".join(r.said("cc")[0]), "with the pool's MAKEFLAGS, not the private one"
    assert bool(r.rows("farm_fault")) is (code in (101, 102) and not fallback)
    assert balanced(r.stop())


def test_the_row_is_in_the_ledger_before_the_token_is_in_the_pool(rig, monkeypatch):
    r, seen, put = rig(), [], lender._put_tokens
    monkeypatch.setattr(lender, "_put_tokens", lambda *a: (seen.append(len(r.rows("lent"))), put(*a))[1])
    assert r.start(FARM_S="0.05").wait(30) == 0
    assert seen[:1] == [1], "a token no row names"
    assert balanced(r.stop())


def test_a_ledger_that_refuses_the_row_lends_nothing(rig, monkeypatch):
    r, append = rig(), lender._append_row
    monkeypatch.setattr(lender, "_append_row", lambda path, row: row.get("event") != "lent" and append(path, row))
    put = []
    monkeypatch.setattr(lender, "_put_tokens", lambda *a: put.append(a))
    assert r.start(FARM_S="0.05").wait(30) == 0
    assert not put, "a token no row names"
    assert (r.unread(), r.lender.counts()) == (3, {"loans": 0, "extra": 0, "gone": 0})


def test_a_finished_compile_starts_nothing_until_the_token_is_back(rig):
    r = rig()
    client = r.start(FARM_S="0.1")
    r.lent()
    r.take(4)  # the pool's three and the lent one: other jobs run on them
    assert until(lambda: r.said("end"))
    assert until(lambda: r.lender._back)
    time.sleep(0.1)
    assert client.poll() is None, "answered before the token was taken back"
    r.give(1)
    assert client.wait(30) == 0
    assert r.unread() == 0
    r.give(3)
    assert balanced(r.stop())


@pytest.mark.parametrize("sig", [signal.SIGKILL, signal.SIGTERM])
@pytest.mark.parametrize("step", ["queued", "lent", "waiting"])
def test_a_client_that_is_ended_owes_its_token(rig, step, sig):
    r = rig(farm=1)
    if step == "queued":  # its ask waits for the one farm token
        r.start(FARM_S="60")
        r.lent()
    client = r.start(FARM_S="0.1" if step == "waiting" else "60")
    if step == "queued":
        assert until(lambda: len(r.lender._want) == 1)
    else:
        r.lent()
    if step == "waiting":
        r.take(4)
        assert until(lambda: len(r.lender._back) == 1)
    recc = int(r.said("start")[-1][1])
    client.send_signal(sig)
    assert client.wait(30) == -sig, "a signalled client waits for nothing"
    assert until(lambda: _gone(recc)), "recc outlives its client"
    if step == "waiting":
        assert until(lambda: r.lender.gone)
        r.give(4)
    if step != "queued":
        assert until(lambda: r.rows("owed")) and not r.rows("returned")
        assert until(lambda: not r.lender.gone), "the vault holds one too many: it is taken"
    assert balanced(r.stop())


def _gone(pid):
    try:
        with open(f"/proc/{pid}/stat") as handle:
            return handle.read().rpartition(")")[2].split()[0] == "Z"
    except OSError:
        return True


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT, signal.SIGHUP])
def test_a_signal_reaches_recc_and_the_client_ends_as_recc_does(rig, sig):
    """recc's own handler cancels its call on the farm and exits 130."""
    r = rig()
    before = signal.signal(sig, signal.SIG_DFL)  # a shell's background job ignores INT, and so would the client
    client = r.start(FARM_S="60", ON_TERM="130")
    signal.signal(sig, before)
    r.lent()
    client.send_signal(sig)
    assert client.wait(30) == (130 if sig == signal.SIGTERM else -sig)
    assert bool(r.said("told")) is (sig == signal.SIGTERM)
    assert until(lambda: r.rows("owed"))
    assert balanced(r.stop())


def test_a_recc_that_does_not_end_on_a_signal_is_ended(rig):
    r = rig()
    client = r.start(FARM_S="60", ON_TERM="stay")
    r.lent()
    client.send_signal(signal.SIGTERM)
    assert client.wait(30) == -signal.SIGTERM and r.said("told")
    assert until(lambda: _gone(int(r.said("start")[0][1])))
    assert balanced(r.stop())


@pytest.mark.parametrize("sig", [signal.SIGKILL, signal.SIGTERM])
def test_a_recc_that_dies_of_a_signal_ends_its_client_by_it(rig, sig):
    r = rig()
    assert r.start(FARM_S="0.05", DIE=str(int(sig))).wait(30) == -sig
    assert len(r.rows("returned")) == 1 and not r.rows("farm_fault")
    assert balanced(r.stop())


@pytest.mark.parametrize("sig", [signal.SIGKILL, signal.SIGTERM])
def test_a_killed_makes_loans_do_not_stop_the_other_make(rig, sig):
    """Attack 16: the dead make's tokens are lost, its clients' loans are owed, and the other make still ends."""
    r = rig(busy=0.0)
    client = f"{r.token} lend -- {r.tmp}/bin/recc {r.tmp}/bin/cc -c x.c"
    names = " ".join(f"u{i}" for i in range(12))
    (r.tmp / "Makefile").write_text(f"all: {names}\n{names}:\n\t@{client}\n")
    fd = os.open(r.pool.fifo, os.O_RDWR)
    try:
        flags = {"MAKEFLAGS": f" -j --jobserver-auth={fd},{fd}", "FARM_S": "0.2"}
        makes = []
        for _ in range(2):
            makes.append(
                subprocess.Popen(["make"], env=r.env(**flags), cwd=r.tmp, pass_fds=[fd], start_new_session=True)
            )
        r.clients += makes
        r.lent(6)
        os.killpg(makes[0].pid, sig)
        assert makes[1].wait(30) == 0
    finally:
        os.close(fd)
    final = r.stop()
    assert not final["surplus"], final
    lost = final["pool"] + final["loans"] + final["extra"] + final["gone"] - final["vault"]
    assert 0 <= lost <= 12, "what the dead make held, and no more"


def test_a_recc_that_takes_its_byte_back_at_once_hangs_nobody(rig):
    r = rig()
    for _ in range(3):
        clients = [r.start(FARM_S="0") for _ in range(8)]
        assert [client.wait(30) for client in clients] == [0] * 8
    assert balanced(r.stop())


def test_a_loan_that_starts_pays_the_one_that_waits(rig):
    r = rig()
    first = r.start(FARM_S="0.1")
    r.lent()
    r.take(4)
    assert until(lambda: r.lender._back)
    second = r.start(FARM_S="60")
    assert first.wait(30) == 0, "a finished compile waited beside a loan that started"
    assert second.poll() is None and r.unread() == 0, "nothing passes through the pool"
    [paid] = r.rows("returned")
    assert (paid["loan"], paid["paid_by"]) == (1, 2)
    second.terminate()
    r.give(4)
    assert until(lambda: r.rows("owed"))
    assert balanced(r.stop())


def _bench(tmp_path, tokens=0, farm=24):
    """A lender with no thread, over a vault of `tokens`; each step is called by hand."""
    os.mkfifo(tmp_path / "vault")
    vault = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(vault, b"+" * tokens)
    one = lender.Lender((vault, -1), farm, 4, str(tmp_path), str(tmp_path / "ledger"))
    (tmp_path / "ledger").touch()
    one.thread = threading.current_thread()
    return one


def _asks(one, said=b"L\t"):
    """A client's end of a connection that has asked."""
    here, there = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    there.settimeout(30)
    here.setblocking(False)
    one._conns[here.fileno()] = here
    there.send(said)
    one._hear(here.fileno(), None)
    return there


def _loan(one, number, fd):
    one._out[number] = one._by_fd[fd] = lender.Loan(number, fd, {})
    return one._out[number]


def _hand_back(one, loan):
    here, there = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    there.settimeout(30)
    here.setblocking(False)
    there.send(b"R")
    one._by_fd[here.fileno()], loan.fd, one._conns[here.fileno()] = loan, here.fileno(), here
    one._hear(here.fileno(), None)
    return there


def _paid(tmp_path):
    return [row["loan"] for row in _rows(tmp_path / "ledger") if row["event"] == "returned"]


def test_who_waits_first_is_paid_first(tmp_path):
    one = _bench(tmp_path)
    kept = [_hand_back(one, _loan(one, number, -number)) for number in (1, 2, 3)]
    one._want = [(-9, {}, 0.0)]
    one._grant()  # a loan that starts pays the oldest
    os.write(one.vault, b"++")
    one._pay()
    assert _paid(tmp_path) == [1, 2, 3], [there.recv(1) for there in kept]


@pytest.mark.parametrize("handed", [True, False])
def test_a_client_that_left_waits_for_nothing(tmp_path, handed):
    one = _bench(tmp_path)
    dead = _loan(one, 1, -1)
    if handed:
        _hand_back(one, dead)
    one._left(dead)
    kept = _hand_back(one, _loan(one, 2, -2))
    assert (one._back[0].number, one.counts()) == (2, {"loans": 1, "extra": 0, "gone": 1})
    os.write(one.vault, b"+")
    one._pay()
    assert _paid(tmp_path) == [2] and kept.recv(1) == b"r"
    assert [row["event"] for row in _rows(tmp_path / "ledger")] == ["owed", "returned"]


#: what the host reads: busy cores, its cores, no memory; and the ticks until each of four clients is let go
CALM, SCARCE, STRAINED = [2, 16, 16, 16], [16, 32, 64, 64], [16, 32, 64, 128]
STATES = {
    "calm": (0.0, 4, False, CALM),
    "calm, one core": (0.5, 1, False, CALM),
    "scarce": (0.0, 4, True, SCARCE),
    "scarce and busy": (3.0, 4, True, STRAINED),
    "busy": (3.0, 4, False, STRAINED),
    "busy, a pool of 3 on 64 cores": (3.0, 64, False, STRAINED),
    "calm, a pool of 3 on 64 cores": (2.9, 64, False, CALM),
    "busy, one core": (1.0, 1, False, STRAINED),
    "unread": (None, 4, False, STRAINED),
}


@pytest.mark.parametrize("state", STATES)
def test_each_client_let_go_takes_longer_and_never_for_ever(tmp_path, state):
    """No reading of the host forbids it: what it would forbid is the end of a stuck build. A wait that stops doubling adds
    a job every so many seconds for as long as local compiles hold the tokens (120 at once, not 11, in an hour)."""
    busy, cores, scarce, waits = STATES[state]
    one = _bench(tmp_path)
    kept = [_hand_back(one, _loan(one, number, -number)) for number in (1, 2, 3, 4)]
    one.gone, ticks = 12, []  # what the dead took with them lengthens nothing
    for tick in range(1, 400):
        one.tick(busy, (cores, 3), lambda: scarce)
        if one.extra > len(ticks):
            ticks.append(tick - sum(ticks))
    assert ticks == waits and len(kept) == 4


@pytest.mark.parametrize("how", ["vault", "ask", "left", "unread", "all left"])
def test_the_count_is_of_ticks_with_no_loan_paid(tmp_path, how):
    one = _bench(tmp_path)
    kept = [_hand_back(one, _loan(one, number, -number)) for number in (1, 2, 3)]

    def ticks(n):
        for _ in range(n):
            one.tick(None, (4, 3), lambda: False)

    ticks(15)
    if how == "vault":
        os.write(one.vault, b"+")
        one._pay()
    elif how == "ask":
        one._want = [(-9, {}, 0.0)]
        one._grant()
    elif how == "left":
        one._left(one._back[0])
    elif how == "unread":  # the lender is about to pay with it
        os.write(one.vault, b"+")
        ticks(50)
        assert not one.extra
        assert _io._read_tokens(one.vault, 1)
    else:
        for loan in list(one._back):
            one._left(loan)
        ticks(1)
        kept.append(_hand_back(one, _loan(one, 4, -4)))
    ticks(1)
    assert one.extra == (1 if how in ("left", "unread") else 0)
    ticks(15)
    assert one.extra == 1, "sixteen from the last one paid"


def test_an_ask_whose_client_has_left_gets_no_loan(tmp_path):
    """It would take the token over from one who waits, and lose it."""
    one = _bench(tmp_path)
    kept, gone = _hand_back(one, _loan(one, 1, -1)), _asks(one)
    gone.close()
    one._grant()
    assert (len(one._out), one._want) == (1, []) and not _paid(tmp_path)
    after = _asks(one)
    one._grant()
    assert _paid(tmp_path) == [1] and kept.recv(1) == b"r" and after


def test_a_token_the_vault_refuses_closes_its_loan(tmp_path, monkeypatch):
    one = _bench(tmp_path)
    monkeypatch.setattr(lender, "_put_tokens", lambda *_: types.SimpleNamespace(unsent=1))
    asks = _asks(one)
    one._grant()
    assert one.counts() == {"loans": 0, "extra": 0, "gone": 0} and asks.recv(1) == b"r"
    assert [(row["event"], row.get("refused")) for row in _rows(tmp_path / "ledger")] == [
        ("lent", None),
        ("returned", True),
    ]


@pytest.mark.parametrize("before", [(None, False), (4.0, False), (0.0, True)])
def test_a_change_of_the_hosts_state_never_restarts_the_count(tmp_path, before):
    one, (busy, scarce) = _bench(tmp_path), before
    kept = _hand_back(one, _loan(one, 1, -1))
    for _ in range(9):
        one.tick(busy, (4, 3), lambda: scarce)
    assert not one.extra
    one.tick(0.0, (4, 3), lambda: False)
    assert one.extra == 1 and kept.recv(1) == b"r"


@pytest.mark.parametrize(
    ("unread", "out", "extra", "left"),
    [(1, 0, 0, 1), (3, 0, 0, 3), (4, 1, 0, 4), (5, 0, 0, 3), (6, 1, 0, 4), (12, 0, 0, 7)],
)
def test_the_tokens_of_the_gone_are_taken_from_a_surplus_alone(tmp_path, unread, out, extra, left):
    """A token taken from a vault that has not shown one too many is a survivor's."""
    one = _bench(tmp_path, tokens=unread)
    one.gone = 5
    for number in range(out):
        _loan(one, number + 1, -number - 1)
    one.tick(0.0, (4, 3), lambda: False)
    assert (_io._count_tokens(one.vault), one.gone) == (left, 5 - unread + left)


def test_the_stop_takes_no_more_than_the_surplus(tmp_path):
    one = _bench(tmp_path, tokens=6)
    _loan(one, 1, -1)
    one.extra, one.gone = 1, 3
    one.settle(3)
    assert (_io._count_tokens(one.vault), one.counts()) == (3, {"loans": 0, "extra": 0, "gone": 2})


def test_a_token_too_many_is_not_taken_from_one_who_waits(tmp_path):
    one = _bench(tmp_path, tokens=1)
    one.extra = 1
    kept = _hand_back(one, _loan(one, 1, -1))
    one.tick(0.0, (4, 3), lambda: False)
    assert one.extra == 1
    one._pay()
    assert kept.recv(1) == b"r"
    os.write(one.vault, b"+")
    one.tick(0.0, (4, 3), lambda: False)
    assert one.extra == 0


def test_an_ask_that_is_handed_back_is_no_ask(rig):
    r = rig(farm=1)
    first = r.start(FARM_S="0.3")
    r.lent()
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as asks:
        asks.settimeout(30)
        asks.connect(r.socket)
        asks.send(b"La.bst\t")
        assert asks.recv(1) == b"a" and until(lambda: r.lender._want)
        asks.send(b"R")
        assert asks.recv(1) == b"r"
        assert first.wait(30) == 0 and until(lambda: not r.lender._out)
        time.sleep(0.3)
        assert len(r.rows("lent")) == 1, "a loan for a compile that is over"
    assert balanced(r.stop())


@pytest.mark.parametrize("code", [errno.EMFILE, errno.ENFILE])
def test_a_client_no_descriptor_is_left_for_is_told_so(tmp_path, code):
    one = _bench(tmp_path)
    here, there = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    there.settimeout(30)
    one._reserve = os.open(tmp_path, os.O_PATH)

    class Server:
        def accept(self):
            if one._reserve is not None:
                raise OSError(code, os.strerror(code))
            return here, None

    began = time.monotonic()
    one._accept(Server(), None)
    assert there.recv(1) == b"n" and there.recv(1) == b""
    assert one._reserve is not None and not one._conns, "the next one is told too"
    assert time.monotonic() - began < lender.POLL_MS / 1000


def test_a_client_nobody_hears_does_not_wait_for_ever(rig):
    r = rig(consent=False)
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as deaf:
        deaf.bind(str(r.tmp / "deaf"))
        deaf.listen(4)
        began = time.monotonic()
        assert r.start(CODE="3", FARM_S="0.1", BGA_LEND=str(r.tmp / "deaf")).wait(30) == 3
    assert time.monotonic() - began > 2.5, "a lender under load is given its time"


def test_one_connection_says_one_fault(rig):
    r = rig()
    for _ in range(2):
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as noisy:
            noisy.settimeout(30)
            noisy.connect(r.socket)
            for _ in range(5):
                noisy.send(b"Fa.bst\t")
            noisy.send(b"R")
            assert (noisy.recv(1), noisy.recv(1)) == (b"a", b"r")
    assert len(r.rows("farm_fault")) == 2


@pytest.mark.parametrize("call", ["open", "bind"])
def test_a_lender_that_cannot_open_its_socket_fails_by_name(rig, monkeypatch, call):
    r = rig(consent=False)
    if call == "bind":
        (r.tmp / lender.SOCKET).mkdir()
    else:  # a descriptor short, as a real one would be told
        real = os.open

        def refused(path, *args, **kwargs):
            if path == str(r.tmp):
                raise OSError(errno.EMFILE, os.strerror(errno.EMFILE))
            return real(path, *args, **kwargs)

        monkeypatch.setattr(lender.os, "open", refused)
    with open(r.pool.env()["BGA_BST_PATCH_FARM"], "wb", buffering=0) as handle:
        handle.write(b"F")
    assert until(lambda: r.lender.failed)
    monkeypatch.undo()
    assert r.lender.thread is None and r.lender._reserve is None
    assert r.start().wait(30) == 0 and not r.rows("lent")
    assert [row["loop"] for row in r.rows("error")] == ["lender"]
    final = r.stop()
    assert final["balanced"] is None and "the lender failed" in final["unknown"]


# The stop


def test_a_loan_out_at_the_stop_is_paid_from_the_vault(rig):
    r = rig()
    client = r.start(FARM_S="60")
    r.lent()
    r.lender.extra, r.lender.gone = 1, 1
    r.give(2)
    r.pool.stop()
    [final] = r.rows("final")
    assert balanced(final) and client.poll() is None
    assert not r.lender.thread.is_alive(), "the books were closed over a lender that lends"


def test_a_lender_that_outlives_its_stop_leaves_the_books_unread(rig, monkeypatch):
    r = rig()
    monkeypatch.setattr(r.lender, "ended", lambda _timeout: False)
    final = r.stop()
    assert r.controller.stopped is False and final["balanced"] is None and final["vault"] is None


def test_the_pools_descriptors_stay_open_while_the_lender_lives(rig, monkeypatch):
    r, held = rig(), threading.Event()
    monkeypatch.setattr(lender, "_thread_exits", lambda: (held.wait(30), _io._thread_exits()))
    monkeypatch.setattr(r.lender, "ended", lambda _timeout: False)
    vault = r.vault
    try:
        r.stop()
        assert os.fstat(vault), "a lender writes into whatever has this number next"
    finally:
        held.set()
    assert until(lambda: not r.lender.thread.is_alive())


@pytest.mark.parametrize("cut_short", [True, False])
def test_what_the_lender_put_in_is_part_of_what_is_unseen(rig, cut_short):
    r = rig()
    with r.lender.lock:
        r.lender._out[99] = lender.Loan(99, -1, {})
        r.lender.extra = r.lender.gone = 1
        r.controller.cut_short = cut_short
        r.controller._latches = [] if cut_short else [[-1, "killed"]]
        row = {"balanced": False, "pool": 3, "vault": 1, "outstanding": 0, "surplus": 0, "debt": 0, "lent": 0}
        assert r.controller._unseen(row | r.lender.counts())["unseen"] == 3 + 1 + 1 + 1 - 1
        r.lender._out, r.lender.extra, r.lender.gone, r.controller._latches = {}, 0, 0, []


def test_a_loan_whose_last_row_is_refused_is_not_balanced(rig, monkeypatch):
    r, append = rig(), lender._append_row
    monkeypatch.setattr(lender, "_append_row", lambda path, row: row["event"] != "returned" and append(path, row))
    assert r.start(FARM_S="0.05").wait(30) == 0
    final = r.stop()
    assert (final["balanced"], final["unknown"]) == (None, "the ledger refused a loan's last row")


def test_a_farm_token_is_free_once_its_compile_is_done(rig):
    r = rig(farm=1)
    first = r.start(FARM_S="0.1")
    r.lent()
    r.take(4)
    assert until(lambda: r.lender._back)
    second = r.start(FARM_S="60")  # its loan pays the first, on the one farm token there is
    assert first.wait(30) == 0
    second.terminate()
    assert until(lambda: r.rows("owed"))
    r.give(4)
    assert balanced(r.stop())


def test_clients_that_hold_what_they_wait_for_are_let_go(rig):
    """Attack 23: every token is held by a tool that ends only once its last compile does."""
    r = rig(busy=0.0)
    clients = [r.start(FARM_S="0.1"), r.start(FARM_S="0.1")]
    r.lent(2)
    r.take(5)
    assert [client.wait(30) for client in clients] == [0, 0], "two tools wait for each other's tokens"
    assert len(r.rows("forgiven")) == 2 and r.lender.extra == 2
    assert not r.rows("surplus")
    r.give(5)
    assert until(lambda: r.unread() == 3 and r.lender.extra == 0), "the token too many is taken back"
    assert balanced(r.stop())


@pytest.mark.parametrize("why", ["none", "pressure", "room"])
def test_the_lender_is_told_when_memory_binds(rig, monkeypatch, why):
    r, told = rig(busy=0.5), []
    monkeypatch.setattr(r.lender, "tick", lambda busy, sizes, scarce: told.append((busy, sizes[0], scarce())))
    if why == "pressure":
        (r.tmp / "psi").write_text("some avg10=90.00 avg60=0.00 avg300=0.00 total=1\n")
        monkeypatch.setattr(r.controller, "psi_memory_path", str(r.tmp / "psi"))
        monkeypatch.setattr(r.controller, "psi_memory_present", True)
    elif why == "room":
        full = types.SimpleNamespace(withhold=lambda _pool: ("rss_over", ""), tick_table=None)
        monkeypatch.setattr(r.controller, "gate_memory", full)
    want = (0.5, 4, why != "none")
    assert until(lambda: want in told) and (why != "none" or set(told) == {want})


KEEPER = """
import os, subprocess, sys
fd, left, run = os.open(sys.argv[1], os.O_RDWR | os.O_NONBLOCK), int(sys.argv[2]), []
try:
    held = os.read(fd, 1)
except BlockingIOError:
    held = b""
while left or run:
    while left and len(run) <= len(held):
        run, left = [*run, subprocess.Popen(sys.argv[3:])], left - 1
    run.pop(0).wait()
os.write(fd, held)
"""


@pytest.mark.parametrize("pressure", [False, True])
@pytest.mark.parametrize("killed", [False, True])
def test_tools_that_keep_their_tokens_until_they_exit_all_end(rig, monkeypatch, pressure, killed):
    """As ninja before 1.13: its last compiles wait for tokens that it and its like hold, and a make's death took more."""
    r = rig(busy=0.0)
    (r.tmp / "psi").write_text("some avg10=90.00 avg60=0.00 avg300=0.00 total=1\n")
    (r.tmp / "keeper").write_text(KEEPER)
    argv = [sys.executable, "-SE", str(r.tmp / "keeper"), r.pool.fifo, "4", r.token, "lend", "--"]
    argv += [f"{r.tmp}/bin/recc", f"{r.tmp}/bin/cc", "-c", "x.c"]
    keepers = [r.start(*argv, FARM_S="0.3") for _ in range(4)]
    r.lent(2)
    if killed:
        os.killpg(keepers.pop().pid, signal.SIGKILL)
    monkeypatch.setattr(r.controller, "psi_memory_path", str(r.tmp / "psi"))
    monkeypatch.setattr(r.controller, "psi_memory_present", pressure)
    assert [keeper.wait(30) for keeper in keepers] == [0] * len(keepers)


def test_who_sees_the_socket_can_connect(rig, monkeypatch):
    """bst starts a sandbox as soon as it does."""
    seen, listen = [], socket.socket.listen
    monkeypatch.setattr(
        lender.socket.socket,
        "listen",
        lambda self, n: (seen.append(os.path.exists(r.socket)), listen(self, n)),
        raising=False,
    )
    r = rig(consent=False)
    with open(r.pool.env()["BGA_BST_PATCH_FARM"], "wb", buffering=0) as handle:
        handle.write(b"F")
    assert until(lambda: os.path.exists(r.socket)) and seen == [False]


def test_a_sandbox_cannot_consent(rig):
    r = rig(consent=False)
    consent = os.path.realpath(r.pool.env()["BGA_BST_PATCH_FARM"])
    assert not consent.startswith(os.path.realpath(r.tmp) + "/"), "the FIFO is in the sandbox's own directory"


@pytest.mark.parametrize("beyond", ["loan", "extra", "gone"])
def test_the_surplus_counts_what_the_lender_put_in(rig, beyond):
    r = rig()
    with r.lender.lock:
        if beyond != "loan":
            setattr(r.lender, beyond, 1)
        else:
            r.lender._out[99] = lender.Loan(99, -1, {})
        r.give(1)
        r.controller._note_surplus()
        assert not r.rows("surplus")
        r.give(1)
        r.controller._note_surplus()
    assert [row["tokens"] for row in r.rows("surplus")] == [1], "one more is still a mint"


def test_a_ticks_row_carries_the_last_sample_with_the_loans_in_it(rig):
    """UX-3742: `out` is what left the vault, the lender's tokens with it, at `mono_s`."""
    r = rig()
    with r.lender.lock:
        r.lender._out[99] = lender.Loan(99, -1, {})
    seen = len(_rows(r.ledger))
    ticks = lambda: [row for row in _rows(r.ledger)[seen:] if "action" in row]
    assert until(lambda: len(ticks()) >= 4)
    before, row = ticks()[-2:]
    assert row["out"] == before["pool"] + 1 - row["vault"]
    assert abs((row["mono_s"] - time.monotonic()) - (before["t_us"] / 1e6 - time.time())) < 0.2, (
        "taken as `before` was written"
    )


def test_nothing_is_opened_until_the_farm_is_consented_to(rig):
    r = rig(consent=False)
    ticks = len(_rows(r.ledger))
    assert until(lambda: len(_rows(r.ledger)) >= ticks + 3)
    assert not os.path.exists(r.socket) and r.lender.thread is None
    assert r.start().wait(30) == 0
    final = r.stop()
    assert not r.rows("lent") and not {"loans", "extra", "gone"} & set(final)
    assert not any("loans" in row for row in _rows(r.ledger))


def test_a_pool_without_the_flag_has_no_lender(tmp_path):
    spec = PoolSpec(4, str(tmp_path), capacity=4, ledger_path=str(tmp_path / "l"), patched=True)
    with Pool(spec) as pool:
        assert pool.env()["BGA_BST_PATCH_FARM"] is None
        assert pool._controller.lender is None and pool._consent is None
        assert os.listdir(os.path.dirname(pool.tickets_path)) != []
        assert not [name for name in os.listdir(os.path.dirname(pool.tickets_path)) if "farm" in name]


def test_a_lender_that_fails_lets_everyone_go_and_never_balances(rig, monkeypatch):
    r = rig()
    client = r.start(FARM_S="0.3")
    r.lent()
    r.take(4)

    def broken(self):
        raise RuntimeError("the lender is broken")

    monkeypatch.setattr(lender.Lender, "_grant", broken)
    assert client.wait(30) == 0, "a client that reads end of file goes on"
    assert until(lambda: r.lender.failed)
    assert not os.path.exists(r.socket)
    assert r.start().wait(30) == 0 and len(r.rows("lent")) == 1, "it lends no more"
    final = r.stop()
    assert final["balanced"] is None and "the lender is broken" in final["unknown"] and final["loans"] == 1


@pytest.mark.parametrize("sig", [signal.SIGKILL, signal.SIGTERM])
def test_a_client_whose_lender_was_killed_goes_on(tmp_path, token, sig):
    """The lender's process ends whole: the socket is there and nobody answers."""
    code = (
        "import os,sys,time; from tools.jobserver import Pool, PoolSpec; d=sys.argv[1]\n"
        "with Pool(PoolSpec(4, d, capacity=4, ledger_path=d+'/ledger.jsonl', patched=True, farm=4)) as p:\n"
        "    open(p.env()['BGA_BST_PATCH_FARM'], 'wb', buffering=0).write(b'F'); time.sleep(60)\n"
    )
    made = Rig.__new__(Rig)
    made.tmp, made.token, made.log, made.ledger, made.clients = tmp_path, token, tmp_path / "log", "", []
    made.socket = str(tmp_path / lender.SOCKET)
    made.pool = type("P", (), {"fifo": str(tmp_path / "jobserver")})
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "recc").write_text(RECC.format(python=sys.executable, log=str(made.log)))
    (tmp_path / "bin" / "recc").chmod(0o755)
    bga = subprocess.Popen([sys.executable, "-c", code, str(tmp_path)], cwd=REPO)
    try:
        assert until(lambda: os.path.exists(made.socket))
        client = made.start(FARM_S="0.5", CODE="3")
        ledger = str(tmp_path / "ledger.jsonl")
        assert until(lambda: [row for row in _rows(ledger) if row.get("event") == "lent"])
    finally:
        bga.send_signal(sig)
        bga.wait()
    assert client.wait(30) == 3
    assert made.start(CODE="4").wait(30) == 4, "a socket nobody listens on is no loan"


def test_one_bad_connection_ends_alone(rig):
    r = rig()
    client = r.start(FARM_S="0.3")
    r.lent()
    for said in (b"?", b"L" + b"\xff" * 3000, b"R", b"R", b""):
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as bad:
            bad.connect(r.socket)
            if said:
                bad.send(said)
    assert client.wait(30) == 0
    assert until(lambda: r.lender.counts()["loans"] == 0)
    assert balanced(r.stop())


def test_a_connection_past_the_room_is_told_no_loan(rig, monkeypatch):
    monkeypatch.setattr(lender, "room_for", lambda _want: 1)
    r = rig()
    with (
        socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as kept,
        socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as past,
    ):
        kept.settimeout(30)
        kept.connect(r.socket)
        assert until(lambda: len(r.lender._conns) == 1)
        assert kept.recv(1) == b"a"
        past.connect(r.socket)
        assert select.select([past], [], [], 30)[0] and past.recv(1) == b"n"
        assert r.start().wait(30) == 0 and not r.rows("lent")


def test_the_room_follows_the_descriptor_limit(monkeypatch):
    limits = [[1024, 2048]]
    monkeypatch.setattr(fdlimit, "open_fd_count", lambda: 100)
    monkeypatch.setattr(fdlimit.resource, "getrlimit", lambda _: tuple(limits[-1]))
    monkeypatch.setattr(fdlimit.resource, "setrlimit", lambda _, pair: limits.append(list(pair)))
    assert fdlimit.room_for(500) == 500 and len(limits) == 1
    assert fdlimit.room_for(1500) == 1500 and limits[-1] == [1500 + 228, 2048]
    assert fdlimit.room_for(9000) == 2048 - 228


def test_a_path_past_a_unix_socket_s_107_bytes_still_listens(tmp_path, token, monkeypatch):
    monkeypatch.setattr(controller, "JOBSERVER_POOL_INTERVAL_S", 0.05)
    deep = tmp_path / ("d" * 120)
    deep.mkdir()
    r = Rig(deep, token)
    assert os.path.exists(r.socket) and len(r.socket) > 107
    assert balanced(r.stop())


# What lends at all


@pytest.mark.parametrize(
    "env",
    [
        {"RECC_CACHE_ONLY": "1"},
        {"RECC_COMPILE_CACHE_ONLY": "1"},
        {"RECC_RUNNER_COMMAND": "buildbox-run"},
        {"RECC_VERIFY": "1"},
        {"MAKEFLAGS": "-k"},
        {"MAKEFLAGS": None},
        {"BGA_LEND": None},
        {"NO_EXECUTE": "1"},
    ],
    ids=lambda env: "-".join(f"{name}={value}" for name, value in env.items()),
)
def test_a_compile_that_runs_here_lends_nothing(rig, env):
    r = rig()
    assert r.start(FARM_S="0.05", CODE="5", **env).wait(30) == 5
    assert not r.rows("lent") and r.unread() == 3


@pytest.mark.parametrize(
    ("line", "env", "lends"),
    [
        ("cache_only=1", {}, False),
        ("RUNNER_COMMAND=x", {}, False),
        ("#cache_only=1", {}, True),
        (" cache_only=1", {}, True),
        ("cache_only=", {}, True),
        ("cache_only=1", {"RECC_CACHE_ONLY": ""}, True),
    ],
)
@pytest.mark.parametrize("where", [".recc", "recc", "conf"])
def test_recc_conf_is_read_as_recc_reads_it(rig, line, env, lends, where):
    r = rig()
    (r.tmp / where).mkdir()
    (r.tmp / where / "recc.conf").write_text(f"server=unix:/x\n{line}\n")
    assert r.start(FARM_S="0.05", RECC_CONFIG_DIRECTORY=str(r.tmp / "conf"), **env).wait(30) == 0
    assert bool(r.rows("lent")) is lends


@pytest.mark.parametrize(
    ("install", "conf", "lends"),
    [("cache_only=1", "", False), ("cache_only=1", "cache_only=", True), ("", "cache_only=1", False)],
)
def test_the_installs_own_recc_conf_is_read_first_and_the_last_file_wins(rig, install, conf, lends):
    r = rig()
    _installed(r, "usr", "../usr/bin/recc")
    for where, line in ((r.tmp / "etc" / "recc", install), (r.tmp / "conf", conf)):
        where.mkdir(parents=True)
        (where / "recc.conf").write_text(f"{line}\n")
    assert r.start(FARM_S="0.05", RECC_CONFIG_DIRECTORY=str(r.tmp / "conf")).wait(30) == 0
    assert bool(r.rows("lent")) is lends


def _installed(r, prefix, to):
    """recc in a prefix of its own, `bin/recc` a link `to` it."""
    (r.tmp / prefix / "bin").mkdir(parents=True)
    (r.tmp / "bin" / "recc").rename(r.tmp / prefix / "bin" / "recc")
    (r.tmp / "bin" / "recc").symlink_to(to.format(tmp=r.tmp))


#: UX-3393: recc reads `<prefix>/../etc/recc`, so `/etc/recc` for one in /usr/bin; a file in the prefix itself is no setting
@pytest.mark.parametrize(
    ("where", "lends"),
    [("etc", False), ("usr/etc", True)],
)
@pytest.mark.parametrize("to", ["../usr/bin/recc", "{tmp}/usr/bin/recc", "../step/bin/recc"])
def test_a_recc_under_usr_reads_etc_recc(rig, to, where, lends):
    r = rig()
    _installed(r, "usr", to)
    (r.tmp / "step").symlink_to("usr")
    (r.tmp / where / "recc").mkdir(parents=True)
    (r.tmp / where / "recc" / "recc.conf").write_text("cache_only=1\n")
    assert r.start(FARM_S="0.05").wait(30) == 0
    assert bool(r.rows("lent")) is lends


@pytest.mark.parametrize(("where", "lends"), [("opt/etc", False), ("opt/recc/etc", True), ("etc", True)])
def test_a_recc_in_a_prefix_of_its_own_reads_etc_beside_the_prefix(rig, where, lends):
    r = rig()
    _installed(r, "opt/recc", "../opt/recc/bin/recc")
    (r.tmp / where / "recc").mkdir(parents=True)
    (r.tmp / where / "recc" / "recc.conf").write_text("cache_only=1\n")
    assert r.start(FARM_S="0.05").wait(30) == 0
    assert bool(r.rows("lent")) is lends


@pytest.mark.parametrize(
    ("argv", "lends"),
    [(["cc", "-c", "x.c"], True), (["cc", "x.o", "-o", "x"], False), (["cc", "--version"], False),
     (["sh", "-c", "exit 0"], False)],
)  # fmt: skip
def test_the_wrapper_lends_for_a_compile_alone(rig, argv, lends):
    """Attack 33: a link under `CC="recc gcc"` keeps the pool make gave it."""
    r = rig()
    path = f"{WRAPPER.parent}:{r.tmp}/bin:{os.environ['PATH']}"
    env = {"PATH": path, "FARM_S": "0.05", "RECC_USE_JOBSERVER": ""}
    assert r.start("recc", *argv, **env).wait(30) == 0
    assert bool(r.rows("lent")) is lends
    assert len(r.said("start")) == 1, "the project's own recc runs, once"


def test_the_wrapper_with_no_recc_past_it_says_so():
    env = {"PATH": f"{WRAPPER.parent}:/usr/bin:/bin"}
    done = subprocess.run(["recc", "cc", "-c", "x.c"], env=env, capture_output=True, text=True)
    assert done.returncode == 127 and "none on PATH" in done.stderr
