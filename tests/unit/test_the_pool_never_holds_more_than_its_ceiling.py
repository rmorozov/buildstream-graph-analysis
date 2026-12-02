"""UX-1454: tokens in the vault + in proxies + held = ceiling - 1, always.
`Broker.note_done` wrote back whatever it drained, so a client that
returned more than it was granted grew the pool for the rest of the run,
and nothing said so. The broker now returns only what it granted and
logs the rest as `surplus`; `PoolController` names any vault reading
above the pool it tracks. UX-1510: a seeded walk of every actor on its
own thread under faults (`tests/jobserver_harness.py`) checks the sum.
"""

import ast
import json
import os
import pathlib

import pytest

from tests import jobserver_harness
from tools.jobserver import pool

CEILING = 6


def _broker(tmp_path, elements=("a.bst", "b.bst", "c.bst")):
    path, vault, _ = pool.open_jobserver(CEILING, str(tmp_path))
    proxies = pool.create_jobserver_proxies(str(tmp_path / "px"), dict.fromkeys(elements, "make"))
    ledger = tmp_path / "ledger.jsonl"
    broker = pool.Broker(vault, proxies, {e: i for i, e in enumerate(elements)}, ledger_path=str(ledger))
    return broker, vault, proxies, ledger


def _rows(ledger, event):
    if not ledger.exists():
        return []
    return [row for row in map(json.loads, ledger.read_text().splitlines()) if row.get("event") == event]


class TestASurplusReturnIsNotMinted:
    def test_three_extra_tokens_from_a_client_stay_out_of_the_vault(self, tmp_path):
        broker, vault, proxies, ledger = _broker(tmp_path, ("a.bst",))
        broker.note_running("a.bst")
        broker.tick()
        assert broker.granted["a.bst"] == CEILING - 1
        os.write(proxies["a.bst"], b"+++")
        broker.note_done("a.bst")
        assert pool._readable_tokens(vault) == CEILING - 1
        assert [row["tokens"] for row in _rows(ledger, "surplus")] == [3]
        assert broker.surplus == 3

    def test_an_honest_return_writes_back_every_token_and_logs_no_surplus(self, tmp_path):
        broker, vault, proxies, ledger = _broker(tmp_path, ("a.bst",))
        broker.note_running("a.bst")
        broker.tick()
        broker.note_done("a.bst")
        assert pool._readable_tokens(vault) == CEILING - 1
        assert _rows(ledger, "surplus") == []
        assert broker.surplus == 0


class TestThePoolControllerNamesAVaultAboveItsPool:
    def _controller(self, tmp_path):
        path, vault, _ = pool.open_jobserver(CEILING, str(tmp_path))
        ledger = tmp_path / "ledger.jsonl"
        paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")}
        pc = pool.PoolController(vault, CEILING, capacity=CEILING, ledger_path=str(ledger), psi_paths=paths)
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


