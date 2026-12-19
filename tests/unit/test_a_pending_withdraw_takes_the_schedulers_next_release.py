"""UX-2221: a due withdraw the vault cannot pay posts one ticket; the patched scheduler's next release reads it after
its release row and destroys that token; the controller's next tick reads the ticket back (EAGAIN: spent) and books
pool - 1 with the posting cause. Real FIFOs, the real `TokenResources` in a `MiniBst` on an asyncio loop; a real
forked bst SIGKILLed in each ticket window.
"""

import asyncio
import collections
import json
import os
import random
import signal
import time
import types

import pytest

from tests import jobserver_harness
from tests.jobserver_harness import MiniBst
from tools.jobserver import _io, bst_scheduler
from tools.jobserver.controller import PoolController

GATE = types.SimpleNamespace(withhold=lambda pool: None, over=lambda pool: False)


def _fifo(path, tokens=0):
    os.mkfifo(path)
    fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"+" * tokens) if tokens else None
    return fd


def _drain(loop):
    for _ in range(8):  # a completion, its `_sched`, the harvest, the settle and its deferral
        loop.call_soon(loop.stop)
        loop.run_forever()


class Rig:
    """A vault of `ceiling - 1`, the ticket FIFO, a patched bst of `builders` with `ready` elements, a controller."""

    def __init__(self, tmp_path, cap, ceiling, builders, ready, **paths):
        self.vault, self.tickets = _fifo(tmp_path / "vault", ceiling - 1), _fifo(tmp_path / "tickets")
        self.loop, self.ledger = asyncio.new_event_loop(), str(tmp_path / "ledger.jsonl")
        identity = (os.getpid(), bst_scheduler.start_time())
        self.bst = MiniBst(
            self.loop, builders, self.vault, str(tmp_path / "bst.jsonl"), True, identity, None, self.tickets
        )
        self.bst.enqueue(ready)
        _drain(self.loop)
        base = {"cpu": str(tmp_path / "x"), "memory": str(tmp_path / "y"), "seed": ceiling - 1, "patched": True}
        self.pc = PoolController(self.vault, ceiling, cap, self.ledger, base | {"tickets": self.tickets} | paths)
        self.pc.memory_gate = GATE

    def complete(self):
        self.loop.call_soon(self.bst.completed, self.bst._active_jobs[0], "OK")
        _drain(self.loop)

    def rows(self):
        with open(self.ledger, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]


def test_the_schedulers_held_count_follows_the_pool_down_within_one_release(tmp_path):
    """w0: capacity 1, ceiling 3, 16 ready, busy 3: held 2 -> 1 -> 0, each at the first release after its post."""
    rig = Rig(tmp_path, 1, 3, 16, 16)
    trace = [(rig.pc.pool, rig.bst.tokens.held, len(rig.bst._active_jobs))]
    for i in range(40):
        rig.pc.tick(3.0)
        if i % 4 == 3 and rig.bst.ready:
            posted = rig.pc._posted is not None
            held = rig.bst.tokens.held
            rig.complete()
            assert not posted or rig.bst.tokens.held == held - 1, (i, held, rig.bst.tokens.held)
        trace.append((rig.pc.pool, rig.bst.tokens.held, len(rig.bst._active_jobs)))
    rig.loop.close()
    assert trace[0] == (2, 2, 3) and trace[-1] == (0, 0, 1), trace
    booked = [row for row in rig.rows() if row.get("from") == "ticket"]
    assert [(row["cause"], row["reason"].endswith("the scheduler's release")) for row in booked] == [
        ("busy_over", True)
    ] * 2


def test_stop_books_a_ticket_spent_after_the_last_tick(tmp_path):
    rig = Rig(tmp_path, 1, 3, 16, 16)
    rig.pc.tick(3.0)  # the vault is empty: a ticket goes out
    assert rig.pc._posted is not None
    rig.complete()  # the release spends it
    rig.pc.stop()
    rig.loop.close()
    assert rig.pc.pool == 1 and [row["pool"] for row in rig.rows() if row.get("from") == "ticket"] == [1]


def test_a_cpu_cause_with_own_unknown_posts_nothing(tmp_path):
    """Stock (no decisions file, own unknown) with a ticket FIFO given: a CPU withdraw the vault cannot pay waits."""
    vault, tickets = _fifo(tmp_path / "vault"), _fifo(tmp_path / "tickets")
    pc = PoolController(vault, 8, 8, None, {"cpu": "x", "memory": "y", "seed": 7, "tickets": tickets})
    rows = [pc.tick(None, 24.0) for _ in range(4)]
    assert {(row["action"], row["cause"], row["own"]) for row in rows} == {("withdraw_held", "cpu_psi", None)}
    assert _io._count_tokens(tickets) == 0 and pc._posted is None


