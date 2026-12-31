"""UX-2220: a dead bst's tokens go home only once its keeper has seen its whole tree leave.

The container case: a stand-in bst booking the real `bst_scheduler` rows runs 8 sandboxes 4 at a time, each the make
wrapper over GNU make in a session of its own, through `run_wrapped` under the keeper and `Pool(dynamic)` at ceiling
4; kill -9 of its pid at 2 s. Recipes log their start and end, a TERM trap the end of a killed one. The keeper cases
run stand-ins that arm C with `A` as bst_patch does (UX-2236: an abnormal end then reads `K`, an unarmed one `N`);
the latch cases the real `PoolController` over a FIFO.
"""

import contextlib
import importlib.util
import json
import os
import pathlib
import signal
import subprocess
import sys
import textwrap
import threading
import time

import pytest
import token_fault

from tests import jobserver_peak
from tools.bst_run_wrapped import Launched, run_wrapped, shutdown_build_group, start_build
from tools.jobserver import Pool, PoolSpec, _io, audit, bst_patch, bst_scheduler, controller, keeper
from tools.jobserver.controller import PoolController

pytestmark = [pytest.mark.timeout(120), pytest.mark.usefixtures("pipes_let_go")]
REPO = pathlib.Path(__file__).resolve().parents[2]
CEILING, RECIPE_S, KILL_AT = 4, 5, 2.0
UNSTAGE_S = 1.5  # a TERMed recipe's end: past one audit interval, so an audit inside the drain is seen
TRAP = 'trap \'trap "" TERM; sleep {slow}; echo "{name} $(date +%s.%N)" >> "{log}"; exit 0\' TERM\n'


def _tool(path, body):
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(0o755)
    return str(path)


def _gone(pid):
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8") as handle:
            return handle.read().rpartition(")")[2].split()[0] == "Z"
    except (FileNotFoundError, ProcessLookupError):  # reaped before the open, or between it and the read
        return True


def _end(pids):
    for pid in pids:  # each a pid this test recorded
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)


def _in_sessions(sids):
    """Live pids whose session is one of `sids`: a `Z` leader with a thread left is live."""
    alive = []
    for name in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{name}/stat", encoding="utf-8") as handle:
                fields = handle.read().rpartition(")")[2].split()
            threads = len(os.listdir(f"/proc/{name}/task")) if fields[0] == "Z" else 2  # a Z leader's threads run on
        except OSError:
            continue
        if int(fields[3]) in sids and threads > 1:  # state, ppid, pgrp, session
            alive.append(int(name))
    return alive


def _pids(tmp, name, count=1):
    """The pids a stand-in wrote to `tmp/name`, once it named `count`."""
    path = tmp / name
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if path.exists() and len(path.read_text().split()) >= count:
            return [int(word) for word in path.read_text().split()]
        time.sleep(0.02)
    raise AssertionError(f"{name} never named {count} pid(s)")


@pytest.fixture(autouse=True)
def _ends_what_it_started(tmp_path):
    """Every session a stand-in recorded is ended after the test, red or green."""
    yield
    names = ("keeper", "bst", "sandbox", "casd", "gc", "unshare", "sandboxes")
    sids = {pid for name in names if (tmp_path / name).exists() for pid in _pids(tmp_path, name)}
    _end(_in_sessions(sids))


def test_the_session_reader_finds_a_live_member_and_a_z_leaders_threads(tmp_path):
    """What the cleanup and the container case's "nothing left alive" read: a session by its own field."""
    orphan = tmp_path / "orphan.py"
    orphan.write_text("import time" + ZLEADER)
    member = subprocess.Popen(["sh", "-c", "sleep 60 & wait"], start_new_session=True)
    leader = subprocess.Popen([sys.executable, str(orphan)], start_new_session=True)
    try:
        deadline = time.monotonic() + 10
        while not _gone(leader.pid) and time.monotonic() < deadline:
            time.sleep(0.02)
        found = set(_in_sessions({member.pid, leader.pid}))
    finally:
        _end([member.pid, leader.pid])
        member.wait(), leader.wait()
    assert {member.pid, leader.pid} <= found and len(found) == 3, found


