"""UX-1454: tokens in the vault + in proxies + held = ceiling - 1, always.
`Broker.note_done` wrote back whatever it drained, so a client that
returned more than it was granted grew the pool for the rest of the run,
and nothing said so. The broker now returns only what it granted and
logs the rest as `surplus`; `PoolController` names any vault reading
above the pool it tracks. UX-1510: a seeded walk of every actor on its
own thread under faults (`tests/jobserver_harness.py`) checks the sum.
"""

import ast
import collections
import json
import os
import pathlib
import shutil
import signal
import subprocess
import types

import pytest
import token_fault

from tests import jobserver_harness
from tests.jobserver_harness import HOST_TIME
from tools.jobserver import _io
from tools.jobserver import audit as audit_mod
from tools.jobserver import broker as broker_mod
from tools.jobserver import controller as controller_mod
from tools.jobserver import ledger as ledger_mod
from tools.native_trace import bwrap_shim

CEILING = 6
COMMON_SH = pathlib.Path(__file__).resolve().parents[2] / "tools/jobserver/client/wrappers/_common.sh"


def _broker(tmp_path, elements=("a.bst", "b.bst", "c.bst")):
    path, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), dict.fromkeys(elements, "make"))
    ledger = tmp_path / "ledger.jsonl"
    broker = broker_mod.Broker(vault, proxies, {e: i for i, e in enumerate(elements)}, ledger_path=str(ledger))
    return broker, vault, proxies, ledger


def _rows(ledger, event):
    if not ledger.exists():
        return []
    return [
        row for row in map(json.loads, filter(str.strip, ledger.read_text().splitlines())) if row.get("event") == event
    ]


class TestASurplusReturnIsNotMinted:
    def test_three_extra_tokens_from_a_client_stay_out_of_the_vault(self, tmp_path):
        broker, vault, proxies, ledger = _broker(tmp_path, ("a.bst",))
        broker.note_running("a.bst")
        broker.tick()
        assert broker.granted["a.bst"] == CEILING - 1
        os.write(proxies["a.bst"], b"+++")
        broker.note_done("a.bst")
        assert _io._readable_tokens(vault) == CEILING - 1
        assert [row["tokens"] for row in _rows(ledger, "surplus")] == [3]
        assert broker.surplus == 3

    def test_an_honest_return_writes_back_every_token_and_logs_no_surplus(self, tmp_path):
        broker, vault, proxies, ledger = _broker(tmp_path, ("a.bst",))
        broker.note_running("a.bst")
        broker.tick()
        broker.note_done("a.bst")
        assert _io._readable_tokens(vault) == CEILING - 1
        assert _rows(ledger, "surplus") == []
        assert broker.surplus == 0


class TestThePoolControllerNamesAVaultAboveItsPool:
    def _controller(self, tmp_path):
        path, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
        ledger = tmp_path / "ledger.jsonl"
        paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")}
        pc = controller_mod.PoolController(vault, CEILING, capacity=CEILING, ledger_path=str(ledger), psi_paths=paths)
        return pc, vault, ledger

    def test_an_inflated_vault_writes_one_surplus_row_per_growth(self, tmp_path):
        pc, vault, ledger = self._controller(tmp_path)
        pc.tick(busy_cores=float(CEILING) - 0.5)  # within band: no move
        assert _rows(ledger, "surplus") == []
        os.write(vault, b"++")
        pc.tick(busy_cores=float(CEILING) - 0.5)
        pc.tick(busy_cores=float(CEILING) - 0.5)
        os.write(vault, b"+")
        pc.tick(busy_cores=float(CEILING) - 0.5)
        assert [row["tokens"] for row in _rows(ledger, "surplus")] == [2, 3]
        assert pc.surplus_max == 3

    def test_tokens_out_with_clients_are_not_surplus(self, tmp_path):
        pc, vault, ledger = self._controller(tmp_path)
        os.read(vault, 3)  # three clients took one each
        pc.tick(busy_cores=float(CEILING) - 0.5)
        os.write(vault, b"+++")  # and gave them back
        pc.tick(busy_cores=float(CEILING) - 0.5)
        assert _rows(ledger, "surplus") == []
        assert pc.surplus_max == 0


@pytest.mark.parametrize("seed", range(20))
def test_a_seeded_walk_of_every_actor_under_faults_conserves_the_pool(tmp_path, monkeypatch, seed):
    """300 seeded steps of the real actors and the client model, faults at their sites, then stop and
    close: the harness checks the invariant after every step and each final row as it lands."""
    harness = jobserver_harness.walk(tmp_path, monkeypatch, seed, steps=300)
    assert harness.judged["quiescent"] > 0 and harness.judged["final"] > 0, "a walk that judged nothing"


def _one(tmp_path, monkeypatch, **kwargs):
    return jobserver_harness.Harness(
        tmp_path, monkeypatch, **{"elements": ("a.bst",), "ceiling": 4, "admission": False} | kwargs
    )


def _to_proxy_read(harness, name, element):
    """Run `name` to its next read of `element`'s proxy, whichever frame makes the call."""
    for _ in range(400):
        harness.resume(name)
        actor = harness.actors[name]
        if actor.site == "read" and actor.info.get("fd") == harness.proxies[element]:
            return
    raise jobserver_harness.Stall(f"{name} never read {element}'s proxy")


@pytest.mark.parametrize("at", ["tick", "stop"])
def test_a_proxy_read_failing_in_a_burst_owes_no_undrained_token(tmp_path, monkeypatch, at):
    """UX-1494: `_drain_proxy` reads through `_read_tokens`, so a burst of `_READ_TRIES` EIOs - one more than
    a single drain absorbs, fewer than an exit's tick or a stop re-reads - leaves no `undrained` debt.
    (One EIO the bare read's re-reads already absorbed.)"""
    harness = _one(tmp_path, monkeypatch)
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    harness.tick("broker")
    assert harness.broker.granted["a.bst"] == 3 and harness.count(harness.proxies["a.bst"]) == 3
    failed = []

    def burst(actor):
        hit = len(failed) < _io._READ_TRIES and actor.site == "read" and actor.info["fd"] == harness.proxies["a.bst"]
        failed.extend([actor.where] if hit else [])
        return "EIO" if hit else None

    if at == "tick":
        harness.exit_sandbox("a.bst")
        harness.resume("broker")  # out of its wait: one tick, the burst landing at its proxy reads
        while harness.actors["broker"].site != "wait":
            harness.resume("broker", burst(harness.actors["broker"]))
        assert (len(failed), harness.broker.debt, harness.count(harness.vault)) == (_io._READ_TRIES, {}, 3)
    harness.stop(fault=burst)
    final = harness.final_rows()[-1]
    assert len(failed) == _io._READ_TRIES and (final["source"], final["debt"], final["balanced"]) == ("broker", 0, True)


def test_a_clean_stop_whose_controller_row_is_refused_counts_the_vault_and_withholds_only_the_verdict(
    tmp_path, monkeypatch
):
    """UX-1494 item 6: both workers stopped, so the broker's vault is read after every writer joined - a
    definitive count; the one unknown is the pool, which `balanced: None` and `_NO_POOL` name."""
    harness = _one(tmp_path, monkeypatch)
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    harness.tick("broker")
    harness.exit_sandbox("a.bst")
    harness.tick("broker")

    def refuse(actor):
        return "ENOSPC" if actor.site == "append" and actor.info.get("source") == "controller" else None

    harness.stop(fault=refuse)
    assert (harness.controller.stopped, harness.broker.stopped, harness.count(harness.vault)) == (True, True, 3)
    (row,) = harness.final_rows()
    books = (row["source"], row["vault"], row["lent"], row["debt"], row["balanced"], row["unknown"])
    assert books == ("broker", 3, 0, 0, None, broker_mod._NO_POOL)


@pytest.mark.parametrize("fault", ["EIO", "rotate"])
def test_a_failed_re_read_after_the_liveness_test_refunds_nothing(tmp_path, monkeypatch, fault):
    """UX-1528: the holder released between the liveness test and the failed re-read - unreadable, or the ledger
    renamed away (UX-1640) - and no audit pays it."""
    harness = _one(tmp_path, monkeypatch, solo=True)
    holder = harness.spawn()
    harness.take(holder, 3)
    harness.acquire(holder)
    harness.run_to("audit", "kill")
    harness.finish_client(holder)  # release row, bytes back, exit
    harness.run_to("audit", "open", "refresh", fault=fault)
    harness.file_fault(harness.ledger, "create")  # a rotated ledger's path made again, empty
    harness.tick("audit")
    harness.tick("audit")  # the next clean audit reads the release row
    assert (harness.loss.get(holder.unit, 0), harness.refund.get(holder.unit, 0)) == (0, 0)
    assert harness.controller._holders.outstanding == {}


def test_a_failed_read_at_a_sandbox_exit_closes_its_holders_on_the_next_read(tmp_path, monkeypatch):
    """UX-1528: the exit refund paid the holder; the failed read leaves it unclosed, the next good read closes it."""
    harness = _one(tmp_path, monkeypatch, ceiling=5)
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    harness.tick("broker")  # granted 3
    holder = harness.spawn("a.bst")
    harness.take(holder, 2)
    harness.acquire(holder)
    harness.exit_sandbox("a.bst")
    harness.tick("broker")  # UX-1663: 2 tokens unclaimed - the close waits for their refund, one read on
    harness.run_to("broker", "open", "refresh", fault="EIO")  # `_close_holders_of` reads nothing
    assert harness.broker._unclosed == {"a.bst"}
    harness.tick("broker")
    harness.tick("broker")  # the next audit's good read closes it before judging anyone
    unit = ("E", "a.bst")
    assert (harness.loss.get(unit), harness.refund.get(unit)) == (2, 2)
    assert harness.broker._unclosed == set() and harness.broker._holders.outstanding == {}
    assert [row["tokens"] for row in _rows(pathlib.Path(harness.ledger), "closed")] == [2]


@pytest.mark.parametrize("solo", [True, False], ids=["controller", "broker"])
def test_a_failed_ledger_read_at_stop_writes_an_unknown_final_row(tmp_path, monkeypatch, solo):
    """UX-1528: each final row's holders come from a read; a failed one withholds the verdict and names why."""
    harness = _one(tmp_path, monkeypatch, solo=solo)
    holder = harness.spawn()
    harness.take(holder, 2)
    harness.acquire(holder)
    landed = len(harness.final_rows())

    def eio(actor):
        late = len(harness.final_rows()) > landed or solo  # the broker's row: after the controller's landed
        return "EIO" if late and actor.site == "open" and actor.where.startswith("refresh") else None

    harness.stop(fault=eio)
    rows = [(row["source"], row["balanced"], row["unknown"]) for row in harness.final_rows()]
    clean = [] if solo else [("controller", None, controller_mod._BROKERS_VERDICT)]  # its own read was clean
    assert rows == [*clean, ("controller" if solo else "broker", None, _io._UNTAILED)]


def test_a_controller_that_cannot_read_the_ledger_leaves_the_broker_its_verdict(tmp_path, monkeypatch):
    """UX-1528 review: the controller's holders are informational under a broker; the broker's own clean read decides."""
    harness = _one(tmp_path, monkeypatch, solo=False)
    holder = harness.spawn()
    harness.take(holder, 2)
    harness.acquire(holder)
    landed = len(harness.final_rows())

    def eio(actor):  # only the reads before the controller's row lands
        early = len(harness.final_rows()) == landed
        return "EIO" if early and actor.site == "open" and actor.where.startswith("refresh") else None

    harness.stop(fault=eio)
    controller, broker = harness.final_rows()
    assert (controller["source"], controller["unknown"], controller["holders"]) == (
        "controller",
        controller_mod._BROKERS_VERDICT,
        None,
    )
    assert controller["pool"] is not None and controller["vault"] is not None
    assert (broker["source"], broker["balanced"], broker["unknown"]) == ("broker", False, None)
    assert broker["outstanding"] == 2  # the holder's tokens, named by the broker's own read


@pytest.mark.parametrize(
    ("steps", "answer"),
    [
        ((), {}),
        (("eio", "delete"), None),
        (("read", "delete"), None),
        (("read", "delete", "empty"), {}),
    ],
    ids=["never existed", "first read failed, deleted", "read, deleted", "read, deleted, recreated empty"],
)
def test_a_ledger_that_existed_is_never_read_as_empty_once_deleted(tmp_path, monkeypatch, steps, answer):
    """UX-1528 review: existence is the path's, not a good read's; only a never-written ledger holds no acquire."""
    path, tail = tmp_path / "ledger.jsonl", audit_mod._HolderTail(str(tmp_path / "ledger.jsonl"))
    row = {"event": "acquire", "tool": "make", "pid": 7, "tokens": 3, "inv": "", "pidns": "", "element": ""}
    if steps:
        path.write_text(json.dumps(row) + "\n")
    for step in steps:
        if step == "eio":
            jobserver_harness.patch_actors(
                monkeypatch, "open", lambda *_a, **_k: (_ for _ in ()).throw(OSError(5, "injected"))
            )
            assert tail.refresh() is None
            monkeypatch.undo()
        elif step == "read":
            assert tail.refresh() == {(7, "", ""): ("make", 3, "")}
        elif step == "delete":
            path.unlink()
        else:
            path.write_text("")
    assert tail.refresh() == answer


#: Defects the walk found, each kept out of it by name (`Harness.unfaulted`) until its own row fixes it:
#: these assert the harness's verdict, red once fixed.
Violation = jobserver_harness.Violation


def test_a_dead_holders_key_reused_before_its_refund_keeps_its_tokens_owed(tmp_path, monkeypatch):
    """Walk seed 2264: a host wrapper dies holding 2; its pid, reaped, is the next wrapper's, which acquires 1
    under the same key and releases it. The release closes the newest acquire; the audit refunds the 2."""
    harness = _one(tmp_path, monkeypatch, solo=True, stamped=False)
    dead = harness.spawn()
    harness.take(dead, 2)
    harness.acquire(dead)
    harness.kill(dead)
    harness.reap(dead)
    reuse = harness.spawn(pid=dead.pid)
    harness.take(reuse, 1)
    harness.acquire(reuse)  # the dead holder's (pid, inv, pidns)
    harness.finish_client(reuse)
    harness.tick("audit")
    assert harness.count(harness.vault) == 3
    assert [row["tokens"] for row in _rows(pathlib.Path(harness.ledger), "leaked")] == [2]


