"""UX-3040: a memory withdraw names the job its sum was made of, and the report says how long the pool stood narrow for it.

The lull of `UX-2667` on the real controller: a giant still runs, tokens stand unread, the pool gives them up, and then
the builds want more and memory refuses. Only the ticks memory itself decided count, and a pool it never took from has no line.
"""

import json

import pytest

from tests.unit.test_the_patched_pool_fits_the_memory import GB, MB, World
from tools.jobserver._jsonl import iter_jsonl_rows
from tools.jobserver.ledger import _jobserver_pool_block, narrowed_line, say_pool, summarize_narrowed

GIANT = "llvm/giant.bst"


@pytest.fixture
def clock(monkeypatch):
    """The rows' own clock, a quarter second a tick."""
    now = [1_000.0]
    monkeypatch.setattr("tools.jobserver.controller.time.time", lambda: now[0])
    return now


def _ticks(world, clock, count, busy):
    for _ in range(count):
        clock[0] += 0.25
        world.pc.tick(busy_cores=busy, psi_some10=0.0)


def _ledger(tmp_path):
    return str(tmp_path / "ledger.jsonl")


def _lull(tmp_path, clock, patched=True):
    world = World(tmp_path, 16, 15, 20 * GB, patched=patched, unread=14)
    world.build(GIANT, 100, 6 * GB, 6 * GB)
    world.build("small.bst", 200, 50 * MB, 50 * MB)
    _ticks(world, clock, 40, 15.5)
    return world


@pytest.mark.parametrize("patched", [True, False])
def test_the_lull_gives_one_line_with_the_element_the_size_the_width_and_the_time(tmp_path, clock, patched):
    world = _lull(tmp_path, clock, patched)
    assert world.pc.pool < 15
    world.drain()
    _ticks(world, clock, 400, 2.0)
    rows = list(iter_jsonl_rows(_ledger(tmp_path)))
    took = [row for row in rows if row["action"] == "withdraw"]
    assert {(row["cause"], row["beside"], row["job_bytes"]) for row in took} == {("rss_over_width", GIANT, 6 * GB)}
    assert {row["reason"] for row in took} == {f"rss over width: {GIANT} job {6 * GB}"}
    said = summarize_narrowed(_ledger(tmp_path))
    assert (said["before"], said["narrowest"]) == (15, world.pc.pool)
    assert [(one["element"], one["job_bytes"]) for one in said["beside"]] == [(GIANT, 6 * GB)]
    assert 99 <= said["seconds"] <= 110, said  # the 100 s memory refused, and the 10 s at most it took tokens in
    line = narrowed_line({"memory": {"narrowed": said}})
    assert (
        f"for {said['seconds']:.0f} s: 15 tokens wide before the longest stretch, {world.pc.pool} at the "
        f"lowest in it; the longest beside {GIANT}" in line
    )
    assert line.endswith("whose largest job held 6.0 GiB") and "\n" not in line


def test_a_narrow_pool_nobody_wants_wider_adds_no_time(tmp_path, clock):
    world = _lull(tmp_path, clock)
    before = summarize_narrowed(_ledger(tmp_path))["seconds"]
    _ticks(world, clock, 400, 15.5)
    assert summarize_narrowed(_ledger(tmp_path))["seconds"] == before


def test_a_pool_memory_took_nothing_from_has_no_line(tmp_path, clock):
    """One refused an add for memory, and never a token taken: `rss_over` alone is no drain."""
    world = World(tmp_path, 16, 3, 7 * GB)
    world.build(GIANT, 100, 6 * GB, 6 * GB)
    _ticks(world, clock, 40, 1.0)
    causes = {row["cause"] for row in iter_jsonl_rows(_ledger(tmp_path))}
    assert "rss_over" in causes and "rss_over_width" not in causes
    assert summarize_narrowed(_ledger(tmp_path)) is None and narrowed_line({"memory": {"narrowed": None}}) is None


def test_the_ticket_the_scheduler_paid_names_the_job_it_was_posted_for(tmp_path):
    world = World(tmp_path, 32, 31, 0.5 * GB)
    world.build(GIANT, 100, 2 * GB, 2 * GB)
    world.pc.tick(busy_cores=31.5, psi_some10=0.0)
    world.pc._read_back = lambda: world.pc._posted  # the scheduler spent it
    row = world.pc.tick(busy_cores=31.5, psi_some10=0.0)
    assert (row["from"], row["beside"], row["job_bytes"]) == ("ticket", GIANT, 2 * GB)


def _written(tmp_path, *rows):
    text = "".join(json.dumps(row) + "\n" for row in rows)
    (tmp_path / "ledger.jsonl").write_text(text)
    return summarize_narrowed(_ledger(tmp_path))


def _row(at, pool, action, cause, **more):
    return {"t_us": int(at * 1e6), "pool": pool, "action": action, "cause": cause} | more


