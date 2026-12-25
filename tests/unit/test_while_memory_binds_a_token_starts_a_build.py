"""UX-2670 beside UX-2610: past bst's floor a freed token widens a running make. While memory binds the pool that is the
make whose jobs may not fit, so the controller says so in one byte and bst hands each token to a ready build again.
Real `TokenResources`, `PoolController`, FIFOs and asyncio loop; scripted `/proc` and meminfo.
"""

import asyncio
import os
import shutil

import pytest

from tests.jobserver_harness import MiniBst
from tests.unit.test_a_ready_build_waits_for_the_running_makes import _end, _run
from tests.unit.test_the_patched_pool_fits_the_memory import GB, MB, World, _clock
from tools.jobserver import _io, bst_patch, bst_scheduler
from tools.jobserver.lifecycle import Pool, PoolSpec
from tools.jobserver.memory import RECENT_S

GRACE = 0.05


class Joined:
    """A `World` and a `MiniBst` over its vault, the byte between them, a floor of 2 builds."""

    def __init__(self, tmp_path, pool, available, unread):
        self.world = World(tmp_path, 16, pool, available, unread=unread)
        self.fd = os.open(tmp_path / "scarce", os.O_RDWR | os.O_CREAT)
        self.world.pc.scarce = self.fd
        self.loop = asyncio.new_event_loop()
        self.bst = MiniBst(self.loop, 16, self.world.fd, str(tmp_path / "bst.jsonl"), True, floor=2)
        self.bst.tokens.scarce = self.fd

    def tick(self, busy=15.5, psi=0.0):
        """The tick's cause and the byte after it, which its row carries too."""
        row, byte = self.world.pc.tick(busy_cores=busy, psi_some10=0.0, psi_mem10=psi), os.pread(self.fd, 1, 0)
        assert row["scarce"] == (byte == b"1")
        return row["cause"], byte

    def exits(self, pid):
        shutil.rmtree(self.world.proc / str(pid))
        shutil.rmtree(self.world.proc / str(pid + 1))

    def vault(self):
        return _io._count_tokens(self.world.fd)


@pytest.fixture
def joined(tmp_path, monkeypatch):
    monkeypatch.setattr(bst_scheduler, "GRACE_S", GRACE)
    made = []

    def make(pool=15, available=100 * GB, unread=0):
        made.append(Joined(tmp_path, pool, available, unread))
        return made[-1]

    yield make
    for each in made:
        each.loop.close()
        os.close(each.fd)


@pytest.mark.parametrize("peak, builds, rests", [(40 * GB, 5, 0), (GB, 4, 1)], ids=["binds", "fits"])
def test_a_freed_token_is_a_ready_builds_only_while_memory_binds(joined, peak, builds, rests):
    """The breaker's High: a giant that linked once took each token a build freed, 13 jobs of 10 GiB in 118 GiB."""
    both = joined(unread=4)
    both.world.build("giant.bst", 100, 40 * MB, peak)
    both.tick()
    both.bst.enqueue(40)
    _run(both.bst, GRACE * 5)
    assert (len(both.bst._active_jobs), both.vault()) == (5, 0)
    _end(both.bst, both.bst._active_jobs[0])
    _run(both.bst, GRACE / 2)
    assert (len(both.bst._active_jobs), both.vault()) == (builds, rests)


def test_no_token_rests_for_the_gate_to_take_while_builds_are_ready(joined):
    """The first breaker's High: a 40 GiB job ended, and the pool went 15 to 3 with 100 GiB free. At 60 no slot of 4 GiB is left over."""
    both = joined(unread=15, available=60 * GB)
    both.world.build("big.bst", 100, 40 * MB, 40 * GB)
    assert both.tick() == ("in_band", b"1"), "the token may rest for a build bst holds back until it reads the byte"
    both.bst.enqueue(400)
    _run(both.bst, GRACE)
    for _ in range(8):
        _end(both.bst, both.bst._active_jobs[-1])
        _run(both.bst, GRACE / 5)
        assert both.tick() == ("in_band", b"1")
    assert (both.world.pc.pool, len(both.bst._active_jobs)) == (15, 16)
    both.bst.ready = 0
    _end(both.bst, both.bst._active_jobs[-1])
    _run(both.bst, GRACE)
    assert (both.tick()[0], both.world.pc.pool) == ("rss_over_width", 14), "a token no build wants still goes"