def test_two_dead_holders_of_one_host_pid_are_refunded_together(tmp_path, monkeypatch):
    """A host wrapper dies holding 2; the next one on its pid acquires 1 and dies too, with no release. The
    key owes both: one refund of 3, which the harness books 2 and 1 to the two holders."""
    harness = _one(tmp_path, monkeypatch, solo=True, stamped=False)
    first = harness.spawn()
    harness.take(first, 2)
    harness.acquire(first)
    harness.kill(first)
    harness.reap(first)
    second = harness.spawn(pid=first.pid)
    harness.take(second, 1)
    harness.acquire(second)
    harness.kill(second)
    harness.tick("audit")
    assert harness.count(harness.vault) == 3
    assert [row["tokens"] for row in _rows(pathlib.Path(harness.ledger), "leaked")] == [3]


def test_a_leaked_row_closes_a_reused_host_key_whole(tmp_path):
    """Another auditor's `leaked` row refunds what the key owes - both holders - so this tail keeps nothing."""
    rows = [
        {"event": "acquire", "tool": "make", "pid": 7, "tokens": 2, "inv": "", "pidns": "h"},
        {"event": "acquire", "tool": "make", "pid": 7, "tokens": 1, "inv": "", "pidns": "h"},
        {"event": "leaked", "pid": 7, "tokens": 3, "inv": "", "pidns": "h"},
    ]
    ledger = tmp_path / "ledger.jsonl"
    ledger.write_text("".join(json.dumps(row) + "\n" for row in rows))
    assert audit_mod._HolderTail(str(ledger)).refresh() == {}


def test_a_sandbox_holders_key_reused_by_another_sandbox_is_repaid_by_its_exit_alone(tmp_path, monkeypatch):
    """Walk seed 2411: b.bst's sandbox reuses a.bst's host pid and namespace, so its first wrapper has the key
    a.bst's dead one had. a.bst's exit refund repays that holder; the key's new acquire owes only its own."""
    harness = _one(tmp_path, monkeypatch, elements=("a.bst", "b.bst"), unproxied=("b.bst",), stamped=False)
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    harness.tick("broker")  # granted 3
    dead = harness.spawn("a.bst")
    harness.take(dead, 2)
    harness.acquire(dead)
    harness.exit_sandbox("a.bst")  # the holder dies with it; its `.done` is not yet read
    harness.rng = types.SimpleNamespace(random=lambda: 0.0, choice=lambda freed: freed[0])  # reuse what is freed
    harness.start_sandbox("b.bst")
    harness.rng = None
    harness.admit("b.bst", via=None)
    holder = harness.spawn("b.bst")
    assert holder.key == dead.key
    harness.take(holder, 1)  # from the vault: b.bst binds no proxy
    harness.acquire(holder)
    harness.tick("broker")  # a.bst's `.done`: its exit refund
    harness.finish_client(holder)
    harness.tick("broker")  # the audit finds the key gone
    harness.exit_sandbox("b.bst")
    harness.stop()
    assert harness.final_rows()[-1]["balanced"] is True


def _dead_host_holder(harness, tokens):
    holder = harness.spawn()
    harness.take(holder, tokens)
    harness.acquire(holder)
    harness.kill(holder)
    harness.reap(holder)
    return holder


def test_a_leaked_row_never_closes_an_acquire_its_audit_had_not_read(tmp_path, monkeypatch):
    """UX-1533 (verifier probe P5): the audit is parked at its refund write while the dead holder's pid acquires 1
    and dies; its `leaked` row names the acquire it refunded (`seq`), so the reused pid's stays owed and is refunded."""
    harness = _one(tmp_path, monkeypatch, solo=True, stamped=False)
    dead = _dead_host_holder(harness, 2)
    harness.run_to("audit", "write")  # judged gone, its refund not yet written
    reuse = harness.spawn(pid=dead.pid)
    harness.take(reuse, 1)
    harness.acquire(reuse)
    harness.tick("audit")  # refund 2, `settle`; the next read: the acquire, then the `leaked` row
    harness.kill(reuse)
    harness.reap(reuse)
    harness.tick("audit")
    harness.stop()
    assert harness.count(harness.vault) == 3
    assert [row["tokens"] for row in _rows(pathlib.Path(harness.ledger), "leaked")] == [2, 1]
    assert harness.final_rows()[-1]["balanced"] is True


def test_a_leaked_row_closes_the_acquires_through_its_seq_in_every_reader(tmp_path):
    """UX-1533: the auditing tail and a fresh one agree: an acquire past the row's `seq` stays open."""
    ledger = tmp_path / "ledger.jsonl"
    first = {"event": "acquire", "tool": "make", "pid": 7, "tokens": 2, "inv": "", "pidns": "h"}
    ledger.write_text(json.dumps(first) + "\n")
    tail = audit_mod._HolderTail(str(ledger))
    tail.refresh()
    closes = tail.settle((7, "", "h"), "make", 2, 2)
    rows = [first | {"tokens": 1}, {"event": "leaked", "pid": 7, "tokens": 2, "inv": "", "pidns": "h"} | closes]
    with ledger.open("a") as handle:
        handle.write("".join(json.dumps(row) + "\n" for row in rows))
    assert closes == {"seq": 1, "of": ""}
    assert tail.refresh() == audit_mod._HolderTail(str(ledger)).refresh() == {(7, "", "h"): ("make", 1, "")}


def test_a_vault_bound_sandbox_key_reused_whole_keeps_the_dead_holder_owed(tmp_path, monkeypatch):
    """UX-1534 (walk seed 94): b.bst's sandbox reuses a.bst's host pid and namespace and its first wrapper a.bst's
    dead holder's pid; the start time on each row keeps the two holders apart, so the dead one's 2 are refunded."""
    harness = _one(tmp_path, monkeypatch, elements=("a.bst", "b.bst"), unproxied=("a.bst", "b.bst"))
    harness.kept_out -= {"UX-1534"}  # UX-1640: the walk excuses its signature; this pin judges it
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    dead = harness.spawn("a.bst")
    harness.take(dead, 2)
    harness.acquire(dead)
    harness.exit_sandbox("a.bst")
    harness.rng = types.SimpleNamespace(random=lambda: 0.0, choice=lambda freed: freed[0])  # reuse what is freed
    harness.start_sandbox("b.bst")  # a.bst's host pid and pid namespace
    harness.rng = None
    harness.admit("b.bst", via=None)
    holder = harness.spawn("b.bst")
    assert holder.key[:3] == dead.key[:3]
    harness.take(holder, 1)
    harness.acquire(holder)
    harness.finish_client(holder)  # its release closes its own acquire alone
    harness.exit_sandbox("b.bst")
    for _ in range(3):
        harness.tick("broker")
    harness.stop()
    assert harness.count(harness.vault) == 3
    assert harness.final_rows()[-1]["balanced"] is True


def test_a_dead_host_holders_pid_held_by_a_live_process_is_refunded(tmp_path, monkeypatch):
    """UX-1534: the pid answers `kill(pid, 0)`, but with another start time - its holder is gone, refunded at once."""
    harness = _one(tmp_path, monkeypatch, solo=True)
    dead = _dead_host_holder(harness, 2)
    reuse = harness.spawn(pid=dead.pid)
    harness.take(reuse, 1)
    harness.acquire(reuse)  # alive, holding 1
    harness.tick("audit")
    assert [row["tokens"] for row in _rows(pathlib.Path(harness.ledger), "leaked")] == [2]
    assert harness.count(harness.vault) == 2


def test_an_auditor_in_its_own_time_namespace_reads_starts_on_the_initial_clock(tmp_path, monkeypatch):
    """UX-1534 breaker 2: `/proc` shifts a starttime by its reader's boottime offset; the audit takes its own off,
    so a live holder stays and a reused pid's dead one is refunded."""
    harness = _one(tmp_path, monkeypatch, solo=True)
    harness.boottime = 100_000
    live = harness.spawn()
    harness.take(live, 1)
    harness.acquire(live)
    dead = _dead_host_holder(harness, 2)
    harness.spawn(pid=dead.pid)  # alive, another process
    harness.tick("audit")
    assert [row["tokens"] for row in _rows(pathlib.Path(harness.ledger), "leaked")] == [2]


@pytest.mark.parametrize("reuser", ["another euid", "its own time namespace", "non-dumpable"])
def test_a_dead_holders_pid_reused_by_a_process_the_audit_cannot_inspect_is_refunded(tmp_path, monkeypatch, reuser):
    """UX-1534 breaker 2 (`clock.py nobody`, `fneg`): the start, read from the world-readable `stat`, decides alone -
    no `ns` link of the reuser's, which another euid's or a non-dumpable process refuses."""
    harness = _one(tmp_path, monkeypatch, solo=True)
    dead = _dead_host_holder(harness, 2)
    reuse = harness.spawn(pid=dead.pid)
    {"another euid": harness.foreign, "non-dumpable": harness.nondumpable}.get(reuser, set()).add(reuse.pid)
    harness.timens[reuse.pid] = "time:[4026532999]" if reuser == "its own time namespace" else HOST_TIME
    harness.tick("audit")
    assert [row["tokens"] for row in _rows(pathlib.Path(harness.ledger), "leaked")] == [2]


def test_a_reused_pids_release_closes_its_own_hold_in_both_readers(tmp_path):
    """UX-1534: a `start` apart, the release closes the later process's hold, not the older one's."""
    rows = [
        {"event": "acquire", "tool": "ninja", "pid": 5, "tokens": 2, "t": 1.0, "inv": "9", "pidns": "n", "start": 20},
        {"event": "acquire", "tool": "make", "pid": 5, "tokens": 1, "t": 2.0, "inv": "9", "pidns": "n", "start": 30},
        {"event": "release", "tool": "make", "pid": 5, "tokens": 1, "t": 3.0, "inv": "9", "pidns": "n", "start": 30},
    ]
    ledger = tmp_path / "ledger.jsonl"
    ledger.write_text("".join(json.dumps(row) + "\n" for row in rows))
    holds = ledger_mod.summarize_jobserver_holds(rows)["by_tool"]
    assert audit_mod._HolderTail(str(ledger)).refresh() == {(5, "9", "n", 20): ("ninja", 2, "")}
    assert (holds["ninja"]["open"], holds["make"]["open"]) == (1, 0)


#: An ancestor's export, as a wrapper above this one leaves it: `pid:start` of this test's own process.
ANCESTOR = f"{os.getpid()}:{audit_mod._start_time(os.getpid())}"


def _helper_in_sh(tmp_path, prelude, wrap=(), launch='exec "$0"'):
    """`bga-token run` exec'd by `sh` (under `wrap`) after `prelude`, holding 2 tokens until its stdin gets a line."""
    helper = token_fault.build_helper()
    if helper is None:
        pytest.fail("this tree's token.c did not build")
    vault, ledger = tmp_path / "vault", tmp_path / "ledger.jsonl"
    os.mkfifo(vault)
    fd = os.open(vault, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"++")
    env = {"PATH": os.environ["PATH"], "MAKEFLAGS": f"-j3 --jobserver-auth=fifo:{vault}"}
    env |= {"BST_TRACE_JOBSERVER_LEDGER": str(ledger), "BGA_TOKEN_START": ANCESTOR}
    script = f'{prelude}; {launch} run --tool ninja --cap 2 --budget-ms 1000 -- sh -c "read line"'
    return ledger, subprocess.Popen([*wrap, "sh", "-c", script, helper], env=env, stdin=subprocess.PIPE), fd


#: `clock.py fpos`'s namespace: 100000 s of boottime ahead of the initial one.
TIMENS = ("unshare", "--time", "--boottime", "100000", "--fork")


def _can_unshare_time():
    return (
        shutil.which("unshare") is not None and subprocess.run([*TIMENS, "true"], capture_output=True).returncode == 0
    )


@pytest.mark.skipif(not _can_unshare_time(), reason="this host cannot make a time namespace (CAP_SYS_ADMIN)")
@pytest.mark.parametrize("moved", [False, True], ids=["stays", "nsenter-to-the-host-clock"])
def test_a_wrapper_in_a_time_namespace_writes_its_start_on_the_initial_clock(tmp_path, moved):
    """UX-1534 breaker 2 (`clock.py fpos`): `_common.sh` takes its boottime offset off the start it reads, so the
    row's start is the host's reading of that pid - also after the helper moves to another clock (`nsenter`)."""
    ledger, child, fd = _helper_in_sh(
        tmp_path,
        f'. "{COMMON_SH}"',
        wrap=TIMENS,
        launch=f'exec {f"nsenter --time=/proc/{os.getpid()}/ns/time " * moved}"$0"',
    )
    try:
        while not _rows(ledger, "acquire"):
            assert child.poll() is None, "the helper exited before its acquire row"
        (acquire,) = _rows(ledger, "acquire")
        host = audit_mod._start_time(acquire["pid"])
    finally:
        child.communicate(b"\n", timeout=10)
        os.close(fd)
    assert abs(acquire["start"] - host) <= 1, (acquire["start"], host)


@pytest.mark.parametrize("prelude", [":", "export BGA_TOKEN_START=$$:0123", "export BGA_TOKEN_START=$$:"])
def test_the_real_helper_writes_no_start_it_cannot_vouch_for(tmp_path, prelude):
    """UX-1534 review: an ancestor's `pid:start`, a start with a leading zero, or none, writes no `start` - never a
    live holder judged gone on another process's start, nor a row JSON cannot read."""
    ledger, child, fd = _helper_in_sh(tmp_path, prelude)
    child.communicate(b"\n", timeout=10)
    os.close(fd)
    rows = _rows(ledger, "acquire") + _rows(ledger, "release")
    assert [row["event"] for row in rows] == ["acquire", "release"] and not any("start" in row for row in rows)


