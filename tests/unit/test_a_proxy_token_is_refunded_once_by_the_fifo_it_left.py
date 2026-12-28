"""UX-1835 on: a dead holder's token goes back once, to the pool its acquire row's `fifo` names - real FIFOs, real
killed holders, the broker driven directly."""

import array
import fcntl
import json
import os
import subprocess
import termios
import time
import traceback

import pytest

from tests import jobserver_harness
from tools.jobserver import _io
from tools.jobserver import audit as audit_mod
from tools.jobserver import broker as broker_mod
from tools.jobserver import ledger as ledger_mod
from tools.jobserver.broker import Broker

FULL_PIPE = "a 16-page pipe: the user's pipe-user-pages-soft is spent"


class _Rig:
    def __init__(self, tmp_path, elements=("e",), pool=4, mode="nodec"):
        self.mode, self.pool, self.procs, self.fds, self.rooms = mode, pool, [], [], []
        self.vault = self._fifo(tmp_path / "global")
        self.proxy = {name: self._fifo(tmp_path / f"proxy-{name}") for name in elements}
        os.write(self.vault, b"+" * pool)
        self.ledger, self.decisions = tmp_path / "ledger.jsonl", tmp_path / "decisions.jsonl"
        self.ledger.touch()
        self.decisions.touch()
        scratch = {"decisions": str(self.decisions)} if mode == "dec" else {}
        self.broker = Broker(self.vault, self.proxy, dict.fromkeys(elements, 1.0), str(self.ledger), scratch)
        self.boxes: dict = {}

    def _fifo(self, path):
        os.mkfifo(path)
        self.fds.append(os.open(path, os.O_RDWR | os.O_NONBLOCK))
        self.rooms.append(jobserver_harness.pipe_room(self.fds[-1]))
        return self.fds[-1]

    def need(self, room=65536):
        """A cell whose arithmetic is a 16-page pipe; a spent soft limit gives new pipes 2 (UX-2435)."""
        if min(self.rooms) < room:
            pytest.skip(FULL_PIPE)

    def sleeper(self):
        self.procs.append(subprocess.Popen(["sleep", "600"]))
        return self.procs[-1]

    def reap(self, proc):
        proc.terminate()
        proc.wait()

    def start(self, element="e", nonce="n1", max_jobs=3):
        box = self.boxes[element] = self.sleeper()
        if self.mode == "dec":
            self.row(self.decisions, element=element, decision="proxied", pid=box.pid, nonce=nonce, max_jobs=max_jobs)
            self.broker._scan_decisions()
        else:
            self.broker.note_running(element, max_jobs)

    def exit(self, element="e"):
        self.reap(self.boxes[element])
        if self.mode == "dec":
            self.broker._exit_dead_shims(self.broker._dead_shims())
        else:
            self.broker.note_done(element)

    @staticmethod
    def row(path, **fields):
        with open(path, "a") as handle:
            handle.write("\n" + json.dumps(fields) + "\n")

    @staticmethod
    def ident(fd):
        stat = os.fstat(fd)
        return f"{stat.st_dev}:{stat.st_ino}"

    def take(self, fd, pid, n=1, element="", fifo=None, write_row=True, **extra):
        if n:
            assert len(os.read(fd, n)) == n
        if write_row:
            fields = {"event": "acquire", "pid": pid, "tool": "make", "tokens": n, "element": element}
            self.row(self.ledger, **fields, fifo=fifo or self.ident(fd), t=time.time(), **extra)

    @staticmethod
    def peek(fd):
        found = array.array("i", [0])
        fcntl.ioctl(fd, termios.FIONREAD, found, True)
        return found[0]

    @staticmethod
    def count(fd):
        try:
            return len(os.read(fd, 1 << 16))
        except BlockingIOError:
            return 0

    def rows(self, *events):
        out = [json.loads(line) for line in open(self.ledger) if line.strip()]
        return [row for row in out if row.get("event") in events]

    def close(self):
        for proc in self.procs:
            if proc.poll() is None:
                self.reap(proc)
        for fd in self.fds:
            os.close(fd)


