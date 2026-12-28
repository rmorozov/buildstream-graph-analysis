"""UX-2610, UX-2660..2666: what the pool's memory gate adds up, and what an over-memory patched pool does about it.
Real `PoolController`, real FIFOs, scripted `/proc`, meminfo, decision rows and hook END lines; the ticket case runs the
real `TokenResources` on an asyncio loop.
"""

import argparse
import json
import os
import re
import threading
import time

import pytest

from tests.unit.test_a_pending_withdraw_takes_the_schedulers_next_release import Rig
from tools import bst_native_build_tracer, jobserver
from tools.jobserver import _io
from tools.jobserver.memory import RECENT_S, MemoryGate, read_build_memory

MB, GB = 1 << 20, 1 << 30
PAGE = os.sysconf("SC_PAGE_SIZE")


class World:
    """A pool of `pool` tokens under `ceiling`, `available` bytes free, every token held unless `unread`."""

    def __init__(self, tmp_path, ceiling, pool, available, patched=True, unread=0, cgroup=None, slot_bytes=None):
        self.proc, self.decisions, self.log = tmp_path / "proc", tmp_path / "decisions.jsonl", tmp_path / "trace.log"
        self.proc.mkdir()
        self.decisions.touch()
        self.log.touch()
        self.meminfo = tmp_path / "meminfo"
        self.free(available)
        (tmp_path / "vault").mkdir()
        _path, fd, _tokens = jobserver.open_jobserver(ceiling, str(tmp_path / "vault"), seed=pool)
        os.read(fd, pool - unread)
        self.fd = fd
        self.gate_file = tmp_path / "gate"
        paths = {"seed": pool, "trace_log": str(self.log), "decisions": str(self.decisions), "patched": patched}
        paths |= {"meminfo": str(tmp_path / "meminfo"), "proc_root": str(self.proc), "gate": str(self.gate_file)}
        paths["slot_bytes"] = slot_bytes
        paths |= {"memory": str(tmp_path / "no-psi"), "self_cgroup": str(tmp_path / "no-cgroup")}
        if cgroup:
            paths |= {"cgroup_root": str(cgroup / "cg"), "self_cgroup": str(cgroup / "member")}
        self.tickets = None
        if patched:
            os.mkfifo(tmp_path / "tickets")
            self.tickets = paths["tickets"] = os.open(tmp_path / "tickets", os.O_RDWR | os.O_NONBLOCK)
        self.pc = jobserver.PoolController(fd, ceiling, ceiling, str(tmp_path / "ledger.jsonl"), paths)
        self.gate = self.pc.memory_gate

    def free(self, available):
        self.meminfo.write_text(f"MemTotal: 0 kB\nMemAvailable: {int(available) // 1024} kB\n")

    def drain(self):
        """A make took every token the vault has."""
        if unread := _io._count_tokens(self.fd):
            os.read(self.fd, unread)

    def process(self, pid, ppid, rss, start=5):
        (self.proc / str(pid)).mkdir(exist_ok=True)
        fields = f"{pid} (cc1) S {ppid} " + "0 " * 17 + f"{start} 0 {int(rss) // PAGE} 0 0\n"
        (self.proc / str(pid) / "stat").write_text(fields)

    def build(self, element, pid, live, finished=None, **row):
        """`element`'s sandbox at `pid` with one job at `live` bytes, and one finished at `finished`."""
        row = {"element": element, "pid": pid, "start": 5, "decision": "joined"} | row
        with open(self.decisions, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")
        self.process(pid, 1, PAGE)
        self.process(pid + 1, pid, live)
        if finished is not None:
            self.end(element, finished)

    def end(self, element, peak):
        with open(self.log, "a", encoding="utf-8") as handle:
            handle.write(f"END pid=7 ppid=1 ts=1.0 element={element} maxrss_kb={int(peak) // 1024} cmd=cc1 x.c\n")

    def widest(self):
        return max(pool for pool in range(self.pc.ceiling) if not self.short(pool))

    def short(self, pool):
        """A held token is to go: `over`'s "unread" is about the others."""
        return self.gate.over(pool) in (True, "held")


def _clock(world):
    now = [0.0]
    world.gate.clock = lambda: now[0]
    return now


def _all_end(world, free):
    """`_sixteen`'s 6 GiB jobs end and 30 MiB ones run."""
    for i in range(16):
        world.process(101 + 10 * i, 100 + 10 * i, 30 * MB)
    world.free((96 + free) * GB - 16 * 30 * MB)


def _sixteen(world, live=GB, finished=GB):
    for i in range(16):
        world.build(f"e{i}.bst", 100 + 10 * i, live, finished)


@pytest.mark.parametrize(("patched", "holds"), [(True, None), (False, "rss_over")])
def test_a_patched_builds_token_is_its_own_slot(tmp_path, patched, holds):
    """UX-2610: 8 builds of 1 GiB on 12 GiB, pool 7: 8 jobs run and 10 GiB fits; stock, 15 may, and it does not."""
    world = World(tmp_path, 9, 7, 11.5 * GB, patched)
    for i in range(8):
        world.build(f"e{i}.bst", 100 + 10 * i, GB // 16, GB)
    held = world.gate.withhold(7)
    assert (held and held[0]) == holds and bool(world.gate.over(7)) is not patched, held


def test_an_add_sizes_every_job_at_the_largest(tmp_path):
    """UX-2610: a 3.9 GiB link beside fifteen 1 GiB elements, 118 GiB: 3.9 x (27 + 1 + 1 + 1) = 117 fits, one more does not."""
    world = World(tmp_path, 32, 31, 102 * GB)
    _sixteen(world)
    world.end("e0.bst", 3.9 * GB)
    assert world.gate.withhold(27) is None and world.gate.withhold(28)[0] == "rss_over"


@pytest.mark.parametrize("giant", [None, 2.8], ids=["compiling", "compiled"])
def test_small_elements_beside_a_giant_are_not_taken_at_their_configure_size(tmp_path, giant):
    """Pass 1, High 1: 28 GiB, pool 8, seven elements at 50 MiB that compile later: main's hold is kept."""
    world = World(tmp_path, 16, 8, 28 * GB)
    world.build("e0.bst", 100, 100 * MB, (giant * GB) if giant else 50 * MB)
    for i in range(1, 8):
        world.build(f"e{i}.bst", 100 + 10 * i, 50 * MB, 50 * MB)
    rows = [world.pc.tick(busy_cores=8.0, psi_some10=0.0) for _ in range(8)]
    assert world.pc.pool == 8 and rows[-1]["cause"] == ("rss_over" if giant else "rss_unsettled"), rows[-1]


def test_an_element_wider_than_its_tokens_gets_no_more(tmp_path):
    """Pass 1, Medium 3: one element's own 32 processes of 2.5 GiB, 6 GiB free: the add and the reserve fit;
    at 4 GiB they do not."""
    for free, held in ((6, None), (4, "rss_over")):
        (tmp_path / str(free)).mkdir()
        world = World(tmp_path / str(free), 32, 24, free * GB)
        _sixteen(world)
        for k in range(1, 33):
            world.process(1000 + k, 100, 2.5 * GB)
        world.end("e0.bst", 2.5 * GB)
        cause = world.gate.withhold(24)
        assert (cause and cause[0]) == held, (free, cause)


@pytest.mark.parametrize("live", [True, False], ids=["running", "ended"])
def test_one_large_job_takes_no_builds_token(tmp_path, live):
    """Pass 1, High 2: a 40 GiB job of 118 GiB, running or ended with its element still live: all 31 tokens fit."""
    world = World(tmp_path, 32, 31, (62 if live else 102) * GB)
    _sixteen(world)
    if live:
        world.process(101, 100, 40 * GB)
    else:
        world.end("e0.bst", 40 * GB)
    assert world.widest() == 31


def test_a_full_memory_is_remembered_for_a_minute(tmp_path):
    """UX-2660: sixteen 6 GiB jobs, since ended, left 4 GiB free, room for one more at 3; or 2, room once one fewer runs,
    pool 14; a minute later all 31 fit again."""
    for free, fits in ((4, 31), (2, 14)):
        (tmp_path / str(free)).mkdir()
        world = World(tmp_path / str(free), 32, 31, free * GB)
        now = _clock(world)
        _sixteen(world, 6 * GB, 6 * GB)
        world.gate.over(31)
        _all_end(world, free)
        assert world.widest() == fits
        now[0] = RECENT_S + 1
        assert world.widest() == 31


def test_a_full_tick_of_someone_elses_is_forgotten_at_once(tmp_path):
    """Pass 3, High 1: 0.2 GiB free for one tick, the builds holding 16 of 118: over then, and not at the next."""
    world = World(tmp_path, 32, 31, 0.2 * GB)
    _clock(world)
    _sixteen(world)
    assert world.short(31)
    world.free(102 * GB)
    assert not world.short(31) and world.gate.withhold(30) is None


def test_a_caps_active_page_cache_is_free_memory(tmp_path):
    """Pass 3, High 2 (`UX-2665`): 28 GiB cap, 20 GiB of it file cache on the active list, 7 GiB of jobs: patched, not
    over; a stock gate reads it as before."""
    (tmp_path / "cg" / "job").mkdir(parents=True)
    for name, text in (("max", 28 * GB), ("current", 27 * GB), ("stat", f"inactive_file 0\nactive_file {20 * GB}")):
        (tmp_path / "cg" / "job" / f"memory.{name}").write_text(f"{text}\n")
    (tmp_path / "member").write_text("0::/job\n")
    for patched, free in ((True, 21), (False, 1)):
        (tmp_path / str(patched)).mkdir()
        world = World(tmp_path / str(patched), 32, 15, 100 * GB, patched, cgroup=tmp_path)
        assert world.gate.mem_available() == free * GB


@pytest.mark.parametrize(("stat", "free"), [("total_active_file 20\n", 24), ("", 4)], ids=["v1", "no-active-file"])
def test_a_caps_page_cache_is_read_by_its_own_name(tmp_path, stat, free):
    """`UX-2665`, pass 4's Low: v1 names it `total_active_file`; a stat without it still gives `inactive_file` back."""
    root = tmp_path / "cg" / "memory"
    root.mkdir(parents=True)
    stat = re.sub(r"(\d+)", lambda gb: str(int(gb[1]) * GB), "total_inactive_file 3\n" + stat)
    for name, text in (("limit_in_bytes", 28 * GB), ("usage_in_bytes", 27 * GB), ("stat", stat)):
        (root / f"memory.{name}").write_text(f"{text}\n")
    (tmp_path / "member").write_text("4:memory:/\n")
    paths = str(tmp_path / "none"), str(tmp_path / "cg"), str(tmp_path / "member")
    assert read_build_memory(*paths, active=True) == (free * GB, "cgroup")


def test_an_element_off_the_jobserver_does_not_hide_a_short_memory(tmp_path):
    """One element's own 32 processes of 2.5 GiB, 0.5 GiB free, pool 15: short; no job outside the pool pays for it."""
    world = World(tmp_path, 32, 15, GB // 2)
    _sixteen(world)
    for k in range(1, 33):
        world.process(1000 + k, 100, 2.5 * GB)
    assert world.short(15)


def test_large_jobs_one_after_another_are_not_counted_together(tmp_path):
    """Pass 2, High 2: thirty 40 GiB links in turn, or a 16 GiB driver whose small children's END lines carry its own
    `ru_maxrss` across exec: 62 GiB free at the least, so no build's token goes."""
    world = World(tmp_path, 32, 31, 62 * GB)
    _clock(world)
    _sixteen(world)
    world.process(101, 100, 40 * GB)
    for _ in range(30):
        world.end("e0.bst", 40 * GB)
        assert not world.short(31)


def test_a_growing_giants_pool_takes_back_one_token_a_minute(tmp_path):
    """UX-2664: opened at 12, shrunk to 10, a job past its element's finished peak: one token a minute, and none past 12
    (pass 3, Medium 3) till the job is settled."""
    world = World(tmp_path, 32, 10, 118 * GB)
    now = _clock(world)
    world.build("giant.bst", 100, 40 * MB, 30 * MB)
    for i in range(1, 14):
        world.build(f"e{i}.bst", 100 + 10 * i, 10 * MB, 10 * MB)
    world.gate.over(12)
    causes, pools = [], {}
    for tick in range(4 * 200):
        now[0] = tick / 4
        world.drain()
        causes.append(world.pc.tick(busy_cores=2.0, psi_some10=0.0)["cause"])
        pools.setdefault(world.pc.pool, now[0])
    assert "rss_unsettled" in causes and sorted(pools) == [10, 11, 12], pools
    assert pools[11] > RECENT_S - 1 and pools[12] - pools[11] >= RECENT_S, pools
    world.end("giant.bst", 40 * MB)
    for _ in range(4):
        world.drain()
        world.pc.tick(busy_cores=2.0, psi_some10=0.0)
    assert world.pc.pool > 12


def test_an_unfinished_job_over_the_memory_is_seen(tmp_path):
    """UX-2661: a 30 GiB job with no finished peak and 2 GiB free is over now; with 20 free it is not, nor is a guess."""
    for free, live, over in ((2, 30 * GB, True), (20, 30 * GB, False), (20, 40 * MB, False)):
        where = tmp_path / f"{free}-{live}"
        where.mkdir()
        world = World(where, 32, 31, free * GB)
        _sixteen(world, 30 * MB, 30 * MB)
        world.process(101, 100, live)
        assert world.short(31) is over, (free, live)
        assert world.gate.withhold(30)[0] in ("rss_unsettled", "rss_over")


def test_workers_that_share_memory_are_no_shortage(tmp_path):
    """Pass 4, High 1: a 4 GiB parent's eight copy-on-write workers read 32 GiB of RSS on 28 GiB, 19.5 of it free."""
    world = World(tmp_path, 16, 15, 19.5 * GB)
    _clock(world)
    _sixteen(world, 0.3 * GB, 0.3 * GB)
    for pid in range(1000, 1008):
        world.process(pid, 101, 4 * GB)
    assert not world.short(15)
    for pid in range(1000, 1008):
        world.process(pid, 101, PAGE)
    assert not world.short(15)


@pytest.mark.parametrize(
    ("free", "finished", "live", "comes"),
    [(100, 7, 0.3, (True, True)), (50, 8, 0.3, (False, False)), (100, 0.1, 0.4, (False, True))]
    + [(100, 0.1, 0.6, (False, False))],
    ids=["the-sum-fits", "it-does-not", "a-small-one-grows", "a-large-one-grows"],
)
def test_a_token_taken_comes_back_when_what_runs_fits(tmp_path, free, finished, live, comes):
    """UX-2664 (passes 4 to 7): opened at 11, now 10, a minute on. On the add's sum of a live element's
    ended job alone, whoever took it; beside a small growing job only if 11 builds ran at once since, not 10."""
    for builds in (10, 11):
        (tmp_path / str(builds)).mkdir()
        world = World(tmp_path / str(builds), 12, 11, free * GB)
        now = _clock(world)
        world.build("giant.bst", 100, live * GB, finished * GB)
        for i in range(1, 11):
            world.build(f"e{i}.bst", 100 + 10 * i, 10 * MB, 10 * MB)
        world.gate.over(11)
        if builds == 11:
            world.gate.over(10)
        world.process(190, 1, PAGE, start=999)  # one of them ends
        world.gate.over(10)
        now[0] = RECENT_S - 1
        assert (world.gate.withhold(10) is None) == comes[0]
        now[0] = RECENT_S
        held = world.gate.withhold(10)
        assert (held is None) == comes[builds - 10], (builds, held)


def test_a_pool_that_shrank_before_the_gate_was_read_knows_its_width(tmp_path):
    """UX-2664: memory pressure from the first tick, when the gate is not asked; the token comes back all the same."""
    world = World(tmp_path, 32, 31, 100 * GB, unread=5)
    now = _clock(world)
    for i in range(27):
        world.build(f"e{i}.bst", 100 + 10 * i, 40 * MB, 30 * MB)
    for _ in range(5):
        world.pc.tick(20.0, 0.0, 24.0)
    assert world.pc.pool == 26
    for tick in range(4 * 70):
        now[0] = tick / 4
        world.pc.tick(20.0, 0.0, 0.0)
    assert world.pc.pool == 27


def test_unread_tokens_go_before_the_wide_phase(tmp_path):
    """Pass 5, High 1: 28 GiB, pool 15, all unread but one, a 2.8 GiB job ended: the pool falls to 8, where main's sum
    fits, and with the tokens held, or a job unsettled as on main, it stays."""
    for unread, live, pool in ((14, 50 * MB, 8), (0, 50 * MB, 15), (14, 2.9 * GB, 15)):
        where = tmp_path / f"{unread}-{live}"
        where.mkdir()
        world = World(where, 16, 15, 28 * GB, unread=unread)
        world.build("e0.bst", 100, live, 2.8 * GB)
        for _ in range(20):
            world.pc.tick(busy_cores=15.5, psi_some10=0.0)
        assert (world.pc.pool, _io._count_tokens(world.tickets)) == (pool, 0)


@pytest.mark.parametrize(("total", "slots", "giant"), [(58, 16, 6), (28, 16, 3.2), (118, 32, 6), (118, 32, 16)])
def test_a_lull_after_one_large_job_keeps_what_a_slot_may_need(tmp_path, total, slots, giant):
    """UX-2667: one large job ended, two minutes of busy slots follow, then the tokens stand unread. A slot is taken at
    that job's size, at most 4 GiB (the owner's bar), beside one more job of that size: the pool left fits that, at most one job under."""
    slot, more = min(giant, 4), giant - min(giant, 4)
    world = World(tmp_path, slots, slots - 1, total * GB)
    now = _clock(world)
    world.build("e0.bst", 100, giant * GB)
    world.free((total - giant) * GB)
    world.pc.tick(busy_cores=1.0, psi_some10=0.0)
    world.process(101, 100, 50 * MB)
    world.end("e0.bst", giant * GB)
    world.free(total * GB - 50 * MB)
    for i in range(1000):
        now[0] = 1 + i / 4
        if i == 480:
            assert world.pc.pool == slots - 1
            os.write(world.fd, b"+" * (slots - 2))
        world.pc.tick(busy_cores=slots - 0.5, psi_some10=0.0)
    assert (world.pc.pool + 1) * slot + more <= total < (world.pc.pool + 3) * slot + more, world.pc.pool


def test_every_running_large_job_is_taken_at_its_own_size(tmp_path):
    """UX-2667: on 118 GiB, 4 GiB a slot and 26 more for each running 30 GiB job: 14 + 2 slots beside two, 21 + 2 beside
    one, and 21 + 2 with both ended, since one more of that size may come. The breaker's one 40 GiB job beside 3.5 GiB ones."""
    world = World(tmp_path, 32, 31, 58 * GB)
    world.build("e0.bst", 100, 30 * GB, 30 * GB)
    world.process(102, 100, 30 * GB)
    assert [world.gate.over(pool) for pool in (14, 15)] == [False, "unread"]
    world.process(102, 100, PAGE)
    world.free(88 * GB)
    assert [world.gate.over(pool) for pool in (21, 22)] == [False, "unread"]
    world.process(101, 100, PAGE)
    world.free(118 * GB)
    assert [world.gate.over(pool) for pool in (21, 22)] == [False, "unread"]


def test_the_cap_takes_no_token_the_largest_job_would_leave(tmp_path):
    """UX-2667: forty processes of 5 GiB hold 200 GiB; twelve jobs of the largest are 60, and that is all twelve are taken at."""
    world = World(tmp_path, 32, 31, 1 * GB)
    world.build("e0.bst", 100, 5 * GB, 5 * GB)
    for k in range(1, 40):
        world.process(1000 + k, 100, 5 * GB)
    assert world.gate._need(*world.gate._measure()[:2], 12) == 60 * GB


@pytest.mark.parametrize(("typed", "kept"), [(None, 18), ("2", 31), ("8.5", 8)])
def test_the_cap_is_the_captures_to_set(tmp_path, typed, kept):
    """UX-2667: a 40 GiB job ended on 118 GiB; the widest pool whose unread tokens stay, by `--jobserver-slot-memory`."""
    size = typed and bst_native_build_tracer._slot_bytes(typed)
    world = World(tmp_path, 32, 31, 118 * GB, slot_bytes=size)
    world.build("e0.bst", 100, PAGE, 40 * GB)
    assert max(pool for pool in range(32) if not world.gate.over(pool)) == kept


def test_an_ended_giant_lets_the_pool_widen_but_not_take_a_freed_build_token(tmp_path):
    """UX-2667: 118 GiB, a 40 GiB job ended, 70 GiB free: 11 slots of 4 GiB and one such job fit, so a token may be added
    though two such jobs would not. UX-2670's reading stays on every slot at 40 GiB: a token a build frees is no make's."""
    world = World(tmp_path, 32, 10, 70 * GB)
    world.build("e0.bst", 100, 4 * GB, 40 * GB)
    for pid in range(102, 113):
        world.process(pid, 100, 4 * GB)
    assert world.gate._no_room(*world.gate._reading(10), 10) is None
    assert world.gate.binds(False)


def test_a_job_just_past_its_slot_moves_no_pool(tmp_path):
    """UX-2667: a 40 GiB job was seen; three jobs growing from 3.9 to 4.1 GiB are 0.2 more, not three of 40."""
    world = World(tmp_path, 32, 18, 106 * GB)
    world.build("e0.bst", 100, 3.9 * GB, 40 * GB)
    for size in (3.9, 4.1):
        for pid in (101, 102, 103):
            world.process(pid, 100, size * GB)
        assert not world.gate.over(18), size


@pytest.mark.parametrize("size", ["0", "-1", "nan", "inf", "1e300", "1e-300"])
def test_a_cap_that_is_no_size_is_refused(size):
    with pytest.raises(argparse.ArgumentTypeError):
        bst_native_build_tracer._slot_bytes(size)


def test_no_add_is_one_the_next_tick_withdraws(tmp_path):
    """UX-2660: pool 14 fits what ran in the last minute and 15 does not: the add is held while it is remembered."""
    world = World(tmp_path, 32, 15, 2 * GB)
    _clock(world)
    _sixteen(world, 6 * GB, 30 * MB)
    assert world.short(15)
    _all_end(world, 2)
    assert not world.short(14)
    assert world.gate.withhold(14)[0] == "rss_over" and world.gate.withhold(13) is None


def test_more_processes_than_a_tick_keeps_are_not_memory_to_come(tmp_path):
    """Pass 3, Low: 290 processes of 250 MiB, nothing free, pool 299."""
    world = World(tmp_path, 400, 299, 0)
    world.build("wide.bst", 100, 250 * MB, 250 * MB)
    for k in range(289):
        world.process(1000 + k, 100, 250 * MB)
    assert world.short(299)


def test_a_tick_with_nothing_live_does_not_forget(tmp_path):
    """UX-2660, a real build (`heavy-fix3`, 13.42 s): a set of builds ends together, no sandbox is live for a tick, and
    the token just withdrawn came back."""
    world = World(tmp_path, 32, 14, 2 * GB)
    now = _clock(world)
    _sixteen(world, 6 * GB, 6 * GB)
    world.gate.over(14)
    world.decisions.write_text("")
    world.free(98 * GB)
    assert world.gate.withhold(14)[0] == "rss_over"
    now[0] = RECENT_S + 1
    assert world.gate.withhold(14) is None


def test_a_stock_gate_reads_as_it_did(tmp_path):
    """Pass 2, Highs 1 and 3: stock holds an add on any unsettled job and does not call the pool over on one."""
    world = World(tmp_path, 16, 8, 29 * GB, patched=False)
    world.build("giant.bst", 100, 100 * MB, 30 * MB)
    rows = [world.pc.tick(busy_cores=2.0, psi_some10=0.0) for _ in range(4)]
    assert (rows[-1]["cause"], world.pc.pool) == ("rss_unsettled", 8), rows
    world.process(101, 100, 28 * GB)
    assert not world.short(8)
    world.end("giant.bst", 28 * GB)
    assert world.short(8)


def test_an_ended_sandboxs_reused_pid_counts_for_nothing(tmp_path):
    """UX-2663: the row's `start` is not the live pid's; a row with no `start` keeps its pid."""
    world = World(tmp_path, 32, 31, 118 * GB)
    world.build("now.bst", 300, GB, GB)
    world.build("ended.bst", 100, GB, 40 * GB)
    assert world.gate.withhold(28)[0] == "rss_over"
    world.process(100, 1, PAGE, start=999)
    assert world.gate.withhold(28) is None
    world.build("old-shim.bst", 500, GB, 40 * GB, start=None)
    assert world.gate.withhold(28)[0] == "rss_over"


def test_an_over_memory_pool_posts_one_ticket(tmp_path):
    """UX-2660: every token held: one ticket out, the row says so, the memory gate reads red."""
    world = World(tmp_path, 32, 31, 0.5 * GB)
    _sixteen(world)
    rows = [world.pc.tick(busy_cores=31.5, psi_some10=0.0) for _ in range(4)]
    assert {(row["action"], row["cause"]) for row in rows} == {("withdraw_held", "rss_over_width")}
    assert _io._count_tokens(world.tickets) == 1 and world.gate_file.read_text() == "red\n"


def test_a_stock_pool_over_its_memory_with_nothing_unread_keeps_its_row(tmp_path):
    world = World(tmp_path, 32, 31, 40 * GB, patched=False)
    _sixteen(world)
    world.end("e0.bst", 6 * GB)
    row = world.pc.tick(busy_cores=31.5, psi_some10=0.0)
    assert world.short(31) and (row["action"], row["cause"], world.pc.pool) == ("hold", "in_band", 31)


def test_the_patched_pool_follows_down_to_the_width_that_fits(tmp_path):
    """UX-2660 on the real scheduler: eight 6 GiB builds left 1 GiB free; each build that ends and is not replaced
    frees 6, so one token goes, 7 -> 6, and no more."""
    (tmp_path / "w").mkdir()
    world = World(tmp_path / "w", 8, 7, GB)
    for i in range(8):
        world.build(f"e{i}.bst", 100 + 10 * i, 6 * GB, 6 * GB)
    rig = Rig(tmp_path, 8, 8, 64, 500)
    free = lambda: GB + 6 * GB * (8 - len(rig.bst._active_jobs))
    rig.pc.memory_gate = MemoryGate(str(world.log), str(world.decisions), free, str(world.proc), patched=True)
    for _ in range(20):
        rig.pc.tick(7.5, 0.0, 0.0)
        rig.complete()
    rig.loop.close()
    booked = [(row["cause"], row["pool"]) for row in rig.rows() if row.get("from") == "ticket"]
    assert booked == [("rss_over_width", 6)], booked
    assert (rig.pc.pool, rig.bst.tokens.held, len(rig.bst._active_jobs)) == (6, 6, 7)
    assert rig.pc.memory_rss_withdraws == 1 and rig.pc.memory_psi_withdraws == 0


@pytest.mark.parametrize("psi", [0.0, 24.0], ids=["rss", "psi"])
def test_a_makes_returned_token_is_waited_for(tmp_path, psi):
    """UX-2666: a token returned while the withdraw waits is taken, and the ticket that stayed out books nothing more."""
    world = World(tmp_path, 32, 31, 0.5 * GB)
    _sixteen(world)
    timer = threading.Timer(0.03, os.write, (world.fd, b"+"))
    timer.start()
    row = world.pc.tick(31.5, 0.0, psi)
    timer.join()
    assert (row["action"], world.pc.pool, _io._count_tokens(world.fd)) == ("withdraw", 30, 0), row
    world.free(100 * GB)
    assert world.pc.tick(31.5, 0.0, 0.0).get("from") is None and world.pc.pool == 30


def test_only_a_memory_withdraw_waits_and_not_for_long(tmp_path):
    """UX-2666: with nothing returned the tick ends in its 0.25 s; a CPU withdraw, which costs no build when late, does
    not wait at all."""
    for psi_cpu, psi_mem, waits in ((99.0, 0.0, False), (0.0, 24.0, True)):
        (tmp_path / str(waits)).mkdir()
        world = World(tmp_path / str(waits), 31, 30, 100 * GB)
        world.pc.capacity = 20
        begun = time.monotonic()
        row = world.pc.tick(31.5, psi_cpu, psi_mem)
        took = time.monotonic() - begun
        assert row["action"] == "withdraw_held" and (took >= 0.09) is waits and took < 0.25, (row["cause"], took)


def test_a_stock_gate_still_counts_a_reused_pid(tmp_path):
    """UX-2663 is the patched gate's: stock answers as main's does."""
    world = World(tmp_path, 32, 31, 118 * GB, patched=False)
    world.build("now.bst", 300, GB, GB)
    world.build("ended.bst", 100, GB, 40 * GB)
    world.process(100, 1, PAGE, start=999)
    assert world.gate.withhold(5)[0] == "rss_over"