def test_the_memory_counter_counts_the_ticket_bookings(tmp_path):
    """Breaker a6: memory PSI 24, every token held: each withdraw is a booked ticket, counted as memory PSI's."""
    from tools.bst_native_build_tracer import count_memory_psi_withdraws

    rig = Rig(tmp_path, 8, 8, 64, 500, gate=str(tmp_path / "gate"))
    gates = []
    for _ in range(12):
        (tmp_path / "gate").unlink(missing_ok=True)  # each tick writes its own
        row = rig.pc.tick(7.0, 2.0, 24.0)
        gate = tmp_path / "gate"
        gates.append((row.get("from"), gate.read_text().strip() if gate.exists() else "unwritten"))
        rig.complete()
    rig.loop.close()
    booked = [row for row in rig.rows() if row.get("from") == "ticket"]
    assert len(booked) >= 4 and {row["cause"] for row in booked} == {"memory_psi"}
    assert count_memory_psi_withdraws(rig.ledger) == len(booked) == rig.pc.memory_psi_withdraws
    assert {gate for source, gate in gates if source == "ticket"} == {"red"}, gates  # a8: the booking tick's gate


def test_memory_psi_at_its_bound_reverses_nothing_with_tickets(tmp_path):
    """Breaker a5: memory PSI 10.5 / 9.5 alternating, busy in band, a joined giant's builds holding every token."""
    from tools.jobserver.ledger import summarize_jobserver_decisions

    rig = Rig(tmp_path, 8, 8, 64, 500)
    for i in range(80):
        rig.pc.tick(7.0, 2.0, 10.5 if i % 2 == 0 else 9.5)
        rig.complete()
    rig.loop.close()
    summary = summarize_jobserver_decisions(rig.ledger)
    counts = {(row["action"], row["cause"]): row["count"] for row in summary["by_cause"]}
    assert counts.get(("withdraw", "memory_psi"), 0) > 0 and summary["reversals"] == 0, summary


@pytest.mark.parametrize("seed", range(20))
def test_the_books_hold_every_step_under_random_ticks_and_releases(tmp_path, monkeypatch, seed):
    """e6: vault + held + W == pool after every step, W a spent ticket not yet booked; the pool moves <= 1 a tick."""
    rng = random.Random(seed)
    cap = rng.choice([1, 2, 4, 8])
    rig = Rig(tmp_path, cap, rng.choice([cap, cap + 2, 3]), rng.choice([2, 4, 16, 32]), rng.randint(1, 40))
    pc, bst, spent = rig.pc, rig.bst, [0]
    real_read = bst_scheduler.os.read

    def read(fd, n):
        data = real_read(fd, n)
        spent[0] += len(data) if fd == rig.tickets else 0
        return data

    monkeypatch.setattr(bst_scheduler, "os", jobserver_harness._Module(os, read=read))
    try:
        for _ in range(300):
            draw, before = rng.random(), pc.pool
            if draw < 0.4:
                busy, psi, mem = rng.choice([None, 0.0, cap - 0.5, cap + 3.0]), rng.choice([None, 2.0, 24.0]), None
                pc.tick(busy, psi, rng.choice([mem, mem, 24.0]))
                assert abs(before - pc.pool) <= 1
            elif draw < 0.85 and bst._active_jobs:
                rig.complete()
            elif draw < 0.95:
                bst.enqueue(rng.randint(1, 5))
                _drain(rig.loop)
            books = (_io._count_tokens(rig.vault), bst.tokens.held, spent[0] - pc.tickets_booked, pc.pool)
            assert books[0] + books[1] + books[2] == books[3] and books[2] in (0, 1), books
            assert bst.tokens.held <= max(len(bst._active_jobs) - 1, 0) + 1
    finally:
        rig.loop.close()


def _child(vault, tickets, ledger, where, park):
    spend, row = bst_scheduler.TokenResources._spend_ticket, bst_scheduler.TokenResources._row

    def parked_spend(self):
        time.sleep(park if where == "before the ticket read" else 0)
        got = spend(self)
        time.sleep(park if where == "after the ticket read" and got else 0)
        return got

    def parked_row(self, r):
        landed = row(self, r)
        time.sleep(park if where == "after the release row" and r["event"] == "release" else 0)
        return landed

    bst_scheduler.TokenResources._spend_ticket, bst_scheduler.TokenResources._row = parked_spend, parked_row
    loop = asyncio.new_event_loop()
    bst = MiniBst(loop, 32, vault, ledger, True, (os.getpid(), bst_scheduler.start_time()), None, tickets)
    bst.enqueue(10_000)

    def done():
        if bst._active_jobs:
            bst.completed(bst._active_jobs[0], "OK")
        loop.call_later(0.01, done)

    loop.call_later(0.01, done)
    loop.run_forever()