def test_a_failed_re_read_after_the_liveness_test_refunds_nothing(tmp_path, monkeypatch):
    """UX-1528: the holder released between the liveness test and the failed re-read; no audit pays it."""
    harness = _one(tmp_path, monkeypatch, solo=True)
    holder = harness.spawn()
    harness.take(holder, 3)
    harness.acquire(holder)
    harness.run_to("audit", "kill")
    harness.finish_client(holder)  # release row, bytes back, exit
    harness.run_to("audit", "open", "refresh", fault="EIO")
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
    clean = [] if solo else [("controller", None, pool._BROKERS_VERDICT)]  # its own read was clean
    assert rows == [*clean, ("controller" if solo else "broker", None, pool._UNTAILED)]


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
        pool._BROKERS_VERDICT,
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
    path, tail = tmp_path / "ledger.jsonl", pool._HolderTail(str(tmp_path / "ledger.jsonl"))
    row = {"event": "acquire", "tool": "make", "pid": 7, "tokens": 3, "inv": "", "pidns": "", "element": ""}
    if steps:
        path.write_text(json.dumps(row) + "\n")
    for step in steps:
        if step == "eio":
            monkeypatch.setattr(
                pool, "open", lambda *_a, **_k: (_ for _ in ()).throw(OSError(5, "injected")), raising=False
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


#: Defects the walk found, each kept out of it by name (`Harness.unfaulted`, `exit_undecided`,
#: `rerun_proxied`) until its own row fixes it: these assert the harness's verdict, red once fixed.
Violation = jobserver_harness.Violation


def test_a_sandbox_that_starts_and_exits_inside_one_poll_is_granted_after_its_exit(tmp_path, monkeypatch):
    harness = _one(tmp_path, monkeypatch)
    harness.run_to("broker", "listdir")  # this poll read the decisions file before a.bst's row
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    harness.exit_sandbox("a.bst")
    harness.tick("broker")  # its `.done`: nothing granted yet, nothing drained
    harness.tick("broker")  # its decision row: running again
    assert harness.broker.granted["a.bst"] == 3 and harness.count(harness.vault) == 0
    with pytest.raises(Violation, match="surplus 3 > the 0 clients minted"):
        harness.stop()


def test_a_second_sandbox_of_one_element_is_never_drained(tmp_path, monkeypatch):
    harness = _one(tmp_path, monkeypatch)
    for _run in range(2):
        harness.start_sandbox("a.bst")
        harness.admit("a.bst", via=None)
        harness.tick("broker")  # granted 3
        harness.exit_sandbox("a.bst")
        harness.tick("broker")  # the second `.done` is the first's name: `_exit_once` passes it
    with pytest.raises(Violation, match="surplus 3 > the 0 clients minted"):
        harness.stop()


PAUSED, UNFAULTED = "paused, interleaved and faulted", "paused and interleaved: a fault is its defect test's"
_RETRIED = "paused and interleaved: its one error, EINTR, Python retries (PEP 475)"
_SETUP = "setup: the test's thread, before any actor starts"
_PATH = "a path string: no syscall"
_TABLE = "behind `_pid_namespace_members`: the virtual process table replaces it"
_CLOSE = "patched to record the close: no token moves at one"

#: Every syscall-shaped call in `pool.py` - `os.*`, `fcntl.*`, `select.*`, `open` - by (qualname, call): how
#: many, and how the walk meets it. A site not named here, or named with another count, is red.
_SITES = {
    ("<module>", "os.sysconf"): (1, "import time: a constant"),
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
    ("_append_row", "os.fstat"): (1, "the ledger the paused open returned: no token moves at it"),
    ("_append_row", "os.pread"): (1, "the ledger the paused open returned: no token moves at it"),
    ("_thread_exits", "os.close"): (1, _CLOSE),
    ("_fit_pipe", "fcntl.fcntl"): (2, _SETUP),
    ("_readable_tokens", "fcntl.ioctl"): (1, PAUSED),
    ("close_jobserver", "os.close"): (1, "the tracer's teardown: the walk's is `PoolShutdown.close`"),
    ("close_jobserver", "os.remove"): (1, "the tracer's teardown: the walk's is `PoolShutdown.close`"),
    ("PoolShutdown.close", "os.close"): (2, _CLOSE),
    ("_fd_identity", "os.fstat"): (1, "teardown's: every worker joined, no token moves at it"),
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
    ("_HolderTail.refresh", "open"): (1, PAUSED),
    ("_HolderTail.refresh", "os.fstat"): (1, "the handle `refresh` just opened: the walk never replaces the ledger"),
    ("_HolderTail._same_file", "os.fstat"): (1, "the handle `refresh` just opened: the walk never replaces the ledger"),
    ("_nspid", "open"): (1, _TABLE),
    ("_scan_one", "os.stat"): (1, _TABLE),
    ("_scan_one", "os.readlink"): (1, _TABLE),
    ("_pid_namespace_members", "os.getuid"): (1, _TABLE),
    ("_pid_namespace_members", "os.listdir"): (1, _TABLE),
    ("_host_pid_namespace", "os.readlink"): (1, "patched to the host's namespace: a constant"),
    ("_holder_is_gone", "os.kill"): (1, PAUSED),
    ("_is_zombie", "open"): (1, PAUSED),
    ("PoolController.__init__", "os.cpu_count"): (1, _SETUP),
    ("PoolController.__init__", "os.path.exists"): (2, _SETUP),
    ("PoolController.__init__", "open"): (1, _SETUP),
    ("PoolController.__init__", "os.set_blocking"): (1, _SETUP),
    ("PoolController._try_withdraw", "os.read"): (1, PAUSED),
    ("Broker.__init__", "os.set_blocking"): (1, _SETUP),
    ("Broker._drain_proxy", "os.read"): (1, PAUSED),
    ("Broker._scan_decisions", "open"): (1, PAUSED),
    ("Broker._scan_done", "os.listdir"): (1, PAUSED),
    ("AdmissionBroker.__init__", "os.set_blocking"): (1, _SETUP),
    ("AdmissionBroker._scan_requests", "open"): (1, PAUSED),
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

    visit(ast.parse(pathlib.Path(pool.__file__).read_text()), "<module>")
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
    seen = {}
    for seed in range(20):
        with monkeypatch.context() as patch:
            for site, marks in jobserver_harness.walk(tmp_path / str(seed), patch, seed).sites.items():
                seen.setdefault(site, set()).update(marks)
        short = {site: sorted(marks - seen.get(site, set())) for site, marks in wanted.items()}
        short = {site: marks for site, marks in short.items() if marks}
        if not short:
            break
    assert short == {}
    assert jobserver_harness.Harness.unfaulted == {site for site, (_n, how) in _SITES.items() if how == UNFAULTED}


def test_a_seed_replays_step_for_step(tmp_path, monkeypatch):
    traces = []
    for run in range(2):
        with monkeypatch.context() as patch:
            traces.append(jobserver_harness.walk(tmp_path / str(run), patch, 3).trace)
    assert traces[0] == traces[1]
