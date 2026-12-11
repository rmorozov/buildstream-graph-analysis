"""UX-1937: with no `--jobserver-capacity` the capacity is re-read when the affinity moves, not kept from start."""

import os

from tests.unit.test_the_pool_capacity_is_the_cpus_the_job_may_use import _Host
from tools import bst_native_build_tracer as tracer
from tools.jobserver import _io, controller


def _ticks(tmp_path, monkeypatch, steps, budget=tracer.cpu_budget):
    host = _Host(tmp_path, monkeypatch)
    monkeypatch.setattr(tracer, "_cgroup_cpu_dirs", lambda *_: [])
    _, vault, _ = _io.open_jobserver(5, str(tmp_path))
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem"), "seed": 1, "cpu_budget": budget}
    monkeypatch.setattr(controller, "cpu_sampler", lambda: tracer.read_cpu_sample(str(host.path)))
    pool, rows = controller.PoolController(vault, 5, 4, None, paths), []
    for affinity in steps:
        host.step(affinity)
        rows.append(pool.tick())
    os.close(vault)
    return pool, rows


def test_a_narrowed_affinity_adds_no_token_against_the_start_capacity(tmp_path, monkeypatch):
    pool, rows = _ticks(tmp_path, monkeypatch, [{0, 1, 2, 3}] * 2 + [{3}] * 4)
    assert pool.capacity == 1
    assert [r["action"] for r in rows] == ["hold"] * 6 and pool.pool == 1, rows


def test_a_widened_affinity_is_read_as_the_new_capacity(tmp_path, monkeypatch):
    pool, rows = _ticks(tmp_path, monkeypatch, [{3}] * 2 + [{0, 1, 2, 3}] * 4)
    assert pool.capacity == 4 and "add" in [r["action"] for r in rows[2:]]


def test_an_explicit_capacity_is_never_re_read(tmp_path, monkeypatch):
    pool, _ = _ticks(tmp_path, monkeypatch, [{0, 1, 2, 3}] * 2 + [{3}] * 2, budget=None)
    assert pool.capacity == 4
