"""UX-1662: with no `--jobserver-capacity` the pool and the report size to the CPUs the job may use, not the host's."""

import os
import pathlib
import re

from tools import bst_native_build_tracer as tracer
from tools.jobserver import controller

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