def test_the_real_helper_writes_its_own_start_time_on_both_rows(tmp_path):
    """UX-1534: `_common.sh` reads `/proc/$$/stat`'s starttime and `bga-token`, exec'd in that pid, writes it on
    its `acquire` and `release`: the tail keys the holder by it, and the release closes that key."""
    ledger, child, fd = _helper_in_sh(tmp_path, f'. "{COMMON_SH}"')
    try:
        while not _rows(ledger, "acquire"):
            assert child.poll() is None, "the helper exited before its acquire row"
        (acquire,) = _rows(ledger, "acquire")
        live = audit_mod._start_time(acquire["pid"])
        held = audit_mod._HolderTail(str(ledger)).refresh()
    finally:
        child.communicate(b"\n", timeout=10)
        os.close(fd)
    (release,) = _rows(ledger, "release")
    assert acquire["pid"] == child.pid and acquire["start"] == release["start"] == live > 1
    assert list(held) == [(child.pid, "", acquire["pidns"], live)]
    assert audit_mod._HolderTail(str(ledger)).refresh() == {}


def test_a_group_read_before_a_relay_release_shrank_its_hold_closes_nothing(tmp_path):
    """UX-1584 review (verifier F4): `close` drops the holds it is handed, never another of the same `seq` - a group
    read before a relay release shrank its hold 3 -> 2 leaves the shrunk hold open."""
    ledger = tmp_path / "ledger.jsonl"
    key = {"pid": 5, "inv": "300", "pidns": "pid:[9]", "tool": "dtlto", "t": 1.0}
    ledger.write_text(json.dumps({"event": "acquire", "tokens": 3, "element": "a.bst"} | key) + "\n")
    tail, held = audit_mod._HolderTail(str(ledger)), (5, "300", "pid:[9]")
    assert tail.refresh() == {held: ("dtlto", 3, "a.bst")}
    [stale] = tail.scopes(held)
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"event": "release", "tokens": 1} | key) + "\n")
    assert tail.refresh() == {held: ("dtlto", 2, "a.bst")}
    tail.close(held, stale)
    assert (tail.outstanding, tail.holds) == ({held: ("dtlto", 2, "a.bst")}, {held: [(1, 2, "dtlto", "a.bst", "")]})


def _open_in_three_readers(ledger, rows):
    """Each reader's open holds as `{(acquire ordinal, tokens)}`: a tail refreshed at every row, a fresh one, and
    `_paired_holds`' end - the tail's `seq` counts acquires from 1, the pairing's key from 0."""
    auditing = audit_mod._HolderTail(str(ledger))
    for row in rows:
        with ledger.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")
        auditing.refresh()
    fresh = audit_mod._HolderTail(str(ledger))
    fresh.refresh()
    *_, end = ledger_mod._paired_holds(ledger_mod.LedgerRows(str(ledger)), None)
    return [
        {(seq, tokens) for holds in tail.holds.values() for seq, tokens, *_ in holds} for tail in (auditing, fresh)
    ] + [{(hold[2] + 1, hold[3]) for hold in end[4]}]


def test_a_release_on_a_reused_key_closes_the_newest_hold_in_every_reader(tmp_path):
    """UX-1583 (`r2.py`): a start-less key, `acquire` 2 (its holder SIGKILLed), `acquire` 1 on the reused pid,
    `release` 1 - the release is the newest acquirer's, so every reader keeps the first hold open."""
    key = {"pid": 5, "inv": "", "pidns": "h"}
    rows = [
        {"event": "acquire", "tool": "make", "tokens": 2, "t": 1.0} | key,
        {"event": "acquire", "tool": "ninja", "tokens": 1, "t": 2.0} | key,
        {"event": "release", "tool": "ninja", "tokens": 1, "t": 3.0} | key,
    ]
    assert _open_in_three_readers(tmp_path / "ledger.jsonl", rows) == [{(1, 2)}] * 3


@pytest.mark.parametrize(
    "rows",
    [
        [("acquire", "b.bst", 2, {}), ("acquire", "a.bst", 1, {}), ("closed", "a.bst", 1, {"of": "a.bst", "seq": 2})],
        [("acquire", "", 2, {}), ("acquire", "", 1, {}), ("release", "", 1, {})],
    ],
    ids=["r1-of", "r2-newest"],
)
def test_the_walks_readers_check_holds_on_a_reused_key(tmp_path, monkeypatch, rows):
    """UX-1585: `Harness.readers_check`, the walk's last check, over UX-1552 F2's r1 (a `closed` row of the newer
    element) and UX-1583's r2 (a release on a reused pid) - the auditing tail, a fresh one and the summary agree."""
    harness = _one(tmp_path, monkeypatch, stamped=False)
    key = {"pid": 5, "inv": "300", "pidns": "pid:[9]", "tool": "make"}
    with open(harness.ledger, "a", encoding="utf-8") as handle:
        for t, (event, element, tokens, extra) in enumerate(rows, 1):
            row = {"event": event, "element": element, "tokens": tokens, "t": 1000.0 + t} | key | extra
            handle.write(json.dumps(row) + "\n")
    harness.readers_check()


def test_a_closed_rows_token_count_closes_the_same_holds_in_both_readers(tmp_path):
    """UX-1552 (breaker S1, `reuse.py`): one sandbox key, its holder SIGKILLed, its pid reused, then `closed`
    tokens 1 - each reader closes the oldest hold its count covers and keeps the other open."""
    key = {"pid": 5, "inv": "300", "pidns": "pid:[9]", "element": "a.bst"}
    ledger = tmp_path / "ledger.jsonl"
    with ledger.open("w", encoding="utf-8") as handle:
        for event, t in (("acquire", 1.0), ("acquire", 2.0), ("closed", 3.0)):
            handle.write(json.dumps({"event": event, "tool": "make", "tokens": 1, "t": t} | key) + "\n")
    holds = ledger_mod.summarize_jobserver_holds(ledger_mod.LedgerRows(str(ledger)))["by_tool"]["make"]
    assert audit_mod._HolderTail(str(ledger)).refresh() == {(5, "300", "pid:[9]"): ("make", 1, "a.bst")}
    assert (holds["audited"], holds["open"]) == (1, 1)


def test_an_audit_refunds_a_reused_keys_newest_element_alone(tmp_path):
    """UX-1552 F1 (`r6.py`): m.bst's untagged holder of 3 its exit refund paid, then o.bst's 1 on the key reused;
    the audit owes o.bst's 1, never 4, and its `leaked` row closes o.bst's hold alone in every reader."""
    key = {"pid": 6, "inv": "3001", "pidns": "pid:[4026532001]", "tool": "make", "t": 1.0}
    ledger = tmp_path / "ledger.jsonl"
    with ledger.open("w", encoding="utf-8") as handle:
        for tokens, element in ((3, ""), (1, "o.bst")):
            handle.write(json.dumps({"event": "acquire", "tokens": tokens, "element": element} | key) + "\n")
    tail, held = audit_mod._HolderTail(str(ledger)), (6, "3001", "pid:[4026532001]")
    tail.refresh()
    assert [[hold[1] for hold in group] for group in tail.scopes(held)] == [[1], [3]]  # o.bst's first
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"event": "leaked", "tokens": 1} | key | tail.settle(held, "make", 1, 1)) + "\n")
    holds = ledger_mod.summarize_jobserver_holds(ledger_mod.LedgerRows(str(ledger)))["by_tool"]["make"]
    assert tail.refresh() == audit_mod._HolderTail(str(ledger)).refresh() == {held: ("make", 3, "")}
    assert (holds["audited"], holds["open"]) == (1, 1)


def test_a_stop_refunds_every_dead_element_on_a_reused_key(tmp_path):
    """UX-1552 breaker (`finalscope.py`): two dead vault-bound holders on one start-less sandbox key, a.bst's 2 then
    b.bst's 1; the stop's audit refunds both, never books a.bst's dead 2 as a live holder's `outstanding`."""
    ceiling = 6
    vault = tmp_path / "vault"
    os.mkfifo(vault)
    fd = os.open(vault, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"+" * (ceiling - 1 - 3))
    ledger = tmp_path / "ledger.jsonl"
    key = {"pid": 5, "inv": "999999", "pidns": "pid:[4026539999]", "tool": "make"}  # inv: a shim pid long gone
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")}
    pc = controller_mod.PoolController(fd, ceiling, ceiling, str(ledger), paths)
    with ledger.open("a", encoding="utf-8") as handle:
        for tokens, element, t in ((2, "a.bst", 1.0), (1, "b.bst", 2.0)):
            handle.write(json.dumps({"event": "acquire", "tokens": tokens, "element": element, "t": t} | key) + "\n")
    pc.stopped = True  # no worker thread started: stop audits once
    pc.stop()
    final = _rows(ledger, "final")[-1]
    assert [(row["tokens"], row["of"]) for row in _rows(ledger, "leaked")] == [(1, "b.bst"), (2, "a.bst")]
    assert (final["vault"], final["outstanding"], final["debt"], final["balanced"]) == (5, 0, 0, True)


def _exit_paid_untagged(tmp_path, monkeypatch, reuse=True, takes=None, fifo=True):
    """UX-1552 F1, walk seed 5191's shape: m.bst's exit refund pays its untagged holder; o.bst reuses the key.
    Without `reuse`, seed 390's: two untagged holders of m.bst, 2 and 1, its exit refund paying both. Without
    `fifo`, an older wrapper's rows: no `fifo` names the proxy an untagged hold read (UX-1721)."""
    if not fifo:
        row = jobserver_harness.Harness._row
        monkeypatch.setattr(jobserver_harness.Harness, "_row", lambda *args: row(*args) | {"fifo": None})
    harness = _one(tmp_path, monkeypatch, elements=("m.bst", "o.bst"), stamped=False)
    harness.start_sandbox("m.bst")
    harness.admit("m.bst", via=None)
    harness.tick("broker")  # m.bst granted 3
    dead = []
    for tokens in takes or ((3,) if reuse else (2, 1)):
        dead.append(harness.spawn("m.bst", tagged=False))
        harness.take(dead[-1], tokens)
        harness.acquire(dead[-1])
    harness.exit_sandbox("m.bst")
    if reuse:
        harness.rng = types.SimpleNamespace(random=lambda: 0.0, choice=lambda freed: freed[0])  # reuse what is freed
        harness.start_sandbox("o.bst")
        harness.rng = None
        harness.admit("o.bst", via=None)
    harness.tick("broker")  # m.bst's exit refund; o.bst granted
    if reuse:
        holder = harness.spawn("o.bst")
        assert holder.key == dead[0].key
        harness.take(holder, 1)
        harness.acquire(holder)
        harness.kill(holder)
        for _ in range(3):
            harness.tick("broker")
        harness.exit_sandbox("o.bst")
    harness.stop()
    return harness


def test_a_proxied_sandboxs_untagged_holder_is_never_refunded_into_the_next_sandbox(tmp_path, monkeypatch):
    harness = _exit_paid_untagged(tmp_path, monkeypatch)
    assert harness.count(harness.vault) == harness.controller.pool


@pytest.mark.parametrize(
    ("reuse", "takes", "outstanding"),
    [(True, None, 3), (True, (1,), 1), (False, None, 3)],
    ids=["f1final-reused-key", "f1-one-token", "seed-390-one-sandbox"],
)
def test_a_final_row_whose_books_pass_the_pool_is_not_balanced(tmp_path, monkeypatch, reuse, takes, outstanding):
    """UX-1586 (`f1final.py`): an exit-paid untagged hold no `fifo` places stays open in the books, so vault +
    outstanding passes the pool - the ceiling too, but for one token; the broker's final row never reads balanced."""
    harness = _exit_paid_untagged(tmp_path, monkeypatch, reuse, takes, fifo=False)
    final = harness.final_rows()[-1]
    assert (final["source"], final["pool"], final["vault"], final["outstanding"]) == ("broker", 3, 3, outstanding)
    assert final["balanced"] is False


def test_the_walk_reddens_a_final_row_balanced_past_its_pool(tmp_path, monkeypatch):
    """UX-1586 review: the walk's check holds the broker to the same rule - 4 against a pool of 3, under the ceiling."""
    harness = _exit_paid_untagged(tmp_path, monkeypatch, takes=(1,), fifo=False)
    with open(harness.ledger, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(harness.final_rows()[-1] | {"balanced": True}) + "\n")
    with pytest.raises(jobserver_harness.Violation, match=r"reads balanced, vault \+ outstanding 4 > pool 3"):
        harness.readers_check()


def test_a_seeded_low_pools_final_row_counts_the_pool_not_the_ceiling(tmp_path):
    """UX-1586 review: ceiling 16, pool 3, the vault's 3 beside an untagged hold of 3 - six against a pool of 3."""
    broker, vault, _proxies, ledger = _broker(tmp_path, ("a.bst",))
    os.read(vault, _io._readable_tokens(vault) - 3)
    controller = {"event": "final", "source": "controller", "ceiling": 16, "pool": 3, "vault": 3, "balanced": True}
    key = {"pid": 5, "inv": "300", "pidns": "pid:[9]", "tool": "make", "t": 1.0}
    with ledger.open("w", encoding="utf-8") as handle:
        handle.write(json.dumps({"event": "acquire", "tokens": 3, "element": "a.bst"} | key) + "\n")
        handle.write(json.dumps(controller) + "\n")
    broker.stopped = True
    broker._write_final()
    final = _rows(ledger, "final")[-1]
    assert (final["source"], final["vault"], final["outstanding"], final["lent"], final["debt"]) == (
        "broker",
        3,
        3,
        0,
        0,
    )
    assert final["balanced"] is False


@pytest.mark.parametrize("reuse", [True, False], ids=["f1final-reused-key", "seed-390-one-sandbox"])
def test_1721_an_exit_paid_untagged_hold_closes_with_its_exit(tmp_path, monkeypatch, reuse):
    """UX-1721: the exit closes the untagged holds that read its proxy's FIFO, so the final row books none of them;
    the walk's ceiling check, no longer kept out, passes."""
    harness = _exit_paid_untagged(tmp_path, monkeypatch, reuse)
    assert "UX-1721" not in harness.kept_out
    final = harness.final_rows()[-1]
    assert (final["source"], final["pool"], final["vault"], final["outstanding"]) == ("broker", 3, 3, 0)
    assert [row["of"] for row in _rows(pathlib.Path(harness.ledger), "closed")][:1] == [""]
    harness.readers_check()


