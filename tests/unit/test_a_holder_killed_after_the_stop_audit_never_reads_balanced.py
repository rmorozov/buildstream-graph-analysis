"""UX-1822: a controller final row reads balanced only if every holder it books was seen alive, through a read it can
vouch for, after its vault count. A holder killed after the stop audit is debt, a holder no read can vouch for is
unknown."""

import contextlib
import json
import os
import signal
import subprocess
import sys
import textwrap
import time

import pytest

from tests.jobserver_harness import Harness
from tools.jobserver import _io, audit
from tools.jobserver import controller as controller_mod
from tools.jobserver.controller import PoolController

POOL = 4
FOREIGN_NS = "pid:[4026999999]"


class _Pool:
    """A vault of `POOL` tokens, a ledger, a controller over both: the books `stop` closes."""

    def __init__(self, tmp_path, broker_owns_audit=False):
        vault = tmp_path / "vault"
        os.mkfifo(vault)
        self.fd = os.open(vault, os.O_RDWR | os.O_NONBLOCK)
        os.write(self.fd, b"+" * POOL)
        self.ledger = tmp_path / "ledger.jsonl"
        self.ledger.write_text("")
        seed = {"seed": POOL, "broker_owns_audit": broker_owns_audit}
        self.controller = PoolController(self.fd, POOL + 1, ledger_path=str(self.ledger), psi_paths=seed)
        self.procs = []

    def process(self, *argv):
        self.procs.append(subprocess.Popen(argv or ("sleep", "600")))
        return self.procs[-1]

    def take(self, pid, tokens=1, **extra):
        """A holder takes `tokens` and writes its acquire row."""
        assert len(os.read(self.fd, tokens)) == tokens
        st = os.fstat(self.fd)
        row = {"event": "acquire", "pid": pid, "tool": "make", "tokens": tokens, "element": "", "t": time.time()}
        row |= {"fifo": f"{st.st_dev}:{st.st_ino}", **extra}
        with open(self.ledger, "a", encoding="utf-8") as handle:
            handle.write("\n" + json.dumps(row) + "\n")

    def vault(self):
        return _io._count_tokens(self.fd)

    def final(self):
        rows = [json.loads(line) for line in self.ledger.read_text().splitlines() if line.strip()]
        return [row for row in rows if row.get("event") == "final"][-1]

    def close(self):
        for proc in self.procs:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
        os.close(self.fd)


@pytest.fixture
def pool(tmp_path):
    made = _Pool(tmp_path)
    yield made
    made.close()


def _kill(proc):
    proc.kill()
    proc.wait()


def _gone_at_read(monkeypatch, nth, pool):
    """A holder takes after the `nth` vault count `_write_final` makes, writes its row, and is dead at the next read."""
    real, calls = controller_mod._count_tokens, []

    def count(fd):
        tokens = real(fd)
        calls.append(fd)
        if fd == pool.fd and len(calls) == nth:
            holder = pool.process()
            pool.take(holder.pid)
            _kill(holder)
        return tokens

    monkeypatch.setattr(controller_mod, "_count_tokens", count)


@pytest.mark.parametrize("where", ["PoolController._write_final", "PoolController.audit_leaks"])
def test_the_verifiers_holder_at_every_park_never_reads_balanced(tmp_path, monkeypatch, where):
    """Round 202's schedule: a holder takes, acquires and is killed at a park of the stop audit or the final row."""
    harness = Harness(tmp_path, monkeypatch, solo=True, ceiling=10, admission=False)
    late, done = harness.spawn(), []

    def fault(actor):
        if actor.inside(where) and not done:
            done.append(actor.site)
            harness.take(late, 1)
            harness.acquire(late)
            harness.kill(late)

    harness.stop(fault=fault)
    assert done and harness.violations == []
    assert harness.final_rows()[-1]["balanced"] is not True or where == "PoolController.audit_leaks"


@pytest.mark.parametrize(("nth", "balanced"), [(1, False), (2, False), (3, True)], ids=["count-1", "count-2", "none"])
def test_a_holder_taking_after_the_vault_count_and_dead_at_the_read_is_debt(pool, monkeypatch, nth, balanced):
    _gone_at_read(monkeypatch, nth, pool)
    pool.controller.stop()
    final = pool.final()
    assert final["balanced"] is balanced
    assert final["debt"] == (0 if balanced else 1)


def test_a_pid_answering_with_another_start_after_the_audit_is_gone(pool, monkeypatch):
    """The holder's row names its start: a pid that answers with another one at the final read is another's now."""
    holder = pool.process()
    pid = holder.pid
    pool.take(pid, start=audit._start_time(pid) - audit._boottime_ticks())
    real, reuse = pool.controller.audit_leaks, []

    def audit_then_restart(final=False):  # UX-2236: stop()'s audit passes `final`
        out = real(final=final)
        monkeypatch.setattr(audit, "_start_time", lambda p, proc="/proc": 10**9 if p == pid else None)
        reuse.append(pid)
        return out

    monkeypatch.setattr(pool.controller, "audit_leaks", audit_then_restart)
    pool.controller.stop()
    assert reuse and pool.final()["balanced"] is False


