"""UX-2083: a holder that outlives its element's exit keeps its token until it releases or dies: real FIFOs, real
processes, the broker driven directly, with and without a decisions file."""

import inspect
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


def _say_release(rig, pid, tokens=1, element="e"):
    fifo = rig.ident(rig.proxy["e"])
    rig.row(rig.ledger, event="release", pid=pid, tool="make", tokens=tokens, element=element, fifo=fifo, t=time.time())


def _exited(rig, holders=1, element="e"):
    """e runs, `holders` host processes take one token each, e exits; ticks past the claim's wait."""
    rig.start()
    rig.broker.tick()
    procs = [rig.sleeper() for _ in range(holders)]
    for proc in procs:
        rig.take(rig.proxy["e"], proc.pid, element=element)
    rig.exit()
    for _ in range(4):
        _tick(rig)
    return procs


def _refuse(unreadable):
    real = broker_mod._read_tokens

    def read(fd, count):
        if fd == unreadable:
            raise OSError(5, "EIO")
        return real(fd, count)

    return read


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
@pytest.mark.parametrize("element", ["e", ""], ids=["tagged", "untagged"])
def test_a_dead_holder_beside_a_live_one_is_paid_alone(make_rig, mode, element):  # noqa: F811
    rig = make_rig(mode=mode)
    live, dead = _exited(rig, 2, element)
    rig.reap(dead)
    for _ in range(4):
        _tick(rig)
    assert _books(rig) == (rig.pool - 1, 0, {"unclaimed": 1})
    assert [row["pid"] for row in rig.rows("closed")] == [dead.pid]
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


@pytest.mark.parametrize("said", ["before the exit", "with the byte"])
def test_a_byte_written_as_its_holder_dies_is_read_before_the_rest_is_paid(make_rig, monkeypatch, said):  # noqa: F811
    """The holder gives back and exits between the drain's read and its look, so the look must come first."""
    rig = make_rig()
    rig.start()
    rig.broker.tick()
    holder = rig.sleeper()
    rig.take(rig.proxy["e"], holder.pid, element="e")
    if said == "before the exit":
        _say_release(rig, holder.pid)
    real = broker_mod._read_tokens

    def gone_after(fd, *args, **kwargs):
        got = real(fd, *args, **kwargs)
        if fd == rig.proxy["e"] and not got and holder.poll() is None:
            if said != "before the exit":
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
@pytest.mark.parametrize("element", ["e", ""], ids=["tagged", "untagged"])
@pytest.mark.parametrize("seen", ["lent", "seen", "unread", "proxy unread"])
def test_a_stop_closes_every_hold_it_pays(make_rig, monkeypatch, mode, element, seen):  # noqa: F811
    """Its holder alive, its element still lent, or its exit seen: the final row balances."""
    rig = make_rig(mode=mode)
    rig.start()
    rig.broker.tick()
    rig.take(rig.proxy["e"], rig.sleeper().pid, element=element)
    if seen != "lent":
        rig.exit()
        _tick(rig)
    rig.row(rig.ledger, event="final", source="controller", vault=0, pool=rig.pool, balanced=None, t=time.time())
    if seen == "unread":
        _fail_opens(monkeypatch, rig.ledger, (1,))
    if seen == "proxy unread":
        monkeypatch.setattr(broker_mod, "_read_tokens", _refuse(rig.proxy["e"]))
    rig.broker.stop()
    (final,) = (row for row in rig.rows("final") if row["source"] == "broker")
    assert (final["balanced"], final["vault"], final["outstanding"], final["debt"]) == (True, rig.pool, 0, 0)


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
    rig.start()
    rig.broker.tick()
    live = rig.sleeper()
    rig.take(rig.proxy["e"], live.pid, element="e")
    rig.take(rig.proxy["e"], 0, write_row=False)  # the sandbox's own, no row: the next poll pays it
    rig.exit()
    real = rig.broker._closed_tail
    monkeypatch.setattr(rig.broker, "_closed_tail", lambda read=True: None)
    _tick(rig)
    assert _books(rig) == (rig.pool - 1, 0, {"unclaimed": 1}) and set(rig.broker._unclosed) == {"e"}
    monkeypatch.setattr(rig.broker, "_closed_tail", real)
    rig.start(nonce="n2")
    for _ in range(3):
        _tick(rig)
    assert rig.rows("closed") == [] and rig.broker._unclosed == {}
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