def test_a_spell_ends_when_the_pool_is_as_wide_again_and_a_gap_counts_a_second(tmp_path):
    a, b = {"beside": "a.bst", "job_bytes": 2 * GB}, {"beside": "b.bst", "job_bytes": 3 * GB}
    said = _written(
        tmp_path,
        _row(1, 8, "hold", "rss_over", **b),  # before any drain
        _row(2, 7, "withdraw", "rss_over_width", **a),
        _row(2.5, 7, "hold", "rss_over", **b),
        _row(60, 7, "hold", "in_band"),  # the host slept: one second of it
        _row(61, 8, "add", "underload"),
        _row(62, 8, "hold", "rss_over", **b),  # as wide as before: refused past its own width
        _row(63, 7, "withdraw", "memory_psi"),
        _row(63.5, 7, "hold", "rss_over", beside=["x"], job_bytes="y"),
        _row(64, 7, "hold", "in_band"),
    )
    assert said == {
        "seconds": 2.5,
        "before": 8,
        "narrowest": 7,
        "beside": [
            {"element": "b.bst", "job_bytes": 3 * GB, "seconds": 1.0},
            {"element": "a.bst", "job_bytes": 2 * GB, "seconds": 0.5},
        ],
    }


def test_pressure_alone_names_no_element(tmp_path):
    said = _written(
        tmp_path, _row(1, 7, "withdraw", "memory_psi"), *(_row(i, 7, "hold", "rss_unsettled") for i in range(2, 9))
    )
    assert (
        narrowed_line({"memory": {"narrowed": said}})
        == "bga: memory kept the pool narrow for 7 s: 8 tokens wide before the longest stretch, 7 at the lowest in it"
    )


def test_the_report_holds_it_and_the_capture_says_it(tmp_path, clock, capsys):
    _lull(tmp_path, clock)
    paths = dict.fromkeys(("jobserver_status_path", "plan_path", "broker_status_path"))
    capture = {"jobserver": 16, "jobserver_seed": 15, "jobserver_pool_mode": "dynamic", "capacity": 16, **paths}
    pool = _jobserver_pool_block(capture | {"jobserver_ledger_path": _ledger(tmp_path)})
    assert pool["memory"]["narrowed"] == summarize_narrowed(_ledger(tmp_path)) is not None
    lost = _jobserver_pool_block(capture | {"jobserver_ledger_path": _ledger(tmp_path), "lost": {_ledger(tmp_path)}})
    assert lost["memory"]["narrowed"] is None
    say_pool(pool)
    assert capsys.readouterr().err == narrowed_line(pool) + "\n"


@pytest.mark.parametrize("patched", [True, False])
def test_an_unsettled_row_names_the_element_that_outgrew_its_jobs(tmp_path, patched):
    world = World(tmp_path, 16, 3, 40 * GB, patched=patched)
    world.build(GIANT, 100, 1 * GB, 2 * GB)
    world.build("small.bst", 200, 600 * MB, 10 * MB)
    world.build("tiny.bst", 300, 90 * MB, 10 * MB)
    row = [world.pc.tick(busy_cores=1.0, psi_some10=0.0) for _ in range(8)][-1]
    assert (row["cause"], row["beside"], row["job_bytes"]) == ("rss_unsettled", "small.bst", 600 * MB), row
    assert row["reason"].startswith("rss unsettled small.bst")


def test_a_refused_add_names_the_running_job_its_sum_doubled(tmp_path):
    world = World(tmp_path, 16, 3, 8 * GB)
    world.build("old.bst", 100, 10 * MB, 6 * GB)
    world.build("now.bst", 200, 5 * GB, 5 * GB)
    row = [world.pc.tick(busy_cores=1.0, psi_some10=0.0) for _ in range(8)][-1]
    assert row["reason"] == f"rss {5 * GB}x2>{8 * GB}"
    assert (row["cause"], row["beside"], row["job_bytes"]) == ("rss_over", "now.bst", 5 * GB), row


def test_a_remembered_shortage_names_the_job_that_ran_in_it(tmp_path, clock):
    """The giant has ended and the memory it left is someone else's: the small job beside is not to blame."""
    world = World(tmp_path, 32, 31, 0.5 * GB)
    world.build(GIANT, 100, 6 * GB, 6 * GB)
    world.build("small.bst", 200, 50 * MB, 50 * MB)
    world.pc.tick(busy_cores=31.5, psi_some10=0.0)
    gate = world.pc.memory_gate
    assert gate._recent[-1][3] == (GIANT, 6 * GB)
    gate.blamed, live = {}, {"small.bst": [50 * MB]}
    gate._live, gate.mem_available = lambda: live, lambda: 3 * GB
    assert gate.over(world.pc.pool) == "held" and gate.blamed["rss_over_width"] == (GIANT, 6 * GB)
    gate.blamed = {}
    assert gate.withhold(world.pc.pool)[1].startswith("rss short") and gate.blamed["rss_over"] == (GIANT, 6 * GB)


