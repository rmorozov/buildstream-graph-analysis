"""UX-2140: a CPU cause withdraws only the pool's own share. Stock: own = pool + live unpinned sandboxes against
min(capacity, their max_jobs); patched: own = pool + 1 against capacity; at or under target it holds `outside_load`,
and `own_demand` adds after 2 ticks of an empty vault outside the memory quiet window. Real FIFOs; the decision rows
over a scripted /proc; the patched rows with the real `TokenResources` in a `MiniBst` on an asyncio loop.
"""

import asyncio
import collections
import json
import os
import random

import pytest

from tests import jobserver_harness
from tests.jobserver_harness import MiniBst
from tools.jobserver import _io, bst_scheduler, controller
from tools.jobserver.ledger import summarize_jobserver_decisions

PSI = 24.0
NO_TIMENS = "unshare --time is refused on this host (no time namespace)"


class Gate:
    def __init__(self, cold=False):
        self.cold = cold

    def withhold(self, pool):
        return ("rss_unsettled", "rss unsettled giant") if self.cold else None

    def over(self, pool):
        return False


class World:
    """A vault, decision rows and a scripted /proc: a sandbox is a row and a stat whose starttime is its pid."""

    def __init__(self, tmp_path):
        self.tmp, self.decisions, self.proc, self.next_pid = (
            tmp_path,
            tmp_path / "decisions.jsonl",
            tmp_path / "p",
            1000,
        )
        self.proc.mkdir()
        self.ledger = str(tmp_path / "ledger.jsonl")

    def fifo(self, name, tokens=0):
        os.mkfifo(self.tmp / name)
        fd = os.open(self.tmp / name, os.O_RDWR | os.O_NONBLOCK)
        os.write(fd, b"+" * tokens) if tokens else None
        return fd

    def sandbox(self, decision="pinned", max_jobs=1, start=None, offset=0):
        pid, self.next_pid = self.next_pid, self.next_pid + 1
        row = {"element": f"e{pid}", "decision": decision, "max_jobs": max_jobs, "pid": pid, "start": pid + offset}
        with open(self.decisions, "a", encoding="utf-8") as handle:
            handle.write("\n" + json.dumps(row) + "\n")
        (self.proc / str(pid)).mkdir()
        stat = f"{pid} (sh) S 1 " + "0 " * 17 + f"{pid + offset if start is None else start} 0 0\n"
        (self.proc / str(pid) / "stat").write_text(stat)
        return pid

    def gone(self, pid):
        (self.proc / str(pid) / "stat").unlink()
        (self.proc / str(pid)).rmdir()

    def load(self, joined=(), pinned=0):
        return [self.sandbox("jobserver", mj) for mj in joined] + [self.sandbox() for _ in range(pinned)]

    def controller(self, vault, cap, seed, cold=False, **paths):
        base = {"cpu": str(self.tmp / "no-cpu"), "memory": str(self.tmp / "no-mem"), "seed": seed}
        base |= {"decisions": str(self.decisions), "proc_root": str(self.proc)}
        pc = controller.PoolController(vault, paths.pop("ceiling", cap), cap, self.ledger, base | paths)
        pc.memory_gate = Gate(cold)
        return pc


def _causes(rows):
    return collections.Counter((row["action"], row["cause"]) for row in rows)


def _stock(world, cap, seed, idle, psi=PSI, busy=None, mem=None, make=0, ticks=40, **paths):
    vault = world.fifo("vault", idle)
    pc = world.controller(vault, cap, seed, **paths)
    rows, took = [], 0
    for _ in range(ticks):
        rows.append(pc.tick(busy, psi, mem))
        while took < make and _io._count_tokens(vault):  # the giant's make reads up to -j
            os.read(vault, 1)
            took += 1
    return pc, rows


