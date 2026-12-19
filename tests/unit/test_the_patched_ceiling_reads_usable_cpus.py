"""UX-2252: `auto`'s ceiling is `usable_cpus()` (affinity, then cgroup quota), so the patched seed is at most usable - 1."""

import os

import pytest

from bga import cli
from tools import bst_native_build_tracer as tracer

HOST = 16
CMD = ["bst", "--builders", "8", "build", "app.bst"]


def _host(tmp_path, monkeypatch, *, affinity, quota=None):
    """A 16-CPU host: `affinity` CPUs allowed, `quota` CPUs of cgroup v2 `cpu.max` (None: no cgroup quota)."""
    root = tmp_path / "cg"
    (root / "job").mkdir(parents=True)
    (root / "job" / "cpu.max").write_text("max 100000\n" if quota is None else f"{quota * 100000} 100000\n")
    (tmp_path / "self").write_text("0::/job\n")
    monkeypatch.setattr(tracer, "CGROUP_ROOT", str(root))
    monkeypatch.setattr(tracer, "SELF_CGROUP", str(tmp_path / "self"))
    monkeypatch.setattr(os, "cpu_count", lambda: HOST)
    monkeypatch.setattr(os, "sched_getaffinity", lambda pid: set(range(affinity)), raising=False)


@pytest.mark.parametrize(
    "affinity, quota, usable",
    [(2, None, 2), (8, 3, 3), (HOST, None, HOST)],
    ids=["affinity-narrower", "quota-below-affinity", "neither"],
)
def test_the_patched_ceiling_is_the_usable_cpus(tmp_path, monkeypatch, affinity, quota, usable):
    _host(tmp_path, monkeypatch, affinity=affinity, quota=quota)
    assert cli.resolve_jobserver_ceiling("auto", CMD, patched=True) == ("auto", usable, usable - 1)
    assert cli.resolve_jobserver_ceiling("auto", CMD, patched=False) == ("auto", usable, max(0, usable - 8))


def test_a_two_cpu_affinity_of_a_sixteen_cpu_host_seeds_one(tmp_path, monkeypatch):
    _host(tmp_path, monkeypatch, affinity=2)
    assert cli.resolve_jobserver_ceiling("auto", CMD, patched=True) == ("auto", 2, 1)


def test_the_capture_argv_carries_the_usable_ceiling(tmp_path, monkeypatch):
    _host(tmp_path, monkeypatch, affinity=2)
    argv = cli._translate_capture_jobserver(
        ["capture", "run", "--jobserver", "auto", "--bst-patch", "jobserver", "--", *CMD]
    )
    assert argv[argv.index("--jobserver") + 1] == "2"
    assert argv[argv.index("--jobserver-seed") + 1] == "1"
