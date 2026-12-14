"""UX-1938: an affinity that moves every tick leaves busy unread, and the PSI withdrawals still run."""

import os

import pytest

from tests.unit.test_the_pool_capacity_is_the_cpus_the_job_may_use import _Host
from tools import bst_native_build_tracer as tracer
from tools.jobserver import _io, controller


@pytest.mark.parametrize("axis", ["cpu", "memory"])
def test_psi_over_its_bound_drains_the_pool_while_the_affinity_churns(tmp_path, monkeypatch, axis):
    host = _Host(tmp_path, monkeypatch)
    psi = tmp_path / "psi"
    psi.write_text(
        "some avg10=90.00 avg60=50.00 avg300=10.00 total=1\nfull avg10=0.00 avg60=0.00 avg300=0.00 total=0\n"
    )
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem"), "seed": 2, axis: str(psi)}
    _, vault, _ = _io.open_jobserver(4, str(tmp_path))
    monkeypatch.setattr(controller, "cpu_sampler", lambda: tracer.read_cpu_sample(str(host.path)))
    pool = controller.PoolController(vault, 4, 1, None, paths)
    rows = []
    for tick in range(4):
        host.step({2} if tick % 2 else {3})
        rows.append(pool.tick())
    os.close(vault)
    assert all(r["busy_cores"] is None for r in rows), "the churn reads no busy at all"
    assert [r["pool"] for r in rows] == [1, 0, 0, 0]
    assert [r["cause"] for r in rows] == [f"{axis}_psi"] * 2 + ["pool_floor"] * 2