@pytest.mark.parametrize(
    "acquires",
    [[("b.bst", 2), ("a.bst", 1)], [("a.bst", 1), ("b.bst", 2), ("a.bst", 1)], [("a.bst", 1), ("b.bst", 2)]],
    ids=["r1-older-hold-closes-second", "probe52-interleaved", "in-order"],
)
@pytest.mark.parametrize("exits", [("a.bst",), ("a.bst", "b.bst")])
def test_a_sandbox_exits_closed_rows_leave_the_same_holds_open_in_every_reader(tmp_path, acquires, exits):
    """UX-1552 F2: start-less holds of two sandboxes on one key; the broker writes `closed` for the exits; its tail,
    a fresh tail and the hold summary keep the same holds open, whatever order the holds and exits come in."""
    broker, _vault, _proxies, ledger = _broker(tmp_path, ("a.bst", "b.bst"))
    key = {"pid": 5, "inv": "300", "pidns": "pid:[9]", "tool": "make", "t": 1.0}
    with ledger.open("w", encoding="utf-8") as handle:
        for element, tokens in acquires:
            handle.write(json.dumps({"event": "acquire", "tokens": tokens, "element": element} | key) + "\n")
    broker._unclosed.update(exits)
    broker._closed_tail()
    left = [element for element, _ in acquires if element not in exits]
    by_element = ledger_mod.summarize_jobserver_holds(ledger_mod.LedgerRows(str(ledger)))["by_element"]
    tails = (broker._holders.refresh(), audit_mod._HolderTail(str(ledger)).refresh())
    assert {element: group["open"] for element, group in by_element.items() if group["open"]} == (
        {left[0]: len(left)} if left else {}
    )
    assert [tail.get((5, "300", "pid:[9]"), ("", 0, ""))[1] for tail in tails] == [
        sum(t for e, t in acquires if e in left)
    ] * 2


@pytest.mark.parametrize(
    ("exits", "left"), [(("a.bst",), 3), (("b.bst",), 1), (("a.bst", "b.bst"), 0), (("c.bst",), 3)]
)
def test_1721_an_untagged_hold_closes_by_its_fifo_and_never_behind_another_sandboxs(tmp_path, exits, left):
    """A reused key's untagged holds, b.bst's 2 then a.bst's 1, each naming its proxy's FIFO: an exit closes its own
    only when no older one of another sandbox stays open - every reader closes an `of ""` row oldest first."""
    broker, _vault, proxies, ledger = _broker(tmp_path, ("a.bst", "b.bst", "c.bst"))
    key = {"pid": 5, "inv": "300", "pidns": "pid:[9]", "tool": "make", "t": 1.0}
    with ledger.open("w", encoding="utf-8") as handle:
        for element, tokens in (("b.bst", 2), ("a.bst", 1)):
            fifo = "{0.st_dev}:{0.st_ino}".format(os.fstat(proxies[element]))
            handle.write(json.dumps({"event": "acquire", "tokens": tokens, "element": "", "fifo": fifo} | key) + "\n")
    broker._unclosed.update(exits)
    broker._closed_tail()
    summary = ledger_mod.summarize_jobserver_holds(ledger_mod.LedgerRows(str(ledger)))["by_tool"]
    tails = (broker._holders.refresh(), audit_mod._HolderTail(str(ledger)).refresh())
    assert [tail.get((5, "300", "pid:[9]"), ("", 0, ""))[1] for tail in tails] == [left, left]
    assert summary["make"]["open"] == {3: 2, 1: 1, 0: 0}[left]


def _two_sandbox_holders(harness):
    """A vault-bound sandbox: a holder of 2 killed, a live one of 1."""
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    dead, live = harness.spawn("a.bst"), harness.spawn("a.bst")
    for client, tokens in ((dead, 2), (live, 1)):
        harness.take(client, tokens)
        harness.acquire(client)
    harness.kill(dead)
    return dead, live


@pytest.mark.parametrize(
    ("site", "fault", "first"), [("status", "nspid", 0), ("status", "EIO", 0), ("readlink", "EACCES", 2)]
)
@pytest.mark.parametrize("auditor", ["audit", "broker"])
def test_1523_a_scan_that_cannot_see_a_holders_namespace_proves_no_death_in_it(
    tmp_path, monkeypatch, site, fault, first, auditor
):
    """The live holder's NSpid absent or status unreadable: neither holder is refunded on that scan; the next,
    clean, refunds the dead one alone. Its `ns` refused (UX-1547): its status places it, the dead one is refunded."""
    harness = _one(tmp_path, monkeypatch, solo=auditor == "audit", unproxied=("a.bst",))
    dead, live = _two_sandbox_holders(harness)
    harness.scan_to(auditor, site, live, fault)
    harness.tick(auditor)
    assert (harness.refund.get(dead.unit, 0), harness.refund.get(live.unit, 0)) == (first, 0)
    harness.tick(auditor)
    assert (harness.refund.get(dead.unit, 0), harness.refund.get(live.unit, 0)) == (2, 0)


@pytest.mark.parametrize("who", ["holder", "pid 1"])
@pytest.mark.parametrize("auditor", ["audit", "broker"])
def test_1523_a_non_dumpable_process_is_placed_by_its_status(tmp_path, monkeypatch, who, auditor):
    """Its `ns` link root's (UX-1547): its NSpid and PPid place it - the holder under pid 1, pid 1 no holder -
    so the dead holder alone is refunded, on that scan."""
    harness = _one(tmp_path, monkeypatch, solo=auditor == "audit", unproxied=("a.bst",))
    dead, live = _two_sandbox_holders(harness)
    harness.nondumpable.add(live.host if who == "holder" else harness.sandboxes["a.bst"].init)
    harness.tick(auditor)
    assert (harness.refund.get(dead.unit, 0), harness.refund.get(live.unit, 0)) == (2, 0)
    harness.nondumpable.clear()
    harness.tick(auditor)
    assert (harness.refund.get(dead.unit, 0), harness.refund.get(live.unit, 0)) == (2, 0)


@pytest.mark.parametrize("auditor", ["audit", "broker"])
def test_1523_a_namespace_with_no_member_in_sight_proves_no_death(tmp_path, monkeypatch, auditor):
    """Every process of the sandbox another euid's, every `ns` link refused: the namespace has no member in sight."""
    harness = _one(tmp_path, monkeypatch, solo=auditor == "audit", unproxied=("a.bst",))
    dead, live = _two_sandbox_holders(harness)
    harness.sandboxes["a.bst"].foreign = True
    harness.tick(auditor)
    assert (harness.refund.get(dead.unit, 0), harness.refund.get(live.unit, 0)) == (0, 0)
    harness.sandboxes["a.bst"].foreign = False
    harness.tick(auditor)
    assert (harness.refund.get(dead.unit, 0), harness.refund.get(live.unit, 0)) == (2, 0)


@pytest.mark.parametrize("nested", [False, True], ids=["two-level", "three-level"])
@pytest.mark.parametrize("reaped", [False, True], ids=["zombie", "reaped"])
def test_1523_a_dead_holder_is_judged_by_its_innermost_pid_zombie_or_reaped(tmp_path, monkeypatch, nested, reaped):
    """`NSpid: host [mid] inner`; a killed holder its parent has not reaped reads `State: Z`, no member."""
    harness = _one(tmp_path, monkeypatch, solo=True, unproxied=("a.bst",), nested=("a.bst",) * nested)
    dead, live = _two_sandbox_holders(harness)
    if reaped:
        harness.reap(dead)
    harness.tick("audit")
    assert (harness.refund.get(dead.unit, 0), harness.refund.get(live.unit, 0)) == (2, 0)


@pytest.mark.parametrize("auditor", ["audit", "broker"])
def test_1547_a_live_holder_of_another_euid_is_not_refunded(tmp_path, monkeypatch, auditor):
    """Its /proc entry is read whatever its euid: its `ns` link refused, its NSpid and PPid place it, so the dead
    holder is refunded and it is not - until it exits."""
    harness = _one(tmp_path, monkeypatch, solo=auditor == "audit", unproxied=("a.bst",))
    dead, live = _two_sandbox_holders(harness)
    harness.foreign.add(live.host)
    harness.tick(auditor)
    assert (harness.refund.get(dead.unit, 0), harness.refund.get(live.unit, 0)) == (2, 0)
    harness.kill(live)
    harness.reap(live)
    harness.tick(auditor)
    assert (harness.refund.get(dead.unit, 0), harness.refund.get(live.unit, 0)) == (2, 1)


@pytest.mark.parametrize("auditor", ["audit", "broker"])
def test_1547_a_foreign_process_in_an_unrelated_namespace_leaves_a_dead_holder_refundable(
    tmp_path, monkeypatch, auditor
):
    """Another euid's container beside the sandbox, its pid 5 the dead holder's: its pid 1 is not the sandbox's,
    so it vouches for nothing there."""
    harness = _one(tmp_path, monkeypatch, solo=auditor == "audit", elements=("a.bst", "z.bst"), unproxied=("a.bst",))
    dead, live = _two_sandbox_holders(harness)
    harness.start_sandbox("z.bst")
    harness.admit("z.bst", via=None)
    harness.sandboxes["z.bst"].foreign = True
    assert harness.spawn("z.bst").pid == dead.pid
    harness.tick(auditor)
    assert (harness.refund.get(dead.unit, 0), harness.refund.get(live.unit, 0)) == (2, 0)


@pytest.mark.parametrize("auditor", ["audit", "broker"])
def test_1547_a_setns_holder_of_another_euid_is_never_refunded(tmp_path, monkeypatch, auditor):
    """Entered from outside (its parent the host's): nothing places it, so its pid stays unknown in the sandbox."""
    harness = _one(tmp_path, monkeypatch, solo=auditor == "audit", unproxied=("a.bst",))
    dead, live = _two_sandbox_holders(harness)
    harness.foreign.add(live.host)
    harness.parents[live.host] = harness.sandboxes["a.bst"].inv
    harness.tick(auditor)
    harness.tick(auditor)
    assert (harness.refund.get(dead.unit, 0), harness.refund.get(live.unit, 0)) == (2, 0)


@pytest.mark.parametrize("auditor", ["audit", "broker"])
def test_1547_a_blind_process_one_namespace_deeper_vouches_for_nothing_above(tmp_path, monkeypatch, auditor):
    """A nested container of another euid, its pid 1 a child of the sandbox's pid 1, its own pid 5 the dead
    holder's: a parent at another depth is in another namespace, so the dead holder is refunded."""
    harness = _one(
        tmp_path,
        monkeypatch,
        solo=auditor == "audit",
        elements=("a.bst", "z.bst"),
        unproxied=("a.bst",),
        nested=("z.bst",),
    )
    dead, live = _two_sandbox_holders(harness)
    harness.start_sandbox("z.bst")
    harness.admit("z.bst", via=None)
    harness.sandboxes["z.bst"].foreign = True
    harness.parents[harness.sandboxes["z.bst"].init] = harness.sandboxes["a.bst"].init
    assert harness.spawn("z.bst").pid == dead.pid
    harness.tick(auditor)
    assert (harness.refund.get(dead.unit, 0), harness.refund.get(live.unit, 0)) == (2, 0)


@pytest.mark.parametrize("auditor", ["audit", "broker"])
def test_1547_a_parent_pid_reused_between_the_two_reads_places_nothing(tmp_path, monkeypatch, auditor):
    """The verifier's kernel case: the scan reads the blind holder, its parent dies and its host pid goes to a
    process of another sandbox at the same depth before the scan reads it. That one started later: no parent."""
    harness = _one(tmp_path, monkeypatch, solo=auditor == "audit", elements=("a.bst", "z.bst"), unproxied=("a.bst",))
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    harness.start_sandbox("z.bst")
    harness.admit("z.bst", via=None)
    live, parent = harness.spawn("a.bst"), harness.spawn("a.bst")
    harness.take(live, 2)
    harness.acquire(live)
    harness.foreign.add(live.host)
    harness.parents[live.host] = parent.host
    harness.scan_to(auditor, "status", live, None)
    harness.kill(parent)
    harness.reap(parent)
    reuser = harness.spawn("z.bst")
    del harness.inner[reuser.host]
    reuser.host = parent.host
    harness.inner[parent.host] = reuser
    harness._born(parent.host)  # its start: later than the holder's
    harness.tick(auditor)
    assert harness.refund.get(live.unit, 0) == 0


def test_1547_a_parent_read_before_its_pid_is_reused_places_nothing(tmp_path, monkeypatch):
    """The other side: the scan reads the parent's entry first; it dies, a process of another sandbox takes its
    pid and becomes the blind process's parent. Its start, read again, is not the one the scan read."""
    harness = _one(tmp_path, monkeypatch, solo=True, elements=("a.bst", "z.bst"))
    for element in ("a.bst", "z.bst"):
        harness.start_sandbox(element)
        harness.admit(element, via=None)
    parent, gone_child = harness.spawn("a.bst"), harness.spawn("a.bst")
    real_status = harness._status

    def status(path, nspid=True):
        read = real_status(path, nspid)
        if path == f"/proc/{parent.host}/status":  # the parent's entry read: now the world moves
            for dying in (parent, gone_child):
                harness.kill(dying)
                harness.reap(dying)
            for old in (parent, gone_child):
                new = harness.spawn("z.bst")
                del harness.inner[new.host]
                new.host = old.host
                harness.inner[old.host] = new
                harness._born(old.host)
            harness.foreign.add(gone_child.host)
            harness.parents[gone_child.host] = parent.host
        return read

    monkeypatch.setattr(harness, "_status", status)
    members, unknown = audit_mod._pid_namespace_members()
    blind = harness.inner[gone_child.host].pid
    assert blind not in members[harness.sandboxes["a.bst"].ns]
    assert (harness.sandboxes["z.bst"].ns, blind) in unknown


