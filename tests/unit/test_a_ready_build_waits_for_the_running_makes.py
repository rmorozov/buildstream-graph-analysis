"""UX-2670: under `--bst-patch jobserver`, past `builds_floor(ceiling)` builds a freed token is offered to the running
makes first, and each token still in the vault a grace later starts one ready build.

The seeded walk (`test_the_patched_scheduler_holds_one_token_per_job.py`) draws a floor per bst and fires its timer; here
the rule itself: a real FIFO, a real asyncio loop, and a real GNU make beside ready builds.
"""

import asyncio
import os
import shutil
import subprocess
import sys
import time

import pytest

from tests.jobserver_harness import MiniBst
from tools.jobserver import bst_patch, bst_scheduler
from tools.jobserver.lifecycle import Pool, PoolSpec, builds_floor

GRACE = 0.05


@pytest.fixture
def bench(tmp_path, monkeypatch):
    """`make(tokens, floor, builders)` gives a `MiniBst` on a FIFO of its own; its loop closed after."""
    monkeypatch.setattr(bst_scheduler, "GRACE_S", GRACE)
    path, loop = tmp_path / "vault", asyncio.new_event_loop()
    os.mkfifo(path)
    fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)

    def make(tokens, floor, builders=16):
        os.write(fd, b"+" * tokens)
        return MiniBst(loop, builders, fd, str(tmp_path / "ledger.jsonl"), True, floor=floor)

    yield make
    loop.close()
    os.close(fd)


def _run(bst, seconds):
    timer = bst.loop.call_later(seconds, bst.loop.stop)
    bst.loop.run_forever()
    timer.cancel()


def _end(bst, job):
    async def execute():
        bst.completed(job, "OK")

    bst.loop.call_soon(lambda: bst.loop.create_task(execute()))


def _vault(bst):
    return bst_scheduler._readable(bst.tokens.fd)


def test_builds_up_to_the_floor_start_at_once_and_the_rest_after_one_grace(bench):
    bst = bench(tokens=15, floor=3)
    bst.enqueue(16)
    _run(bst, GRACE / 2)
    assert (len(bst._active_jobs), _vault(bst)) == (3, 13)
    _run(bst, GRACE * 1.5)
    assert (len(bst._active_jobs), _vault(bst), bst.ready) == (16, 0, 0), "a grace per build leaves cores idle"


def test_a_token_that_came_during_the_grace_waits_for_its_own(bench):
    bst = bench(tokens=2, floor=2)
    bst.enqueue(9)
    _run(bst, GRACE / 2)
    os.write(bst.tokens.fd, b"+++")
    _run(bst, GRACE)
    assert (len(bst._active_jobs), _vault(bst)) == (3, 3), "a token seen once started a build"
    _run(bst, GRACE * 2)
    assert (len(bst._active_jobs), _vault(bst)) == (6, 0)


def test_a_look_with_nothing_ready_leaves_no_pass_to_a_later_build(bench):
    bst = bench(tokens=3, floor=2)
    bst.enqueue(3)
    _run(bst, GRACE / 2)
    bst.ready = 0
    _run(bst, GRACE * 2)
    bst.enqueue(1)
    _run(bst, GRACE / 2)
    assert (len(bst._active_jobs), bst.ready) == (2, 1), "it read with no grace of its own"


def test_a_build_past_the_floor_ends_and_its_token_goes_home_before_the_harvest(bench):
    bst = bench(tokens=3, floor=2)
    bst.enqueue(5)
    _run(bst, GRACE * 5)
    assert (len(bst._active_jobs), _vault(bst)) == (4, 0)
    _end(bst, bst._active_jobs[0])
    _run(bst, GRACE / 2)
    assert (len(bst._active_jobs), _vault(bst)) == (3, 1), "the next ready build took the token a make could have had"


def test_a_build_at_the_floor_ends_and_the_next_ready_one_keeps_its_token(bench):
    bst = bench(tokens=1, floor=2)
    bst.enqueue(3)
    _run(bst, GRACE / 2)
    _end(bst, bst._active_jobs[0])
    _run(bst, GRACE / 2)
    assert (len(bst._active_jobs), _vault(bst), bst.ready) == (2, 0, 0)


def test_a_token_taken_within_the_grace_starts_no_build_and_the_next_one_still_wakes(bench):
    bst = bench(tokens=2, floor=2)
    bst.enqueue(4)
    _run(bst, GRACE / 2)
    assert (len(bst._active_jobs), _vault(bst)) == (2, 1)
    os.read(bst.tokens.fd, 1)  # a make's
    _run(bst, GRACE * 3)
    assert len(bst._active_jobs) == 2
    os.write(bst.tokens.fd, b"+")
    _run(bst, GRACE * 3)
    assert len(bst._active_jobs) == 3, "the reader was not armed again after an empty look"


