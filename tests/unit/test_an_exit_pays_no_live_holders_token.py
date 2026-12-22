"""UX-2083: a holder that outlives its element's exit keeps its token until it releases or dies: real FIFOs, real
processes, the broker driven directly, with and without a decisions file."""

import itertools
import os
import signal
import subprocess
import time

import pytest

from tests.unit.test_a_proxy_token_is_refunded_once_by_the_fifo_it_left import make_rig  # noqa: F401
from tests.unit.test_an_unread_ledger_decides_no_byte import _fail_opens
from tools.jobserver import broker as broker_mod

MODES = pytest.mark.parametrize("mode", ["nodec", "dec"])


def _tick(rig):
    rig.broker.poll() if rig.mode == "dec" else rig.broker.tick()


def _say_release(rig, pid, tokens=1):
    fifo = rig.ident(rig.proxy["e"])
    rig.row(rig.ledger, event="release", pid=pid, tool="make", tokens=tokens, element="e", fifo=fifo, t=time.time())


def _exited(rig, holders=1):
    """e runs, `holders` host processes take one token each, e exits; ticks past the claim's wait."""
    rig.start()
    rig.broker.tick()
    procs = [rig.sleeper() for _ in range(holders)]
    for proc in procs:
        rig.take(rig.proxy["e"], proc.pid, element="e")
    rig.exit()
    for _ in range(4):
        _tick(rig)
    return procs


def _books(rig):
    return rig.peek(rig.vault), rig.broker.surplus, rig.broker.debt.get("e", {})


@MODES
def test_a_release_after_the_exit_is_no_mint(make_rig, mode):  # noqa: F811
    rig = make_rig(mode=mode)
    (holder,) = _exited(rig)
    assert _books(rig) == (rig.pool - 1, 0, {"unclaimed": 1}), "the exit paid a token its holder still has"
    _say_release(rig, holder.pid)
    os.write(rig.proxy["e"], b"+")
    _tick(rig)
    assert _books(rig) == (rig.pool, 0, {})
    os.write(rig.proxy["e"], b"+")  # no release row, no token owed: a mint
    rig.broker.stop()
    assert (rig.broker.surplus, rig.count(rig.vault)) == (1, rig.pool)


@MODES
def test_a_dead_holder_beside_a_live_one_is_paid_alone(make_rig, mode):  # noqa: F811
    rig = make_rig(mode=mode)
    live, dead = _exited(rig, 2)
    rig.reap(dead)
    for _ in range(4):
        _tick(rig)
    assert _books(rig) == (rig.pool - 1, 0, {"unclaimed": 1})
    rig.reap(live)
    for _ in range(4):
        _tick(rig)
    assert _books(rig) == (rig.pool, 0, {})
    assert [row["pid"] for row in rig.rows("closed")] == [dead.pid, live.pid], "each hold closes with its own payment"


@MODES
@pytest.mark.parametrize("ends", ["continued", "killed"])
@pytest.mark.parametrize("said", ["before the exit", "after the exit"])
def test_a_holder_between_its_row_and_its_byte_still_holds(make_rig, mode, ends, said):  # noqa: F811
    """Its release row is down, its byte is not: running or stopped, it is owed; killed there, it is paid once."""
    rig = make_rig(mode=mode)
    if said == "after the exit":
        (holder,) = _exited(rig)
        _say_release(rig, holder.pid)
    else:
        rig.start()
        rig.broker.tick()
        holder = rig.sleeper()
        rig.take(rig.proxy["e"], holder.pid, element="e")
        _say_release(rig, holder.pid)
        rig.exit()
    holder.send_signal(signal.SIGSTOP)
    for _ in range(4):
        _tick(rig)
    books = _books(rig)
    holder.send_signal(signal.SIGCONT)
    assert books == (rig.pool - 1, 0, {"unclaimed": 1})
    if ends == "continued":
        os.write(rig.proxy["e"], b"+")
    holder.kill()
    holder.wait()
    for _ in range(4):
        _tick(rig)
    assert _books(rig) == (rig.pool, 0, {})