@pytest.mark.parametrize("element", ["e", ""], ids=["tagged", "untagged"])
@pytest.mark.parametrize("dies", ["before the claim", "after the claim"])
@pytest.mark.parametrize("partly", [False, True], ids=["exited before", "a dead one paid"])
def test_a_holder_whose_tokens_a_claim_lent_on_is_refunded_to_the_proxy(make_rig, element, dies, partly):  # noqa: F811
    """An untagged holder of an element that exited once is not a paid one: its token was lent on, never refunded."""
    rig = make_rig(mode="dec")
    if not partly:
        rig.start(nonce="n0")
        rig.exit()
        _tick(rig)
    holder, *dead = _exited(rig, 1 + partly, element)
    for proc in dead:
        rig.reap(proc)
        for _ in range(3):
            _tick(rig)
    assert _books(rig) == (rig.pool - 1, 0, {"unclaimed": 1})
    if dies == "before the claim":
        rig.reap(holder)
        rig.broker._audit_wrapper_leaks({})  # the audit meets it before any look or payment
    rig.start(nonce="n2", max_jobs=9)
    _tick(rig)
    if dies == "after the claim":
        assert rig.peek(rig.proxy["e"]) == rig.pool - 1
        rig.reap(holder)
        _tick(rig)
    assert (rig.peek(rig.proxy["e"]), rig.peek(rig.vault), rig.broker.surplus) == (rig.pool, 0, 0)
    rig.exit()
    for _ in range(4):
        _tick(rig)
    assert _books(rig) == (rig.pool, 0, {})


def test_a_hold_an_exit_paid_is_not_refunded_after_the_next_start(make_rig):  # noqa: F811
    """Two exits of one element, the first's holder still unclaimed at the second: one payment closes both holds."""
    rig = make_rig(mode="nodec")
    first = _exited(rig)[0]
    rig.start(nonce="n2")
    rig.broker.tick()
    second = rig.sleeper()
    rig.take(rig.proxy["e"], second.pid, element="e")
    rig.reap(first)
    rig.reap(second)
    rig.exit()
    rig.start(nonce="n3")
    for _ in range(3):
        rig.broker.tick()
    assert rig.peek(rig.vault) + rig.peek(rig.proxy["e"]) == rig.pool


@MODES
def test_a_token_handed_on_is_paid_when_its_second_holder_dies(make_rig, mode):  # noqa: F811
    """The first gave it back and lives; the second took that byte before any look: the first hides no dead one."""
    rig = make_rig(mode=mode)
    (first,) = _exited(rig)
    _say_release(rig, first.pid)
    os.write(rig.proxy["e"], b"+")
    second = rig.sleeper()
    rig.take(rig.proxy["e"], second.pid, element="e")
    for _ in range(3):
        _tick(rig)
    assert _books(rig) == (rig.pool - 1, 0, {"unclaimed": 1})
    rig.reap(second)
    for _ in range(4):
        _tick(rig)
    assert first.poll() is None and _books(rig) == (rig.pool, 0, {})


def _hand_over(rig, giver, taker, slow=False):
    """`giver`'s token goes to `taker` through the proxy and a tick runs; `slow`: its row lands after that tick."""
    _say_release(rig, giver.pid)
    os.write(rig.proxy["e"], b"+")
    rig.take(rig.proxy["e"], taker.pid, element="e", write_row=not slow)
    _tick(rig)
    if slow:
        fifo = rig.ident(rig.proxy["e"])
        rig.row(rig.ledger, event="acquire", pid=taker.pid, tool="make", tokens=1, element="e", fifo=fifo, t=1.0)