class Keeper:
    """The keeper over a stand-in child (`code`, Python); `D` read with the time it was read."""

    def __init__(self, tmp_path, code, kill_s=None, give_up_s=None, stderr=None, close_d=False, args=()):
        self.tmp = tmp_path
        self.r, w = os.pipe()
        child = [sys.executable, "-c", textwrap.dedent(code), str(tmp_path), *args]
        argv, extra = keeper.spawn_argv(child, w)
        if kill_s is not None or give_up_s is not None:
            boot = (
                f"import sys; sys.path.insert(0, {str(REPO / 'tools/jobserver')!r}); import keeper; "
                f"keeper.KILL_S, keeper.GIVE_UP_S = {kill_s or keeper.KILL_S}, {give_up_s or keeper.GIVE_UP_S}; "
                "sys.exit(keeper.main(sys.argv[1:]))"
            )
            argv = [sys.executable, "-I", "-c", boot, str(w)]
        env = {**os.environ, **extra, "PYTHONPATH": str(REPO)}
        self.proc = subprocess.Popen(argv, env=env, pass_fds=(w,), start_new_session=True, stderr=stderr)
        with open(tmp_path / "keeper", "a", encoding="utf-8") as pids:
            pids.write(f"{self.proc.pid}\n")
        os.close(w)
        if close_d:
            os.close(self.r)
            self.r = None
        self.started = time.time()

    def pids(self, name, count=1):
        return _pids(self.tmp, name, count)

    def finish(self, timeout=60):
        rc = self.proc.wait(timeout=timeout)
        data, at = b"", None
        if self.r is not None:
            data, at = os.read(self.r, 8), time.time()
            os.close(self.r)
        return rc, data, at

    def log(self):
        path = self.tmp / "ends.log"
        return dict(line.split() for line in path.read_text().splitlines()) if path.exists() else {}


BASE = """
import os, subprocess, sys, time
tmp = sys.argv[1]
def spawn(name, argv, **kw):
    p = subprocess.Popen(argv, start_new_session=kw.pop("session", True), **kw)
    with open(os.path.join(tmp, name), "a") as f:
        f.write(f"{p.pid}\\n")
    return p
def sandbox(name="sandbox", slow=0, ignore=False):
    trap = "trap '' TERM;" if ignore else (
        f"trap 'trap \\"\\" TERM; sleep {slow}; echo \\"{name} $(date +%s.%N)\\" >> {tmp}/ends.log; exit 0' TERM;")
    return spawn(name, ["sh", "-c", trap + " sleep 60 & wait"])
with open(os.path.join(tmp, "bst"), "w") as f:
    f.write(f"{os.getpid()}\\n")
"""
SPAWN = (
    BASE
    + """
if os.environ.get("BGA_KEEPER_CLEAN"):  # bst_patch.clean_fd(): armed
    os.write(int(os.environ["BGA_KEEPER_CLEAN"].split(":")[0]), b"A")
"""
)


@pytest.mark.parametrize("how", ["kill -9 bst", "kill -9 bst's group", "SIGTERM keeper", "SIGUSR1 keeper"])
def test_a_death_drains_bsts_tree_before_d(tmp_path, how):
    handle = Keeper(tmp_path, SPAWN + "sandbox(slow=0.5)\ntime.sleep(60)\n")
    (bst,), (box,) = handle.pids("bst"), handle.pids("sandbox")
    try:
        time.sleep(0.3)
        {
            "kill -9 bst": lambda: os.kill(bst, signal.SIGKILL),
            "kill -9 bst's group": lambda: os.killpg(bst, signal.SIGKILL),
            "SIGTERM keeper": lambda: os.kill(handle.proc.pid, signal.SIGTERM),
            "SIGUSR1 keeper": lambda: os.kill(handle.proc.pid, signal.SIGUSR1),
        }[how]()
        rc, data, at = handle.finish()
    finally:
        _end([bst, box])
    assert data == b"K" and rc == (-15 if how == "SIGTERM keeper" else -9)
    assert float(handle.log()["sandbox"]) <= at, "D was read before the TERMed sandbox ended"
    assert _gone(bst) and _gone(box)