def test_a_byte_written_as_its_holder_dies_is_read_before_the_rest_is_paid(make_rig, monkeypatch):  # noqa: F811
    """The holder gives back and exits between the drain's read and its look, so the look must come first."""
    rig = make_rig()
    rig.start()
    rig.broker.tick()
    holder = rig.sleeper()
    rig.take(rig.proxy["e"], holder.pid, element="e")
    real = broker_mod._read_tokens

    def gone_after(fd, *args, **kwargs):
        got = real(fd, *args, **kwargs)
        if fd == rig.proxy["e"] and not got and holder.poll() is None:
            _say_release(rig, holder.pid)
            os.write(fd, b"+")
            rig.reap(holder)
        return got

    monkeypatch.setattr(broker_mod, "_read_tokens", gone_after)
    rig.exit()
    _tick(rig)
    _tick(rig)
    assert _books(rig) == (rig.pool, 0, {})
    rig.broker.stop()
    assert (rig.broker.surplus, rig.peek(rig.vault)) == (0, rig.pool), "paid at its death, and its byte a mint"


STEPS = ("release", "claim", "expire")


@pytest.mark.parametrize("order", itertools.permutations(STEPS), ids="-".join)
def test_no_order_of_a_claim_and_a_late_release_mints(make_rig, order):  # noqa: F811
    rig = make_rig(mode="dec")
    rig.start()
    rig.broker.tick()
    holder = rig.sleeper()
    rig.take(rig.proxy["e"], holder.pid)
    rig.exit()
    for step in order:
        if step == "release":
            _say_release(rig, holder.pid)
            os.write(rig.proxy["e"], b"+")
        elif step == "claim":
            rig.start(nonce="n2")
        else:
            for _ in range(3):
                _tick(rig)
    rig.exit()
    rig.broker.stop()
    assert (rig.count(rig.vault), rig.broker.surplus) == (rig.pool, 0), order


@MODES
def test_stop_pays_a_token_its_holder_never_gave_back(make_rig, mode):  # noqa: F811
    rig = make_rig(mode=mode)
    _exited(rig)
    rig.broker.stop()
    assert (rig.count(rig.vault), rig.broker.surplus) == (rig.pool, 0)


@MODES
def test_a_mint_beside_a_rowless_tokens_payment_is_named(make_rig, mode):  # noqa: F811
    """The sandbox's own client took a token and died before its row: paying it closes the room it left open."""
    rig = make_rig(mode=mode)
    rig.start()
    rig.broker.tick()
    holder = rig.sleeper()
    rig.take(rig.proxy["e"], holder.pid, element="e")
    rig.take(rig.proxy["e"], 0, write_row=False)
    rig.exit()
    for _ in range(4):
        _tick(rig)
    assert _books(rig) == (rig.pool - 1, 0, {"unclaimed": 1})
    os.write(rig.proxy["e"], b"+")
    for _ in range(4):
        _tick(rig)
    assert _books(rig) == (rig.pool - 1, 1, {"unclaimed": 1}), "a mint repaid a live holder's token"
    _say_release(rig, holder.pid)
    os.write(rig.proxy["e"], b"+")
    _tick(rig)
    assert _books(rig) == (rig.pool, 1, {})


@MODES
@pytest.mark.parametrize("opens", [range(1, 12), (2,)], ids=["both counts", "the count after the bytes"])
def test_a_mint_parked_by_a_failed_read_closes_no_live_hold(make_rig, monkeypatch, mode, opens):  # noqa: F811
    rig = make_rig(mode=mode)
    (holder,) = _exited(rig)
    _fail_opens(monkeypatch, rig.ledger, opens)
    os.write(rig.proxy["e"], b"+")
    _tick(rig)
    assert _books(rig) == (rig.pool - 1, 0, {"undecided": 1})
    for _ in range(12):
        _tick(rig)
    assert _books(rig) == (rig.pool - 1, 1, {"unclaimed": 1})
    assert rig.rows("closed") == [] and rig.broker._holders.holds, "the live hold was closed"
    _say_release(rig, holder.pid)
    os.write(rig.proxy["e"], b"+")
    _tick(rig)
    assert _books(rig) == (rig.pool, 1, {})