@MODES
@pytest.mark.parametrize("leaves", [False, True], ids=["they stay", "each gone after its own"])
@pytest.mark.parametrize("slow", [False, True], ids=["row first", "row after the tick"])
def test_a_busy_proxy_does_not_put_off_a_dead_holders_payment(make_rig, mode, leaves, slow):  # noqa: F811
    """A token is handed on between every two ticks, and may meet each one with its row still to come: the dead
    holder's comes home, nothing else does, and only the dead one's hold closes."""
    rig = make_rig(mode=mode)
    rig.start()
    rig.broker.tick()
    dead, giver = rig.sleeper(), rig.sleeper()
    for proc in (giver, dead):
        rig.take(rig.proxy["e"], proc.pid, element="e")
    rig.exit()
    rig.reap(dead)
    for _ in range(12):
        taker = rig.sleeper()
        _hand_over(rig, giver, taker, slow)
        if leaves:
            rig.reap(giver)
        giver = taker
        assert rig.peek(rig.vault) <= rig.pool - 1 and rig.broker.surplus == 0, "a live client's token was paid"
    assert rig.peek(rig.vault) == rig.pool - 1
    assert [row["pid"] for row in rig.rows("closed")] == [dead.pid]
    _say_release(rig, giver.pid)
    os.write(rig.proxy["e"], b"+")
    for _ in range(3):
        _tick(rig)
    assert _books(rig) == (rig.pool, 0, {})


@MODES
@pytest.mark.parametrize("element", ["e", ""], ids=["tagged", "untagged"])
@pytest.mark.parametrize("held", [0, 1])
def test_an_exit_whose_proxy_cannot_be_read_closes_no_hold(make_rig, monkeypatch, mode, element, held):  # noqa: F811
    """The exit's drain fails whole: who lives is unknown, and the next look decides - nothing paid, no hold closed."""
    rig = make_rig(mode=mode)
    rig.start()
    rig.broker.tick()
    if held:
        holder = rig.sleeper()
        rig.take(rig.proxy["e"], holder.pid, element=element)
    real, fails = broker_mod._read_tokens, [1]

    def flaky(fd, count):
        if fd == rig.proxy["e"] and fails:
            fails.pop()
            raise OSError(5, "EIO")
        return real(fd, count)

    monkeypatch.setattr(broker_mod, "_read_tokens", flaky)
    rig.exit()
    assert not fails and rig.rows("closed") == []
    for _ in range(5):
        _tick(rig)
    assert _books(rig) == (rig.pool - held, 0, {"unclaimed": 1} if held else {})
    assert rig.rows("closed") == []
    assert held or not rig.broker._deferred, "an exit with nothing left owed still waits"
    if held:
        _say_release(rig, holder.pid, element=element)
        os.write(rig.proxy["e"], b"+")
        for _ in range(3):
            _tick(rig)
        assert _books(rig) == (rig.pool, 0, {})


def test_a_close_that_could_not_read_the_ledger_is_done_by_the_next_read(make_rig, monkeypatch):  # noqa: F811
    """UX-1528: every byte is home, one dead holder's row open: the audit must not pay it before the close."""
    rig = make_rig(mode="dec")
    rig.start()
    rig.broker.tick()
    holder = rig.sleeper()
    rig.take(rig.proxy["e"], holder.pid, element="e")
    os.write(rig.proxy["e"], b"+")  # its byte is back, its release row refused
    rig.reap(holder)
    real = rig.broker._holders.refresh

    def refresh():
        closing = any(frame.function == "_closed_tail" for frame in inspect.stack())
        return None if closing and rig.broker.rows_fail else real()

    rig.broker.rows_fail = True
    monkeypatch.setattr(rig.broker._holders, "refresh", refresh)
    rig.exit()
    assert set(rig.broker._unclosed) == {"e"} and rig.rows("closed") == []
    rig.broker.rows_fail = False
    _tick(rig)
    assert _books(rig) == (rig.pool, 0, {})
    assert [row["pid"] for row in rig.rows("closed")] == [holder.pid] and rig.rows("leaked") == []