def test_exit_255_with_an_orphan_writes_d_only_after_it(tmp_path):
    handle = Keeper(tmp_path, SPAWN + "sandbox(slow=0.5)\ntime.sleep(0.3)\nos._exit(255)\n")
    rc, data, at = handle.finish()
    box = handle.pids("sandbox")[0]
    assert (rc, data) == (255, b"K")
    assert float(handle.log()["sandbox"]) <= at and _gone(box)


def test_a_stopped_orphan_is_continued_for_its_term(tmp_path):
    code = SPAWN + "p = sandbox()\ntime.sleep(0.3)\nos.kill(p.pid, 19)\nos._exit(1)\n"
    started = time.monotonic()
    rc, data, _ = Keeper(tmp_path, code).finish()
    assert (rc, data) == (1, b"K")
    assert time.monotonic() - started < keeper.KILL_S / 3, "the stopped orphan waited for the KILL step"


def test_casd_is_termed_once_no_other_child_is_left(tmp_path):
    casd = _tool(
        tmp_path / keeper.CASD, TRAP.format(slow=0, name="casd", log=tmp_path / "ends.log") + "sleep 60 &\nwait\n"
    )
    code = SPAWN + f"spawn('casd', [{casd!r}], session=False)\nsandbox(slow=0.5)\ntime.sleep(60)\n"
    handle = Keeper(tmp_path, code)
    (bst,), (casd_pid,) = handle.pids("bst"), handle.pids("casd")
    time.sleep(0.3)
    os.kill(bst, signal.SIGKILL)
    rc, data, _ = handle.finish()
    ends = handle.log()
    assert data == b"K" and float(ends["casd"]) >= float(ends["sandbox"]), ends
    assert _gone(casd_pid)


def test_pgrep_for_bsts_argv_never_matches_the_keeper(tmp_path):
    handle = Keeper(tmp_path, SPAWN + "time.sleep(60)\n", args=("bga-keeper-marker-2220",))
    (bst,) = handle.pids("bst")
    found = subprocess.run(["pgrep", "-f", "bga-keeper-marker-2220"], capture_output=True, text=True).stdout.split()
    os.kill(bst, signal.SIGKILL)
    handle.finish()
    assert [int(pid) for pid in found] == [bst]


def test_a_double_forked_setsid_grandchild_is_drained(tmp_path):
    inner = TRAP.format(slow=0.3, name="grandchild", log=tmp_path / "ends.log") + "echo $$ > " + str(tmp_path / "gc")
    script = _tool(tmp_path / "gc.sh", inner + "\nsleep 60 &\nwait\n")
    code = SPAWN + f"subprocess.run(['sh', '-c', 'setsid {script} &'])\ntime.sleep(60)\n"
    handle = Keeper(tmp_path, code)
    (bst,), (grandchild,) = handle.pids("bst"), handle.pids("gc")
    try:
        os.kill(bst, signal.SIGKILL)
        rc, data, at = handle.finish()
    finally:
        _end([grandchild])
    assert data == b"K" and float(handle.log()["grandchild"]) <= at


ZLEADER = """
import ctypes, threading
threading.Thread(target=time.sleep, args=(60,)).start()
ctypes.CDLL(None).pthread_exit(None)
"""


def test_an_orphan_whose_main_thread_exited_is_drained(tmp_path):
    """Its leader reads `Z` in its stat while a thread runs on: it is still bst's tree."""
    orphan = tmp_path / "orphan.py"
    orphan.write_text("import time" + ZLEADER)
    code = SPAWN + f"spawn('sandbox', [sys.executable, {str(orphan)!r}])\ntime.sleep(60)\n"
    handle = Keeper(tmp_path, code, kill_s=30, give_up_s=3)
    (bst,), (box,) = handle.pids("bst"), handle.pids("sandbox")
    deadline = time.monotonic() + 10
    while not _gone(box) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert len(os.listdir(f"/proc/{box}/task")) > 1, "the stand-in's leader never read Z with a thread left"
    os.kill(bst, signal.SIGKILL)
    rc, data, _ = handle.finish()
    assert (rc, data) == (-9, b"K") and not os.path.exists(f"/proc/{box}")


needs_root = pytest.mark.skipif(os.geteuid() != 0 or not os.path.exists("/usr/bin/unshare"), reason="needs root")