@MODES
@pytest.mark.parametrize("opens", [1, 2, 4, 30])
def test_an_exit_behind_an_unread_ledger_pays_nothing(make_rig, monkeypatch, mode, opens):  # noqa: F811
    """The holder's acquire row is down and unread: whoever holds the token is unknown until a good read."""
    rig = make_rig(mode=mode)
    rig.start()
    rig.broker.tick()
    holder = rig.sleeper()
    rig.take(rig.proxy["e"], holder.pid, element="e")
    _fail_opens(monkeypatch, rig.ledger, range(1, opens + 1))
    rig.exit()
    for _ in range(opens + 4):
        _tick(rig)
        assert _books(rig) == (rig.pool - 1, 0, {"unclaimed": 1})
    rig.reap(holder)
    for _ in range(4):
        _tick(rig)
    assert _books(rig) == (rig.pool, 0, {})


def test_bytes_parked_at_a_claim_are_read_once_more_and_lent(make_rig, monkeypatch):  # noqa: F811
    """One failed read must not take the pool out for the next sandbox's life."""
    rig = make_rig(mode="dec")
    (holder,) = _exited(rig)
    _say_release(rig, holder.pid)
    os.write(rig.proxy["e"], b"+")
    _fail_opens(monkeypatch, rig.ledger, (1, 2, 3, 4))
    _tick(rig)
    assert rig.broker.debt["e"] == {"undecided": 1}
    monkeypatch.undo()
    rig.start(nonce="n2", max_jobs=9)
    _tick(rig)
    assert (rig.peek(rig.proxy["e"]), rig.broker.surplus, rig.broker.debt) == (rig.pool, 0, {})


def test_a_claim_before_a_failed_close_is_redone_closes_no_live_hold(make_rig, monkeypatch):  # noqa: F811
    rig = make_rig(mode="dec")
    live, dead = _exited(rig, 2)
    rig.reap(dead)
    _tick(rig)  # the drain's look finds it gone; the next poll pays it
    real = rig.broker._closed_tail
    monkeypatch.setattr(rig.broker, "_closed_tail", lambda read=True: None)
    _tick(rig)
    assert _books(rig) == (rig.pool - 1, 0, {"unclaimed": 1}) and rig.broker._unclosed == {"e"}
    monkeypatch.setattr(rig.broker, "_closed_tail", real)
    rig.start(nonce="n2")
    for _ in range(3):
        _tick(rig)
    assert [row["pid"] for row in rig.rows("closed")] == [dead.pid]
    rig.exit()
    for _ in range(4):
        _tick(rig)
    assert _books(rig) == (rig.pool - 1, 0, {"unclaimed": 1})
    _say_release(rig, live.pid)
    os.write(rig.proxy["e"], b"+")
    _tick(rig)
    assert _books(rig) == (rig.pool, 0, {})


def test_a_byte_still_in_flight_across_a_claim_is_no_mint(make_rig):  # noqa: F811
    rig = make_rig(mode="dec")
    (holder,) = _exited(rig)
    _say_release(rig, holder.pid)
    rig.start(nonce="n2")
    _tick(rig)
    rig.exit()
    for _ in range(4):
        _tick(rig)
    assert _books(rig) == (rig.pool - 1, 0, {"unclaimed": 1})
    os.write(rig.proxy["e"], b"+")
    _tick(rig)
    assert _books(rig) == (rig.pool, 0, {})


