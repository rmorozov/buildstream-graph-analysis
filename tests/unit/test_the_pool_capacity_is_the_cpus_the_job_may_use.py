"""UX-1662: with no `--jobserver-capacity` the pool and the report size to the CPUs the job may use, not the host's."""

import os
import pathlib
import re

import pytest

from tools import bst_native_build_tracer as tracer
from tools.jobserver import _io, controller

TRACER = pathlib.Path(tracer.__file__).read_text()


def _confined(monkeypatch, allowed=8, host=16):
    monkeypatch.setattr(os, "cpu_count", lambda: host)
    monkeypatch.setattr(os, "sched_getaffinity", lambda _pid: set(range(host - allowed, host)))
    monkeypatch.setattr(tracer, "_cgroup_cpu_quotas", lambda *_: [])


def test_the_default_capacity_is_the_affinity_not_the_host(monkeypatch):
    _confined(monkeypatch)
    assert tracer.pool_capacity(None) == 8
    assert tracer.pool_capacity(0) == 8


def test_a_cgroup_quota_below_the_affinity_wins(monkeypatch):
    _confined(monkeypatch)
    monkeypatch.setattr(tracer, "_cgroup_cpu_quotas", lambda *_: [4])
    assert tracer.pool_capacity(None) == 4


def test_an_explicit_capacity_is_kept(monkeypatch):
    _confined(monkeypatch)
    assert tracer.pool_capacity(12) == 12


def test_the_controllers_own_fallback_reads_the_affinity(monkeypatch):
    _confined(monkeypatch)
    assert controller._affine_cpus() == 8


def test_the_pool_spec_and_the_report_both_resolve_through_the_one_function():
    assert "capacity=pool_capacity(jobserver_capacity)" in TRACER
    assert '"capacity": pool_capacity(args.jobserver_capacity)' in TRACER
    assert not re.search(r'"capacity":[^\n]*os\.cpu_count', TRACER)


def _stat(tmp_path, name, busy_low, idle_high):
    """16 vCPUs: 0-7 at `busy_low` user jiffies and no idle, 8-15 at `idle_high` idle and no busy."""
    rows = [(busy_low, 0) if cpu < 8 else (0, idle_high) for cpu in range(16)]
    total_busy, total_idle = sum(b for b, _ in rows), sum(i for _, i in rows)
    lines = [f"cpu  {total_busy} 0 0 {total_idle} 0 0 0 0 0 0"]
    lines += [f"cpu{n} {b} 0 0 {i} 0 0 0 0 0 0" for n, (b, i) in enumerate(rows)]
    path = tmp_path / name
    path.write_text("\n".join(lines + ["intr 0"]) + "\n")
    return str(path)


def test_busy_is_read_over_the_jobs_cpus_not_the_hosts(monkeypatch, tmp_path):
    _confined(monkeypatch)
    # Other tenants saturate vCPUs 0-7 for the whole window; the job's 8-15 sit idle.
    first, second = _stat(tmp_path, "a", 0, 0), _stat(tmp_path, "b", 1000, 1000)
    samples = iter([tracer.read_cpu_sample(first), tracer.read_cpu_sample(second)])
    monkeypatch.setattr(controller, "cpu_sampler", lambda: next(samples))
    clock = iter([100.0, 200.0])
    monkeypatch.setattr(controller.time, "monotonic", lambda: next(clock))
    pool = object.__new__(controller.PoolController)
    pool._cpu, pool.capacity = None, 8
    assert pool._sample_busy_cores() is None
    assert pool._sample_busy_cores() == 0.0


# Since-boot (busy, idle) per CPU on a 4-vCPU box: unequal totals, so a delta spanning two sets reads nonsense.
_BOOT = [(19870, 64227), (18692, 65363), (25176, 58745), (17770, 66033)]
WIDE = "host-wide"  # `sched_getaffinity` raising: the reader falls back to the `cpu ` line


