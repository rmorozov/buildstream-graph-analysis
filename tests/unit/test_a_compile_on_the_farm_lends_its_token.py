"""UX-3182: a compile that waits on a build farm lends its make token, and bga's lender owns the loan.

`bga-token lend` around a stand-in recc, over a real `Pool`, its controller and the lender's socket. The books at the
end are the assertion: vault + held = pool + loans out + extra, and every loan closed.
"""

import contextlib
import json
import os
import pathlib
import select
import signal
import socket
import subprocess
import sys
import time

import pytest

from tests import token_fault
from tools.jobserver import Pool, PoolSpec, _io, controller, fdlimit, lender

REPO = pathlib.Path(__file__).resolve().parents[2]
WRAPPER = REPO / "tools" / "jobserver" / "client" / "farm" / "recc"
RECC = """#!{python} -SE
import os, sys, time
def say(what):
    with open({log!r}, "a") as log:
        log.write(f"{{what}} {{os.getpid()}} {{time.monotonic()}}\\n")
say("start")
flags = os.environ.get("MAKEFLAGS", "")
if os.environ.get("RECC_USE_JOBSERVER") and "fifo:" in flags and "NO_EXECUTE" not in os.environ:
    path = flags.rpartition("fifo:")[2]
    r, w = os.open(path, os.O_RDONLY), os.open(path, os.O_WRONLY)  # as buildboxcommon_jobserver.cpp opens it
    os.write(w, b"+")
    time.sleep(float(os.environ.get("FARM_S", "0")))
    os.read(r, 1)
say("end fallback=" + repr(os.environ.get("RECC_FALLBACK_TO_LOCAL")))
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


def until(what, seconds=5.0):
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
        assert len(_io._read_tokens(self.vault, n)) == n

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
        made.append(Rig(tmp_path, token, **kwargs))
        return made[-1]

    yield make
    for one in made:
        if one.pool.stopped is None:
            one.stop()


def balanced(final):
    got = {key: final.get(key) for key in ("balanced", "pool", "vault", "loans", "extra", "surplus")}
    assert got == {"balanced": True, "pool": 3, "vault": 3, "loans": 0, "extra": 0, "surplus": 0}, final
    return True


@pytest.mark.parametrize("fallback", ["", "1"])
@pytest.mark.parametrize("code", [0, 1, 101, 102, 130])
def test_a_compile_ends_as_recc_did_and_its_loan_is_closed(rig, code, fallback):
    r = rig()
    here = code in (101, 102) and fallback
    client = r.start(CODE=str(code), CC_CODE="7", FARM_S="0.05", RECC_FALLBACK_TO_LOCAL=fallback)
    assert client.wait(5) == (7 if here else code)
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
    assert r.start().wait(5) == 0
    assert seen[:1] == [1], "a token no row names"
    assert balanced(r.stop())


def test_a_ledger_that_refuses_the_row_lends_nothing(rig, monkeypatch):
    r, append = rig(), lender._append_row
    monkeypatch.setattr(lender, "_append_row", lambda path, row: row.get("event") != "lent" and append(path, row))
    assert r.start().wait(5) == 0
    assert (r.unread(), r.lender.counts()) == (3, {"loans": 0, "extra": 0})


def test_a_finished_compile_starts_nothing_until_the_token_is_back(rig):
    r = rig()
    client = r.start(FARM_S="0.1")
    r.lent()
    r.take(4)  # the pool's three and the lent one: other jobs run on them
    assert until(lambda: r.said("end"))
    time.sleep(0.3)
    assert client.poll() is None, "answered before the token was taken back"
    r.give(1)
    assert client.wait(5) == 0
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
    began = time.monotonic()
    client.send_signal(sig)
    assert client.wait(5) == -sig
    assert time.monotonic() - began < 1, "a signalled client waits for nothing"
    assert until(lambda: _gone(recc)), "recc outlives its client"
    if step == "waiting":
        assert until(lambda: r.lender._out[1].fd is None)
        r.give(4)
    if step != "queued":
        assert until(lambda: r.rows("returned")), "the lender collects what a dead client owes"
        assert r.rows("returned")[0]["owed"] is True
    assert balanced(r.stop())


def _gone(pid):
    try:
        with open(f"/proc/{pid}/stat") as handle:
            return handle.read().rpartition(")")[2].split()[0] == "Z"
    except OSError:
        return True


def test_a_killed_makes_loans_do_not_stop_the_other_make(rig):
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
        os.killpg(makes[0].pid, signal.SIGKILL)
        assert makes[1].wait(20) == 0
    finally:
        os.close(fd)
    final = r.stop()
    assert not final["surplus"], final
    lost = final["pool"] + final["loans"] + final["extra"] - final["vault"]
    assert 0 <= lost <= 12, "what the dead make held, and no more"


def test_a_recc_that_takes_its_byte_back_at_once_hangs_nobody(rig):
    r = rig()
    for _ in range(3):
        clients = [r.start(FARM_S="0") for _ in range(8)]
        assert [client.wait(10) for client in clients] == [0] * 8
    assert balanced(r.stop())


def test_a_loan_that_starts_pays_the_one_that_waits(rig):
    r = rig()
    first = r.start(FARM_S="0.1")
    r.lent()
    r.take(4)
    assert until(lambda: r.lender._back)
    second = r.start(FARM_S="1")
    assert first.wait(3) == 0, "a finished compile waited beside a loan that started"
    assert second.poll() is None and r.unread() == 0, "nothing passes through the pool"
    [paid] = r.rows("returned")
    assert (paid["loan"], paid["paid_by"]) == (1, 2)
    r.give(4)
    assert second.wait(5) == 0
    assert balanced(r.stop())


def test_a_farm_token_is_free_once_its_compile_is_done(rig):
    r = rig(farm=1)
    first = r.start(FARM_S="0.1")
    r.lent()
    r.take(4)
    assert until(lambda: r.lender._back)
    second = r.start(FARM_S="0")  # its loan pays the first, on the one farm token there is
    assert first.wait(3) == 0
    r.give(4)
    assert second.wait(5) == 0
    assert balanced(r.stop())


def test_clients_that_hold_what_they_wait_for_are_let_go(rig):
    """Attack 23: every token is held by a tool that ends only once its last compile does."""
    r = rig(busy=0.0)
    clients = [r.start(FARM_S="0.1"), r.start(FARM_S="0.1")]
    r.lent(2)
    r.take(5)
    assert [client.wait(5) for client in clients] == [0, 0], "two tools wait for each other's tokens"
    assert len(r.rows("forgiven")) == 2 and r.lender.extra == 2
    assert not r.rows("surplus")
    r.give(5)
    assert until(lambda: r.unread() == 3 and r.lender.extra == 0), "the token too many is taken back"
    assert balanced(r.stop())


@pytest.mark.parametrize("busy", [None, 3.5])
def test_nothing_is_forgiven_on_a_host_at_work(rig, busy):
    r = rig(busy=busy)
    client = r.start(FARM_S="0.1")
    r.lent()
    r.take(4)
    assert until(lambda: r.lender._back)
    time.sleep(0.4)  # eight ticks
    assert client.poll() is None and not r.rows("forgiven")
    r.give(4)
    assert client.wait(5) == 0
    assert balanced(r.stop())


@pytest.mark.parametrize("beyond", ["loan", "extra"])
def test_the_surplus_counts_what_the_lender_put_in(rig, beyond):
    r = rig()
    with r.lender.lock:
        if beyond == "extra":
            r.lender.extra += 1
        else:
            r.lender._out[99] = lender.Loan(99, -1, {})
        r.give(1)
        r.controller._note_surplus()
        assert not r.rows("surplus")
        r.give(1)
        r.controller._note_surplus()
    assert [row["tokens"] for row in r.rows("surplus")] == [1], "one more is still a mint"


def test_nothing_is_opened_until_the_farm_is_consented_to(rig):
    r = rig(consent=False)
    time.sleep(0.4)  # eight ticks
    assert not os.path.exists(r.socket) and r.lender.thread is None
    assert r.start().wait(5) == 0
    final = r.stop()
    assert not r.rows("lent") and not {"loans", "extra"} & set(final)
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
    assert client.wait(5) == 0, "a client that reads end of file goes on"
    assert until(lambda: r.lender.failed)
    assert not os.path.exists(r.socket)
    assert r.start().wait(5) == 0 and len(r.rows("lent")) == 1, "it lends no more"
    final = r.stop()
    assert final["balanced"] is None and "the lender is broken" in final["unknown"] and final["loans"] == 1


def test_a_client_whose_lender_was_killed_goes_on(tmp_path, token):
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
        assert until(lambda: os.path.exists(made.socket), 20)
        client = made.start(FARM_S="0.5", CODE="3")
        ledger = str(tmp_path / "ledger.jsonl")
        assert until(lambda: [row for row in _rows(ledger) if row.get("event") == "lent"])
    finally:
        bga.kill()
        bga.wait()
    assert client.wait(5) == 3
    assert made.start(CODE="4").wait(5) == 4, "a socket nobody listens on is no loan"


def test_one_bad_connection_ends_alone(rig):
    r = rig()
    client = r.start(FARM_S="0.3")
    r.lent()
    for said in (b"?", b"L" + b"\xff" * 3000, b"R", b"R", b""):
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as bad:
            bad.connect(r.socket)
            if said:
                bad.send(said)
    assert client.wait(5) == 0
    assert until(lambda: r.lender.counts()["loans"] == 0)
    assert balanced(r.stop())


def test_a_connection_past_the_room_is_told_no_loan(rig, monkeypatch):
    monkeypatch.setattr(lender, "room_for", lambda _want: 1)
    r = rig()
    with (
        socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as kept,
        socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as past,
    ):
        kept.connect(r.socket)
        assert until(lambda: len(r.lender._conns) == 1)
        past.connect(r.socket)
        assert select.select([past], [], [], 3)[0] and past.recv(1) == b"n"
        assert r.start().wait(5) == 0 and not r.rows("lent")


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
    assert r.start(FARM_S="0.05", CODE="5", **env).wait(5) == 5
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
    assert r.start(FARM_S="0.05", RECC_CONFIG_DIRECTORY=str(r.tmp / "conf"), **env).wait(5) == 0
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
    assert r.start("recc", *argv, **env).wait(5) == 0
    assert bool(r.rows("lent")) is lends
    assert len(r.said("start")) == 1, "the project's own recc runs, once"


def test_the_wrapper_with_no_recc_past_it_says_so():
    env = {"PATH": f"{WRAPPER.parent}:/usr/bin:/bin"}
    done = subprocess.run(["recc", "cc", "-c", "x.c"], env=env, capture_output=True, text=True)
    assert done.returncode == 127 and "none on PATH" in done.stderr
