"""UX-2213: under `--bst-patch jobserver` bst's scheduler holds one vault token per build past its first, and every
token it reads goes home once - by its settle, or by the leak audit once bst is gone.

The walk: `tests/jobserver_harness.py`'s, with bst's loop thread as an actor (the real `TokenResources` inside 2.8.2's
scheduler shape, `MiniBst`), killed at its park sites, beside the controller, its audit and the vault's clients.
The cases: a real FIFO, real asyncio loops, real processes `os._exit`ed under the real audit, and a real GNU make
blocked on the vault while a release hands its token to the next harvest.
"""

import asyncio
import json
import os
import shutil
import subprocess
import sys
import textwrap
import time

import pytest

from tests import jobserver_harness
from tests.jobserver_harness import MiniBst, StockResources
from tools.jobserver import _io, audit, bst_scheduler
from tools.jobserver.controller import PoolController

SEEDS = 20
POOL = 4


class Vault:
    """A FIFO vault of `tokens`, its ledger, and the rows the scheduler wrote to it."""

    def __init__(self, tmp_path, tokens):
        self.path = tmp_path / "vault"
        os.mkfifo(self.path)
        self.fd = os.open(self.path, os.O_RDWR | os.O_NONBLOCK)
        os.write(self.fd, b"+" * tokens)
        self.ledger = str(tmp_path / "ledger.jsonl")

    def count(self):
        return _io._count_tokens(self.fd)

    def rows(self, event=None):
        if not os.path.exists(self.ledger):
            return []
        with open(self.ledger, encoding="utf-8") as handle:
            rows = [json.loads(line) for line in handle if line.strip()]
        return [row for row in rows if event is None or row.get("event") == event]


@pytest.fixture
def vault(tmp_path, request):
    made = Vault(tmp_path, getattr(request, "param", POOL))
    yield made
    os.close(made.fd)


@pytest.fixture
def loop():
    made = asyncio.new_event_loop()
    asyncio.set_event_loop(made)
    yield made
    made.close()
    asyncio.set_event_loop(None)


def _run(loop, seconds=0.05):
    """Runs the loop until bst stops it or `seconds` pass; True when bst stopped it."""
    timer = loop.call_later(seconds, loop.stop)
    started = time.monotonic()
    loop.run_forever()
    timer.cancel()
    return time.monotonic() - started < seconds * 0.9


def _complete(bst, job, status="OK"):
    """A job thread's end: `_parent_child_completed` as a task's step, as `Job.start`'s `execute()` runs it."""

    async def execute():
        bst.completed(job, status)

    bst.loop.call_soon(lambda: bst.loop.create_task(execute()))


def _bst(loop, vault, builders=4, **kwargs):
    return MiniBst(loop, builders, vault.fd, vault.ledger, True, **kwargs)


def _reads(monkeypatch):
    """Every `os.read` the scheduler makes, counted."""
    calls = []

    def read(fd, n):
        calls.append(fd)
        return os.read(fd, n)

    monkeypatch.setattr(bst_scheduler, "os", jobserver_harness._Module(os, read=read))
    return calls


@pytest.mark.parametrize("seed", [*range(SEEDS), 1089, 1630])  # UX-2671: the two red on a living bst's cut row
def test_the_walk_with_bst_patched_holds_the_books(tmp_path, monkeypatch, seed):
    harness = jobserver_harness.walk(tmp_path, monkeypatch, seed, steps=300, scheduler=True)
    assert harness.landed["bst exit"] + harness.landed["bst died"] >= 1, "no bst ever ended: the walk read nothing"