@needs_root
def test_a_pid_namespaces_init_is_reparented_and_killed(tmp_path):
    code = SPAWN + "spawn('unshare', ['unshare', '--pid', '--fork', 'sleep', '60'])\ntime.sleep(60)\n"
    handle = Keeper(tmp_path, code, kill_s=1.0)
    (bst,), (unshare,) = handle.pids("bst"), handle.pids("unshare")
    time.sleep(0.3)
    inner = [
        int(p) for p in subprocess.run(["pgrep", "-P", str(unshare)], capture_output=True, text=True).stdout.split()
    ]
    os.kill(unshare, signal.SIGKILL)
    time.sleep(0.2)
    os.kill(bst, signal.SIGKILL)
    rc, data, _ = handle.finish()
    assert inner and data == b"K" and all(_gone(pid) for pid in inner)


@needs_root
def test_a_keeper_whose_proc_is_not_its_namespaces_refuses(tmp_path):
    r, w = os.pipe()
    argv, extra = keeper.spawn_argv(["true"], w)
    done = subprocess.run(
        ["unshare", "--pid", "--fork", *argv],
        env={**os.environ, **extra},
        pass_fds=(w,),
        capture_output=True,
        text=True,
    )
    os.close(w)
    assert done.returncode == 2 and "refused: /proc is not this pid namespace's" in done.stderr
    os.close(r)


def test_a_term_proof_child_past_the_give_up_gets_no_d(tmp_path):
    handle = Keeper(tmp_path, SPAWN + "sandbox(ignore=True)\ntime.sleep(0.3)\nos._exit(7)\n", kill_s=30, give_up_s=1)
    rc, data, _ = handle.finish()
    box = handle.pids("sandbox")[0]
    alive = not _gone(box)
    _end([box])
    assert (rc, data, alive) == (7, b"", True)


@pytest.mark.parametrize("gone", ["D's reader, at the KILL step", "stderr's reader, at the give-up"])
def test_with_bga_gone_the_keeper_still_drains_and_mirrors_bst(tmp_path, gone):
    r, w = os.pipe()
    os.close(r)
    at_kill = gone.startswith("D")
    timings = {"kill_s": 0.5, "give_up_s": 5} if at_kill else {"kill_s": 30, "give_up_s": 0.5}
    code = SPAWN + "sandbox(ignore=True)\ntime.sleep(0.3)\nos._exit(7)\n"
    handle = Keeper(tmp_path, code, stderr=w, close_d=at_kill, **timings)
    os.close(w)
    rc, _, _ = handle.finish()
    assert (rc, _gone(handle.pids("sandbox")[0])) == (7, at_kill)


def test_bsts_argv_past_max_arg_strlen_reaches_it_whole(tmp_path):
    targets = [f"element-{n:06d}/with-a-long-name.bst" for n in range(4200)]
    r, w = os.pipe()
    argv, extra = keeper.spawn_argv([sys.executable, "-c", "import sys; print(len(sys.argv[1:]))", *targets], w)
    assert len(json.dumps(targets)) > 131072
    done = subprocess.run(argv, env={**os.environ, **extra}, pass_fds=(w,), capture_output=True, text=True)
    os.close(w)
    assert (done.returncode, done.stdout.strip(), os.read(r, 4)) == (0, "4200", b"N")  # never armed
    os.close(r)


CLI = """
import importlib.util
sys.path.insert(0, os.environ["PYTHONPATH"])
from tools.jobserver import bst_patch, bst_scheduler
clean = bst_patch.clean_fd()
r, w = os.pipe()
os.write(w, b"++")
tokens = bst_scheduler.TokenResources(bst_scheduler._Stock(3), bst_scheduler._Scheduler(), bst_scheduler.Vault(r))
tokens.fd = r
tokens.reserve([2, 0]); tokens.reserve([2, 0])
if sys.argv[2] == "idle":
    tokens.release([2, 0]); tokens.release([2, 0])
sandbox(slow=0.5)
bst_patch.run_cli(lambda: 0, bst_scheduler, clean)
"""


def test_a_clean_idle_exit_writes_d_at_once_and_ends_nothing(tmp_path):
    handle = Keeper(tmp_path, BASE + CLI, args=("idle",))
    rc, data, _ = handle.finish()
    box = handle.pids("sandbox")[0]
    alive = not _gone(box)
    _end([box])
    assert (rc, data, alive) == (0, b"D", True)