@pytest.mark.skipif(os.geteuid() != 0, reason="a forced pid and a foreign /proc need root, unshare and nsenter")
def test_a_pid_reused_by_a_real_process_before_the_read_is_gone_by_its_start(pool, monkeypatch):
    holder = pool.process()
    pid = holder.pid
    pool.take(pid, start=audit._start_time(pid) - audit._boottime_ticks())
    real, reuse = pool.controller.audit_leaks, []

    last = "/proc/sys/kernel/ns_last_pid"
    with open(last, encoding="utf-8") as handle:
        was = handle.read()

    def audit_then_reuse(final=False):  # UX-2236: stop()'s audit passes `final`
        out = real(final=final)
        _kill(holder)
        time.sleep(0.05)  # the reuser starts on a later tick
        with open(last, "w", encoding="utf-8") as handle:
            handle.write(str(pid - 1))
        reuse.append(pool.process())
        return out

    monkeypatch.setattr(pool.controller, "audit_leaks", audit_then_reuse)
    try:
        pool.controller.stop()
    finally:
        with open(last, "w", encoding="utf-8") as handle:
            handle.write(was)
    if reuse[0].pid != pid:
        pytest.skip("another process took the forced pid")
    assert pool.final()["balanced"] is False


def test_a_holder_its_invocation_stands_for_is_not_vouched_alive(pool):
    """A key naming a sandbox invocation and no namespace: the invocation alive says nothing of the holder."""
    holder, invocation = pool.process(), pool.process()
    pool.take(holder.pid, inv=str(invocation.pid))
    _kill(holder)
    pool.controller.stop()
    final = pool.final()
    assert (final["balanced"], final["unknown"]) == (None, audit._UNVOUCHED)
    assert pool.vault() == POOL - 1


def test_a_zombie_read_through_a_foreign_proc_is_not_vouched_by_the_kill_that_a_zombie_answers(pool, monkeypatch):
    holder = pool.process()
    pool.take(holder.pid)
    os.kill(holder.pid, signal.SIGKILL)
    time.sleep(0.2)  # never waited: a zombie that still answers kill(pid, 0)
    real = os.readlink
    monkeypatch.setattr(audit.os, "readlink", lambda path, *a: "1" if path == "/proc/self" else real(path, *a))
    pool.controller.stop()
    final = pool.final()
    assert (final["balanced"], final["unknown"]) == (None, audit._UNVOUCHED)


def test_a_live_host_pid_read_through_a_foreign_proc_is_not_vouched(pool, monkeypatch):
    """Another namespace's /proc names a process of its own at the holder's pid: its stat is not the holder's."""
    holder = pool.process()
    pool.take(holder.pid)
    real = os.readlink
    monkeypatch.setattr(audit.os, "readlink", lambda path, *a: "1" if path == "/proc/self" else real(path, *a))
    pool.controller.stop()
    final = pool.final()
    assert (final["balanced"], final["unknown"]) == (None, audit._UNVOUCHED)


def test_a_zombie_holder_on_our_own_proc_is_refunded_by_the_stop_audit(pool):
    holder = pool.process()
    pool.take(holder.pid)
    os.kill(holder.pid, signal.SIGKILL)
    time.sleep(0.2)
    pool.controller.stop()
    final = pool.final()
    assert (final["balanced"], final["vault"]) == (True, POOL)


@pytest.mark.parametrize("state", ["alive", "zombie"])
def test_another_uids_holder_the_auditor_cannot_signal_is_vouched_by_its_stat(pool, monkeypatch, state):
    """kill answers EPERM: a live holder reads balanced through its stat, an unreaped one reads unknown."""
    holder = pool.process()
    pool.take(holder.pid)
    if state == "zombie":
        os.kill(holder.pid, signal.SIGKILL)
        time.sleep(0.2)
    real = os.kill

    def kill(pid, sig):
        if pid == holder.pid and sig == 0:
            raise PermissionError(1, "not permitted")
        return real(pid, sig)

    monkeypatch.setattr(audit.os, "kill", kill)
    pool.controller.stop()
    final = pool.final()
    assert (final["balanced"], final["unknown"]) == ((True, None) if state == "alive" else (None, audit._UNVOUCHED))