def test_the_walk_kills_bst_at_each_park_site(tmp_path):
    """Over the seeds bst moves tokens both ways, the audit refunds a dead one, and it dies at a read, an append,
    the count's open, a `call_soon`, between callbacks and on a token's way home; a raise lands in a release, SIGINT
    terminates, SIGTSTP stops it. UX-2220: its keeper is killed, gives up on an orphan, writes its byte between the
    tail's two refreshes, and a bst restarts before the last keeper's D. UX-2236: an orphan takes vault bytes rowless;
    the vault loses and mints a byte of the final scheduler refund."""
    landed, rows = jobserver_harness.collections.Counter(), set()
    for seed in [*range(2 * SEEDS), 50]:  # 50 is the first with K between the tail's refreshes
        with pytest.MonkeyPatch.context() as patch:
            harness = jobserver_harness.walk(tmp_path / str(seed), patch, seed, scheduler=True)
        landed.update(harness.landed)
        rows |= {row["event"] for row in harness.attempted if row.get("tool") == bst_scheduler.TOOL}
    sites = {key.rsplit(" at ", 1)[1] for key in landed if key.startswith("bst ") and " at " in key}
    assert sites >= {"read", "append", "open", "call_soon", "wait", "write"}, sites
    assert landed["bst raise in release"] and landed["bst SIGINT"] and landed["bst SIGTSTP"], landed
    assert landed["bst's floor set or lifted"], landed  # UX-2670
    assert rows == {"acquire", "release", "leaked"}, "the audit refunds a dead bst under its key"
    keeper = {key for key in landed if key.startswith(("keeper", "bst restarted"))}  # UX-2220's faults
    assert keeper >= {
        "keeper killed: EOF",
        "keeper gave up on an orphan",
        "keeper K between the tail's refreshes",
        "bst restarted before the last keeper's D",
    }, keeper
    assert landed["an orphan took vault bytes rowless"] and landed["vault lost a scheduler refund"], landed
    assert landed["vault minted a scheduler refund"], landed


def test_a_release_then_a_harvest_spends_the_token_while_make_waits(tmp_path, loop, monkeypatch):
    """A GNU make blocked on the vault: the build that ends hands its token to the next harvest, no vault read."""
    if shutil.which("make") is None:
        pytest.skip("GNU make is not installed on the host")
    vault = Vault(tmp_path, POOL)
    bst = _bst(loop, vault)
    bst.enqueue(2)  # the implicit slot, then one token read
    assert not _run(loop) and (bst.tokens.running, bst.tokens.held, len(vault.rows("acquire"))) == (2, 1, 1)
    makefile = tmp_path / "Makefile"
    makefile.write_text("all: " + " ".join(f"t{i}" for i in range(16)) + "\nt%:\n\t@sleep 30\n")
    pair = os.open(vault.path, os.O_RDWR)
    make = subprocess.Popen(
        ["make", "-s", "-f", str(makefile)],
        env=dict(os.environ, MAKEFLAGS=f" -j --jobserver-auth={pair},{pair}"),
        pass_fds=(pair,),
        cwd=tmp_path,
    )
    os.close(pair)
    try:
        deadline = time.monotonic() + 10
        while vault.count() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert vault.count() == 0, "make never took the vault's tokens"
        time.sleep(0.2)  # make is in its read, waiting for one more
        reads = _reads(monkeypatch)
        bst.ready += 1
        _complete(bst, bst._active_jobs[0])
        _run(loop, 0.3)
        assert (reads, bst.tokens.held, bst.tokens.running, len(bst._active_jobs)) == ([], 1, 2, 2)
        assert vault.count() == 0 and make.poll() is None and not vault.rows("release")
    finally:
        make.kill()
        make.wait()
        os.close(vault.fd)


@pytest.mark.parametrize("vault", [0], indirect=True)
def test_with_the_pool_withdrawn_to_0_one_build_runs_and_the_loop_never_stops_with_one_ready(vault, loop):
    bst = _bst(loop, vault)
    bst.enqueue(3)
    for left in (2, 1, 0):
        _run(loop)
        assert (len(bst._active_jobs), bst.ready, bst.tokens.held) == (1, left, 0)
        _complete(bst, bst._active_jobs[0], "FAIL" if left == 1 else "OK")
    assert _run(loop, 1.0), "the loop never stopped once nothing was ready"
    assert (bst.started, bst.stopped_with, vault.rows()) == (3, [], [])


@pytest.mark.parametrize("vault", [0], indirect=True)
def test_a_token_returned_while_starved_wakes_one_sched_and_drops_the_reader(vault, loop):
    bst = _bst(loop, vault)
    sched, real = [], bst._sched
    bst._sched = lambda: (sched.append(1), real())[1]
    bst.enqueue(2)
    _run(loop)
    assert bst.tokens._armed is loop and len(bst._active_jobs) == 1
    sched.clear()
    os.write(vault.fd, b"+")
    _run(loop)
    assert (sched, bst.tokens._armed, len(bst._active_jobs), bst.tokens.held) == ([1], None, 2, 1)
    assert loop.remove_reader(vault.fd) is False, "the reader outlived its wake"