def test_a_clean_exit_holding_a_token_takes_the_drain(tmp_path):
    """bst_patch writes C only when idle(): a held token sends the keeper down the abnormal path."""
    handle = Keeper(tmp_path, BASE + CLI, args=("held",))
    rc, data, at = handle.finish()
    assert (rc, data) == (0, b"K")
    assert float(handle.log()["sandbox"]) <= at and _gone(handle.pids("sandbox")[0])


def test_a_c_write_to_a_gone_keeper_keeps_bsts_exit(tmp_path):
    r, w = os.pipe()
    os.close(r)
    with pytest.raises(SystemExit) as exited:
        bst_patch.run_cli(lambda: 3, bst_scheduler, w)
    os.close(w)
    assert exited.value.code == 3


def test_the_plain_paths_kill_step_reaches_bst_through_the_keeper(tmp_path, monkeypatch):
    monkeypatch.setattr("tools.bst_run_wrapped.TERM_WAIT_S", 0.5)
    r, w = os.pipe()
    code = SPAWN + "import signal\nsignal.signal(2, 1); signal.signal(15, 1)\nsandbox()\ntime.sleep(60)\n"
    proc = start_build(
        [sys.executable, "-c", code, str(tmp_path)], (keeper.spawn_argv, w), env={**os.environ, "PYTHONPATH": str(REPO)}
    )
    (bst,), (box,) = _pids(tmp_path, "bst"), _pids(tmp_path, "sandbox")
    try:
        assert shutdown_build_group(proc, grace=0.3) is False
    finally:
        _end([bst, box])
    assert proc.returncode == -9 and os.read(r, 4) == b"K"
    assert _gone(bst) and _gone(box)
    os.close(r)


REUSED = """
import json, os, signal, subprocess, sys, time, types
sys.path.insert(0, sys.argv[1])
import keeper
child, orphan = subprocess.Popen(["sleep", "0.2"]), subprocess.Popen(["sleep", "1"])
state, after = {"reaped": False}, []
real_reap, real_killpg = keeper._reap, os.killpg
def reap(pid):
    got = real_reap(pid)
    state["reaped"] = state["reaped"] or got[0] is not None
    return got
def killpg(group, sig):
    if state["reaped"] and group == child.pid:
        after.append(sig)
    return real_killpg(group, sig)
def sigtimedwait(_signals, timeout):
    time.sleep(timeout)
    return types.SimpleNamespace(si_signo=signal.SIGTERM)
keeper._reap, keeper.os.killpg, keeper.signal.sigtimedwait = reap, killpg, sigtimedwait
d, w = os.pipe()
c, _ = os.pipe()
os.set_blocking(c, False)
rc = keeper._loop(child.pid, w, c)
print(json.dumps([rc, os.read(d, 1).decode(), after]))
"""


def test_a_signal_after_bsts_reap_is_never_forwarded_to_its_pid(tmp_path):
    """Once the keeper reaps bst its pid and group may be another process's: a TERM then is not forwarded."""
    done = subprocess.run(
        [sys.executable, "-c", REUSED, str(REPO / "tools/jobserver")], capture_output=True, text=True, timeout=60
    )
    assert json.loads(done.stdout) == [0, "N", []], done.stderr  # C never armed; a forward is never clean


# -- the latch -----------------------------------------------------------------------------------------------------


class Books:
    """A FIFO vault at pool 3 under a real `PoolController`; `bst(pid)` books one token under a dead pid."""

    def __init__(self, tmp_path):
        os.mkfifo(tmp_path / "vault")
        self.fd = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
        os.write(self.fd, b"+++")
        self.ledger = str(tmp_path / "ledger.jsonl")
        paths = {"seed": 3, "broker_owns_audit": False, "cpu": "/nonexistent", "memory": "/nonexistent"}
        self.controller = PoolController(self.fd, CEILING, ledger_path=self.ledger, psi_paths=paths)

    def bst(self):
        dead = subprocess.Popen(["true"])
        dead.wait()
        books = bst_scheduler.Vault(self.fd, self.ledger, True, (dead.pid, None))
        tokens = bst_scheduler.TokenResources(bst_scheduler._Stock(3), bst_scheduler._Scheduler(), books)
        tokens.reserve([2, 0])
        assert tokens.reserve([2, 0]) and tokens.booked == 1

    def latch(self):
        r, w = os.pipe()
        self.controller.hold_scheduler(r)
        return w

    def refunded(self, final=True):
        return sum(row["tokens"] for row in self.controller.audit_leaks(final=final))

    def final(self):
        self.controller.stop()
        rows = [json.loads(line) for line in open(self.ledger, encoding="utf-8") if line.strip()]
        return [row for row in rows if row.get("event") == "final"][-1]