@pytest.fixture
def make_rig(tmp_path):
    rigs = []

    def make(**kwargs):
        (tmp_path / str(len(rigs))).mkdir()
        rigs.append(_Rig(tmp_path / str(len(rigs)), **kwargs))
        return rigs[-1]

    yield make
    for rig in rigs:
        rig.close()


@pytest.mark.parametrize("mode", ["dec", "nodec"])
@pytest.mark.parametrize("f_state", ["frun", "fdone"])
def test_a_stale_pid_map_does_not_outrank_the_rows_fifo(make_rig, mode, f_state):
    rig = make_rig(elements=("e", "f"), mode=mode)
    rig.start("e")
    if f_state == "frun":
        rig.broker.note_running("f", 3)
    rig.broker.tick()
    holder = rig.sleeper()
    rig.take(rig.proxy["e"], holder.pid)
    rig.broker.pid_to_element = {holder.pid: "f"}  # a reused host pid, named f
    rig.reap(holder)
    rig.exit("e")
    rig.broker._audit_wrapper_leaks(rig.broker.pid_to_element)
    if f_state == "frun":
        rig.broker.note_done("f")
    rig.broker.stop()
    total = sum(rig.count(fd) for fd in (rig.vault, *rig.proxy.values()))
    assert (total, rig.broker.surplus) == (rig.pool, 0)


@pytest.mark.parametrize("tagged", [True, False])
def test_a_foreign_fifo_is_closed_not_refunded_to_the_vault(make_rig, tagged):
    rig = make_rig()
    private = rig._fifo(rig.ledger.parent / "make-own")
    os.write(private, b"+++")
    rig.broker.note_running("e", 3)
    rig.broker.tick()
    holder = rig.sleeper()
    rig.take(private, holder.pid, element="e" if tagged else "")
    rig.reap(holder)
    rig.broker._audit_wrapper_leaks(rig.broker.pid_to_element)
    rig.broker.note_done("e")
    rig.broker.stop()
    assert (rig.count(rig.vault), rig.broker.surplus) == (rig.pool, 0)


def _jsonl(path, row):
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")


def _giveback_rig(tmp_path, acquired):
    """a.bst's sandbox is granted 3 and drained with H's 3 unclaimed; `acquired` says whether H's row landed."""
    _path, vault, _ = _io.open_jobserver(4, str(tmp_path))
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make"})
    ledger, decisions = tmp_path / "ledger.jsonl", tmp_path / "decisions.jsonl"
    ledger.touch()
    scratch = {"decisions": str(decisions), "proxies_dir": str(tmp_path / "px")}
    broker = Broker(vault, proxies, {"a.bst": 1.0}, str(ledger), scratch)
    shim = {"element": "a.bst", "decision": "jobserver", "max_jobs": 4, "pid": os.getpid()}
    _jsonl(decisions, shim | {"start": audit_mod._start_time(os.getpid()), "nonce": "0000000000000007"})
    broker.poll()
    client = os.open(tmp_path / "px" / "a.bst.fifo", os.O_RDWR | os.O_NONBLOCK)
    assert len(os.read(client, 3)) == 3
    holder = {"tool": "make", "pid": os.getpid(), "inv": "3012", "pidns": os.readlink("/proc/self/ns/pid")}
    if acquired:
        _jsonl(ledger, {"event": "acquire", "tokens": 3, "t": 1.0, "element": "a.bst"} | holder)
    (tmp_path / "px" / "a.bst.0000000000000007.done").touch()
    broker.poll()
    assert broker.debt == {"a.bst": {"unclaimed": 3}}, broker.debt
    return broker, ledger, client, holder, vault


def _twin_acquire(ledger, holder):
    twin = {"tool": "make", "pid": 1, "inv": "77", "pidns": holder["pidns"]}
    _jsonl(ledger, {"event": "acquire", "tokens": 2, "t": 2.0, "element": "a.bst", "fifo": "0:0"} | twin)