def _eio(fd, n):
    raise OSError(5, "Input/output error")


@pytest.mark.parametrize("vault", [0], indirect=True)
@pytest.mark.parametrize("refusal", ["EAGAIN", "EIO"])
def test_starved_through_four_harvests_then_fed_bst_runs_a_build_per_token(vault, loop, monkeypatch, refusal):
    """Each refused reservation gives back its stock slot: a slot kept per refusal caps bst at one build."""
    bst = _bst(loop, vault)
    if refusal == "EIO":
        monkeypatch.setattr(bst_scheduler, "os", jobserver_harness._Module(os, read=_eio))
    bst.enqueue(8)
    for _ in range(4):  # another queue's job ends: its `job_completed` runs `_sched`
        bst._sched()
        _run(loop)
    assert (len(bst._active_jobs), bst.resources.used, bst.tokens.held) == (1, 1, 0)
    monkeypatch.undo()
    os.write(vault.fd, b"+++")
    if refusal == "EIO":  # a failed read arms no reader: the next job's end harvests
        bst._sched()
    _run(loop)
    assert (len(bst._active_jobs), bst.resources.used, bst.tokens.held, vault.count()) == (4, 4, 3, 0)


@pytest.mark.parametrize("vault", [1], indirect=True)
def test_a_peek_answers_without_reading_or_reserving(vault, loop, monkeypatch):
    """`peek=True` is `Queue.harvest_jobs`'s question: a build could start, nothing taken."""
    bst = _bst(loop, vault)
    reads, tokens = _reads(monkeypatch), bst.tokens
    answers = [tokens.reserve([0, 1], peek=True)]  # the implicit slot
    tokens.running = 2
    answers.append(tokens.reserve([0, 1], peek=True))  # one token in the vault
    os.read(vault.fd, 1)
    answers.append(tokens.reserve([0, 1], peek=True))  # none: the vault empty, nothing held past need
    tokens.held = 2
    answers.append(tokens.reserve([0, 1], peek=True))  # one held past need
    assert (answers, reads, bst.resources.used, tokens.running) == ([True, True, False, True], [], 0, 2)


def test_the_builders_cap_arms_no_reader_with_tokens_idle(vault, loop):
    """A reader armed there would wake `_sched` every iteration while the vault holds a token."""
    bst = _bst(loop, vault, builders=2)
    sched, real = [], bst._sched
    bst._sched = lambda: (sched.append(1), real())[1]
    bst.enqueue(4)
    _run(loop)
    assert (len(bst._active_jobs), bst.tokens.held, vault.count(), len(sched)) == (2, 1, POOL - 1, 1)
    assert bst.tokens._armed is None and loop.remove_reader(vault.fd) is False


def test_a_failed_job_releases_and_its_settle_writes_the_excess_home(vault, loop):
    bst = _bst(loop, vault)
    bst.enqueue(3)
    _run(loop)
    assert (bst.tokens.held, vault.count()) == (2, POOL - 2)
    _complete(bst, bst._active_jobs[-1], "FAIL")
    _run(loop)
    assert (bst.tokens.running, bst.tokens.held, vault.count(), len(vault.rows("release"))) == (2, 1, POOL - 1, 1)


def test_sigints_terminate_brings_every_token_home(vault, loop):
    bst = _bst(loop, vault)
    bst.enqueue(5)
    _run(loop)
    assert bst.tokens.held == 3
    loop.call_soon(bst.interrupt)
    _run(loop)
    assert all(job.terminating for job in bst._active_jobs)
    for job in list(bst._active_jobs):
        _complete(bst, job, "TERMINATED")
    assert _run(loop, 1.0), "the loop never stopped"
    assert (bst.tokens.held, vault.count(), len(vault.rows("release")), bst.ready) == (0, POOL, 3, 1)


class _ClosedPipe:
    def write(self, text):
        raise BrokenPipeError(32, "Broken pipe")

    def flush(self):
        raise BrokenPipeError(32, "Broken pipe")