_PTRACE = {"CapEff": f"{1 << 19:016x}"}


_CHILD = "0 1000 1"  # an id map below the initial user namespace


@pytest.mark.parametrize(
    ("mount", "me", "maps", "hidden", "dead"),
    [
        ("rw,hidepid=invisible", {}, {}, True, 0),
        ("rw,hidepid=2,gid=4242", {"Groups": "7 4242"}, {}, False, 2),
        ("rw,hidepid=1,gid=4242", {"Gid": "7\t7\t7\t4242"}, {}, False, 2),
        ("rw,hidepid=1,gid=4242", {"Gid": "4242\t4242\t4242\t7"}, {}, True, 0),
        ("rw,hidepid=2,gid=4242", {"Groups": "4242"}, {"gid_map": _CHILD}, True, 0),
        ("rw,hidepid=2", _PTRACE, {}, False, 2),
        ("rw,hidepid=2", _PTRACE, {"uid_map": _CHILD}, True, 0),
        ("rw,hidepid=2", _PTRACE, {"uid_map": None}, True, 0),
        ("rw,hidepid=ptraceable,gid=4242", {"Groups": "4242"}, {}, True, 0),
        ("rw,hidepid=off", {}, {}, False, 2),
    ],
    ids=[
        "hidden",
        "gid-group",
        "gid-fsgid",
        "gid-egid-not-fsgid",
        "gid-in-a-child-userns",
        "cap-sys-ptrace",
        "cap-in-a-child-userns",
        "cap-no-uid-map",
        "ptraceable-gid-exempts-nothing",
        "off",
    ],
)
@pytest.mark.parametrize("auditor", ["audit", "broker"])
def test_1581_under_hidepid_a_hidden_live_holder_is_not_refunded(
    tmp_path, monkeypatch, mount, me, maps, hidden, dead, auditor
):
    """A /proc that hides another euid's live holder vouches for no namespace: nothing is refunded until a scan
    can see it - unless CAP_SYS_PTRACE, or the mount's `gid=` (the fsgid's, or a group's) for hidepid 1 or 2, shows
    the auditor everything; each only from the initial user namespace."""
    harness = _one(tmp_path, monkeypatch, solo=auditor == "audit", unproxied=("a.bst",))
    dead_holder, live = _two_sandbox_holders(harness)
    harness.foreign.add(live.host)
    harness.mount, harness.me = mount, harness.me | me
    harness.idmaps = {name: text for name, text in (harness.idmaps | maps).items() if text is not None}
    if hidden:
        harness.hidden.add(live.host)
    harness.tick(auditor)
    assert (harness.refund.get(dead_holder.unit, 0), harness.refund.get(live.unit, 0)) == (dead, 0)
    harness.mount, harness.hidden = "rw", set()
    harness.tick(auditor)
    assert (harness.refund.get(dead_holder.unit, 0), harness.refund.get(live.unit, 0)) == (2, 0)


@pytest.mark.parametrize(
    ("mounts", "hides"),
    [
        ([("id", "proc rw")], False),
        ([("id", "proc rw,hidepid=2"), ("other", "proc rw")], True),
        ([("other", "proc rw,hidepid=2"), ("id", "proc rw")], False),
        ([("id", " rw,hidepid=invisible")], True),
        ([("other", "proc rw,<ff>"), ("id", "proc rw")], False),
        ([("other", "proc rw")], True),
        ([], True),
        (None, True),
    ],
    ids=["shown", "its-id-hides", "its-id-shows", "empty-source", "a-byte-not-utf-8", "no-id", "empty", "unreadable"],
)
@pytest.mark.parametrize("fdinfo", [True, False], ids=["", "no-fdinfo"])
def test_1581_the_mount_found_by_its_id_decides_and_an_unread_one_hides(tmp_path, mounts, hides, fdinfo):
    """UX-1581: the mountinfo line whose id is the one `proc`'s fdinfo names, whatever the order (6.8+ lists by
    id, not by stacking); its super options the last field. No line, no id, or nothing read: it hides."""
    proc = tmp_path / "proc"
    (proc / "self").mkdir(parents=True)
    if fdinfo:
        (proc / "self" / "fdinfo").symlink_to("/proc/self/fdinfo")
    ids = {"id": jobserver_harness.mount_id(proc), "other": "1"}
    if mounts is not None:
        text = "".join(f"{ids[which]} 1 0:1 / /proc rw,relatime - proc {sb}\n" for which, sb in mounts)
        (proc / "self" / "mountinfo").write_bytes(text.encode().replace(b"<ff>", b"\xff"))
    assert audit_mod._proc_hides(str(proc), {}) is (hides or not fdinfo)


def _unsure(monkeypatch):
    """Liveness that cannot tell (`kill` refused): a marker alone ends a sandbox."""
    jobserver_harness.patch_actors(monkeypatch, "_holder_is_gone", lambda *_args, **_kwargs: False)


@pytest.mark.parametrize(
    ("site", "where", "lent"),
    [("listdir", "", 0), ("open", "_read_rows", 3)],
    ids=["before the listing", "after the listing"],
)
def test_a_sandbox_that_starts_and_exits_inside_one_poll_is_drained_by_the_next(
    tmp_path, monkeypatch, site, where, lent
):
    """UX-1529: a marker listed has its decision row read in the same poll; one written after the listing
    is granted once, then drained by the next poll (liveness unsure: with it, the same poll drops it)."""
    harness = _one(tmp_path, monkeypatch)
    _unsure(monkeypatch)
    harness.run_to("broker", site, where)
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    harness.exit_sandbox("a.bst")
    harness.tick("broker")
    assert harness.broker.granted["a.bst"] == lent and harness.count(harness.vault) == 3 - lent
    harness.tick("broker")
    assert harness.broker.granted["a.bst"] == 0 and harness.count(harness.vault) == 3
    harness.stop()
    assert harness.final_rows()[-1]["balanced"] is True and harness.broker.surplus == 0


def test_an_exit_listed_in_a_poll_whose_decisions_read_failed_waits_for_its_row(tmp_path, monkeypatch):
    """UX-1529: the read fails after the listing; the exit applied anyway precedes its own decision row,
    which the next poll would then grant (liveness unsure)."""
    harness = _one(tmp_path, monkeypatch)
    _unsure(monkeypatch)
    harness.run_to("broker", "listdir")
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    harness.exit_sandbox("a.bst")
    harness.run_to("broker", "open", "_read_rows", fault="EIO")
    for _ in range(2):
        harness.tick("broker")
        assert harness.broker.granted["a.bst"] == 0 and harness.count(harness.vault) == 3
    harness.stop()
    assert harness.final_rows()[-1]["balanced"] is True and harness.broker.surplus == 0


def test_a_decisions_file_unreadable_for_ten_polls_applies_the_exits_it_held(tmp_path, monkeypatch):
    """UX-1529 review: EIO is retried, then the listed exits apply and a `decisions_unread` row names it."""
    harness = _one(tmp_path, monkeypatch)
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    harness.exit_sandbox("a.bst")
    sandbox = ("a.bst", harness.sandboxes["a.bst"].nonce)
    for poll in range(1, broker_mod._UNREAD_POLLS + 1):
        harness.run_to("broker", "open", "_read_rows", fault="EIO")
        harness.tick("broker")
        assert (sandbox in harness.broker._done_seen) == (poll == broker_mod._UNREAD_POLLS)
    assert [(row["polls"], row["markers"]) for row in _rows(pathlib.Path(harness.ledger), "decisions_unread")] == [
        (broker_mod._UNREAD_POLLS, 1)
    ]
    harness.tick("broker")  # the row read late: running for one poll, until the liveness test ends it
    harness.tick("broker")
    assert harness.broker.granted["a.bst"] == 0 and harness.broker.running == set()
    harness.stop()
    assert harness.final_rows()[-1]["balanced"] is True


def test_an_absent_decisions_file_holds_no_exit(tmp_path):
    """UX-1529 review: no decisions file yet is no row yet, never an unreadable one."""
    _path, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make"})
    scratch = {"decisions": str(tmp_path / "absent.jsonl"), "proxies_dir": str(tmp_path / "px")}
    broker = broker_mod.Broker(vault, proxies, {"a.bst": 0}, scratch=scratch)
    broker.note_running("a.bst")
    (tmp_path / "px" / "a.bst.0123456789abcdef.done").touch()
    broker.poll()
    assert broker.running == set() and broker._unread_polls == 0


def test_a_second_sandbox_of_one_element_is_drained(tmp_path, monkeypatch):
    """UX-1530: each sandbox's marker is `<element>.<its shim's nonce>.done`, so the second is not the first's."""
    harness = _one(tmp_path, monkeypatch)
    _unsure(monkeypatch)
    for _run in range(2):
        harness.start_sandbox("a.bst")
        harness.admit("a.bst", via=None)
        harness.tick("broker")
        assert harness.broker.granted["a.bst"] == 3
        harness.exit_sandbox("a.bst")
        harness.tick("broker")
        assert harness.broker.granted["a.bst"] == 0 and harness.count(harness.vault) == 3
    harness.stop()
    assert harness.final_rows()[-1]["balanced"] is True and harness.broker.surplus == 0


@pytest.mark.parametrize("element", ["a.bst", "components/core.bst", "x%2F/y.bst"])
def test_the_shims_marker_names_the_sandbox_the_broker_reads(tmp_path, monkeypatch, element):
    """UX-1530: the shim's marker sits in the directory the broker lists and parses to its element and the
    nonce its decision row carries."""
    nonce = "0123456789abcdef"
    fifo = tmp_path / f"{element}.fifo"
    fifo.parent.mkdir(parents=True, exist_ok=True)
    fifo.touch()
    monkeypatch.setenv("BST_TRACE_PROXY_DIR", str(tmp_path))
    _fifo, done = bwrap_shim._element_proxy_paths(element, False, nonce)
    assert os.path.dirname(done) == str(tmp_path)
    assert _io._done_marker(os.path.basename(done)) == (element, nonce)
    rows = tmp_path / "decisions.jsonl"
    bwrap_shim.record_jobserver_decision(str(rows), [], element, None, kind_context={"nonce": nonce})
    assert json.loads(rows.read_text().strip())["nonce"] == nonce


def test_the_shims_row_carries_its_own_start_time(tmp_path):
    """Breaker, round 184: `start` is the writer's `/proc/self/stat` field 22, the value the broker's liveness
    test reads for its pid - this process's, here, since the shim writes from its own pid."""
    rows = tmp_path / "decisions.jsonl"
    bwrap_shim.record_jobserver_decision(str(rows), [], "a.bst", None, kind_context={"nonce": "0" * 16})
    assert json.loads(rows.read_text().strip())["start"] == audit_mod._start_time(os.getpid()) is not None


def test_each_shim_draws_its_own_nonce():
    """UX-1530 review: the nonce `main` passes to both the decision row and the marker."""
    nonces = {bwrap_shim._resolve_kind_and_probe("a.bst", None, None, None, "/bin/true")["nonce"] for _ in range(2)}
    assert len(nonces) == 2 and all(_io._done_marker(f"a.bst.{nonce}.done") for nonce in nonces)


@pytest.mark.parametrize("name", ["a.bst.done", "a.123.done", "a.bst.0123456789ABCDEF.done", "a." + "١" * 16 + ".done"])
def test_a_marker_without_a_nonce_is_no_marker(name):
    assert _io._done_marker(name) is None


def test_concurrent_sandboxes_of_one_element_drain_its_proxy_once_both_exit(tmp_path, monkeypatch):
    """UX-1530: two live sandboxes share a.bst's proxy; the first exit leaves it lent, the second drains it."""
    harness = _one(tmp_path, monkeypatch, twins=("a.bst",))
    _unsure(monkeypatch)
    for key in ("a.bst", "a.bst#2"):
        harness.start_sandbox(key)
        harness.admit(key, via=None)
    harness.tick("broker")
    assert harness.broker.granted["a.bst"] == 3
    harness.exit_sandbox("a.bst")
    harness.tick("broker")
    assert harness.broker.granted["a.bst"] == 3 and harness.broker.running == {"a.bst"}
    harness.exit_sandbox("a.bst#2")
    harness.tick("broker")
    assert harness.broker.granted["a.bst"] == 0 and harness.count(harness.vault) == 3
    harness.stop()
    assert harness.final_rows()[-1]["balanced"] is True


def test_the_walk_exits_one_of_two_live_sandboxes_of_an_element(tmp_path, monkeypatch):
    """UX-1530 review: the walk's twins are real sandboxes, so an exit that leaves another live is walked."""
    kept = []
    real = broker_mod.Broker._exit_once

    def counted(self, element, nonce):
        kept.append(len(self._live.get(element, {})) > 1 and nonce in self._live[element])
        return real(self, element, nonce)

    for seed in range(20):
        with monkeypatch.context() as patch:
            patch.setattr(broker_mod.Broker, "_exit_once", counted)
            jobserver_harness.walk(tmp_path / str(seed), patch, seed)
        if any(kept):
            break
    assert any(kept)


def test_a_reused_shim_pid_never_ends_the_new_sandbox(tmp_path, monkeypatch):
    """UX-1530 review: the second sandbox has the first's shim pid; the first's marker names another nonce."""
    harness = _one(tmp_path, monkeypatch)
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    harness.tick("broker")
    harness.exit_sandbox("a.bst")
    harness.tick("broker")
    first = harness.sandboxes["a.bst"].shim
    harness.rng = types.SimpleNamespace(random=lambda: 0.0, choice=lambda freed: freed[0])  # reuse what is freed
    harness.start_sandbox("a.bst")
    harness.rng = None
    assert harness.sandboxes["a.bst"].shim == first
    harness.admit("a.bst", via=None)
    for _ in range(2):
        harness.tick("broker")
        assert harness.broker.granted["a.bst"] == 3, "the first's marker drained the live second"
    harness.exit_sandbox("a.bst")
    harness.tick("broker")
    assert harness.broker.granted["a.bst"] == 0
    harness.stop()
    assert harness.final_rows()[-1]["balanced"] is True