def test_a_byte_that_turns_during_the_grace_starts_the_build(joined):
    both = joined(unread=3)
    os.pwrite(both.fd, b"0", 0)
    both.bst.enqueue(9)
    _run(both.bst, GRACE / 2)
    assert (len(both.bst._active_jobs), both.vault()) == (2, 2)
    os.pwrite(both.fd, b"1", 0)
    _run(both.bst, GRACE)
    assert (len(both.bst._active_jobs), both.vault()) == (4, 0)


def test_a_byte_that_turned_since_the_last_harvest_keeps_the_token(joined):
    both = joined(unread=3)
    os.pwrite(both.fd, b"0", 0)
    both.bst.enqueue(9)
    _run(both.bst, GRACE * 3)
    os.pwrite(both.fd, b"1", 0)
    both.bst.tokens.release([2, 0])
    assert (both.vault(), both.bst.tokens.held) == (0, 3)


@pytest.mark.parametrize("why", ["sum", "pressure"])
def test_the_byte_holds_until_what_ran_then_has_ended(joined, why):
    both = joined()
    now = _clock(both.world)
    both.world.build("small.bst", 200, 10 * MB, 10 * MB)
    assert both.tick() == ("in_band", b"0")
    both.world.build("giant.bst", 100, GB, 40 * GB if why == "sum" else GB)
    assert both.tick(psi=50.0 if why == "pressure" else 0.0)[1] == b"1"
    both.world.pc.pool = 15  # what it took is back
    now[0] = RECENT_S + 1
    both.exits(200)
    assert both.tick()[1] == b"1", "the giant still runs"
    both.exits(100)
    both.world.build("next.bst", 300, 10 * MB, 10 * MB)
    assert both.tick()[1] == b"0"


def test_the_byte_holds_until_the_pool_is_as_wide_as_before(joined):
    """The breaker's Medium: past the floor makes hold the tokens, `pool + 1` builds never run, and none comes back."""
    both = joined(unread=2)
    now = _clock(both.world)
    both.world.build("e1.bst", 100, 10 * MB, 10 * MB)
    for _ in range(2):
        assert both.tick(psi=50.0) == ("memory_psi", b"1")
    assert both.world.pc.pool == 13
    both.exits(100)
    both.world.build("e2.bst", 200, 10 * MB, 10 * MB)
    seen = []
    for tick in range(1, 4 * 200):
        now[0] = tick / 4
        seen.append((both.world.pc.pool, both.tick(busy=2.0)[1]))
        both.world.drain()
    assert {byte for pool, byte in seen if pool < 14} == {b"1"}, seen
    assert {byte for pool, byte in seen if pool == 15} == {b"0"}, seen


def _squeezed(joined, builds=8, job=40 * MB):
    """13 of 15 tokens left by a pressure whose element has ended, 100 GiB free, `builds` of one `job` still growing."""
    both = joined(unread=2)
    now = _clock(both.world)
    both.world.build("e1.bst", 100, 10 * MB, 10 * MB)
    for _ in range(2):
        assert both.tick(psi=50.0) == ("memory_psi", b"1")
    both.exits(100)
    for i in range(builds):
        both.world.build(f"n{i}.bst", 200 + 10 * i, job, job - MB)  # a job past every finished one holds each add
    return both, now