def test_a_later_drained_keeper_never_opens_an_earlier_ones_gate(tmp_path):
    """The restart: keeper 1 still draining, keeper 2 writes D - bst 1's key waits for D1."""
    assert controller.SCHEDULER_TOOL == bst_scheduler.TOOL
    books = Books(tmp_path)
    first, second = books.latch(), books.latch()
    books.bst()
    os.write(second, b"D")
    assert books.refunded() == 0
    os.write(first, b"D")
    assert books.refunded(final=False) == 0, "UX-2236: a scheduler key refunds only in stop()'s audit"
    assert books.refunded() == 1
    assert books.final()["balanced"] is True


def test_a_hold_landing_inside_the_audit_tail_read_is_seen_by_its_gate(tmp_path, monkeypatch):
    """The gate is read after `_gone_holders`' second refresh: a keeper held, its bst booked and dead while the tail is
    read, is in the gate that judges it."""
    books = Books(tmp_path)
    os.write(books.latch(), b"D")
    real = audit._gone_holders

    def interleaved(holders):
        books.latch()
        books.bst()
        return real(holders)

    monkeypatch.setattr("tools.jobserver.controller._gone_holders", interleaved)
    assert books.refunded() == 0


def test_a_killed_keepers_eof_withholds_the_refund_and_the_verdict(tmp_path):
    books = Books(tmp_path)
    handle = Keeper(tmp_path, SPAWN + "sandbox()\ntime.sleep(60)\n")
    books.controller.hold_scheduler(handle.r)
    (bst,), (box,) = handle.pids("bst"), handle.pids("sandbox")
    books.bst()
    os.kill(handle.proc.pid, signal.SIGKILL)
    handle.proc.wait()
    try:
        assert books.refunded() == 0
        final = books.final()
    finally:
        _end([bst, box])
    os.close(handle.r)
    assert (final["balanced"], final["unknown"]) == (None, audit._UNVOUCHED)
    assert _io._count_tokens(books.fd) == 2


def test_a_sigkilled_keeper_takes_bst_with_it(tmp_path):
    handle = Keeper(tmp_path, SPAWN + "time.sleep(60)\n")
    (bst,) = handle.pids("bst")
    os.kill(handle.proc.pid, signal.SIGKILL)
    handle.proc.wait()
    deadline = time.monotonic() + 2.0
    while not _gone(bst) and time.monotonic() < deadline:
        time.sleep(0.02)
    gone = _gone(bst)
    _end([bst])
    os.close(handle.r)
    assert gone


def test_a_child_whose_keeper_died_before_the_prctl_kills_itself():
    child = subprocess.Popen(["sleep", "30"], preexec_fn=keeper._dies_with(-1))  # a pid getppid() never reads
    try:
        rc = child.wait(timeout=10)
    finally:
        child.kill()  # a no-op once reaped
    assert rc == -signal.SIGKILL


# -- the container case ----------------------------------------------------------------------------------------------

STANDIN = """
import importlib.machinery, importlib.util, os, subprocess, sys
vault_path, ledger, scheduler_path, work, tmp = sys.argv[1:6]
loader = importlib.machinery.SourceFileLoader("bga_bst_scheduler", scheduler_path)
sched = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(sched)
scheduler = sched._Scheduler()
tokens = sched.TokenResources(sched._Stock(4), scheduler, sched.Vault(os.open(vault_path, os.O_RDWR | os.O_NONBLOCK), ledger, True))
elements, running = list(range(8)), {}
with open(os.path.join(tmp, "bst"), "w") as f:
    f.write(f"{os.getpid()}\\n")
while elements or running:
    taken = []
    while elements and tokens.reserve([2, 0]):  # every slot first: no make borrows a token bst is about to read
        taken.append(elements.pop(0))
    for n in taken:
        p = subprocess.Popen(["make", "-j8", "-C", os.path.join(work, f"e{n}")], start_new_session=True)
        running[p.pid] = p
        with open(os.path.join(tmp, "sandboxes"), "a") as f:
            f.write(f"{p.pid}\\n")
    pid, _ = os.wait()
    running.pop(pid, None)
    tokens.release([2, 0])
    for callback, args in scheduler.loop.soon:
        callback(*args)
    scheduler.loop.soon.clear()
"""