@pytest.mark.parametrize("when", ["mid_drain", "before_drain"])
def test_a_tagged_vault_acquire_does_not_shrink_the_proxys_room(tmp_path, monkeypatch, when):
    broker, ledger, client, holder, vault = _giveback_rig(tmp_path, True)
    if when == "before_drain":
        _twin_acquire(ledger, holder)
    else:
        counts, calls = broker._counts, []

        def hooked(element):
            calls.append(1)
            out = counts(element)
            if len(calls) == 1:
                _twin_acquire(ledger, holder)
            return out

        monkeypatch.setattr(broker, "_counts", hooked)
    _jsonl(ledger, {"event": "release", "tokens": 3, "t": 2.0} | holder)
    os.write(client, b"+++")
    try:
        broker.stop()
        assert broker.surplus == 0, f"honest give-back booked surplus {broker.surplus}"
    finally:
        os.close(client)
        os.close(vault)


def _settled(rig):
    """The books at stop: `(vault, proxy of e, surplus)`."""
    rig.broker.stop()
    return rig.count(rig.vault), rig.count(rig.proxy["e"]), rig.broker.surplus


def _untagged_proxy_holder(rig):
    holder = rig.sleeper()
    rig.take(rig.proxy["e"], holder.pid)
    return holder


@pytest.mark.parametrize("mode", ["dec", "nodec"])
def test_a_running_elements_proxy_hold_goes_back_to_its_proxy(make_rig, mode):
    rig = make_rig(mode=mode)
    rig.start("e")
    rig.broker.tick()
    rig.reap(_untagged_proxy_holder(rig))
    rig.broker._audit_wrapper_leaks({})
    assert rig.peek(rig.proxy["e"]) == 2, "the grant of 2, less the token taken, plus the refund"
    rig.exit("e")
    assert _settled(rig) == (rig.pool, 0, 0)


@pytest.mark.parametrize("poll", [False, True])
def test_a_claim_after_a_deferred_exit_refunds_the_holder_once(make_rig, poll):
    rig = make_rig(mode="dec")
    broker = rig.broker

    def step():
        if poll:
            return broker.poll()
        broker._exit_dead_shims(broker._dead_shims())
        broker._scan_decisions()
        broker._audit_wrapper_leaks(broker.pid_to_element)

    rig.start("e", "n1")
    broker.tick()
    holder = _untagged_proxy_holder(rig)
    if poll:  # the holder dies first; e's next sandbox starts within one poll of e's exit
        rig.reap(holder)
    rig.reap(rig.boxes["e"])
    step()
    if not poll:
        rig.reap(holder)
        step()
    rig.start("e", "n2")
    step()
    step()
    rig.reap(rig.boxes["e"])
    step()
    assert _settled(rig) == (rig.pool, 0, 0)


@pytest.mark.parametrize("late", [False, True])
@pytest.mark.parametrize("mode", ["dec", "nodec"])
def test_a_hold_straddling_an_exit_is_paid_once(make_rig, mode, late):
    rig = make_rig(mode=mode)
    audit = rig.broker._audit_wrapper_leaks
    rig.start("e", "n1")
    rig.broker.tick()
    holder = rig.sleeper()
    if not late:
        rig.take(rig.vault, holder.pid)  # v0, from the vault
    rig.take(rig.proxy["e"], holder.pid, write_row=not late)  # h1, from e#1's proxy
    rig.exit("e")
    audit({})
    rig.start("e", "n2")
    rig.broker.tick()
    if late:  # h1's row lands after e#2 started
        rig.row(
            rig.ledger,
            event="acquire",
            pid=holder.pid,
            tool="make",
            tokens=1,
            element="",
            fifo=rig.ident(rig.proxy["e"]),
        )
    else:
        rig.take(rig.proxy["e"], holder.pid)  # h2, from e#2's proxy
    rig.reap(holder)
    audit({})
    rig.exit("e")
    audit({})
    assert _settled(rig) == (rig.pool, 0, 0)