def test_a_ledger_started_over_leaves_a_live_holder_its_token(make_rig):  # noqa: F811
    """Its acquire row is gone with the old file; dead, it may have handed its token on by a row that went (UX-2613), so
    the exit pays at the stop."""
    rig = make_rig(mode="dec")
    (holder,) = _exited(rig)
    os.truncate(rig.ledger, 0)
    for _ in range(4):
        _tick(rig)
    assert rig.broker._holders.restarts and _books(rig) == (rig.pool - 1, 0, {"unclaimed": 1})
    rig.reap(holder)
    for _ in range(4):
        _tick(rig)
    assert _books(rig) == (rig.pool - 1, 0, {"unclaimed": 1})
    rig.broker.stop()
    assert _books(rig) == (rig.pool, 0, {})


def test_a_ledger_read_again_counts_its_give_backs_once(make_rig):  # noqa: F811
    rig = make_rig()
    holder = rig.sleeper()
    rig.take(rig.vault, holder.pid)
    _say_release(rig, holder.pid)
    rig.broker._holders.refresh()
    before = {key: dict(gave) for key, gave in rig.broker._holders.let_go.items()}
    copy = rig.ledger.with_suffix(".new")
    copy.write_text(rig.ledger.read_text() + "\n")
    copy.replace(rig.ledger)
    rig.broker._holders.refresh()
    assert rig.broker._holders.restarts and rig.broker._holders.let_go == before != {}


def test_a_late_row_of_a_paid_token_is_not_refunded_as_one_lent_on(make_rig):  # noqa: F811
    """The holder's first token was lent on to sandbox 2; its second, taken there, exit 2 paid before its row."""
    rig = make_rig(mode="dec")
    (holder,) = _exited(rig, 1, "")
    rig.start(nonce="n2", max_jobs=9)
    _tick(rig)
    _say_release(rig, holder.pid, element="")
    os.write(rig.proxy["e"], b"+")
    rig.take(rig.proxy["e"], holder.pid, write_row=False)
    rig.exit()
    rig.reap(holder)
    for _ in range(4):
        _tick(rig)
    assert _books(rig) == (rig.pool, 0, {})
    fifo = rig.ident(rig.proxy["e"])
    rig.row(rig.ledger, event="acquire", pid=holder.pid, tool="make", tokens=1, element="", fifo=fifo, t=time.time())
    rig.start(nonce="n3", max_jobs=9)
    for _ in range(3):
        _tick(rig)
    assert rig.peek(rig.vault) + rig.peek(rig.proxy["e"]) == rig.pool


@pytest.mark.parametrize("opens", [(1,), (1, 2), (2,)], ids=str)
def test_a_stop_reads_the_ledger_again_before_it_names_a_mint(make_rig, monkeypatch, opens):  # noqa: F811
    rig = make_rig(mode="dec")
    (holder,) = _exited(rig)
    _say_release(rig, holder.pid)
    os.write(rig.proxy["e"], b"+")
    _fail_opens(monkeypatch, rig.ledger, opens)
    rig.broker.stop()
    assert (rig.broker.surplus, rig.count(rig.vault)) == (0, rig.pool)


def test_a_claim_reads_who_holds_what_it_lends_on(make_rig):  # noqa: F811
    """The token changed hands since the last poll, and the next sandbox's row lands first."""
    rig = make_rig(mode="dec")
    rig.start(nonce="n0")
    rig.exit()
    _tick(rig)
    (first,) = _exited(rig, 1, "")
    _say_release(rig, first.pid, element="")
    os.write(rig.proxy["e"], b"+")
    second = rig.sleeper()
    rig.take(rig.proxy["e"], second.pid)
    rig.start(nonce="n2", max_jobs=9)
    _tick(rig)
    rig.reap(second)
    _tick(rig)
    assert (rig.peek(rig.proxy["e"]), rig.broker.surplus) == (rig.pool, 0)