def test_a_shim_gone_without_its_marker_is_an_exit(tmp_path, monkeypatch):
    """UX-1530 review: a killed shim writes no `.done`; the audit's liveness test ends its sandbox, so a later
    sandbox of the element is drained at its own exit."""
    harness = _one(tmp_path, monkeypatch)
    for kill in (True, False):
        harness.start_sandbox("a.bst")
        harness.admit("a.bst", via=None)
        harness.tick("broker")
        assert harness.broker.granted["a.bst"] == 3
        (harness.kill_shim if kill else harness.exit_sandbox)("a.bst")
        harness.tick("broker")
        assert harness.broker.granted["a.bst"] == 0 and harness.count(harness.vault) == 3
    harness.stop()
    assert harness.final_rows()[-1]["balanced"] is True


def test_a_shim_killed_before_its_row_is_read_is_an_exit_whoever_holds_its_pid(tmp_path, monkeypatch):
    """Breaker, round 184: the row carries the shim's own start time, so a pid reused before the broker read the
    row is another process's - the sandbox ends at that read's poll. Read at the read, it stayed live for good."""
    harness = _one(tmp_path, monkeypatch)
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    shim = harness.sandboxes["a.bst"].shim
    harness.kill_shim("a.bst")
    assert harness.spawn(pid=shim).pid == shim  # a host process born since, on the shim's pid
    for _ in range(3):
        harness.tick("broker")
    assert harness.broker.granted["a.bst"] == 0 and "a.bst" not in harness.broker.running
    assert harness.count(harness.vault) == 3
    harness.stop()
    assert harness.final_rows()[-1]["balanced"] is True


def test_a_sibling_that_takes_proxy_tokens_before_the_drain_owns_them(tmp_path, monkeypatch):
    """UX-1530 review: a.bst starts and takes 2 between the broker's decisions read and its drain of a.bst#2's
    exit; the drain reads back 1 and keeps 2 lent, which a.bst's row claims at the next read."""
    harness = _one(tmp_path, monkeypatch, twins=("a.bst",))
    harness.start_sandbox("a.bst#2")
    harness.admit("a.bst#2", via=None)
    harness.tick("broker")
    assert harness.broker.granted["a.bst"] == 3
    harness.exit_sandbox("a.bst#2")
    _to_proxy_read(harness, "broker", "a.bst")  # past the decisions read: a.bst's row comes too late for it
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    holder = harness.spawn("a.bst")
    harness.take(holder, 2)
    harness.tick("broker")
    assert harness.broker.debt == {"a.bst": {"unclaimed": 2}} and harness.count(harness.vault) == 1
    harness.tick("broker")
    assert [row["tokens"] for row in _rows(pathlib.Path(harness.ledger), "claimed")] == [2]
    assert harness.broker.granted["a.bst"] == 3  # the 2 it claimed, and the 1 the vault held
    harness.finish_client(holder)
    harness.exit_sandbox("a.bst")
    harness.tick("broker")
    assert harness.broker.granted["a.bst"] == 0 and harness.count(harness.vault) == 3
    harness.stop()
    assert harness.final_rows()[-1]["balanced"] is True


def test_a_missing_remainder_no_sandbox_claims_is_refunded_after_one_read(tmp_path, monkeypatch):
    """UX-1530 review: a dead holder's 2, kept lent through one decisions read, then refunded as before."""
    harness = _one(tmp_path, monkeypatch)
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    harness.tick("broker")
    harness.take(harness.spawn("a.bst"), 2)
    harness.exit_sandbox("a.bst")
    harness.tick("broker")
    assert harness.broker.debt == {"a.bst": {"unclaimed": 2}} and harness.count(harness.vault) == 1
    harness.tick("broker")
    assert harness.broker.debt == {} and harness.count(harness.vault) == 3
    assert [row["tokens"] for row in _rows(pathlib.Path(harness.ledger), "leaked")] == [2]


def _jsonl(path, row):
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")


def _twin_exit_after_a_decisions_restart(tmp_path, takes, released=(), given=0, copied=False, untagged=False):
    """UX-1663 (`twin.py`): a.bst#2 is granted the vault's 3; a truncate erases a.bst's row unread; a.bst's live
    holders each take `took` of them and acquire `tokens`, those `released` names write their release row and
    `given` bytes come back; a.bst#2 exits. Every shim and holder is this process; `untagged` rows name no element,
    only the FIFO they read (UX-1721)."""
    _path, vault, _ = _io.open_jobserver(4, str(tmp_path))
    px = tmp_path / "px"
    proxies = _io.create_jobserver_proxies(str(px), {"a.bst": "make"})
    ledger, decisions = tmp_path / "ledger.jsonl", tmp_path / "decisions.jsonl"
    ledger.touch()
    decisions.touch()
    scratch = {"decisions": str(decisions), "proxies_dir": str(px)}
    broker = broker_mod.Broker(vault, proxies, {"a.bst": 1.0}, str(ledger), scratch)
    shim = {"element": "a.bst", "decision": "jobserver", "max_jobs": 4, "pid": os.getpid()}
    shim["start"] = audit_mod._start_time(os.getpid())
    _jsonl(decisions, shim | {"nonce": "0000000000000007"})
    broker.poll()
    assert broker.granted["a.bst"] == 3
    _jsonl(decisions, shim | {"nonce": "0000000000000006"})
    os.truncate(decisions, 0)
    _jsonl(decisions, {"element": "regrown", "decision": "pinned", "filler": 1})
    client = os.open(px / "a.bst.fifo", os.O_RDWR | os.O_NONBLOCK)
    st = os.stat(px / "a.bst.fifo")
    tag = {"element": "", "fifo": f"{st.st_dev}:{st.st_ino}"} if untagged else {"element": "a.bst"}
    holders = []
    for inv, took, tokens in takes:
        assert not took or len(os.read(client, took)) == took
        pidns = os.readlink("/proc/self/ns/pid")
        holders.append({"tool": "make", "pid": os.getpid(), "inv": inv, "pidns": pidns} | tag)
        _jsonl(ledger, {"event": "acquire", "tokens": tokens, "t": 1.0} | holders[-1])
    broker.poll()
    assert broker._decisions_at.restarts == 1
    for i in released:  # `token.c`'s order: the row first, its bytes later
        _jsonl(ledger, {"event": "release", "tokens": takes[i][2], "t": 2.0} | holders[i])
    os.write(client, b"+" * given)
    if copied:  # the ledger replaced by a copy of itself: the tail starts over, its counts no longer this proxy's
        shutil.copy(ledger, tmp_path / "copy")
        os.replace(tmp_path / "copy", ledger)
    (px / "a.bst.0000000000000007.done").touch()
    broker.poll()
    broker.poll()
    return broker, vault, client, ledger, holders


def _closes(ledger, holder):
    return [row for row in _rows(ledger, "closed") + _rows(ledger, "leaked") if row.get("inv") == holder["inv"]]


@pytest.mark.parametrize(
    ("took", "copied"), [(0, False), (2, False), (0, True)], ids=["twin.py", "twin2.py", "twin.py-ledger-copied"]
)
def test_1663_a_twin_exit_after_a_decisions_restart_closes_no_live_holder(tmp_path, took, copied):
    broker, vault, client, ledger, (holder,) = _twin_exit_after_a_decisions_restart(
        tmp_path, [("3012", took, 2)], copied=copied
    )
    assert _closes(ledger, holder) == [], "a.bst's holder is live: a.bst#2's exit paid none of its tokens"
    assert broker._holders.refresh() != {}
    os.write(client, b"+" * took)
    _jsonl(ledger, {"event": "release", "tokens": 2, "t": 2.0, "element": "a.bst"} | holder)
    broker.stop()  # a.bst's own marker never written
    final = _rows(ledger, "final")[-1]
    assert (final["surplus"], final["debt"], final["outstanding"], _io._readable_tokens(vault)) == (0, 0, 0, 3)
    assert _closes(ledger, holder) == []


RELEASE_ROW = pytest.mark.parametrize("early", [False, True], ids=["row-after-the-park", "row-before-the-park"])


@RELEASE_ROW
def test_1663_a_give_back_of_unclaimed_tokens_is_no_surplus(tmp_path, early):
    """`twin3.py`: the holder gives its 2 back after a.bst#2's exit left them unclaimed; a.bst's marker drains them.
    Its release row before the park or after: the proxy's conservation reads the same either way."""
    broker, vault, client, ledger, (holder,) = _twin_exit_after_a_decisions_restart(
        tmp_path, [("3012", 2, 2)], released=(0,) * early
    )
    _give_back(tmp_path, broker, client, ledger, holder, early)
    assert (broker.surplus, broker.debt, _io._readable_tokens(vault)) == (0, {}, 3)
    assert [(row.get("cause"), row["tokens"]) for row in _rows(ledger, "repaid")] == [("drain_back", 2)]


def test_1663_a_give_back_after_a_tail_restart_is_surplus(tmp_path):
    """The same give-back, the ledger copied over itself before the park: the tail's counts are not the proxy's, so
    the 2 bytes take no `unclaimed` credit - surplus, the safe side."""
    broker, _vault, client, ledger, (holder,) = _twin_exit_after_a_decisions_restart(
        tmp_path, [("3012", 2, 2)], copied=True
    )
    _give_back(tmp_path, broker, client, ledger, holder, False)
    assert (broker.surplus, broker.debt) == (2, {"a.bst": {"unclaimed": 2}})


def _give_back(tmp_path, broker, client, ledger, holder, early):
    assert broker.debt == {"a.bst": {"unclaimed": 2}}
    if not early:
        _jsonl(ledger, {"event": "release", "tokens": 2, "t": 2.0} | holder)
    os.write(client, b"++")
    (tmp_path / "px" / "a.bst.0000000000000006.done").touch()
    broker.poll()


@RELEASE_ROW
@pytest.mark.parametrize("untagged", [False, True], ids=["tagged", "untagged-by-its-fifo"])
def test_1663_a_mint_inside_an_unclaimed_window_stays_surplus(tmp_path, early, untagged):
    """Two holders take 1 each; the first releases and writes back 2, the second holds on: the drain reads 2 against
    2 unclaimed, but only 1 was released - the other is a mint, whichever side of the park its row landed."""
    broker, vault, client, ledger, (first, second) = _twin_exit_after_a_decisions_restart(
        tmp_path, [("3012", 1, 1), ("3013", 1, 1)], released=(0,) * early, untagged=untagged
    )
    assert broker.debt == {"a.bst": {"unclaimed": 2}}
    if not early:
        _jsonl(ledger, {"event": "release", "tokens": 1, "t": 2.0} | first)
    os.write(client, b"++")
    (tmp_path / "px" / "a.bst.0000000000000006.done").touch()
    broker.poll()
    assert (broker.surplus, broker.debt) == (1, {"a.bst": {"unclaimed": 1}})
    assert [row["tokens"] for row in _rows(ledger, "surplus")] == [1]
    _jsonl(ledger, {"event": "release", "tokens": 1, "t": 3.0} | second)
    os.write(client, b"+")
    broker.stop()  # the second's byte is the proxy's own: the mint's took none of its room
    assert (broker.surplus, broker.debt, _io._readable_tokens(vault)) == (1, {}, 3)


def test_1663_a_mint_after_a_give_back_before_the_park_stays_surplus(tmp_path):
    """The verifier's `test_a3`: the first holder takes 1 and gives it back before a.bst#2's exit, the second takes 2
    and holds; the park drains the first's byte. One byte nobody released then reaches the proxy: a mint."""
    broker, vault, client, ledger, (first, _second) = _twin_exit_after_a_decisions_restart(
        tmp_path, [("3012", 1, 1), ("3013", 2, 2)], released=(0,), given=1
    )
    assert broker.debt == {"a.bst": {"unclaimed": 2}}  # the first's byte came back before the drain: no mint yet
    os.write(client, b"+")
    (tmp_path / "px" / "a.bst.0000000000000006.done").touch()
    broker.poll()
    assert (broker.surplus, broker.debt) == (1, {"a.bst": {"unclaimed": 2}})


def test_1663_a_mint_after_a_failed_ledger_read_stays_surplus(tmp_path, monkeypatch):
    """Codex on PR #397: a.bst's holder acquires its 3, the ledger then unreadable through its exit and the next
    drain; 3 bytes nobody released reach the proxy. The counts are unknown, not the last read's: a mint."""
    _path, vault, _ = _io.open_jobserver(4, str(tmp_path))
    px = tmp_path / "px"
    proxies = _io.create_jobserver_proxies(str(px), {"a.bst": "make"})
    ledger, decisions = tmp_path / "ledger.jsonl", tmp_path / "decisions.jsonl"
    ledger.touch()
    scratch = {"decisions": str(decisions), "proxies_dir": str(px)}
    broker = broker_mod.Broker(vault, proxies, {"a.bst": 1.0}, str(ledger), scratch)
    shim = {"element": "a.bst", "decision": "jobserver", "max_jobs": 4, "pid": os.getpid()}
    _jsonl(decisions, shim | {"start": audit_mod._start_time(os.getpid()), "nonce": "0000000000000007"})
    broker.poll()
    assert broker.granted["a.bst"] == 3
    client = os.open(px / "a.bst.fifo", os.O_RDWR | os.O_NONBLOCK)
    assert len(os.read(client, 3)) == 3
    holder = {"tool": "make", "pid": os.getpid(), "inv": "3012", "pidns": os.readlink("/proc/self/ns/pid")}
    _jsonl(ledger, {"event": "acquire", "tokens": 3, "t": 1.0, "element": "a.bst"} | holder)

    def unreadable(path, flags):
        raise OSError(5, "EIO")

    monkeypatch.setattr(audit_mod, "regular_file", unreadable)
    (px / "a.bst.0000000000000007.done").touch()
    broker.poll()
    assert broker.debt == {"a.bst": {"unclaimed": 3}}
    os.write(client, b"+++")
    broker.stop()
    assert broker.surplus == 3, "the client still holds its 3: the proxy's 3 are a mint, not their repayment"


