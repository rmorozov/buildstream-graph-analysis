"""UX-1462 review: an element's exit refund the vault refuses is a debt the
broker retries every tick, not tokens forgotten in `lent`; until it is paid
the books never read balanced. Real FIFOs; the vault is refused by filling
its pipe, or by a `_put_tokens` that lands nothing on it. UX-1462 review 2:
a `.done` marker the last poll missed is read at stop.
"""

import contextlib
import errno
import json
import os
import threading

import pytest

from tests import jobserver_harness
from tools.jobserver import _io, controller, report_block
from tools.jobserver import broker as broker_mod
from tools.jobserver.ledger import summarize_jobserver_leaks

CEILING = 4  # the vault holds CEILING - 1


def _books(tmp_path):
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem"), "broker_owns_audit": True}
    pc = controller.PoolController(vault, CEILING, capacity=CEILING, ledger_path=str(ledger), psi_paths=paths)
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make"})
    scratch = {"proxies_dir": str(tmp_path / "px")}
    broker = broker_mod.Broker(vault, proxies, {"a.bst": 0}, ledger_path=str(ledger), scratch=scratch)
    broker.note_running("a.bst", max_jobs=CEILING)
    broker.tick()
    assert (_io._readable_tokens(vault), broker.granted["a.bst"]) == (0, CEILING - 1), "a.bst holds all three"
    return pc, broker, vault, ledger


def _fill(fd):
    filler = 0
    while True:
        try:
            filler += os.write(fd, b"-" * 4096)
        except BlockingIOError:
            return filler


def _final(ledger):
    return [
        row
        for row in map(json.loads, filter(str.strip, ledger.read_text().splitlines()))
        if row.get("event") == "final"
    ][-1]


def test_a_refused_exit_refund_is_paid_on_a_later_tick(tmp_path, monkeypatch):
    """UX-1462 review 2: a.bst's make keeps one token, so the debt is 2 drained and 1 held by no one -
    one leak incident, whatever the retries, and each cause's refill under its own name."""
    jobserver_harness.patch_actors(monkeypatch, "_PUT_WAIT_S", 0.01)
    pc, broker, vault, ledger = _books(tmp_path)
    assert len(os.read(broker.proxy_fds["a.bst"], 1)) == 1, "the element's make holds one and exits"
    filler = _fill(vault)
    broker.note_done("a.bst")
    assert len(os.read(vault, filler)) == filler, "the vault has room again"
    assert _io._readable_tokens(vault) == 0
    broker.tick()
    assert _io._readable_tokens(vault) == CEILING - 1, "the debt is paid with a.bst long gone"
    pc.stop()
    broker.stop()
    final = _final(ledger)
    assert (final["vault"], final["lent"], final["debt"], final["balanced"]) == (CEILING - 1, 0, 0, True)
    assert final["refills"] == {"sandbox_exit": 1, "wrapper_audit": 0, "drain_back": CEILING - 2}
    assert summarize_jobserver_leaks(str(ledger)) == (1, 1), "published: one incident, one token refilled"
    assert (broker.leaks, broker.tokens_refilled) == (1, 1)


def test_an_unpaid_debt_never_reads_balanced(tmp_path, monkeypatch):
    pc, broker, vault, ledger = _books(tmp_path)
    real = _io._put_tokens
    jobserver_harness.patch_actors(
        monkeypatch, "_put_tokens", lambda fd, n, *owner: _io.Put(n, 0) if fd == vault else real(fd, n, *owner)
    )
    broker.note_done("a.bst")
    broker.tick()
    pc.stop()
    broker.stop()
    final = _final(ledger)
    assert final["balanced"] is False, "vault + lent + debt is the pool, but the debt is unpaid"
    assert (final["vault"], final["lent"], final["debt"]) == (0, 0, CEILING - 1), "owed, not lent"
    capture = {
        "jobserver": CEILING,
        "jobserver_seed": CEILING - 1,
        "jobserver_auth": "fd",
        "jobserver_pool_mode": "dynamic",
        "capacity": CEILING,
        "jobserver_ledger_path": str(ledger),
        "jobserver_status_path": None,
        "plan_path": None,
        "broker_status_path": None,
        "element_kinds_present": True,
        "jobserver_decisions_path": None,
        "jobserver_wrappers": [],
    }
    conservation = report_block(capture)["jobserver_pool"]["conservation"]
    assert (conservation["debt"], conservation["balanced"]) == (CEILING - 1, False)