@pytest.mark.parametrize("claimed", [False, True], ids=["exited", "claimed"])
def test_a_token_paid_before_its_row_landed_is_not_paid_again(make_rig, claimed):  # noqa: F811
    """Two rows name one unpaid token, a live holder's: the other's death pays nothing, nor in the next sandbox."""
    rig = make_rig(mode="dec")
    rig.start()
    rig.broker.tick()
    holder, late = rig.sleeper(), rig.sleeper()
    rig.take(rig.proxy["e"], holder.pid)
    rig.take(rig.proxy["e"], late.pid, write_row=False)
    rig.exit()
    for _ in range(4):
        _tick(rig)
    assert _books(rig) == (rig.pool - 1, 0, {"unclaimed": 1})
    rig.row(
        rig.ledger, event="acquire", pid=late.pid, tool="make", tokens=1, element="", fifo=rig.ident(rig.proxy["e"])
    )
    if claimed:
        rig.start(nonce="n2", max_jobs=9)
        _tick(rig)
    rig.reap(late)
    for _ in range(3):
        _tick(rig)
    assert rig.peek(rig.proxy["e"]) + rig.peek(rig.vault) == rig.pool - 1


@pytest.mark.parametrize("read", [1, 2], ids=["took", "gave"])
def test_a_look_whose_count_failed_is_taken_again(make_rig, monkeypatch, read):  # noqa: F811
    """One gave back and lives, one is the sandbox's, that no audit can judge: a failed count hides neither's end."""
    rig = make_rig(mode="dec")
    rig.start()
    rig.broker.tick()
    live, inner = rig.sleeper(), {"inv": str(os.getpid()), "pidns": "pid:[1]"}
    rig.take(rig.proxy["e"], live.pid, element="e")
    rig.take(rig.proxy["e"], 5, element="e", **inner)
    _say_release(rig, live.pid)
    os.write(rig.proxy["e"], b"+")
    real, seen = rig.broker._counts, []

    def counts(element):
        found = real(element)
        seen.append(element)
        if len(seen) == read:
            rig.broker._holders.unread = True
            return None
        return found

    monkeypatch.setattr(rig.broker, "_counts", counts)
    rig.exit()
    for _ in range(4):
        _tick(rig)
    assert live.poll() is None and _books(rig) == (rig.pool, 0, {})


@pytest.mark.parametrize("element", ["e", ""], ids=["tagged", "untagged"])
@pytest.mark.parametrize("ends", ["stop", "its holder"])
def test_a_claim_reads_the_proxy_its_exit_could_not(make_rig, monkeypatch, element, ends):  # noqa: F811
    rig = make_rig(mode="dec")
    rig.start(nonce="n0")
    rig.exit()
    _tick(rig)
    rig.start()
    rig.broker.tick()
    holder = rig.sleeper()
    rig.take(rig.proxy["e"], holder.pid, element=element)
    with monkeypatch.context() as patch:
        patch.setattr(broker_mod, "_read_tokens", _refuse(rig.proxy["e"]))
        rig.exit()
    rig.start(nonce="n2", max_jobs=9)
    _tick(rig)
    if ends == "its holder":
        rig.reap(holder)
        _tick(rig)
        assert rig.peek(rig.proxy["e"]) == rig.pool
    rig.row(rig.ledger, event="final", source="controller", vault=0, pool=rig.pool, balanced=None, t=time.time())
    rig.broker.stop()
    (final,) = (row for row in rig.rows("final") if row["source"] == "broker")
    assert (final["balanced"], final["vault"], final["outstanding"], final["debt"]) == (True, rig.pool, 0, 0)