def _killed(tmp_path, seed, where, mode):
    rng = random.Random(seed)
    vault, tickets = _fifo(tmp_path / "vault", 7), _fifo(tmp_path / "tickets")
    ledger = str(tmp_path / "ledger.jsonl")
    cap, mem = (4, None) if mode == "capacity 4" else (8, 24.0)
    pc = PoolController(
        vault, 8, cap, ledger, {"cpu": "x", "memory": "y", "seed": 7, "patched": True, "tickets": tickets}
    )
    pc.memory_gate = GATE
    pid = os.fork()
    if pid == 0:  # pragma: no cover - the child never returns
        try:
            _child(vault, tickets, ledger, where, 0.03)
        finally:
            os._exit(0)
    for _ in range(rng.randint(3, 20)):
        pc.tick(None, 24.0, mem)
        time.sleep(rng.uniform(0.0, 0.03))
    os.kill(pid, signal.SIGKILL)
    os.waitpid(pid, 0)
    pc.audit_leaks()
    for _ in range(3):
        pc.tick(None, 2.0)
    pc.stop()
    return _io._count_tokens(vault), pc.pool, pc.tickets_booked


@pytest.mark.filterwarnings("ignore:This process .* is multi-threaded:DeprecationWarning")
@pytest.mark.parametrize("mode", ["capacity 4", "memory psi 24"])
def test_a_bst_killed_in_each_ticket_window_loses_and_never_mints(tmp_path, mode):
    """Breaker a4b at ceiling 8: SIGKILL before the ticket read, after the release row, after the ticket read."""
    runs = collections.Counter()
    for where in ("before the ticket read", "after the release row", "after the ticket read"):
        for seed in range(4):
            (tmp_path / where / str(seed)).mkdir(parents=True)
            vault, pool, booked = _killed(tmp_path / where / str(seed), seed, where, mode)
            assert vault <= pool, f"{where}, seed {seed}: vault {vault} > pool {pool}: minted"
            runs["booked"] += booked
    assert runs["booked"] > 0, "no ticket was booked: the windows were never reached"


def test_the_patch_pops_the_tickets_and_names_an_unopened_one(tmp_path, capsys):
    from tools.jobserver import bst_patch

    env = {"BGA_BST_PATCH_TICKETS": str(tmp_path / "plain")}
    (tmp_path / "plain").touch()
    assert bst_patch.tickets_fd(env) is None and env == {}
    assert capsys.readouterr().err.count("bga: bst-patch: no withdraw tickets") == 1
    os.mkfifo(tmp_path / "fifo")
    fd = bst_patch.tickets_fd({"BGA_BST_PATCH_TICKETS": str(tmp_path / "fifo")})
    assert fd is not None and not os.get_inheritable(fd) and not os.get_blocking(fd)
    os.close(fd)


def test_the_pool_makes_the_fifo_outside_the_bind_only_when_patched(tmp_path):
    from tools.jobserver.lifecycle import Pool, PoolSpec

    for patched in (False, True):
        scratch = tmp_path / str(patched)
        scratch.mkdir()
        with Pool(PoolSpec(4, str(scratch), capacity=4, patched=patched)) as pool:
            path = pool.env()["BGA_BST_PATCH_TICKETS"]
            assert (path is not None) == patched
            if patched:
                assert not path.startswith(str(scratch)) and os.stat(os.path.dirname(path)).st_mode & 0o777 == 0o700
                assert pool._controller.tickets is not None
            pool.stop()
        assert path is None or not os.path.lexists(os.path.dirname(path))


@pytest.mark.parametrize("seed", range(20))
def test_a_seeded_walk_with_bst_patched_and_tickets_holds_the_books(tmp_path, monkeypatch, seed):
    """The walk's scheduler arm with tickets: W in the books, each post's rule and each booking checked."""
    harness = jobserver_harness.walk(tmp_path, monkeypatch, seed, steps=300, scheduler=True, rule=True)
    assert harness.judged["quiescent"] > 0 and harness.control_rows > 0, "a walk that judged nothing"