def test_a_done_marker_after_the_last_poll_is_drained_at_stop(tmp_path):
    """The last sandbox exits after the broker's last `_scan_done`: stop reads its marker before the books."""
    pc, broker, vault, ledger = _books(tmp_path)
    broker.poll()
    (tmp_path / "px" / "a.bst.0123456789abcdef.done").touch()
    pc.stop()
    broker.stop()
    final = _final(ledger)
    assert (final["vault"], final["lent"], final["balanced"]) == (CEILING - 1, 0, True), "drained, not lent"
    assert _io._readable_tokens(vault) == CEILING - 1


def _raising_once(real, fd, *, after, times=1):
    """`real`, except that the `times` calls on `fd` after `after` successful ones raise EIO."""
    calls = []

    def call(target, *args):
        if target == fd:
            calls.append(target)
            if after < len(calls) <= after + times:
                raise OSError(errno.EIO, "refused")
        return real(target, *args)

    return call


@pytest.mark.parametrize("io", ["drain write", "proxy read"])
def test_an_exit_whose_first_io_raises_still_owes_every_token(tmp_path, monkeypatch, io):
    """UX-1462 review 2: the obligation is on the books before any I/O; only what landed retires it."""
    pc, broker, vault, ledger = _books(tmp_path)
    if io == "drain write":
        monkeypatch.setattr(_io.os, "write", _raising_once(os.write, vault, after=0))
    else:
        monkeypatch.setattr(_io.os, "read", _raising_once(os.read, broker.proxy_fds["a.bst"], after=1))
    (tmp_path / "px" / "a.bst.0123456789abcdef.done").touch()
    with contextlib.suppress(OSError):
        broker.poll()  # the real loop's boundary writes an `error` row and runs on
    monkeypatch.undo()
    broker.tick()
    assert _io._readable_tokens(vault) == CEILING - 1, "every token a.bst was lent is back"
    pc.stop()
    broker.stop()
    final = _final(ledger)
    assert (final["vault"], final["lent"], final["debt"], final["balanced"]) == (CEILING - 1, 0, 0, True)


class _SeenAtOnce(set):
    """A `_done_seen` whose membership test waits for a second scan to make it too."""

    def __init__(self, barrier):
        super().__init__()
        self.barrier = barrier

    def __contains__(self, item):
        seen = super().__contains__(item)  # read first, then wait: both scans read before either adds
        with contextlib.suppress(threading.BrokenBarrierError):
            self.barrier.wait()
        return seen


def test_two_scans_of_one_marker_exit_the_sandbox_once(tmp_path, monkeypatch):
    """A poll thread that outlived its join and `stop()` scan the same marker together."""
    _pc, broker, _vault, _ledger = _books(tmp_path)
    exits = []
    real = broker.note_done
    monkeypatch.setattr(broker, "note_done", lambda element: (exits.append(element), real(element)))
    broker._done_seen = _SeenAtOnce(threading.Barrier(2, timeout=0.5))
    (tmp_path / "px" / "a.bst.0123456789abcdef.done").touch()
    scans = [threading.Thread(target=broker._scan_done) for _ in range(2)]
    for scan in scans:
        scan.start()
    for scan in scans:
        scan.join(timeout=5)
    assert exits == ["a.bst"], "one exit per marker"


def test_a_write_that_lands_one_then_raises_retires_that_one(tmp_path, monkeypatch):
    """`os.write` lands one token, then EIO: the one that landed is never paid again."""
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    os.read(vault, CEILING - 1)
    real, writes = os.write, []

    def one_then_eio(fd, data):
        if fd != vault:
            return real(fd, data)
        writes.append(len(data))
        if len(writes) == 1:
            return real(fd, bytes(data[:1]))
        raise OSError(errno.EIO, "refused")

    monkeypatch.setattr(_io.os, "write", one_then_eio)
    put = _io._put_tokens(vault, CEILING - 1)
    assert (put.landed, put.unsent, getattr(put.error, "errno", None)) == (1, CEILING - 2, errno.EIO), "returned"
    writes.clear()
    broker = broker_mod.Broker(vault, {}, {})
    broker.debt = {"a.bst": {"drain_back": CEILING - 1}}
    broker._repay("a.bst")
    assert broker.debt == {"a.bst": {"drain_back": CEILING - 2}}, "one retired, two still owed"
    monkeypatch.undo()
    broker._repay("a.bst")
    assert _io._readable_tokens(vault) == 1 + CEILING - 1, "4 = the first write's 1 + the 3 repaid: no mint"
    assert broker.debt == {}


def _held(vault, broker):
    return _io._readable_tokens(vault), _io._readable_tokens(broker.proxy_fds["a.bst"])