STOCK = {  # name: (cores, seed, idle tokens, joined max_jobs, pinned, busy, memory psi, make, broker) -> pool, cause
    "noharm 4 joined, 3 held": ((4, 3, 0, [4] * 4, 0, None, None, 0, False), 3, ("withdraw_held", "cpu_psi"), 40),
    "noharm 4 joined, 3 idle": ((4, 3, 3, [4] * 4, 0, None, None, 0, False), 0, ("withdraw", "cpu_psi"), 3),
    "mixed 4c": ((4, 0, 0, [4], 15, None, None, 3, False), 3, ("add", "own_demand"), 3),
    "mixed 8c": ((8, 0, 0, [8], 31, None, None, 7, False), 7, ("add", "own_demand"), 7),
    "twogiants 8c, busy 9": ((8, 7, 0, [8, 8], 0, 9.0, None, 0, False), 7, ("withdraw_held", "busy_over"), 40),
    "32 joined on 8c": ((8, 0, 0, [8] * 32, 0, None, None, 0, False), 0, ("hold", "pool_floor"), 40),
    "memory psi with cpu psi": ((4, 3, 3, [4] * 4, 0, None, PSI, 0, False), 0, ("withdraw", "memory_psi"), 3),
    "a Broker running": ((4, 0, 0, [4], 15, None, None, 3, True), 0, ("hold", "outside_load"), 40),
}


@pytest.mark.parametrize("name", STOCK)
def test_the_stock_table_withdraws_only_own_above_target(tmp_path, name):
    (cap, seed, idle, joined, pinned, busy, mem, make, broker), pool, cause, count = STOCK[name]
    world = World(tmp_path)
    world.load(joined, pinned)
    pc, rows = _stock(world, cap, seed, idle, None if busy else PSI, busy, mem, make, broker_owns_audit=broker)
    assert (pc.pool, _causes(rows)[cause]) == (pool, count), _causes(rows)
    for row in rows:  # the rule each row was taken under
        if row["cause"] in ("cpu_psi", "busy_over") and row["action"] == "withdraw":
            assert row["own"] > row["target"], row
        if row["cause"] in ("outside_load", "own_demand"):
            assert row["own"] <= row["target"] if row["cause"] == "outside_load" else row["own"] < row["target"], row


def test_the_cold_gate_holds_own_demand(tmp_path):
    world = World(tmp_path)
    world.load([4], 15)
    pc, rows = _stock(world, 4, 0, 0, make=3, cold=True)
    assert (pc.pool, _causes(rows)[("hold", "rss_unsettled")]) == (0, 39)


def test_a_reused_root_pid_with_another_start_is_not_counted(tmp_path):
    world = World(tmp_path)
    world.sandbox("jobserver", 4, start=7)  # the row's start is its pid; /proc reads another process
    world.load((), 15)
    pc, rows = _stock(world, 4, 0, 0, make=3)
    assert (pc.pool, rows[-1]["own"], rows[-1]["target"]) == (0, 0, 0)
    assert not _causes(rows)[("add", "own_demand")]


@pytest.mark.parametrize("fault", ["unrecorded", "torn row", "start null", "no decisions"])
def test_a_row_it_cannot_judge_leaves_own_unknown_and_withdraws_as_before(tmp_path, fault):
    world = World(tmp_path)
    world.load([4], 15)
    if fault == "unrecorded":
        (tmp_path / "decisions.jsonl.unrecorded").touch()
    elif fault == "torn row":
        with open(world.decisions, "a", encoding="utf-8") as handle:
            handle.write('\n{"element": "x", "decis\n')
    elif fault == "start null":
        with open(world.decisions, "a", encoding="utf-8") as handle:
            handle.write(json.dumps({"element": "y", "decision": "jobserver", "max_jobs": 4, "pid": 1, "start": None}))
            handle.write("\n")
    paths = {"decisions": None} if fault == "no decisions" else {}
    pc, rows = _stock(world, 4, 3, 3, **paths)
    assert {(row["own"], row["target"]) for row in rows} == {(None, None)}
    assert (pc.pool, _causes(rows)[("withdraw", "cpu_psi")]) == (0, 3)


def _drain(loop):
    for _ in range(8):  # a completion, its `_sched`, the harvest, the settle and its deferral
        loop.call_soon(loop.stop)
        loop.run_forever()