def test_a_width_that_does_not_come_back_gives_bst_its_floor_again(joined):
    """UX-2658: a return needs `pool + 1` builds at one tick, which fewer builders, or a ceiling above the capacity,
    never show. The byte waits `NO_RETURN_S` from the last time the pool was wider than since the pressure."""
    both, now = _squeezed(joined)
    said = {}
    for now[0], both.world.pc.pool in ((1.0, 13), (100.0, 14), (110.0, 13), (219.0, 14), (220.5, 14), (300.0, 13)):
        said[now[0]] = both.tick()[1]
    assert said == {1.0: b"1", 100.0: b"1", 110.0: b"1", 219.0: b"1", 220.5: b"0", 300.0: b"0"}


@pytest.mark.parametrize("why", ["a large job grows", "few builds run", "a withdraw is held"])
def test_the_time_a_return_waits_for_more_than_builds_does_not_count(joined, why):
    """The breaker's Medium: a 125 s job held each return, the byte fell with it, and 5 of 15 tokens were the rest."""
    both, now = _squeezed(joined, builds=7 if why == "few builds run" else 8, job=GB if "large" in why else 40 * MB)
    said = []
    for now[0] in range(20, 400, 20):
        if why == "a withdraw is held":
            both.world.gate._recent.append((now[0], [10 * GB] * 16, 0, ("giant.bst", 10 * GB)))
        both.world.pc.pool = 13
        said.append(both.tick()[1])
    assert set(said) == {b"1"}, said.index(b"0")


def test_the_pressure_itself_does_not_count(joined):
    """The breaker's High: 100 s of pressure asked the gate nothing, its last answer counted, and at pool 0 the byte fell
    40 s later: 5 of 15 tokens and 1473 builds, where main ends 15 and 2758."""
    both, now = _squeezed(joined)
    assert both.tick()[1] == b"1" and both.world.gate.lacks_builds
    said = {}
    for now[0] in range(10, 350, 10):
        for i in range(8 if now[0] == 210 else 0):  # those that ran under it end, others start
            both.exits(200 + 10 * i)
            both.world.build(f"m{i}.bst", 400 + 10 * i, 40 * MB, 39 * MB)
        said[now[0]] = both.tick(psi=50.0 if now[0] <= 200 else 0.0)[1]
        both.world.pc.pool = 13
    assert [at for at, byte in said.items() if byte == b"0"][0] == 330, said


def test_the_byte_is_on_while_memory_takes_from_a_pool_wider_than_the_capacity(joined):
    both = joined(available=10 * GB, unread=1)
    both.world.pc.capacity = 8
    both.world.build("e1.bst", 100, 10 * MB, 10 * MB)
    both.world.gate._recent.append((0.0, [10 * GB] * 16, 0, ("giant.bst", 10 * GB)))
    _clock(both.world)
    assert both.tick(busy=7.5) == ("rss_over_width", b"1")


@pytest.mark.parametrize("broken", ["empty", "closed"])
def test_a_byte_bst_cannot_read_is_memory_that_binds(joined, broken):
    both = joined(unread=15)
    if broken == "closed":
        both.bst.tokens.scarce = -1
    both.bst.enqueue(16)
    _run(both.bst, GRACE / 2)
    assert len(both.bst._active_jobs) == 16


def test_the_pool_hands_bst_the_byte_and_leaves_no_file(tmp_path):
    spec = PoolSpec(8, str(tmp_path), seed=3, ledger_path=str(tmp_path / "l"), patched=True, dynamic=True, capacity=8)
    with Pool(spec) as pool:
        env = {key: value for key, value in pool.env().items() if value is not None}
        path = env["BGA_BST_PATCH_SCARCE"]
        fd = bst_patch.scarce_fd(env)
        os.pwrite(pool._controller.scarce, b"1", 0)
        assert (os.pread(fd, 1, 0), "BGA_BST_PATCH_SCARCE" in env) == (b"1", False)
        os.close(fd)
    assert not os.path.exists(os.path.dirname(path))
    assert bst_patch.scarce_fd({"BGA_BST_PATCH_SCARCE": path}) == -1 and bst_patch.scarce_fd({}) is None