@pytest.mark.parametrize("where", ["release", "settle"])
def test_a_raise_in_release_or_settle_with_stderr_gone_still_completes_the_job(vault, loop, monkeypatch, where):
    bst = _bst(loop, vault, stock=StockResources(4))
    bst.enqueue(2)
    _run(loop)
    monkeypatch.setattr(sys, "stderr", _ClosedPipe())
    if where == "release":
        bst.resources.raises = 2
    else:
        monkeypatch.setattr(bst_scheduler, "_append_row", lambda path, row: 1 / 0)
    errors = []
    loop.set_exception_handler(lambda _loop, context: errors.append(context))
    for job in list(bst._active_jobs):
        _complete(bst, job)
    assert _run(loop, 1.0), "the loop never stopped: a job's completion raised"
    assert (bst._active_jobs, errors, bst.tokens.running) == ([], [], 0)


CHILD = textwrap.dedent(
    """
    import importlib.util, os, sys, types
    path, vault, ledger, mode = sys.argv[1:5]
    spec = importlib.util.spec_from_file_location("bga_bst_scheduler", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    fd = os.open(vault, os.O_RDWR | os.O_NONBLOCK)

    class Stock:
        def reserve(self, resources, exclusive=None, *, peek=False):
            return True

        def release(self, resources):
            pass

    soon = []
    loop = types.SimpleNamespace(call_soon=lambda cb, *a: soon.append((cb, a)), add_reader=None, remove_reader=None)
    sched = types.SimpleNamespace(loop=loop, _sched_handle=None)
    tokens = mod.TokenResources(Stock(), sched, mod.Vault(fd, ledger, True))
    real_row, real_write = mod._append_row, os.write

    def row(path, data):
        if mode == data["event"]:
            os._exit(0)
        return real_row(path, data)

    def write(target, data):
        if mode == "write" and target == fd:
            os._exit(0)
        return real_write(target, data)

    mod._append_row = row
    mod.os = types.SimpleNamespace(**{**vars(os), "write": write})
    tokens.reserve([2, 0])
    tokens.reserve([2, 0])
    if mode == "held":
        os._exit(0)
    tokens.release([2, 0])
    tokens.release([2, 0])
    os._exit(0)
    """
)


@pytest.mark.parametrize(
    "mode, refunded",
    [("acquire", 0), ("held", 1), ("release", 1), ("write", 0)],
    ids=["mid-reserve, before its row", "holding", "mid-settle, before its row", "mid-settle, row landed"],
)
def test_os_exit_mid_reserve_or_mid_settle_mints_nothing_under_the_real_audit(tmp_path, mode, refunded):
    vault = Vault(tmp_path, POOL)
    (tmp_path / "ledger.jsonl").write_text("")
    controller = PoolController(
        vault.fd, POOL + 1, ledger_path=vault.ledger, psi_paths={"seed": POOL, "broker_owns_audit": False}
    )
    child = subprocess.run(
        [sys.executable, "-c", CHILD, bst_scheduler.__file__, str(vault.path), vault.ledger, mode], timeout=30
    )
    assert child.returncode == 0
    lost = 1 - refunded
    leaked = controller.audit_leaks(final=True)  # UX-2236: a scheduler key refunds only in stop()'s audit
    assert sum(row["tokens"] for row in leaked) == refunded
    assert vault.count() == POOL - lost, "a token minted or lost past the one the window costs"
    os.close(vault.fd)


def test_its_start_and_frame_are_the_pools(tmp_path):
    """The key's start is the audit's reading of this process, less its time namespace's offset; a row is framed
    as `_io._ledger_frame` frames it."""
    assert bst_scheduler.start_time() == audit._start_time(os.getpid()) - audit._boottime_ticks()
    ledger, row = str(tmp_path / "ledger.jsonl"), {"event": "acquire", "tool": "bst-scheduler", "tokens": 1}
    assert bst_scheduler._append_row(ledger, dict(row))
    with open(ledger, "rb") as handle:
        assert handle.read() == _io._ledger_frame(row)


def test_selftest_installs_on_a_stub_and_reads_its_rows_back():
    bst_scheduler.selftest()