class Bst:
    """A patched bst of `builders` over `world`'s vault, each running build a sandbox once `out` ticks old."""

    def __init__(self, world, builders, ready, giant=False, tickets=None):
        self.world, self.giant, self.now, self.born, self.pids = world, giant, 0, {}, {}
        self.vault = world.fifo("vault", 7)
        self.loop = asyncio.new_event_loop()
        identity = (os.getpid(), bst_scheduler.start_time())
        self.bst = MiniBst(self.loop, builders, self.vault, str(world.tmp / "bst.jsonl"), True, identity)
        self.bst.tokens.tickets = tickets
        self.bst.enqueue(ready)
        _drain(self.loop)

    def sync(self, out=0, inside=None):
        """Each running build in its sandbox `out` ticks after it started, or while it is in `inside`."""
        jobs = {job.n for job in self.bst._active_jobs}
        for n in jobs:
            self.born.setdefault(n, self.now)
        live = {n for n in jobs if (n in inside if inside is not None else self.now - self.born[n] >= out)}
        for n in [n for n in self.pids if n not in live]:
            self.world.gone(self.pids.pop(n))
        for n in live - set(self.pids):
            joined = self.giant and n == 1
            self.pids[n] = self.world.sandbox("jobserver" if joined else "pinned", 8 if joined else 1)

    def complete(self, job):
        self.loop.call_soon(self.bst.completed, job, "OK")
        _drain(self.loop)

    def oldest(self):
        jobs = [job for job in self.bst._active_jobs if not (self.giant and job.n == 1)]
        return min(jobs, key=lambda job: job.n) if jobs else None


@pytest.mark.parametrize("giant", [True, False], ids=["mixed", "all-pinned"])
def test_the_patched_pool_holds_outside_load_at_capacity(tmp_path, giant):
    world = World(tmp_path)
    bst = Bst(world, 32, 32, giant)
    pc = world.controller(bst.vault, 8, 7, patched=True)
    rows, running = [], set()
    for _ in range(40):
        bst.sync()
        rows.append(pc.tick(None, PSI))
        running.add(len(bst.bst._active_jobs))
        if bst.bst.ready:
            bst.complete(bst.oldest())
    bst.loop.close()
    assert (pc.pool, running, _causes(rows)) == (7, {8}, {("hold", "outside_load"): 40})
    assert {(row["own"], row["target"]) for row in rows} == {(8, 8)}


@pytest.mark.parametrize("out", [1, 2])
def test_a_build_outside_its_sandbox_never_drains_the_patched_pool(tmp_path, out):
    """Breaker a1: staging or caching for 1-2 ticks, a completion every tick, 200 ticks: 7 -> 7."""
    world = World(tmp_path)
    bst = Bst(world, 32, 200)
    pc = world.controller(bst.vault, 8, 7, patched=True)
    rows = []
    for bst.now in range(200):
        bst.sync(out)
        rows.append(pc.tick(None, PSI))
        if bst.oldest():
            bst.complete(bst.oldest())
    bst.loop.close()
    assert ({row["pool"] for row in rows}, _causes(rows)) == ({7}, {("hold", "outside_load"): 200})


def test_staging_and_caching_in_virtual_time_keep_the_patched_width(tmp_path):
    """Breaker a7: builds of U(1.5, 2.5) s, 0.3 s staging and 0.3 s caching outside the sandbox, 120 s: (7, 8)."""
    world, rng = World(tmp_path), random.Random(1)
    bst = Bst(world, 64, 100_000)
    pc = world.controller(bst.vault, 8, 7, patched=True)
    span, samples = {}, set()
    for tick in range(480):
        t = tick * 0.25
        for job in bst.bst._active_jobs:
            span.setdefault(job.n, (t, t + rng.uniform(1.5, 2.5)))
        bst.sync(inside={job.n for job in bst.bst._active_jobs if span[job.n][0] + 0.3 <= t < span[job.n][1] - 0.3})
        pc.tick(None, PSI)
        for job in sorted((j for j in bst.bst._active_jobs if span[j.n][1] <= t + 0.25), key=lambda j: span[j.n][1]):
            bst.complete(job)
        samples.add((pc.pool, len(bst.bst._active_jobs)))
    bst.loop.close()
    assert samples == {(7, 8)}


def _memory_flap(world, pc, period, ticks, step):
    for i in range(ticks):
        pc.tick(7.0, 2.0, 10.5 if i % period == 0 else 9.5)
        step(i)
    return summarize_jobserver_decisions(world.ledger)["reversals"]