def test_an_exit_read_that_recovers_after_the_next_grant_pays_each_hold_once(make_rig, monkeypatch):
    rig = make_rig()
    broker, fails = rig.broker, [1, 1]
    rig.start("e")
    broker.tick()
    holder = rig.sleeper()
    rig.take(rig.vault, holder.pid)
    rig.take(rig.proxy["e"], holder.pid)
    real = audit_mod._HolderTail.refresh

    def refresh(self):
        if fails and self is broker._holders and any(f.name == "_closed_tail" for f in traceback.extract_stack()):
            fails.pop()
            return None
        return real(self)

    monkeypatch.setattr(audit_mod._HolderTail, "refresh", refresh)
    with monkeypatch.context() as unseen:  # UX-2083: a holder the exit cannot vouch for is paid by it
        unseen.setattr(broker_mod, "_holder_lives", lambda key: False)
        broker.note_done("e")
    assert set(broker._unclosed) == {"e"}
    rig.start("e", "n2")
    broker.tick()  # the tail read recovers inside this tick
    rig.take(rig.proxy["e"], holder.pid)
    broker.tick()
    rig.reap(holder)
    broker.tick()
    broker.note_done("e")
    broker.tick()
    assert _settled(rig) == (rig.pool, 0, 0)


def _final_after_foreign_holder(rig, reuse):
    private = rig._fifo(rig.ledger.parent / "make-own")
    os.write(private, b"+++")
    rig.broker.note_running("e", 3)
    rig.broker.tick()
    holder = rig.sleeper()
    rig.take(private, holder.pid)
    rig.reap(holder)
    if reuse:  # an unstamped host pid, reused: a second row of the same key, from our vault
        rig.take(rig.vault, holder.pid)
    for _ in range(3):
        rig.broker.tick()
    rig.broker.note_done("e")
    rig.row(rig.ledger, event="final", source="controller", pool=rig.pool, vault=0, ceiling=5, balanced=None)
    rig.broker.stop()
    return rig.rows("final")[-1]


@pytest.mark.parametrize("reuse", [False, True])
def test_a_foreign_run_does_not_hold_the_books_open(make_rig, reuse):
    rig = make_rig()
    final = _final_after_foreign_holder(rig, reuse)
    assert (final["balanced"], final["outstanding"], rig.count(rig.vault)) == (True, 0, rig.pool)


def test_an_old_client_row_landing_after_the_exit_is_paid_once(make_rig):
    rig = make_rig()
    broker = rig.broker
    rig.start("e")
    broker.tick()
    holder = rig.sleeper()
    assert len(os.read(rig.proxy["e"], 1)) == 1
    broker.note_done("e")  # e#1 exits: the token is missing, paid as sandbox_exit
    rig.start("e", "n2")
    broker.tick()
    rig.row(rig.ledger, event="acquire", pid=holder.pid, tool="make", tokens=1, element="", t=time.time())
    broker.pid_to_element = {holder.pid: "e"}
    rig.reap(holder)
    broker._audit_wrapper_leaks(broker.pid_to_element)
    broker.note_done("e")
    assert _settled(rig) == (rig.pool, 0, 0)


@pytest.mark.parametrize("case", ["dec", "nodec", "tagged"])
def test_a_deferred_exit_pays_an_unmapped_holders_token_once(make_rig, case):
    rig = make_rig(mode="nodec" if case == "nodec" else "dec")
    broker = rig.broker
    if case != "nodec":
        rig.start("e")
    os.write(rig.proxy["e"], os.read(rig.vault, 2))  # two granted
    broker.granted["e"] += 2
    broker._lent_in["e"] = 2
    holder = rig.sleeper()
    rig.take(rig.proxy["e"], holder.pid, element="e" if case == "tagged" else "")
    broker.note_done("e")
    rig.reap(holder)
    broker._audit_wrapper_leaks(broker.pid_to_element)
    rig.reap(rig.boxes["e"]) if "e" in rig.boxes else None
    assert _settled(rig) == (rig.pool, 0, 0)