@pytest.mark.parametrize(
    ("scans", "balanced"),
    [
        ([({FOREIGN_NS: {7}}, set())], True),
        ([({FOREIGN_NS: {7}}, set()), ({FOREIGN_NS: {8}}, set())], False),
        ([({FOREIGN_NS: {7}}, set()), ({FOREIGN_NS: {8}}, {FOREIGN_NS})], None),
    ],
    ids=["a-member", "left-after-the-audit", "unscanned-after-the-audit"],
)
def test_a_namespaced_holder_is_vouched_only_by_a_member_of_its_scan(pool, monkeypatch, scans, balanced):
    """The stop audit's scan and the final read's are two: the last of them answers for the books."""
    walked = []
    monkeypatch.setattr(
        audit, "_pid_namespace_members", lambda: walked.append(1) or scans[min(len(walked), len(scans)) - 1]
    )
    pool.take(7, pidns=FOREIGN_NS)
    pool.controller.stop()
    assert pool.final()["balanced"] is balanced


@pytest.mark.parametrize("unknown", [FOREIGN_NS, "*", (FOREIGN_NS, 7)], ids=["namespace", "partial-scan", "pid"])
def test_a_member_of_a_scan_that_could_not_finish_is_not_vouched(monkeypatch, unknown):
    """The holder's pid in its namespace's table, but the scan names that namespace, itself or the pid unread."""
    monkeypatch.setattr(audit, "_pid_namespace_members", lambda: ({FOREIGN_NS: {7}}, {unknown}))
    assert audit._judged_at_read({(7, "", FOREIGN_NS): ("make", 1, "e")}) == ({}, True)


@pytest.mark.parametrize(("owns", "scans"), [(False, 1), (True, 0)], ids=["own-audit", "brokers-audit"])
def test_a_thousand_namespaced_holders_cost_one_scan(tmp_path, monkeypatch, owns, scans):
    seen = []
    real = audit._pid_namespace_members
    monkeypatch.setattr(audit, "_pid_namespace_members", lambda: seen.append(1) or real())
    made = _Pool(tmp_path, owns)
    try:
        with open(made.ledger, "a", encoding="utf-8") as handle:
            for pid in range(100, 1100):
                row = {"event": "acquire", "pid": pid, "pidns": FOREIGN_NS, "tool": "make", "element": "e"}
                handle.write("\n" + json.dumps(row | {"tokens": int(pid == 100), "t": time.time()}) + "\n")
        made.controller._write_final()
    finally:
        made.close()
    assert len(seen) == scans


_HIDDEN = textwrap.dedent(
    """
    import os, subprocess, sys, time
    sys.path.insert(0, sys.argv[1])
    from tests.unit.test_a_holder_killed_after_the_stop_audit_never_reads_balanced import _Pool
    from pathlib import Path
    pool = _Pool(Path(sys.argv[2]))
    inv = subprocess.Popen(["unshare", "--pid", "--fork", "sh", "-c", "sleep 601 & sleep 602 & wait"])
    time.sleep(0.5)
    sh = int(open(f"/proc/{inv.pid}/task/{inv.pid}/children").read().split()[0])
    kids = [int(k) for k in open(f"/proc/{sh}/task/{sh}/children").read().split()]
    host = [k for k in kids if "601" in open(f"/proc/{k}/cmdline").read()][0]
    nspid = int([l for l in open(f"/proc/{host}/status") if l.startswith("NSpid")][0].split()[-1])
    pool.take(nspid, inv=str(inv.pid), pidns=os.readlink(f"/proc/{sh}/ns/pid"))
    os.kill(host, 9)
    time.sleep(0.3)
    pool.controller.stop()
    final = pool.final()
    print("RESULT", final["balanced"], final["vault"], flush=True)
    os.kill(sh, 9)  # the namespace's init: its sleeps die with it, nothing outside it is signalled
    inv.kill()
    inv.wait()
    pool.close()
    """
)


@pytest.mark.skipif(os.geteuid() != 0, reason="needs root, unshare -m, setpriv, nsenter and a hidepid proc mount")
def test_a_holder_no_hidepid_proc_can_vouch_for_reads_unknown(tmp_path):
    script = tmp_path / "hidden.py"
    script.write_text(_HIDDEN)
    root = os.getcwd()
    command = (
        f"mount -t proc -o hidepid=2 proc /proc && setpriv --bounding-set=-sys_ptrace "
        f"{sys.executable} -I {script} {root} {tmp_path / 'pool'}"
    )
    (tmp_path / "pool").mkdir()
    run = subprocess.Popen(
        ["unshare", "-m", "sh", "-c", command], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        start_new_session=True,
    )  # fmt: skip
    try:
        out, err = run.communicate(timeout=60)
    finally:
        with contextlib.suppress(ProcessLookupError):  # a group that already exited has nothing left to kill
            os.killpg(run.pid, signal.SIGKILL)  # the sandbox's namespace init ignores SIGTERM from outside
        run.wait()
    assert "RESULT None 3" in out, out + err