@pytest.mark.parametrize("reread", ["tick", "stop"])
def test_a_proxy_read_failing_mid_drain_refunds_only_what_it_read(tmp_path, monkeypatch, reread):
    """A short first read, EIO past its tries on the second: one token read and repaid, two still in the proxy -
    owed, never minted (UX-1494: one EIO is read again)."""
    pc, broker, vault, ledger = _books(tmp_path)
    proxy, real = broker.proxy_fds["a.bst"], os.read
    short = lambda fd, n: real(fd, 1 if fd == proxy else n)  # a pipe may return fewer bytes than asked (UX-1485)
    monkeypatch.setattr(_io.os, "read", _raising_once(short, proxy, after=1, times=_io._READ_TRIES))
    broker.note_done("a.bst")  # the failing read is caught, not raised
    assert _held(vault, broker) == (1, CEILING - 2), "vault + proxy is the pool: 3, never 5"
    monkeypatch.undo()
    if reread == "tick":
        broker.tick()
        assert _held(vault, broker) == (CEILING - 1, 0), "re-read from the proxy, then repaid"
    pc.stop()
    broker.stop()
    assert _held(vault, broker) == (CEILING - 1, 0)
    final = _final(ledger)
    assert (final["vault"], final["lent"], final["debt"], final["balanced"]) == (CEILING - 1, 0, 0, True)
    assert final["refills"] == {"sandbox_exit": 0, "wrapper_audit": 0, "drain_back": CEILING - 1}


def test_a_drain_raising_past_the_catch_still_owes_every_token(tmp_path, monkeypatch):
    """Not an OSError: only the obligation seeded before the first read keeps the tokens on the books."""
    _pc, broker, vault, _ledger = _books(tmp_path)
    proxy, real, raised = broker.proxy_fds["a.bst"], os.read, []

    def once(fd, n):
        if fd == proxy and not raised:
            raised.append(fd)
            raise RuntimeError("not an OSError")
        return real(fd, n)

    monkeypatch.setattr(_io.os, "read", once)
    with pytest.raises(RuntimeError):
        broker.note_done("a.bst")
    monkeypatch.undo()
    broker.tick()
    assert _held(vault, broker) == (CEILING - 1, 0), "the next tick drains what the raise left"


def test_a_sandbox_with_no_marker_is_drained_at_stop(tmp_path):
    """bst has exited by stop and no sandbox lives: a proxy still lent is an exit."""
    pc, broker, vault, ledger = _books(tmp_path)
    broker.poll()
    pc.stop()
    broker.stop()
    final = _final(ledger)
    assert (final["vault"], final["lent"], final["debt"], final["balanced"]) == (CEILING - 1, 0, 0, True)
    assert _held(vault, broker) == (CEILING - 1, 0)


def test_a_proxy_stop_cannot_drain_reads_unbalanced(tmp_path, monkeypatch):
    pc, broker, vault, ledger = _books(tmp_path)
    proxy, real = broker.proxy_fds["a.bst"], os.read

    def refused(fd, n):
        if fd == proxy:
            raise OSError(errno.EIO, "refused")
        return real(fd, n)

    monkeypatch.setattr(_io.os, "read", refused)
    pc.stop()
    broker.stop()
    final = _final(ledger)
    assert (final["vault"], final["lent"], final["debt"], final["balanced"]) == (0, 0, CEILING - 1, False)
    monkeypatch.undo()
    assert _held(vault, broker) == (0, CEILING - 1), "never refunded from nothing"


def test_tokens_still_lent_at_the_final_row_read_unbalanced(tmp_path):
    pc, broker, _vault, ledger = _books(tmp_path)
    pc.stop()
    broker._write_final()
    final = _final(ledger)
    assert (final["vault"], final["lent"], final["balanced"]) == (0, CEILING - 1, False)


def test_a_holder_releasing_after_its_exit_refund_reads_minted(tmp_path):
    """UX-1462 review 3: the refund already paid the vault for the holder's token; its late `+` in the
    orphan proxy is a second copy - drained at stop as surplus, never returned, never balanced."""
    pc, broker, vault, ledger = _books(tmp_path)
    proxy = broker.proxy_fds["a.bst"]
    assert len(os.read(proxy, 1)) == 1, "a wrapper holds one"
    (tmp_path / "px" / "a.bst.0123456789abcdef.done").touch()
    broker.poll()
    assert _io._readable_tokens(vault) == CEILING - 1, "2 drained + 1 refunded for the holder gone with it"
    os.write(proxy, b"+")  # the holder was not gone: it releases into the orphan proxy
    pc.stop()
    broker.stop()
    final = _final(ledger)
    assert (final["vault"], final["surplus"], final["balanced"]) == (CEILING - 1, 1, False)
    assert _io._readable_tokens(proxy) == 0, "read at stop, not left behind"