def _one_key_on_two_fifos(rig, order, restart):
    """H holds a vault token and a proxy token of e (an unstamped reused host pid: two rows, one key)."""
    broker = rig.broker
    rig.start("e")
    broker.tick()
    holder = rig.sleeper()
    os.write(rig.vault, os.read(rig.proxy["e"], 1))  # a granted token back to the vault, so it holds one to take
    broker.granted["e"] -= 1
    for fd in (rig.vault, rig.proxy["e"]) if order == "vault-first" else (rig.proxy["e"], rig.vault):
        rig.take(fd, holder.pid)
    broker._lent_in["e"] = broker.granted["e"]
    if restart:  # e exits and restarts with the holder alive: its proxy hold cannot close behind the vault one
        rig.exit("e")
        broker._audit_wrapper_leaks({})
        rig.start("e", "n2")
        rig.reap(holder)
    else:
        rig.reap(holder)
        rig.exit("e")
    broker._audit_wrapper_leaks({})
    if restart:
        rig.exit("e")
        broker._audit_wrapper_leaks({})
    return _settled(rig)


@pytest.mark.parametrize("mode", ["dec", "nodec"])
@pytest.mark.parametrize("order", ["vault-first", "proxy-first"])
@pytest.mark.parametrize("restart", [False, True])
def test_one_untagged_key_on_two_fifos_is_refunded_once(make_rig, mode, order, restart):
    rig = make_rig(mode=mode)
    assert _one_key_on_two_fifos(rig, order, restart) == (rig.pool, 0, 0)


def _open_sets(rig):
    """What the broker's tail, a fresh `_HolderTail` and the ledger's own summary say is still open."""
    fresh = audit_mod._HolderTail(str(rig.ledger))
    fresh.refresh()
    summary = ledger_mod.summarize_jobserver_holds(ledger_mod.read_jobserver_ledger(str(rig.ledger)))

    def seqs(tail):
        return sorted(hold[0] for held in tail.holds.values() for hold in held)

    return seqs(rig.broker._holders), seqs(fresh), summary["by_tool"]["make"]["open"]


def _fresh(rig):
    fresh = audit_mod._HolderTail(str(rig.ledger))
    fresh.refresh()
    return fresh


def _fill(fd):
    try:
        while True:
            os.write(fd, b"+" * 4096)
    except BlockingIOError:
        pass


def test_a_zero_token_hold_is_closed_with_the_run_it_rides_in(make_rig, monkeypatch):
    monkeypatch.setattr(_io, "_PUT_WAIT_S", 0.05)
    rig = make_rig()
    rig.broker.note_running("e", 3)
    rig.broker.tick()
    holder = rig.sleeper()
    rig.take(rig.proxy["e"], holder.pid, n=0)  # hZ: a helper that took no token, on e's proxy
    rig.take(rig.vault, holder.pid)  # hB: one from the vault
    rig.broker.note_done("e")
    _fill(rig.vault)  # the vault refund of hB is refused: hB stays owed
    rig.reap(holder)
    rig.broker._audit_wrapper_leaks({})
    broker_open, fresh_open, summary_open = _open_sets(rig)
    assert broker_open == fresh_open == [1, 2] and summary_open == 1


@pytest.mark.parametrize("case", ["running", "exited"])
def test_a_zero_token_hold_ahead_of_a_vault_hold_blocks_nothing(make_rig, case):
    rig = make_rig()
    rig.broker.note_running("e", 3)
    rig.broker.tick()
    holder = rig.sleeper()
    rig.take(rig.proxy["e"], holder.pid, n=0)
    rig.take(rig.vault, holder.pid)
    if case == "exited":
        rig.broker.note_done("e")
    rig.reap(holder)
    rig.broker._audit_wrapper_leaks({})
    rig.broker._audit_wrapper_leaks({})
    assert _open_sets(rig) == ([], [], 0)
    if case == "running":
        rig.broker.note_done("e")
    assert _settled(rig) == (rig.pool, 0, 0)


@pytest.mark.parametrize("case", ["running", "exited"])
def test_a_trailing_zero_token_hold_closes_with_the_run_before_it(make_rig, case):
    """A zero-token hold with no run after it rides the one before: one audit closes both."""
    rig = make_rig()
    rig.broker.note_running("e", 3)
    rig.broker.tick()
    holder = rig.sleeper()
    rig.take(rig.vault, holder.pid)
    rig.take(rig.proxy["e"], holder.pid, n=0)
    if case == "exited":
        rig.broker.note_done("e")
    rig.reap(holder)
    rig.broker._audit_wrapper_leaks({})
    assert _open_sets(rig) == ([], [], 0)


