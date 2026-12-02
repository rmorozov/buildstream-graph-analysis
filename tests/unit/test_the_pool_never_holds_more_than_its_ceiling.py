"""UX-1454: tokens in the vault + in proxies + held = ceiling - 1, always.
`Broker.note_done` wrote back whatever it drained, so a client that
returned more than it was granted grew the pool for the rest of the run,
and nothing said so. The broker now returns only what it granted and
logs the rest as `surplus`; `PoolController` names any vault reading
above the pool it tracks. UX-1510: a seeded walk of every actor on its
own thread under faults (`tests/jobserver_harness.py`) checks the sum.
"""

import ast
import json
import os
import pathlib

import pytest

from tests import jobserver_harness
from tools.jobserver import pool

CEILING = 6


def _broker(tmp_path, elements=("a.bst", "b.bst", "c.bst")):
    path, vault, _ = pool.open_jobserver(CEILING, str(tmp_path))
    proxies = pool.create_jobserver_proxies(str(tmp_path / "px"), dict.fromkeys(elements, "make"))
    ledger = tmp_path / "ledger.jsonl"
    broker = pool.Broker(vault, proxies, {e: i for i, e in enumerate(elements)}, ledger_path=str(ledger))
    return broker, vault, proxies, ledger


def _rows(ledger, event):
    if not ledger.exists():
        return []
    return [row for row in map(json.loads, ledger.read_text().splitlines()) if row.get("event") == event]


class TestASurplusReturnIsNotMinted:
    def test_three_extra_tokens_from_a_client_stay_out_of_the_vault(self, tmp_path):
        broker, vault, proxies, ledger = _broker(tmp_path, ("a.bst",))
        broker.note_running("a.bst")
        broker.tick()
        assert broker.granted["a.bst"] == CEILING - 1
        os.write(proxies["a.bst"], b"+++")
        broker.note_done("a.bst")
        assert pool._readable_tokens(vault) == CEILING - 1
        assert [row["tokens"] for row in _rows(ledger, "surplus")] == [3]
        assert broker.surplus == 3

    def test_an_honest_return_writes_back_every_token_and_logs_no_surplus(self, tmp_path):
        broker, vault, proxies, ledger = _broker(tmp_path, ("a.bst",))
        broker.note_running("a.bst")
        broker.tick()
        broker.note_done("a.bst")
        assert pool._readable_tokens(vault) == CEILING - 1
        assert _rows(ledger, "surplus") == []
        assert broker.surplus == 0


class TestThePoolControllerNamesAVaultAboveItsPool:
    def _controller(self, tmp_path):
        path, vault, _ = pool.open_jobserver(CEILING, str(tmp_path))
        ledger = tmp_path / "ledger.jsonl"
        paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")}
        pc = pool.PoolController(vault, CEILING, capacity=CEILING, ledger_path=str(ledger), psi_paths=paths)
        return pc, vault, ledger

    def test_an_inflated_vault_writes_one_surplus_row_per_growth(self, tmp_path):
        pc, vault, ledger = self._controller(tmp_path)
        pc.tick(busy_cores=float(CEILING) - 0.5)  # within band: no move
        assert _rows(ledger, "surplus") == []
        os.write(vault, b"++")
        pc.tick(busy_cores=float(CEILING) - 0.5)
        pc.tick(busy_cores=float(CEILING) - 0.5)
        os.write(vault, b"+")
        pc.tick(busy_cores=float(CEILING) - 0.5)
        assert [row["tokens"] for row in _rows(ledger, "surplus")] == [2, 3]
        assert pc.surplus_max == 3

    def test_tokens_out_with_clients_are_not_surplus(self, tmp_path):
        pc, vault, ledger = self._controller(tmp_path)
        os.read(vault, 3)  # three clients took one each
        pc.tick(busy_cores=float(CEILING) - 0.5)
        os.write(vault, b"+++")  # and gave them back
        pc.tick(busy_cores=float(CEILING) - 0.5)
        assert _rows(ledger, "surplus") == []
        assert pc.surplus_max == 0


@pytest.mark.parametrize("seed", range(20))
def test_a_seeded_walk_of_every_actor_under_faults_conserves_the_pool(tmp_path, monkeypatch, seed):
    """300 seeded steps of the real actors and the client model, faults at their sites, then stop and
    close: the harness checks the invariant after every step and each final row as it lands."""
    harness = jobserver_harness.walk(tmp_path, monkeypatch, seed, steps=300)
    assert harness.judged["quiescent"] > 0 and harness.judged["final"] > 0, "a walk that judged nothing"


#: Sites no actor reaches: the tracer's plan and meminfo readers, and `_nspid` behind the namespace walk
#: the virtual process table stands in for.
_OFF_THE_TOKEN_PATH = {"read_plan_slack", "read_plan_peak_rss", "read_mem_available_bytes", "_nspid"}
_SYSCALLS = ("os.read", "os.write", "open", "fcntl.ioctl")


def _syscall_sites():
    sites = set()

    def visit(node, function):
        for child in ast.iter_child_nodes(node):
            inner = child.name if isinstance(child, ast.FunctionDef) else function
            if isinstance(child, ast.Call) and ast.unparse(child.func) in _SYSCALLS:
                sites.add((inner, child.lineno))
            visit(child, inner)

    visit(ast.parse(pathlib.Path(pool.__file__).read_text()), None)
    return sites


def test_the_walk_reaches_every_syscall_site(tmp_path, monkeypatch):
    sites = _syscall_sites()
    assert {function for function, _line in sites} >= _OFF_THE_TOKEN_PATH
    wanted, reached = {site for site in sites if site[0] not in _OFF_THE_TOKEN_PATH}, set()
    for seed in range(20):
        with monkeypatch.context() as patch:
            reached |= jobserver_harness.walk(tmp_path / str(seed), patch, seed).sites
        if wanted <= reached:
            break
    assert len(wanted) >= 14 and wanted - reached == set()


def test_a_seed_replays_step_for_step(tmp_path, monkeypatch):
    traces = []
    for run in range(2):
        with monkeypatch.context() as patch:
            traces.append(jobserver_harness.walk(tmp_path / str(run), patch, 3).trace)
    assert traces[0] == traces[1]