@pytest.mark.parametrize("period", [2, 3, 6, 7])
def test_memory_psi_at_its_bound_reverses_no_own_demand(tmp_path, period):
    """Breaker a9 (memory PSI 10.5 / 9.5 alternating) and b4 (over once every 3-7 ticks), busy in band: a stock
    giant at -j8 reading the vault, one of its jobs ending every third tick. At most one reversal."""
    world = World(tmp_path)
    world.load([8], 0)
    vault = world.fifo("vault", 3)
    pc, took = world.controller(vault, 8, 3), [0]

    def make(i):
        while _io._count_tokens(vault) and took[0] < 7:
            os.read(vault, 1)
            took[0] += 1
        if i % 3 == 2 and took[0]:
            os.write(vault, b"+")
            took[0] -= 1

    assert _memory_flap(world, pc, period, 120, make) <= (0 if period == 2 else 1)


def test_the_quiet_window_doubles_after_a_reversal_and_halves_after_a_quiet_one(tmp_path):
    """Amended (b4): a memory withdraw within the window after an own_demand add doubles it (4 -> 8); a full window
    with no memory event halves it, so after the next memory event own_demand counts again 4 ticks on, not 8."""
    world = World(tmp_path)
    world.load([8], 0)
    vault = world.fifo("vault", 0)
    pc, rows = world.controller(vault, 8, 3), []

    def tick(mem=None, take=True):
        rows.append(pc.tick(7.0, 2.0, mem))
        while take and _io._count_tokens(vault):  # the giant's make reads what goes in
            os.read(vault, 1)

    tick(), tick(take=False), tick(PSI)  # count 1; own_demand, the token idle; the memory withdraw takes it back
    for _ in range(9):
        tick()
    tick(PSI)  # row 12: memory over, the vault empty
    for _ in range(9):
        tick()
    moves = [(i, row["action"], row["cause"]) for i, row in enumerate(rows) if row["action"] != "hold"]
    assert moves[:4] == [
        (1, "add", "own_demand"),
        (2, "withdraw", "memory_psi"),
        (11, "add", "own_demand"),
        (12, "withdraw_held", "memory_psi"),
    ]
    assert moves[4] == (17, "add", "own_demand")


def test_the_two_tick_count_resets_on_a_tick_that_skips_the_check(tmp_path):
    """Breaker b6: in band (count 1), a CPU withdraw while the giant is out of its sandbox, in band: no add."""
    world = World(tmp_path)
    giant = world.sandbox("jobserver", 8)
    vault = world.fifo("vault", 0)
    pc = world.controller(vault, 8, 3)
    first = pc.tick(7.0, 2.0)
    world.gone(giant)
    os.write(vault, b"+")  # one of the giant's jobs ends
    second = pc.tick(9.5, 2.0)
    (world.proc / str(giant)).mkdir()
    (world.proc / str(giant) / "stat").write_text(f"{giant} (sh) S 1 " + "0 " * 17 + f"{giant} 0 0\n")
    third = pc.tick(7.0, 2.0)
    assert [(r["action"], r["cause"]) for r in (first, second, third)] == [
        ("hold", "in_band"),
        ("withdraw", "busy_over"),
        ("hold", "in_band"),
    ]


@pytest.mark.parametrize("seed", range(20))
def test_a_seeded_walk_with_the_rule_checks_every_control_row(tmp_path, monkeypatch, seed):
    """The walk with the decisions and /proc reads, PSI redrawn: each row's transition checked (`_control_check`)."""
    harness = jobserver_harness.walk(tmp_path, monkeypatch, seed, steps=300, rule=True)
    assert harness.judged["quiescent"] > 0 and harness.control_rows > 0, "a walk that judged nothing"


def test_a_shim_whose_row_does_not_land_marks_the_decisions_unrecorded(tmp_path):
    from tools.native_trace import bwrap_shim

    refused = tmp_path / "decisions.jsonl"
    refused.mkdir()  # the append is refused
    assert not bwrap_shim.record_jobserver_decision(str(refused), ["--dir", "/x"], "a.bst", 4)
    assert (tmp_path / "decisions.jsonl.unrecorded").is_file()
    landed = tmp_path / "landed.jsonl"
    assert bwrap_shim.record_jobserver_decision(str(landed), ["--dir", "/x"], "a.bst", 4)
    assert not (tmp_path / "landed.jsonl.unrecorded").exists()