@MODES
@pytest.mark.parametrize("order", [("e", "f"), ("f", "e")], ids="-".join)
def test_a_stop_closes_one_holders_tokens_of_two_proxies(make_rig, mode, order):  # noqa: F811
    rig = make_rig(mode=mode, elements=("e", "f"))
    for name in order:
        rig.start(name, nonce=name, max_jobs=2)
    rig.broker.tick()
    holder = rig.sleeper()
    for name in order:
        rig.take(rig.proxy[name], holder.pid)
    rig.row(rig.ledger, event="final", source="controller", vault=0, pool=rig.pool, balanced=None, t=time.time())
    rig.broker.stop()
    (final,) = (row for row in rig.rows("final") if row["source"] == "broker")
    assert (final["balanced"], final["vault"], final["outstanding"]) == (True, rig.pool, 0)


def test_a_dead_holders_hold_is_closed_with_its_payment(make_rig, monkeypatch):  # noqa: F811
    """The exit's proxy is unreadable for three ticks: its tokens are not placed, so no hold is closed as paid."""
    rig = make_rig(mode="dec")
    rig.start()
    rig.broker.tick()
    holder = rig.sleeper()
    rig.take(rig.proxy["e"], holder.pid, element="e")
    rig.reap(holder)
    with monkeypatch.context() as patch:
        patch.setattr(broker_mod, "_read_tokens", _refuse(rig.proxy["e"]))
        rig.exit()
        for _ in range(3):
            _tick(rig)
        assert rig.rows("closed") == [] and rig.broker.debt["e"].keys() == {"undrained"}
    _tick(rig)
    assert _books(rig) == (rig.pool, 0, {}) and [row["pid"] for row in rig.rows("closed")] == [holder.pid]


def test_a_dead_holder_is_paid_after_the_decisions_file_started_over(make_rig):  # noqa: F811
    """A live sandbox's row may be lost, so nothing else is paid before the stop (UX-1656): its own row names it."""
    rig = make_rig(mode="dec")
    (holder, other) = _exited(rig, 2)
    os.truncate(rig.decisions, 0)
    for _ in range(3):
        _tick(rig)
    rig.reap(holder)
    for _ in range(3):
        _tick(rig)
    assert rig.broker._decisions_at.restarts and other.poll() is None
    assert _books(rig) == (rig.pool - 1, 0, {"unclaimed": 1})


def test_a_payment_that_cannot_read_the_ledger_waits(make_rig, monkeypatch):  # noqa: F811
    """The look counted; the holder's row landed since, and the read that would show it fails."""
    rig = make_rig(mode="dec")
    rig.start()
    rig.broker.tick()
    holder = rig.sleeper()
    rig.take(rig.proxy["e"], holder.pid, write_row=False)
    rig.exit()
    rig.row(
        rig.ledger, event="acquire", pid=holder.pid, tool="make", tokens=1, element="", fifo=rig.ident(rig.proxy["e"])
    )
    _fail_opens(monkeypatch, rig.ledger, range(1, 3))
    for _ in range(4):
        _tick(rig)
        assert _books(rig) == (rig.pool - 1, 0, {"unclaimed": 1})


def test_a_byte_parked_across_a_claim_is_placed_after_the_next_exit(make_rig, monkeypatch):  # noqa: F811
    """Unread at the drain, at the claim and at the next exit, which misses no token: the next good read places it."""
    rig = make_rig(mode="dec")
    (holder,) = _exited(rig)
    _say_release(rig, holder.pid)
    os.write(rig.proxy["e"], b"+")
    with monkeypatch.context() as patch:
        _fail_opens(patch, rig.ledger, range(1, 100))
        _tick(rig)
        rig.start(nonce="n2")
        _tick(rig)
        assert rig.broker.debt["e"] == {"undecided": 1}
        rig.exit()
        assert rig.broker.debt["e"]["undecided"] == 1
    for _ in range(3):
        _tick(rig)
    assert _books(rig) == (rig.pool, 0, {})


