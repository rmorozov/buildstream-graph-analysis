"""UX-1454: tokens in the vault + in proxies + held = ceiling - 1, always.
`Broker.note_done` wrote back whatever it drained, so a client that
returned more than it was granted grew the pool for the rest of the run,
and nothing said so. The broker now returns only what it granted and
logs the rest as `surplus`; `PoolController` names any vault reading
above the pool it tracks. A seeded random walk drives grant, client
take/return, crash and done against real FIFOs and checks the sum.
"""

import json
import os
import random

import pytest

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
def test_a_random_walk_keeps_the_sum_at_the_ceiling(tmp_path, seed):
    """Client takes and honest returns, crashes, minted returns, ticks, done:
    vault + proxies + held == ceiling - 1 plus what running elements minted,
    after every step; at the end every token is home and none minted."""
    rng = random.Random(seed)
    elements = ("a.bst", "b.bst", "c.bst")
    broker, vault, proxies, ledger = _broker(tmp_path, elements)
    held = dict.fromkeys(elements, 0)
    minted = dict.fromkeys(elements, 0)
    running = set()
    for _ in range(400):
        element = rng.choice(elements)
        step = rng.random()
        if element not in running and step < 0.3:
            broker.note_running(element)
            running.add(element)
        elif element in running and step < 0.55 and pool._readable_tokens(proxies[element]):
            os.read(proxies[element], 1)
            held[element] += 1
        elif element in running and step < 0.75 and held[element]:
            os.write(proxies[element], b"+")
            held[element] -= 1
        elif element in running and step < 0.8:
            os.write(proxies[element], b"+")  # a buggy client mints one
            minted[element] += 1
        elif element in running and step < 0.9:
            broker.note_done(element)  # whatever it still held dies with the sandbox
            running.discard(element)
            held[element] = minted[element] = 0
        broker.tick()
        in_proxies = sum(pool._readable_tokens(fd) for fd in proxies.values())
        total = pool._readable_tokens(vault) + in_proxies + sum(held.values())
        assert total == CEILING - 1 + sum(minted.values())
    for element in list(running):
        broker.note_done(element)
    assert pool._readable_tokens(vault) == CEILING - 1, "every token home, none minted"