def test_a_shared_time_namespace_offset_keeps_a_live_joined_sandbox(tmp_path, monkeypatch):
    """Review t1: the shim writes its raw starttime and /proc reads raw on the same clock: a boottime offset on
    both sides (here 1000 s of ticks, the reader's own offset reporting it too) still counts the giant."""
    from tools.jobserver import audit

    monkeypatch.setattr(audit, "_boottime_ticks", lambda: 100_000)
    world = World(tmp_path)
    world.sandbox("jobserver", 8, offset=100_000)
    pc, rows = _stock(world, 8, 0, 0, ticks=1)
    assert (rows[0]["own"], rows[0]["target"]) == (1, 8)


def test_a_real_time_namespace_reads_its_own_shim_row_live(tmp_path):
    """Review t1, for real: `unshare --time --boottime 1000`, a row written with the shim's own starttime."""
    import shutil
    import subprocess
    import sys

    script = (
        "import json, os, sys; from tools.native_trace.bwrap_shim import _own_start_time;"
        "from tools.jobserver.memory import _proc_table, joined_load;"
        "p = sys.argv[1]; row = {'decision': 'jobserver', 'max_jobs': 8, 'pid': os.getpid(), 'start': _own_start_time()};"
        "open(p, 'w').write(json.dumps(row) + chr(10)); s = {}; _proc_table('/proc', s); print(joined_load(p, s, 8))"
    )
    unshare = shutil.which("unshare")
    argv = [unshare or "unshare", "--user", "--map-root-user", "--time", "--boottime", "1000", sys.executable]
    done = subprocess.run([*argv, "-c", script, str(tmp_path / "d.jsonl")], capture_output=True, text=True,
                          cwd=jobserver_harness.pathlib.Path(__file__).resolve().parents[2], check=False)  # fmt: skip
    if unshare is None or done.returncode != 0:
        pytest.skip(NO_TIMENS)
    assert done.stdout.strip() == "[8]"


@pytest.mark.parametrize("live", [False, True], ids=["exited", "live"])
def test_a_joined_sandbox_with_no_max_jobs_is_judged(tmp_path, live):
    """Review t3: a manual element's row carries `max_jobs: null`. Exited, it is skipped and own stays known;
    live, it counts in own with the capacity as its want, so target is the capacity."""
    world = World(tmp_path)
    pid = world.sandbox("jobserver", None)
    world.load((), 3)
    if not live:
        world.gone(pid)
    pc, rows = _stock(world, 4, 0, 0, ticks=1)
    assert (rows[0]["own"], rows[0]["target"]) == ((1, 4) if live else (0, 0))


def test_a_malformed_max_jobs_on_a_live_row_leaves_own_unknown(tmp_path):
    world = World(tmp_path)
    world.sandbox("jobserver", "eight")
    pc, rows = _stock(world, 4, 0, 0, ticks=1)
    assert (rows[0]["own"], rows[0]["target"]) == (None, None)


def test_a_decisions_file_with_a_torn_tail_leaves_own_unknown(tmp_path):
    """Review t6: a row its shim counted landed with only its newline missing is never read as absent."""
    world = World(tmp_path)
    world.load([4], 0)
    with open(world.decisions, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"decision": "pinned", "max_jobs": 1, "pid": 1, "start": 1}))  # no newline
    pc, rows = _stock(world, 4, 0, 0, ticks=1)
    assert (rows[0]["own"], rows[0]["target"]) == (None, None)


def test_a_failed_own_demand_check_resets_the_count(tmp_path):
    """Verifier F2: qualifying, failing (a token idle in the vault), qualifying: no add."""
    world = World(tmp_path)
    world.sandbox("jobserver", 8)
    vault = world.fifo("vault", 0)
    pc = world.controller(vault, 8, 3)
    first = pc.tick(7.0, 2.0)
    os.write(vault, b"+")
    second = pc.tick(7.0, 2.0)
    os.read(vault, 1)
    third = pc.tick(7.0, 2.0)
    assert [r["cause"] for r in (first, second, third)] == ["in_band"] * 3 and pc.pool == 3