class _Host:
    """A 4-vCPU `/proc/stat` plus the affinity, both scripted; each `step` is one tick's worth of jiffies."""

    def __init__(self, tmp_path, monkeypatch, spinning=()):
        self.rows, self.spinning, self.affinity = [list(r) for r in _BOOT], set(spinning), None
        self.path, self.now = tmp_path / "stat", 100.0
        monkeypatch.setattr(os, "sched_getaffinity", self._affinity)
        monkeypatch.setattr(controller.time, "monotonic", lambda: self.now)

    def _affinity(self, _pid):
        if self.affinity == WIDE:
            raise OSError("scripted")
        return set(self.affinity)

    def step(self, affinity):
        self.affinity, self.now = affinity, self.now + 1.0
        for cpu, row in enumerate(self.rows):
            row[0 if cpu in self.spinning else 1] += 100
        total = [sum(r[i] for r in self.rows) for i in (0, 1)]
        lines = [f"cpu  {total[0]} 0 0 {total[1]} 0 0 0 0 0 0"]
        lines += [f"cpu{n} {b} 0 0 {i} 0 0 0 0 0 0" for n, (b, i) in enumerate(self.rows)]
        self.path.write_text("\n".join(lines + ["intr 0"]) + "\n")


def _ticks(tmp_path, monkeypatch, steps, capacity, spinning=()):
    """Real `tick()` over a real FIFO vault (ceiling 4, pool 3), one scripted affinity per tick."""
    host = _Host(tmp_path, monkeypatch, spinning)
    _, vault, _ = _io.open_jobserver(4, str(tmp_path))
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")}
    pool = controller.PoolController(vault, 4, capacity, None, paths)
    monkeypatch.setattr(controller, "cpu_sampler", lambda: tracer.read_cpu_sample(str(host.path)))
    start, rows = pool.pool, []
    for affinity in steps:
        host.step(affinity)
        rows.append((affinity, pool.tick()))
    os.close(vault)
    return start, pool, rows


_MOVES = {
    "an affinity move to a lower CPU": ([{3}] * 3 + [{2}] * 3, 1),
    "a two-CPU set moving to the other two": ([{2, 3}] * 3 + [{0, 1}] * 3, 2),
    "a move to the whole host": ([{3}] * 3 + [{0, 1, 2, 3}] * 3, 1),
    "a move to host-wide and back": ([{3}] * 3 + [WIDE] * 2 + [{3}] * 3, 1),
    "host-wide to an affinity": ([WIDE] * 3 + [{3}] * 3, 1),
}


@pytest.mark.parametrize("name", _MOVES)
def test_no_tick_reads_a_busy_count_outside_its_cpu_set_and_the_pool_keeps_its_token(tmp_path, monkeypatch, name):
    steps, capacity = _MOVES[name]
    start, pool, rows = _ticks(tmp_path, monkeypatch, steps, capacity)
    for affinity, row in rows:
        width = 4 if affinity == WIDE else len(affinity)
        assert row["busy_cores"] is None or 0 <= row["busy_cores"] <= width, (affinity, row)
    assert rows[-1][1]["busy_cores"] == 0.0, "the reading resumes on the new set"
    assert pool.pool == start and pool.moves == 0, "an idle move withdrew a token it never gives back"


def test_the_tick_after_a_move_is_a_new_baseline_not_a_delta(tmp_path, monkeypatch):
    _, _, rows = _ticks(tmp_path, monkeypatch, [{3}, {3}, {2}, {2}], 1)
    assert [row["busy_cores"] for _, row in rows] == [None, 0.0, None, 0.0]


def test_load_on_the_new_set_is_read_once_the_baseline_is_taken(tmp_path, monkeypatch):
    _, _, rows = _ticks(tmp_path, monkeypatch, [{3}, {3}, {2}, {2}], 1, spinning=[2])
    assert rows[-1][1]["busy_cores"] == 1.0