def test_1663_an_acquire_landing_mid_drain_shrinks_the_room(tmp_path, monkeypatch):
    """Codex on PR #397 (2): a.bst's holder reads its 3 and writes its acquire row only once the next drain's first
    count is read; its exit parked the 3 `unclaimed`. 3 bytes nobody released reach the proxy: a mint."""
    _path, vault, _ = _io.open_jobserver(4, str(tmp_path))
    px = tmp_path / "px"
    proxies = _io.create_jobserver_proxies(str(px), {"a.bst": "make"})
    ledger, decisions = tmp_path / "ledger.jsonl", tmp_path / "decisions.jsonl"
    ledger.touch()
    scratch = {"decisions": str(decisions), "proxies_dir": str(px)}
    broker = broker_mod.Broker(vault, proxies, {"a.bst": 1.0}, str(ledger), scratch)
    shim = {"element": "a.bst", "decision": "jobserver", "max_jobs": 4, "pid": os.getpid()}
    _jsonl(decisions, shim | {"start": audit_mod._start_time(os.getpid()), "nonce": "0000000000000007"})
    broker.poll()
    assert broker.granted["a.bst"] == 3
    client = os.open(px / "a.bst.fifo", os.O_RDWR | os.O_NONBLOCK)
    assert len(os.read(client, 3)) == 3
    (px / "a.bst.0000000000000007.done").touch()
    broker.poll()
    assert broker.debt == {"a.bst": {"unclaimed": 3}}
    holder = {"tool": "make", "pid": os.getpid(), "inv": "3012", "pidns": os.readlink("/proc/self/ns/pid")}
    counts, landed = broker._counts, []

    def acquire_after_the_first_read(element):
        first = counts(element)
        if not landed:
            landed.append(_jsonl(ledger, {"event": "acquire", "tokens": 3, "t": 1.0, "element": "a.bst"} | holder))
        return first

    monkeypatch.setattr(broker, "_counts", acquire_after_the_first_read)
    os.write(client, b"+++")
    broker.stop()
    assert landed and broker.surplus == 3, "the client still holds its 3: the proxy's 3 are a mint"


def test_1663_a_sigint_inside_an_exit_refund_write_pays_once(tmp_path, monkeypatch):
    """The verifier's `test_a1`: a real SIGINT landing in `_repay`'s write raises after its booking, as in
    `_send_home` (UX-1650) - the next `_settle` pays nothing twice."""
    before = signal.signal(signal.SIGINT, signal.default_int_handler)
    broker, vault, _proxies, _ledger = _broker(tmp_path, ("a.bst",))
    os.read(vault, CEILING)
    broker.debt = {"a.bst": {"sandbox_exit": 3}}
    real = os.write

    def lands_then_signalled(fd, data):
        landed = real(fd, data)
        os.kill(os.getpid(), signal.SIGINT)  # its handler runs at this call's end, past the bytes it moved
        return landed

    monkeypatch.setattr(os, "write", lands_then_signalled)
    try:
        with pytest.raises(KeyboardInterrupt):
            broker._repay("a.bst")
    finally:
        monkeypatch.undo()
        signal.signal(signal.SIGINT, before)
    broker._settle()
    assert (_io._readable_tokens(vault), broker.debt) == (3, {})


def test_1663_a_ledger_copied_over_itself_counts_each_row_once(tmp_path):
    """The verifier's third: a ledger replaced by an identical copy (a new inode) starts the tail over, and its
    counts are the copy's rows, not twice them."""
    ledger = tmp_path / "ledger.jsonl"
    key = {"pid": 5, "inv": "300", "pidns": "pid:[9]", "tool": "make", "t": 1.0, "element": "a.bst"}
    ledger.write_text(
        "".join(json.dumps({"event": event, "tokens": 2} | key) + "\n" for event in ("acquire", "release"))
    )
    tail = audit_mod._HolderTail(str(ledger))
    tail.refresh()
    shutil.copy(ledger, tmp_path / "copy")
    os.replace(tmp_path / "copy", ledger)
    tail.refresh()
    assert (tail.restarts, tail.acquired, tail.released) == (1, {("a.bst", ""): 2}, {("a.bst", ""): 2})


@pytest.mark.parametrize("shape", ["untagged", "tagged", "nodec"])
def test_1721_an_audit_skips_a_deferred_hold_it_attributes_by_its_fifo(tmp_path, shape):
    """The breaker's `defer_double.py`: a host holder no pid map names takes 1 of e's 2 and its row names only e's
    proxy FIFO; e's exit parks the token `unclaimed` and defers e; the holder dies. The audit must skip it as e's -
    stop's `sandbox_exit` pays that token once. `tagged` (its row names e) and `nodec` (no deferral) are controls."""
    vault_path, proxy_path = tmp_path / "global", tmp_path / "proxy"
    os.mkfifo(vault_path)
    os.mkfifo(proxy_path)
    vault = os.open(vault_path, os.O_RDWR | os.O_NONBLOCK)
    proxy = os.open(proxy_path, os.O_RDWR | os.O_NONBLOCK)
    os.write(vault, b"++++")
    ledger, decisions = tmp_path / "ledger.jsonl", tmp_path / "decisions.jsonl"
    ledger.touch()
    box = subprocess.Popen(["cat"], stdin=subprocess.PIPE)
    holder = subprocess.Popen(["cat"], stdin=subprocess.PIPE)
    try:
        _jsonl(decisions, {"element": "e", "decision": "proxied", "pid": box.pid, "nonce": "n1"})
        scratch = {} if shape == "nodec" else {"decisions": str(decisions)}
        broker = broker_mod.Broker(vault, {"e": proxy}, {"e": 1.0}, str(ledger), scratch)
        broker._scan_decisions()
        os.read(vault, 2)
        os.write(proxy, b"++")
        broker.granted["e"] += 2
        broker._lent_in["e"] = 2
        os.read(proxy, 1)
        st = os.fstat(proxy)
        row = {"event": "acquire", "pid": holder.pid, "tool": "make", "tokens": 1, "t": 1.0}
        _jsonl(ledger, row | {"element": "e" if shape == "tagged" else "", "fifo": f"{st.st_dev}:{st.st_ino}"})
        broker.note_done("e")
        assert broker.debt == ({} if shape == "nodec" else {"e": {"unclaimed": 1}})
    finally:
        holder.kill()
        holder.wait()
    broker._audit_wrapper_leaks(broker.pid_to_element)
    box.kill()
    box.wait()
    broker.stop()
    assert (_io._readable_tokens(vault), _io._readable_tokens(proxy), broker.debt) == (4, 0, {}), "pool 4"


def test_1663_an_interrupt_inside_an_exit_refund_keeps_the_rest_owed(tmp_path, monkeypatch):
    """`_repay` books each landed write as `_send_home` does (UX-1650): a SIGINT at the second write owes the rest."""
    broker, vault, _proxies, _ledger = _broker(tmp_path, ("a.bst",))
    os.read(vault, CEILING)
    broker.debt = {"a.bst": {"sandbox_exit": 3, "unclaimed": 1}}
    real, calls = os.write, []

    def one_byte_then_interrupted(fd, data):
        calls.append(len(data))
        if len(calls) > 1:
            raise KeyboardInterrupt
        return real(fd, bytes(data[:1]))

    monkeypatch.setattr(os, "write", one_byte_then_interrupted)
    with pytest.raises(KeyboardInterrupt):
        broker._repay("a.bst")
    monkeypatch.undo()
    assert (_io._readable_tokens(vault), broker.debt) == (1, {"a.bst": {"sandbox_exit": 2, "unclaimed": 1}})


@pytest.mark.parametrize("seed", [4235, 7362, 10808, 1271, 4516, 415, 575, 1773, 1613])
def test_1663_the_walks_that_found_it_are_green(tmp_path, monkeypatch, seed):
    jobserver_harness.walk(tmp_path, monkeypatch, seed)


def test_a_shim_pid_reused_before_the_probe_reads_as_gone(tmp_path, monkeypatch):
    """UX-1530 review: a.bst's shim dies with no marker and a host process takes its pid; the start time differs."""
    harness = _one(tmp_path, monkeypatch)
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    harness.tick("broker")
    assert harness.broker.granted["a.bst"] == 3
    shim = harness.sandboxes["a.bst"].shim
    harness.kill_shim("a.bst")
    harness.spawn(pid=shim)  # alive: `kill(pid, 0)` answers for it
    harness.tick("broker")
    assert harness.broker.granted["a.bst"] == 0 and harness.count(harness.vault) == 3


def test_a_torn_last_decision_row_is_read_once_it_completes(tmp_path, monkeypatch):
    harness = _one(tmp_path, monkeypatch)
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None, torn=True)
    harness.tick("broker")
    assert "a.bst" not in harness.broker.running and harness.broker.granted["a.bst"] == 0
    harness._complete_torn()
    harness.tick("broker")
    assert "a.bst" in harness.broker.running and harness.broker.granted["a.bst"] == 3


def test_a_torn_last_request_row_is_read_once_it_completes(tmp_path, monkeypatch):
    harness = _one(tmp_path, monkeypatch, admission=True)
    harness.start_sandbox("a.bst", torn=True)
    harness.tick("admission")
    assert harness.admission._pending == [] and harness.count(harness.adm["a.bst"]) == 0
    harness._complete_torn()
    harness.tick("admission")
    assert harness.admission.grants == 1 and harness.admit("a.bst")


def test_a_row_a_short_write_abandoned_is_named_with_the_row_it_swallowed(tmp_path, monkeypatch):
    harness = _one(tmp_path, monkeypatch, admission=True)
    for path in (harness.decisions, harness.requests):
        with open(path, "a", encoding="utf-8") as handle:
            handle.write('{"element": "a.bst", "deci')  # a short write, never completed
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via="vault")
    harness.tick("broker")
    harness.tick("admission")
    lost = _rows(pathlib.Path(harness.ledger), "malformed_rows")
    assert sorted((row["file"], row["rows"]) for row in lost) == [("decisions", 1), ("requests", 1)]


ELEMENTS = ("a.bst", "b.bst", "c.bst")


def test_three_timed_out_admission_requests_strand_no_token(tmp_path, monkeypatch):
    harness = _one(tmp_path, monkeypatch, elements=ELEMENTS, admission=True)
    holder = harness.spawn()
    harness.take(holder, 3)  # the vault empty for the whole wait
    for element in ELEMENTS:
        harness.start_sandbox(element)
    harness.tick("admission")
    for element in ELEMENTS:
        harness.give_up(element)  # its last read: empty
        harness.withdraw(element)
    harness.give_back(holder)
    harness.tick("admission")
    assert harness.count(harness.vault) == 3 and [harness.count(harness.adm[e]) for e in ELEMENTS] == [0, 0, 0]
    assert all(harness.admit(element, via="vault") for element in ELEMENTS)
    assert len(_rows(pathlib.Path(harness.ledger), "admission_withdrawn")) == 3


def test_a_grant_after_the_shims_last_read_goes_home(tmp_path, monkeypatch):
    harness = _one(tmp_path, monkeypatch, admission=True)
    harness.start_sandbox("a.bst")
    harness.run_to("admission", "write", "_put_tokens")  # the grant, parked at its write into a.bst's proxy
    harness.give_up("a.bst")  # its last read: empty
    harness.withdraw("a.bst")  # it falls back to the vault
    harness.tick("admission")  # the grant lands after that last read
    harness.tick("admission")
    assert harness.count(harness.vault) == 3 and harness.count(harness.adm["a.bst"]) == 0
    assert harness.admit("a.bst", via="vault")


def test_a_grant_a_sibling_shim_read_leaves_no_request_open_when_the_first_withdraws(tmp_path, monkeypatch):
    """Scenario B: two shims of a.bst share its FIFO; the second reads the token ranked for the first, which
    withdraws. The withdraw closes the second's request, so the token the second returns stays home."""
    harness = _one(tmp_path, monkeypatch, ceiling=2, admission=True, twins=("a.bst",))
    harness.start_sandbox("a.bst")
    harness.start_sandbox("a.bst#2")
    harness.tick("admission")  # the pool's one token, ranked for the first request
    assert harness.admit("a.bst#2")  # the second shim reads it
    harness.give_up("a.bst")  # its last read: empty
    harness.withdraw("a.bst")
    harness.tick("admission")
    harness.exit_sandbox("a.bst#2")  # its token home
    harness.tick("admission")
    assert harness.admission._pending == [] and harness.count(harness.adm["a.bst"]) == 0
    assert harness.admit("a.bst", via="vault")


def test_a_request_whose_shim_read_a_withdrawn_requests_token_is_not_granted_again(tmp_path, monkeypatch):
    """Walk seed 837: the second shim reads the token granted after the first's last read, before the broker
    reads the first's withdraw and the second's request in one scan; that request is already served."""
    harness = _one(tmp_path, monkeypatch, ceiling=3, admission=True, twins=("a.bst",))
    harness.start_sandbox("a.bst")
    harness.run_to("admission", "write", "_put_tokens")  # the grant, parked at its write
    harness.give_up("a.bst")  # its last read: empty
    harness.tick("admission")  # the grant lands
    harness.withdraw("a.bst")
    harness.start_sandbox("a.bst#2")
    assert harness.admit("a.bst#2")  # it reads that token before its request row is read
    harness.tick("admission")  # the withdraw and the request, one scan; the vault holds 1
    assert harness.count(harness.adm["a.bst"]) == 0 and harness.admit("a.bst", via="vault")
    assert harness.admission._pending == []  # served: it waits for no grant
    harness.exit_sandbox("a.bst#2")  # its token home
    harness.rerun("a.bst#2")
    harness.start_sandbox("a.bst#2")
    harness.tick("admission")
    grants = _rows(pathlib.Path(harness.ledger), "admission_grant")
    assert grants[-1]["pid"] == harness.sandboxes["a.bst#2"].inv and harness.admit("a.bst#2")


def test_a_grant_names_a_request_still_waiting_not_a_withdrawn_one(tmp_path, monkeypatch):
    harness = _one(tmp_path, monkeypatch, admission=True, twins=("a.bst",))
    holder = harness.spawn()
    harness.take(holder, 3)  # the vault empty while both shims wait
    harness.start_sandbox("a.bst")
    harness.start_sandbox("a.bst#2")
    harness.tick("admission")
    harness.give_up("a.bst")  # its last read: empty
    harness.withdraw("a.bst")
    harness.give_back(holder)
    harness.tick("admission")
    grants = _rows(pathlib.Path(harness.ledger), "admission_grant")
    assert [row["pid"] for row in grants] == [harness.sandboxes["a.bst#2"].inv] and harness.admit("a.bst#2")


