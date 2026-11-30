"""UX-1455: `Broker.note_done` writes a `leaked` row with `pid: null` for
tokens a sandbox died holding; the next tick's wrapper audit read it
with `int(None)`, raised TypeError, and the broker thread died - every
later grant lost for the rest of the run. Real FIFOs, real ledger.
"""

import os
import time

from tools.jobserver import pool


def _broker(tmp_path):
    path, vault, _ = pool.open_jobserver(4, str(tmp_path))
    proxies = pool.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make", "b.bst": "make"})
    broker = pool.Broker(vault, proxies, {"a.bst": 1, "b.bst": 2}, ledger_path=str(tmp_path / "ledger.jsonl"))
    return broker, vault, proxies


def _die_holding_one(broker, proxies):
    broker.note_running("a.bst")
    broker.tick()
    os.read(proxies["a.bst"], 1)
    broker.note_done("a.bst")


def test_the_tick_after_a_sandbox_exit_leak_still_grants(tmp_path):
    broker, vault, proxies = _broker(tmp_path)
    _die_holding_one(broker, proxies)
    broker.note_running("b.bst")
    broker.tick()
    assert broker.granted["b.bst"] == 3, "the next element gets the whole pool"


def test_the_running_thread_survives_a_sandbox_exit_leak(tmp_path):
    broker, vault, proxies = _broker(tmp_path)
    _die_holding_one(broker, proxies)
    broker.start()
    time.sleep(3 * broker.interval_s)
    alive = broker._thread.is_alive()
    broker.stop()
    assert alive, "the broker thread died on its own ledger row"


def test_a_wrapper_row_with_a_real_pid_is_still_audited(tmp_path):
    """The positive side: skipping `null` must not skip a dead holder."""
    broker, vault, proxies = _broker(tmp_path)
    _die_holding_one(broker, proxies)
    broker.note_running("b.bst")
    broker.tick()
    os.read(proxies["b.bst"], 2)
    child = os.fork()
    if child == 0:
        os._exit(0)
    os.waitpid(child, 0)
    with open(broker.ledger_path, "a", encoding="utf-8") as ledger:
        ledger.write(f'{{"event":"acquire","tool":"ld.lld","pid":{child},"tokens":2,"t":0}}\n')
    broker.tick({child: "b.bst"})
    assert pool._readable_tokens(proxies["b.bst"]) == 3, "the dead holder's 2 go back to its proxy"