def _recipes(log):
    """`(start, end)` per recipe; an end is its exit or its TERM trap's time."""
    starts, spans = {}, []
    for line in pathlib.Path(log).read_text().splitlines():
        stamp, what, who = line.split()
        if what == "+":
            starts[who] = float(stamp)
        else:
            spans.append((starts.pop(who), float(stamp)))
    assert not starts, f"recipes with no end: {sorted(starts)}"
    return spans


def _most_overlapping(spans):
    events = sorted([(s, 1) for s, _ in spans] + [(e, -1) for _, e in spans], key=lambda x: (x[0], -x[1]))
    running = top = 0
    for _, delta in events:
        running += delta
        top = max(top, running)
    return top


def test_bst_killed_mid_build_refunds_after_its_last_recipe_ends(tmp_path):
    helper = token_fault.build_helper()
    if helper is None:
        pytest.fail("this tree's token.c did not build")
    work, bin_dir, log = tmp_path / "work", tmp_path / "bin", tmp_path / "recipes.log"
    bin_dir.mkdir()
    recipe = _tool(
        bin_dir / "recipe",
        f'id="$$"; echo "$(date +%s.%N) + $id" >> {log}\n'
        f"end() {{ trap '' TERM; echo \"$(date +%s.%N) - $id\" >> {log}; exit \"$1\"; }}\n"
        f"trap 'sleep {UNSTAGE_S}; end 143' TERM\nsleep {RECIPE_S} & wait $!\nend 0\n",
    )
    for n in range(8):
        (work / f"e{n}").mkdir(parents=True)
        (work / f"e{n}" / "Makefile").write_text(f"all: a b c\na b c:\n\t+{recipe}\n.PHONY: all a b c\n")
    ledger = str(tmp_path / "ledger.jsonl")
    paths = {"cpu": "/nonexistent", "memory": "/nonexistent"}
    spec = PoolSpec(width=CEILING, scratch=str(tmp_path), dynamic=True, ledger_path=ledger, controller_paths=paths)
    with Pool(spec) as pool:
        env = jobserver_peak.clean_env([jobserver_peak.WRAPPERS])
        env.update({k: v for k, v in pool.env().items() if v is not None})
        env.update(
            MAKEFLAGS=f" --jobserver-auth=fifo:{pool.fifo}",
            BGA_TOKEN=helper,
            BST_TRACE_JOBSERVER_LEDGER=ledger,
            BST_TRACE_JOBSERVER_SUBPOOL="ceiling",
        )
        r, w = os.pipe()
        pool.hold_scheduler(r)
        argv = [sys.executable, "-c", STANDIN, pool.fifo, ledger, bst_scheduler.__file__, str(work), str(tmp_path)]

        def kill():
            (bst,) = _pids(tmp_path, "bst")
            time.sleep(KILL_AT)
            os.kill(bst, signal.SIGKILL)

        killer = threading.Thread(target=kill)
        killer.start()
        with open(tmp_path / "wrapped.log", "w", encoding="utf-8") as out:
            cmd = Launched(["bst", "build"], argv)
            cmd.keeper = (keeper.spawn_argv, w)
            run_wrapped(str(tmp_path), cmd, out, env=env)
        killer.join()
        pool.stop()
    sandboxes = _pids(tmp_path, "sandboxes", 4)
    left = _in_sessions(set(sandboxes))
    _end(left)
    assert not left, f"processes of bst's sandboxes alive after: {left}"
    spans = _recipes(log)
    rows = [json.loads(line) for line in open(ledger, encoding="utf-8") if line.strip()]
    leaked = [row for row in rows if row.get("event") == "leaked" and row.get("tool") == bst_scheduler.TOOL]
    final = [row for row in rows if row.get("event") == "final"][-1]
    assert leaked, "bst's tokens were never refunded"
    assert leaked[0]["t"] >= max(end for _, end in spans), "bst's refund landed while a recipe of its tree still ran"
    assert _most_overlapping(spans) <= CEILING
    assert final["balanced"] is True, final