def test_a_withdraw_drains_its_elements_surplus_and_leaves_a_siblings_grant(tmp_path, monkeypatch):
    harness = _one(tmp_path, monkeypatch, admission=True, twins=("a.bst",))
    holder = harness.spawn()
    harness.take(holder, 3)  # the vault empty while both shims wait
    harness.start_sandbox("a.bst")
    harness.start_sandbox("a.bst#2")
    harness.tick("admission")
    harness.give_up("a.bst")  # its last read: empty
    harness.give_back(holder)
    harness.tick("admission")  # both requests granted after that read: two tokens in a.bst's FIFO
    harness.withdraw("a.bst")
    harness.tick("admission")  # one is surplus; the other is the second shim's
    assert harness.count(harness.adm["a.bst"]) == 1 and harness.admit("a.bst#2")
    assert [row["tokens"] for row in _rows(pathlib.Path(harness.ledger), "admission_withdrawn")] == [1]


def test_a_timed_out_shim_takes_a_grant_that_landed_and_writes_no_withdraw(tmp_path, monkeypatch):
    os.mkfifo(tmp_path / "a.bst.fifo")
    keeper = os.open(tmp_path / "a.bst.fifo", os.O_RDWR)
    monkeypatch.setattr(bwrap_shim, "select", types.SimpleNamespace(select=lambda *_: ([], [], [])))  # times out
    try:
        os.write(keeper, b"+")  # a grant landed between the timeout and the last read
        assert bwrap_shim._admitted_via_broker(str(tmp_path), "a.bst", 7, timeout_s=1.0) is True
        assert bwrap_shim._admitted_via_broker(str(tmp_path), "a.bst", 8, timeout_s=1.0) is False
        rows = [json.loads(line) for line in (tmp_path / "requests.jsonl").read_text().splitlines() if line.strip()]
        assert [(row.get("event"), row["pid"]) for row in rows] == [(None, 7), (None, 8), ("withdraw", 8)]
    finally:
        os.close(keeper)


def test_a_shim_whose_request_row_is_refused_does_not_wait_on_the_fifo(tmp_path, monkeypatch):
    os.mkfifo(tmp_path / "a.bst.fifo")
    keeper = os.open(tmp_path / "a.bst.fifo", os.O_RDWR)
    os.mkdir(tmp_path / "requests.jsonl")  # the append fails: no request row
    try:
        os.write(keeper, b"+")  # another request's grant
        assert bwrap_shim._admitted_via_broker(str(tmp_path), "a.bst", 7, timeout_s=1.0) is False
        assert _io._count_tokens(keeper) == 1  # left for the request it was granted to
    finally:
        os.close(keeper)


PAUSED, UNFAULTED = "paused, interleaved and faulted", "paused and interleaved: a fault is its defect test's"
_RETRIED = "paused and interleaved: its one error, EINTR, Python retries (PEP 475)"
_SETUP = "setup: the test's thread, before any actor starts"
_PATH = "a path string: no syscall"
_UNPAUSED = "the virtual /proc answers it unpaused: another euid's process is the listing's `foreign` fault"
_OWN = "the auditor's own identity: no actor moves it"
_CLOSE = "patched to record the close: no token moves at one"

#: Every syscall-shaped call in the actor modules - `os.*`, `fcntl.*`, `select.*`, `open` - by (qualname, call): how
#: many, and how the walk meets it. A site not named here, or named with another count, is red.
_SITES = {
    ("<module>", "os.sysconf"): (2, "import time: a constant"),
    ("open_jobserver", "os.path.join"): (1, _PATH),
    ("open_jobserver", "os.mkfifo"): (1, _SETUP),
    ("open_jobserver", "os.open"): (1, _SETUP),
    ("open_jobserver", "os.close"): (2, _SETUP),
    ("open_jobserver", "os.remove"): (2, _SETUP),
    ("open_jobserver", "fcntl.ioctl"): (1, _SETUP),
    ("_put_tokens", "os.write"): (1, PAUSED),
    ("_put_tokens", "select.poll"): (1, _RETRIED),
    ("_read_tokens", "os.read"): (1, PAUSED),
    ("_count_tokens", "fcntl.ioctl"): (1, PAUSED),
    ("_append_row", "open"): (1, PAUSED),
    ("_read_rows", "open"): (1, PAUSED),
    ("_read_rows", "os.fstat"): (1, "the handle `_read_rows` just opened: a file fault lands at its open"),
    ("_thread_exits", "os.close"): (1, _CLOSE),
    ("_fit_pipe", "fcntl.fcntl"): (2, _SETUP),
    ("_readable_tokens", "fcntl.ioctl"): (1, "the tests' probe (UX-1494): no actor calls it"),
    ("close_jobserver", "os.close"): (1, "the tracer's teardown: the walk's is `PoolShutdown.close`"),
    ("close_jobserver", "os.remove"): (1, "the tracer's teardown: the walk's is `PoolShutdown.close`"),
    ("PoolShutdown._close", "os.close"): (1, _CLOSE),
    ("PoolShutdown._close_if_same", "os.close"): (1, _CLOSE),
    ("_ledger_size", "os.stat"): (1, "teardown's (UX-1558): where a stop's rows begin, no token moves at it"),
    ("_written_since", "open"): (1, "teardown's (UX-1558): read only after a stop raised, no token moves at it"),
    ("_fd_identity", "os.fstat"): (1, "teardown's: no token moves at it; an interrupt lands at its call (UX-1640)"),
    ("read_plan_slack", "open"): (1, "the tracer's plan reader: no actor calls it"),
    ("read_plan_peak_rss", "open"): (1, "the tracer's plan reader: no actor calls it"),
    ("read_mem_available_bytes", "open"): (1, "reached only with a `peak_rss` plan: the walk grants without one"),
    ("read_psi_some_avg10", "open"): (1, PAUSED),
    ("create_jobserver_proxies", "os.makedirs"): (2, _SETUP),
    ("create_jobserver_proxies", "os.path.join"): (1, _PATH),
    ("create_jobserver_proxies", "os.path.dirname"): (1, _PATH),
    ("create_jobserver_proxies", "os.mkfifo"): (1, _SETUP),
    ("create_jobserver_proxies", "os.open"): (1, _SETUP),
    ("create_jobserver_proxies", "os.set_blocking"): (1, _SETUP),
    ("_count_acquire", "open"): (1, "the row count beside the ledger (UX-1643): a byte lost reads low, never erased"),
    ("_acquires_landed", "os.lstat"): (1, "the row count, read before each tail read: no token moves at it"),
    ("_HolderTail.refresh", "open"): (1, PAUSED),
    ("_HolderTail.refresh", "os.fstat"): (2, "the handle `refresh` just opened: a file fault lands at its open"),
    ("_HolderTail.refresh", "os.pread"): (1, "the handle `refresh` just opened: a file fault lands at its open"),
    ("_status_fields", "open"): (1, PAUSED),
    ("_proc_text", "open"): (1, PAUSED),
    ("_mount_options", "os.open"): (1, "an O_PATH handle on the /proc mount, for its mount id: no token moves at it"),
    ("_mount_options", "os.close"): (1, "an O_PATH handle on the /proc mount, for its mount id: no token moves at it"),
    ("_read_entry", "os.readlink"): (1, PAUSED),
    ("_scan_one", "os.stat"): (1, _UNPAUSED),
    ("_pid_namespace_members", "os.listdir"): (1, PAUSED),
    ("_host_pid_namespace", "os.readlink"): (1, "patched to the host's namespace: a constant"),
    ("_holder_is_gone", "os.kill"): (1, PAUSED),
    ("_is_zombie", "open"): (1, PAUSED),
    ("_is_zombie", "os.kill"): (1, PAUSED),
    ("_is_zombie", "os.readlink"): (1, _OWN),
    ("_is_zombie", "os.getpid"): (1, _OWN),
    ("_vouched", "os.readlink"): (1, _OWN),
    ("_vouched", "os.getpid"): (1, _OWN),
    ("_vouched", "open"): (1, PAUSED),
    ("_start_time", "open"): (1, PAUSED),
    ("_boottime_ticks", "open"): (1, PAUSED),
    ("_read_usage_s", "open"): (
        1,
        "the binding quota's usage file (UX-1936), read before the decision: no token moves at it",
    ),
    ("_affine_cpus", "os.sched_getaffinity"): (1, _SETUP),
    ("_affine_cpus", "os.cpu_count"): (1, _SETUP),
    ("PoolController.__init__", "os.path.exists"): (2, _SETUP),
    ("PoolController.__init__", "open"): (2, _SETUP),
    ("PoolController.__init__", "os.unlink"): (1, _SETUP),
    ("PoolController.__init__", "os.set_blocking"): (1, _SETUP),
    ("PoolController._try_withdraw", "os.read"): (1, PAUSED),
    ("PoolController._init_rule", "os.set_blocking"): (1, _SETUP),
    ("PoolController._post", "os.write"): (1, "the withdraw ticket (UX-2221): the rule walk's scheduler arm faults it"),
    ("PoolController._await_token", "select.poll"): (1, "waits for a readable vault (UX-2666): the read is paused"),
    ("PoolController._read_back", "os.read"): (
        1,
        "the withdraw ticket (UX-2221): the rule walk's scheduler arm faults it",
    ),
    ("PoolController.hold_scheduler", "os.set_blocking"): (1, "a keeper's latch, before its bst starts (UX-2220)"),
    ("PoolController._drained", "os.read"): (
        1,
        "a keeper's D (UX-2220): no token moves at it; the scheduler walk reads it",
    ),
    ("PoolController._say_scarce", "os.pwrite"): (1, "the byte bst's floor hangs on (UX-2670): no token moves at it"),
    ("PoolController._write_gate", "open"): (1, "the gate file a relay reads (UX-1543): no token moves at it"),
    ("PoolController._write_gate", "os.replace"): (1, "the gate file a relay reads (UX-1543): no token moves at it"),
    ("Broker.__init__", "os.set_blocking"): (1, _SETUP),
    ("Broker._list_done", "os.listdir"): (1, PAUSED),
    ("AdmissionBroker.__init__", "os.set_blocking"): (1, _SETUP),
}


def _syscall_sites():
    found = {}

    def visit(node, scope):
        for child in ast.iter_child_nodes(node):
            inner = scope
            if isinstance(child, (ast.FunctionDef, ast.ClassDef)):
                inner = child.name if scope == "<module>" else f"{scope}.{child.name}"
                if isinstance(node, ast.FunctionDef):
                    inner = f"{scope}.<locals>.{child.name}"
            if isinstance(child, ast.Call):
                call = ast.unparse(child.func)
                if call == "open" or call.split(".")[0] in ("os", "fcntl", "select"):
                    found[(scope, call)] = found.get((scope, call), 0) + 1
            visit(child, inner)

    for module in jobserver_harness.ACTORS:
        visit(ast.parse(pathlib.Path(module.__file__).read_text()), "<module>")
    return found


def test_every_syscall_site_in_the_pool_is_paused_or_named_exempt():
    found, named = _syscall_sites(), {site: count for site, (count, _how) in _SITES.items()}
    new = {site: count for site, count in found.items() if named.get(site) != count}
    assert (new, named.keys() - found.keys()) == ({}, set()), "a site the harness neither pauses nor exempts"


def test_the_walk_interleaves_and_faults_every_paused_site(tmp_path, monkeypatch):
    """Reached is not enough: another actor or the world moves while it waits there, and - unless its
    defect test owns the fault - a fault lands there, over the committed seeds."""
    wanted = {
        site: {"reached", "interleaved"} | ({"faulted"} if how == PAUSED else set())
        for site, (_count, how) in _SITES.items()
        if how in (PAUSED, UNFAULTED, _RETRIED)
    }
    seen, landed = {}, collections.Counter()
    for seed in range(100):
        with monkeypatch.context() as patch:
            harness = jobserver_harness.walk(tmp_path / str(seed), patch, seed)
            for site, marks in harness.sites.items():
                seen.setdefault(site, set()).update(marks)
            if seed < 20:  # UX-1640: every new fault lands in the tier's 20 seeds
                landed.update(harness.landed)
        short = {site: sorted(marks - seen.get(site, set())) for site, marks in wanted.items()}
        short = {site: marks for site, marks in short.items() if marks}
        if not short:
            break
    assert short == {}
    kinds = {
        f"{kind} {path}"
        for kind in ("truncate", "regrow", "rotate", "create")
        for path in ("ledger", "decisions", "requests")  # UX-1644: the admission broker's requests file
    }
    kinds |= {"stop interrupt", "stop interrupt after", "close interrupt", "stop again", "report", "report check"}
    assert kinds - set(landed) == set(), "a new fault the tier's walk never lands"
    assert jobserver_harness.Harness.unfaulted == {site for site, (_n, how) in _SITES.items() if how == UNFAULTED}


def test_an_interrupt_lands_only_on_the_thread_running_stop_or_close(tmp_path, monkeypatch):
    """UX-1640: a SIGINT reaches the tracer's main thread, which runs stop and close - never a pool worker's."""
    harness = _one(tmp_path, monkeypatch)
    with pytest.raises(jobserver_harness.Stall, match="a SIGINT lands on the thread running stop or close"):
        harness.resume("controller", "interrupt")
    harness.begin_shutdown()
    with pytest.raises(jobserver_harness.Stall, match="a SIGINT lands on the thread running stop or close"):
        harness.resume("shutdown", "interrupt")  # parked at its start: no stop entered yet


def test_a_seed_replays_step_for_step(tmp_path, monkeypatch):
    traces = []
    for run in range(2):
        with monkeypatch.context() as patch:
            traces.append(jobserver_harness.walk(tmp_path / str(run), patch, 3).trace)
    assert traces[0] == traces[1]
