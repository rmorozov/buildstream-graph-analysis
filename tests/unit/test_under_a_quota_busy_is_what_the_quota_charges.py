"""UX-1936: under a cgroup cpu quota the pool reads busy from that cgroup's own usage, so foreign load withdraws nothing."""

import os

import pytest

from tools import bst_native_build_tracer as tracer
from tools.jobserver import _io, controller


def _cgroup(tmp_path, quota="200000 100000", v1=False):
    """A one-level cgroup tree holding the process, v2 `cpu.max` or v1 `cpu,cpuacct`; returns (root, self, leaf)."""
    root, sub = tmp_path / "cg", "cpu,cpuacct" if v1 else ""
    leaf = root / sub / "build" if sub else root / "build"
    leaf.mkdir(parents=True)
    if v1:
        low, period = quota.split()
        (leaf / "cpu.cfs_quota_us").write_text(low + "\n")
        (leaf / "cpu.cfs_period_us").write_text(period + "\n")
        (leaf / "cpuacct.usage").write_text("0\n")
    else:
        (leaf / "cpu.max").write_text(quota + "\n")
        (leaf / "cpu.stat").write_text("usage_usec 0\nuser_usec 0\n")
    own = tmp_path / "self_cgroup"
    own.write_text(f"4:{sub}:/build\n" if v1 else "0::/build\n")
    return str(root), str(own), leaf


@pytest.fixture
def four_cpus(monkeypatch):
    monkeypatch.setattr(os, "sched_getaffinity", lambda _pid: {0, 1, 2, 3})


@pytest.mark.parametrize("v1", [False, True])
def test_a_binding_quota_names_its_usage_file(tmp_path, four_cpus, v1):
    root, own, leaf = _cgroup(tmp_path, v1=v1)
    usage = leaf / ("cpuacct.usage" if v1 else "cpu.stat")
    assert tracer.cpu_budget(root, own) == (2, str(usage), 2.0)


def test_a_quota_under_one_cpu_binds_on_one_cpu(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "sched_getaffinity", lambda _pid: {0})
    root, own, leaf = _cgroup(tmp_path, "50000 100000")
    assert tracer.cpu_budget(root, own) == (1, str(leaf / "cpu.stat"), 0.5)


@pytest.mark.parametrize("quota", ["max 100000", "800000 100000"])
def test_a_quota_at_or_above_the_affinity_leaves_busy_on_the_affinity(tmp_path, four_cpus, quota):
    root, own, _ = _cgroup(tmp_path, quota)
    assert tracer.cpu_budget(root, own) == (4, None, None)


def _stat(path, busy, total):
    """`/proc/stat` for 4 CPUs, `busy[n]` user jiffies on CPU n and the rest of `total` idle."""
    lines = [f"cpu  {sum(busy)} 0 0 {total * 4 - sum(busy)} 0 0 0 0 0 0"]
    lines += [f"cpu{n} {b} 0 0 {total - b} 0 0 0 0 0 0" for n, b in enumerate(busy)]
    path.write_text("\n".join(lines + ["intr 0"]) + "\n")


def _ticks(tmp_path, monkeypatch, quota, job_cores, ticks=4):
    """CPUs 0-1 spun by a foreign tenant, the job's `job_cores` charged to the quota on CPU 2; real `tick()`."""
    root, own, leaf = _cgroup(tmp_path, quota)
    monkeypatch.setattr(tracer, "CGROUP_ROOT", root)
    monkeypatch.setattr(tracer, "SELF_CGROUP", own)
    now, stat = [100.0], tmp_path / "stat"
    monkeypatch.setattr(controller.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(controller, "cpu_sampler", lambda: tracer.read_cpu_sample(str(stat)))
    _, vault, _ = _io.open_jobserver(4, str(tmp_path))
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem"), "seed": 1}
    pool = controller.PoolController(
        vault, 4, tracer.pool_capacity(None), None, {**paths, "cpu_budget": tracer.cpu_budget}
    )
    rows = []
    for n in range(ticks):
        now[0] += 1.0
        _stat(stat, [100 * (n + 1), 100 * (n + 1), int(100 * min(job_cores, 1) * (n + 1)), 0], 100 * (n + 1))
        (leaf / "cpu.stat").write_text(f"usage_usec {int(job_cores * 1e6 * (n + 1))}\n")
        rows.append(pool.tick())
    os.close(vault)
    return pool, rows


def test_foreign_load_the_quota_never_charges_withdraws_no_token(tmp_path, monkeypatch, four_cpus):
    pool, rows = _ticks(tmp_path, monkeypatch, "200000 100000", 1.0)
    assert pool.capacity == 2
    assert [(r["busy_cores"], r["cause"], r["pool"]) for r in rows[1:]] == [(1.0, "in_band", 1)] * 3


def test_a_fractional_quota_used_in_full_reads_as_the_capacity_not_over_it(tmp_path, monkeypatch, four_cpus):
    pool, rows = _ticks(tmp_path, monkeypatch, "250000 100000", 2.5)
    assert pool.capacity == 2
    assert [(r["busy_cores"], r["cause"]) for r in rows[1:]] == [(2.0, "in_band")] * 3