@MODES
def test_a_holder_that_gave_everything_back_hides_no_dead_one(make_rig, mode):  # noqa: F811
    rig = make_rig(mode=mode)
    live, dead = _exited(rig, 2)
    _say_release(rig, live.pid)
    os.write(rig.proxy["e"], b"+")
    _tick(rig)
    rig.reap(dead)
    for _ in range(4):
        _tick(rig)
    assert live.poll() is None and _books(rig) == (rig.pool, 0, {})


def test_an_acquire_row_landing_before_the_payment_is_a_holders(make_rig):  # noqa: F811
    """Its byte left before the exit's drain, its row landed after: the look at the payment finds it."""
    rig = make_rig(mode="dec")
    rig.start()
    rig.broker.tick()
    holder = rig.sleeper()
    rig.take(rig.proxy["e"], holder.pid, write_row=False)
    rig.exit()
    fifo = rig.ident(rig.proxy["e"])
    rig.row(rig.ledger, event="acquire", pid=holder.pid, tool="make", tokens=1, element="e", fifo=fifo, t=time.time())
    rig.broker.tick()  # its audit reads the row
    for _ in range(6):
        _tick(rig)
    assert _books(rig) == (rig.pool - 1, 0, {"unclaimed": 1})


@MODES
def test_a_give_back_between_the_look_and_the_read_hides_no_dead_holder(make_rig, monkeypatch, mode):  # noqa: F811
    rig = make_rig(mode=mode)
    rig.start()
    rig.broker.tick()
    live, dead = rig.sleeper(), rig.sleeper()
    for proc in (live, dead):
        rig.take(rig.proxy["e"], proc.pid, element="e")
    rig.reap(dead)
    real, said = broker_mod._read_tokens, []

    def gives_back_first(fd, *args, **kwargs):
        if fd == rig.proxy["e"] and not said:
            said.append(_say_release(rig, live.pid))
            os.write(fd, b"+")
        return real(fd, *args, **kwargs)

    monkeypatch.setattr(broker_mod, "_read_tokens", gives_back_first)
    rig.exit()
    for _ in range(4):
        _tick(rig)
    assert said and live.poll() is None and _books(rig) == (rig.pool, 0, {})


@MODES
def test_a_byte_written_behind_an_unread_exit_is_read_before_the_rest_is_paid(make_rig, monkeypatch, mode):  # noqa: F811
    """The exit's read failed and the holder gave back and died before the next: its byte is still in the proxy."""
    rig = make_rig(mode=mode)
    rig.start()
    rig.broker.tick()
    holder = rig.sleeper()
    _fail_opens(monkeypatch, rig.ledger, (1, 2))
    rig.take(rig.proxy["e"], holder.pid, element="e")
    rig.exit()
    _say_release(rig, holder.pid)
    os.write(rig.proxy["e"], b"+")
    rig.reap(holder)
    if mode == "dec":
        rig.broker._scan_decisions()
        rig.broker._scan_decisions()
    rig.broker._expire("e")
    for _ in range(4):
        _tick(rig)
    rig.broker.stop()
    assert (rig.broker.surplus, rig.peek(rig.vault)) == (0, rig.pool)


def test_a_long_ledgers_released_holders_are_kept_only_while_they_live(make_rig):  # noqa: F811
    rig = make_rig()
    live = rig.sleeper()
    dead = subprocess.Popen(["true"])
    dead.wait()
    rows = [{"event": "acquire"}, {"event": "release"}]
    for start in range(1, 2001):
        for row in rows:
            pid = live.pid if start == 1 else dead.pid
            stamp = {} if start == 1 else {"start": start}
            rig.row(rig.ledger, **row, **stamp, pid=pid, tool="make", tokens=1, element="e", t=1.0)
    holders = rig.broker._holders
    holders.refresh()
    assert (live.pid, "", "") in holders.let_go and len(holders.let_go) <= 256