# -- the CI step's reading -------------------------------------------------------------------------------------------

_SPEC = importlib.util.spec_from_file_location("check_shape_property", REPO / "examples/check_shape_property.py")
shape_property = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(shape_property)


@pytest.mark.parametrize(
    ("case", "spans", "refund", "ok"),
    [
        ("drained", [(0, 5)] * 4 + [(5, 10)] * 2 + [(6, None)], 10.5, True),
        ("orphans past the ceiling", [(0, 5)] * 4 + [(3, 8)] * 3, 20, False),
        ("refund before the last cc1", [(0, 5)] * 4, 3, False),
        ("unfinished cc1s past the ceiling", [(0, 5)] + [(0, None)] * 7, 20, False),
        ("an unfinished cc1 starting after the refund", [(0, 1), (5, None)], 3, False),
        ("a refund 4 ms before the last cc1 ends", [(0, 5)], 4.996, False),
    ],
)
def test_the_kill_steps_check_reads_the_defect(tmp_path, case, spans, refund, ok):
    """`killed-bst`: the base reading (7 at ceiling 4, the refund 12 s early) is red; a drained run green."""
    cmd = "cmd=/usr/libexec/gcc/x86_64-linux-gnu/12/cc1 -quiet a.c"
    lines = [
        f"START pid={n} ppid=1 ts={start} element=e.bst inv=i argv=whole {cmd}" for n, (start, _) in enumerate(spans)
    ]
    lines += [f"END pid={n} ppid=1 ts={end} element=e.bst inv=i {cmd}" for n, (_, end) in enumerate(spans) if end]
    (tmp_path / "trace.log").write_text("\n".join(lines) + "\n")
    rows = [
        {"event": "leaked", "tool": bst_scheduler.TOOL, "tokens": 3, "t": 100 + refund},
        {"event": "final", "ceiling": 4},
    ]
    (tmp_path / "ledger.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
    got, line = shape_property.killed_bst(str(tmp_path / "trace.log"), str(tmp_path / "ledger.jsonl"), wall=100)
    assert got is ok, line


def test_one_pid_in_two_sandboxes_is_two_cc1s(tmp_path):
    """`killed-bst`: two invocations' cc1 both pid 17 overlap; at ceiling 1 that is red, not one cc1."""
    cmd = "cmd=/usr/libexec/gcc/x86_64-linux-gnu/12/cc1 -quiet a.c"
    lines = [
        f"START pid=17 ppid=1 ts=0 element=e.bst inv=a argv=whole {cmd}",
        f"START pid=17 ppid=1 ts=1 element=e.bst inv=b argv=whole {cmd}",
        f"END pid=17 ppid=1 ts=4 element=e.bst inv=a {cmd}",
        f"END pid=17 ppid=1 ts=5 element=e.bst inv=b {cmd}",
    ]
    (tmp_path / "trace.log").write_text("\n".join(lines) + "\n")
    rows = [{"event": "leaked", "tool": bst_scheduler.TOOL, "tokens": 1, "t": 110}, {"event": "final", "ceiling": 1}]
    (tmp_path / "ledger.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
    got, line = shape_property.killed_bst(str(tmp_path / "trace.log"), str(tmp_path / "ledger.jsonl"), wall=100)
    assert not got and "cc1s 2 " in line, line


def test_the_bst_examples_kill_step_runs_that_check_on_its_raw_log():
    import yaml

    ci = yaml.safe_load((REPO / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    (step,) = [s for s in ci["jobs"]["bst-examples"]["steps"] if "(UX-2220)" in s.get("name", "")]
    assert '--raw-log "$OUT/trace.log"' in step["run"]
    assert 'check_shape_property.py killed-bst "$OUT/trace.log" "$LEDGER"' in step["run"]
    tail = "no ledger row names: lost unseen"  # UX-2236: the step reads true or null unseen
    assert _io._UNSEEN.endswith(tail) and f'"balanced":null.*{tail}' in step["run"]