def test_a_row_under_a_later_tick_names_no_element_of_an_earlier_one(tmp_path):
    world = World(tmp_path, 16, 3, 7 * GB)
    world.build(GIANT, 100, 6 * GB, 6 * GB)
    assert [world.pc.tick(busy_cores=1.0, psi_some10=0.0) for _ in range(8)][-1]["beside"] == GIANT
    world.pc.memory_gate.withhold = lambda pool: ("rss_unsettled", "stale")
    world.pc.memory_gate.over = lambda pool: False
    world.pc.memory_gate.blamed = {"rss_unsettled": ("gone.bst", 1)}
    row = world.pc.tick(busy_cores=1.0, psi_some10=0.0)
    assert row["cause"] == "rss_unsettled" and "beside" not in row, row


def test_the_widths_are_the_longest_spells_and_memorys_own_rows(tmp_path):
    said = _written(
        tmp_path,
        _row(1, 14, "withdraw", "rss_over_width"),
        _row(2, 2, "withdraw", "cpu_psi"),  # not memory's
        _row(3, 9, "hold", "rss_over"),
        _row(4, 11, "hold", "rss_over"),
        _row(5, 15, "add", "underload"),
        _row(6, 2, "withdraw", "rss_over_width"),  # a short spell from 3
        _row(6.5, 3, "add", "underload"),
    )
    assert (said["seconds"], said["before"], said["narrowest"]) == (3.5, 15, 9), said


def test_time_that_runs_back_takes_none_off_and_under_a_second_is_no_line(tmp_path):
    said = _written(
        tmp_path,
        _row(10, 7, "withdraw", "rss_over_width"),
        _row(10.75, 7, "hold", "rss_over"),
        _row(5, 7, "hold", "in_band"),
    )
    assert said["seconds"] == 0.75 and narrowed_line({"memory": {"narrowed": said}}) is None


def test_a_row_no_pool_wrote_ends_no_report(tmp_path, capsys):
    """A sandbox can write the ledger (UX-1514)."""
    huge = 10**4000
    said = _written(
        tmp_path,
        _row(1, 7, "withdraw", "rss_over_width", beside="a\n\x1b[31m.bst", job_bytes=GB),
        _row(1.25, 7, "hold", "rss_over", beside="x", job_bytes=huge),
        _row(1.5, huge, "withdraw", "rss_over_width"),
        _row(1.5, -5, "withdraw", "rss_over_width"),
        _row(1.5, 7, "hold", "rss_over", beside="", job_bytes=GB),
        {"t_us": huge, "pool": 7, "action": "hold", "cause": "rss_over"},
        _row(1.75, 7, "hold", "rss_over", beside="a\n\x1b[31m.bst", job_bytes=GB),
        _row(2.75, 7, "hold", "in_band"),
    )
    assert (said["seconds"], said["narrowest"], len(said["beside"])) == (1.75, 7, 1), said
    say_pool({"memory": {"narrowed": said}})
    err = capsys.readouterr().err
    assert err.count("\n") == 1 and "\x1b" not in err and r"a\n\x1b[31m.bst" in err


@pytest.mark.parametrize("patched", [True, False])
def test_pressure_that_holds_an_empty_pool_counts(tmp_path, clock, patched):
    """The breaker: with no token left the row's cause is `pool_floor`, and 600 s of pressure read as 2 s."""
    world = World(tmp_path, 8, 7, 2 * GB, patched=patched, unread=7)
    for psi, ticks in ((45.0, 400), (0.0, 1)):
        for _ in range(ticks):
            clock[0] += 0.25
            world.pc.tick(busy_cores=6.0, psi_some10=0.0, psi_mem10=psi)
    said = summarize_narrowed(_ledger(tmp_path))
    assert (said["seconds"], said["before"], said["narrowest"]) == (100.0, 7, 0), said


def test_an_empty_pool_with_no_memory_pressure_adds_nothing(tmp_path):
    said = _written(
        tmp_path,
        _row(1, 0, "withdraw", "memory_psi", psi_mem10=45.0),
        *(_row(i, 0, "hold", "pool_floor", psi_mem10=psi) for i, psi in ((2, 10.0), (3, None), (4, "x"), (5, 0.0))),
    )
    assert said["seconds"] == 1.0


def test_a_forged_peak_ends_no_tick_and_a_long_name_is_cut(tmp_path):
    world = World(tmp_path, 16, 8, 1 * GB, unread=6)
    world.build("a" * 5000, 100, 2 * GB, 2 * GB)
    with open(world.log, "a") as log:
        log.write(f"END pid=7 ppid=1 ts=1.0 element=a.bst maxrss_kb={'9' * 4300} cmd=cc1 x.c\n")
    rows = [world.pc.tick(busy_cores=15.5, psi_some10=0.0) for _ in range(4)]
    assert {(row["cause"], row["beside"], row["job_bytes"]) for row in rows} == {("rss_over_width", "a" * 512, 2 * GB)}
    assert "a.bst" not in world.pc.memory_gate.finished_peak


def test_a_job_under_a_gib_is_said_in_mib():
    beside = [{"element": "hello.bst", "job_bytes": 30 * MB, "seconds": 50.0}]
    line = narrowed_line({"memory": {"narrowed": {"seconds": 50.0, "before": 15, "narrowest": 14, "beside": beside}}})
    assert line.endswith("hello.bst (50 s), whose largest job held 30 MiB")