def test_the_unpaid_rest_of_a_partial_refund_stays_the_oldest_hold(make_rig, monkeypatch):
    monkeypatch.setattr(_io, "_PUT_WAIT_S", 0.05)
    rig = make_rig(pool=12000)
    rig.need()
    rig.broker.note_running("e", 10001)
    rig.broker.tick()
    holder = rig.sleeper()
    rig.take(rig.proxy["e"], holder.pid, n=9000)  # h1, then hB: one from the vault
    rig.take(rig.vault, holder.pid)
    filler = 65536 - rig.peek(rig.proxy["e"]) - 8292  # the proxy takes 8192 of the 9000 (a write past PIPE_BUF)
    os.write(rig.proxy["e"], b"x" * filler)
    rig.reap(holder)
    rig.broker._audit_wrapper_leaks({})
    os.read(rig.proxy["e"], filler)
    rig.broker._audit_wrapper_leaks({})
    broker_open, fresh_open, summary_open = _open_sets(rig)
    assert broker_open == fresh_open == [] and summary_open == 0
    rig.broker.note_done("e")
    rig.broker.stop()
    assert (rig.count(rig.vault), rig.broker.surplus) == (rig.pool, 0)


@pytest.mark.parametrize("zero", ["foreign", "vault"])
def test_a_partial_refunds_rest_goes_to_the_fifo_its_tokens_left(make_rig, monkeypatch, zero):
    """UX-1907: a trailing zero-token hold names the rest's FIFO only when it is the run's last non-zero hold."""
    monkeypatch.setattr(_io, "_PUT_WAIT_S", 0.05)
    rig = make_rig(pool=0)
    rig.need()
    rig.broker.note_running("e", 3)
    rig.broker.tick()
    _fill(rig.proxy["e"])
    holder = rig.sleeper()
    rig.take(rig.proxy["e"], holder.pid, n=6000)  # H's 6000 from e's proxy, then a zero-token acquire
    zfd = rig.vault if zero == "vault" else rig._fifo(rig.ledger.parent / "foreign")
    rig.take(zfd, holder.pid, n=0)
    total = rig.peek(rig.vault) + rig.peek(rig.proxy["e"]) + 6000
    rig.reap(holder)
    rig.broker._audit_wrapper_leaks({})
    fifos = [[h[4] for held in tail.holds.values() for h in held] for tail in (rig.broker._holders, _fresh(rig))]
    assert fifos == [[rig.ident(rig.proxy["e"])]] * 2
    os.read(rig.proxy["e"], 8000)  # room again
    rig.broker._audit_wrapper_leaks({})
    broker_open, fresh_open, summary_open = _open_sets(rig)
    held = sum(h[1] for v in rig.broker._holders.holds.values() for h in v)
    assert broker_open == fresh_open == [] and summary_open == 0
    assert rig.peek(rig.vault) == 0  # the rest went back to e's proxy, not the vault
    assert rig.peek(rig.vault) + rig.peek(rig.proxy["e"]) + 8000 + held == total == 65536


@pytest.mark.parametrize("cell", ["unpaid_rest", "foreign", "vault"])
def test_a_spent_pipe_page_limit_skips_the_16_page_cells(make_rig, monkeypatch, cell):
    """UX-2435: 3.14 and xdist runs gave these cells 8192-byte pipes, and they read `8192 == 9000`."""

    def two_pages(fd):
        return fcntl.fcntl(fd, fcntl.F_SETPIPE_SZ, 8192)

    monkeypatch.setattr(jobserver_harness, "pipe_room", two_pages)
    with pytest.raises(pytest.skip.Exception, match="16-page"):
        if cell == "unpaid_rest":
            test_the_unpaid_rest_of_a_partial_refund_stays_the_oldest_hold(make_rig, monkeypatch)
        else:
            test_a_partial_refunds_rest_goes_to_the_fifo_its_tokens_left(make_rig, monkeypatch, cell)