def test_a_build_under_the_floor_waits_for_no_grace(bench, monkeypatch):
    """The grace is running when the builds fall under the floor: the refused one arms the reader at once."""
    bst = bench(tokens=2, floor=2)
    bst.enqueue(3)
    _run(bst, GRACE / 2)
    monkeypatch.setattr(bst_scheduler, "GRACE_S", 30)
    bst.tokens._look[1].cancel()
    bst.tokens._look = None
    bst._sched()
    _run(bst, GRACE / 2)
    assert bst.tokens._look is not None, "no grace is running"
    os.read(bst.tokens.fd, 1)
    bst.ready = 0
    _end(bst, bst._active_jobs[0])
    _run(bst, GRACE / 2)
    os.read(bst.tokens.fd, 1)
    bst.enqueue(1)
    _run(bst, GRACE / 2)
    assert (len(bst._active_jobs), bst.ready) == (1, 1)
    os.write(bst.tokens.fd, b"+")
    _run(bst, GRACE)
    assert (len(bst._active_jobs), bst.ready) == (2, 0)


def test_a_peek_past_the_floor_says_what_a_reserve_would(bench):
    bst = bench(tokens=2, floor=2)
    bst.tokens.running, bst.tokens.held = 2, 1
    assert (bst.tokens.reserve([2, 0], peek=True), _vault(bst)) == (False, 2)
    bst.tokens._idle = 1
    assert (bst.tokens.reserve([2, 0], peek=True), _vault(bst)) == (True, 2)


#: A client with a rest the loop can wake in: each token it can read, held 50 ms, back in the pipe for 10 ms, under a grace.
CLIENT = """
import os, sys, time
fd = int(sys.argv[1])
os.set_blocking(fd, False)
while True:
    try:
        held = os.read(fd, 64)
    except BlockingIOError:
        held = b""
    time.sleep(0.05)
    os.write(fd, held) if held else None
    time.sleep(0.01)
"""


def _beside(bst, vault, argv, *, seconds, until, **env):
    """The tokens the builds held, read each 50 ms: builds of 0.2 s keep coming beside `argv`, a client that has
    taken every token before the first; for `seconds`, or to `until` tokens."""
    pair = os.open(vault, os.O_RDWR)
    env = {**os.environ, **{var: value.format(pair) for var, value in env.items()}}
    client = subprocess.Popen([arg.format(pair) for arg in argv], env=env, pass_fds=(pair,))
    os.close(pair)
    real, builds = bst.harvest_jobs, []

    def harvest():
        jobs = real()
        for job in jobs:
            bst.loop.call_later(0.2, _end, bst, job)
        return jobs

    def sample():
        builds.append(bst.tokens.held)
        if builds[-1] >= until:
            bst.loop.stop()
        bst.loop.call_later(0.05, sample)

    bst.harvest_jobs = harvest
    try:
        deadline = time.monotonic() + 10
        while _vault(bst) and time.monotonic() < deadline:
            time.sleep(0.01)
        bst.enqueue(500)
        bst.loop.call_later(0.05, sample)
        _run(bst, seconds)
        assert client.poll() is None, f"the client left with {client.returncode}: the builds ran beside nothing"
    finally:
        client.kill()
        client.wait()
    return builds


def test_a_make_beside_ready_builds_keeps_its_width(bench, tmp_path):
    """A pool of 8 and a floor of 2, beside a real make of 0.05 s jobs."""
    if shutil.which("make") is None:
        pytest.skip("GNU make is not installed on the host")
    names = " ".join(f"t{i}" for i in range(4000))
    (tmp_path / "Makefile").write_text(f"all: {names}\nt%:\n\t@sleep 0.05\n")
    builds = _beside(
        bench(tokens=7, floor=2, builders=8),
        tmp_path / "vault",
        ["make", "-s", "-f", str(tmp_path / "Makefile")],
        MAKEFLAGS=" -j --jobserver-auth={0},{0}",
        seconds=3,
        until=8,
    )[30:]
    held = sorted(builds)[len(builds) // 2]
    assert held <= 2, f"the builds held {held} of 7 tokens: {builds}"


def test_with_no_floor_the_ready_builds_take_every_token_a_client_rests(bench, tmp_path):
    """`UX-3708`: a make reads its token back in microseconds, so how far builds climb beside one is chance; this client
    leaves every token it had in the pipe for 10 ms, less than a grace."""
    builds = _beside(
        bench(tokens=7, floor=None, builders=8),
        tmp_path / "vault",
        [sys.executable, "-c", CLIENT, "{}"],
        seconds=12,
        until=7,
    )
    assert builds[-1] == 7, f"the builds held {builds[-1]} of 7 tokens: {builds}"


@pytest.mark.parametrize("ceiling, floor", [(1, 2), (4, 2), (8, 2), (16, 4), (32, 8), (40, 10)])
def test_the_floor_is_a_quarter_of_the_ceiling_and_never_under_two(ceiling, floor):
    assert builds_floor(ceiling) == floor


@pytest.mark.parametrize("patched, value", [(True, "4"), (False, None)])
def test_the_pool_names_the_floor_to_a_patched_bst_alone(tmp_path, patched, value):
    with Pool(PoolSpec(16, str(tmp_path), seed=3, ledger_path=str(tmp_path / "l"), patched=patched)) as pool:
        assert pool.env()["BGA_BST_PATCH_FLOOR"] == value


@pytest.mark.parametrize("value, floor", [("4", 4), ("0", None), ("-1", None), ("x", None), ("²", None), ("", None)])
def test_the_patch_reads_the_floor_once(value, floor):
    env = {"BGA_BST_PATCH_FLOOR": value}
    assert (bst_patch.builds_floor(env), env) == (floor, {})