def test_a_look_whose_proxy_read_failed_pays_nobody(make_rig, monkeypatch):  # noqa: F811
    """A mint's byte is read, the next proxy read fails and so does the count: nothing was seen, and one still holds."""
    rig = make_rig(mode="dec")
    (holder,) = _exited(rig)
    os.write(rig.proxy["e"], b"+")
    real, seen = broker_mod._read_tokens, []

    def read(fd, count):
        if fd == rig.proxy["e"]:
            seen.append(fd)
            if len(seen) == 2:
                raise OSError(5, "EIO")
        return real(fd, count)

    with monkeypatch.context() as patch:
        patch.setattr(broker_mod, "_read_tokens", read)
        _fail_opens(patch, rig.ledger, range(1, 2))
        _tick(rig)
        assert len(seen) == 2 and rig.broker.debt["e"] == {"undecided": 1}
    for _ in range(4):
        _tick(rig)
    assert holder.poll() is None and rig.rows("closed") == []
    assert _books(rig) == (rig.pool - 1, 1, {"unclaimed": 1})


@pytest.mark.parametrize("element", ["e", "f"], ids=["exited", "running"])
def test_a_stop_leaves_a_dead_vault_holders_token_to_the_audit(make_rig, element):  # noqa: F811
    """Its row names the element, its token is the vault's: no exit pays it, so none closes its hold."""
    rig = make_rig(mode="dec", elements=("e", "f"))
    rig.start("e", nonce="e", max_jobs=2)
    rig.start("f", nonce="f", max_jobs=2)
    rig.broker.tick()
    rig.exit("e")
    for _ in range(3):
        _tick(rig)
    holder = rig.sleeper()
    rig.take(rig.vault, holder.pid, element=element)
    rig.reap(holder)
    rig.row(rig.ledger, event="final", source="controller", vault=0, pool=rig.pool, balanced=None, t=time.time())
    rig.broker.stop()
    (final,) = (row for row in rig.rows("final") if row["source"] == "broker")
    assert (final["balanced"], final["vault"], final["outstanding"]) == (True, rig.pool, 0)


def test_a_stop_closes_the_holds_of_a_claim_that_could_read_nothing(make_rig, monkeypatch):  # noqa: F811
    """The exit's drain fails and the claim's: the element runs with no grant, its last exit still owed."""
    rig = make_rig(mode="dec")
    rig.start(max_jobs=9)
    rig.broker.tick()
    holder = rig.sleeper()
    rig.take(rig.proxy["e"], holder.pid, element="e")
    with monkeypatch.context() as patch:
        patch.setattr(broker_mod, "_read_tokens", _refuse(rig.proxy["e"]))
        rig.exit()
        rig.start(nonce="n2", max_jobs=9)
        _tick(rig)
    assert rig.broker.debt["e"].keys() == {"undrained"} and not rig.broker.granted["e"]
    rig.row(rig.ledger, event="final", source="controller", vault=0, pool=rig.pool, balanced=None, t=time.time())
    rig.broker.stop()
    (final,) = (row for row in rig.rows("final") if row["source"] == "broker")
    assert (final["balanced"], final["vault"], final["outstanding"]) == (True, rig.pool, 0)


@MODES
@pytest.mark.parametrize("first", ["vault", "proxy"])
def test_an_exits_close_reads_back_as_the_holds_it_closed(make_rig, mode, first):  # noqa: F811
    """One dead holder, tagged, of a vault token and a proxy one: a fresh reader of the ledger finds what the broker has."""
    rig = make_rig(mode=mode)
    rig.start()
    rig.broker.tick()
    holder = rig.sleeper()
    for fd in (rig.vault, rig.proxy["e"])[:: 1 if first == "vault" else -1]:
        rig.take(fd, holder.pid, element="e")
    rig.reap(holder)
    rig.exit()
    for _ in range(3):
        _tick(rig)
    fresh = broker_mod._HolderTail(str(rig.ledger))
    fresh.refresh()
    seen = {key: [hold[:2] for hold in holds] for key, holds in fresh.holds.items() if holds}
    assert seen == {key: [hold[:2] for hold in holds] for key, holds in rig.broker._holders.holds.items() if holds}
    assert [row["tokens"] for row in rig.rows("closed")] == [2 if first == "vault" else 1]
    assert rig.peek(rig.vault) == rig.pool - (first == "vault")  # lost, as before this round: never minted
