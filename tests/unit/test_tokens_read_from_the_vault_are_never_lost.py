"""UX-1462 review 3: a token a broker reads off the vault is booked the moment it is read, so a read
that fails part-way, or anything later in the tick that raises, never loses it: it is handed out,
or sent home on the next tick or at stop. Real FIFOs; both brokers.
"""

import errno
import json
import os

from tests import jobserver_harness
from tools.jobserver import _io, admission, controller
from tools.jobserver import broker as broker_mod

CEILING = 4  # the vault holds CEILING - 1
_n = _io._readable_tokens


def _eio_from_second_read(monkeypatch, fd):
    real, calls = os.read, []

    def read(target, n):
        if target == fd:
            calls.append(target)
            if len(calls) >= 2:  # UX-1462 review 5: past every try - a single EIO is tried again
                raise OSError(errno.EIO, "refused")
        return real(target, n)

    monkeypatch.setattr(_io.os, "read", read)


def _step(step):
    """The real loop's boundary (`_run_guarded`): an exception ends the step, the loop runs on."""
    try:
        step()
    except Exception as exc:  # the boundary under test catches everything too
        return exc
    return None


def _broker(tmp_path, peak_rss=None):
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    psi = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem"), "broker_owns_audit": True}
    pc = controller.PoolController(vault, CEILING, CEILING, str(ledger), psi)
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make"})
    broker = broker_mod.Broker(vault, proxies, {"a.bst": 0}, str(ledger), {"peak_rss": peak_rss or {}})
    return pc, broker, vault, ledger


def _final(ledger):
    with open(ledger, encoding="utf-8") as handle:
        return [row for row in map(json.loads, filter(str.strip, handle)) if row.get("event") == "final"][-1]


def test_a_vault_read_failing_part_way_loses_nothing(tmp_path, monkeypatch):
    pc, broker, vault, ledger = _broker(tmp_path)
    _eio_from_second_read(monkeypatch, vault)
    assert _step(broker.tick) is None, "a failing read ends the drain, not the tick"
    assert _n(vault) == CEILING - 1, "the one read went home; the two unread never left"
    pc.stop()
    broker.stop()
    assert _final(ledger)["balanced"] is True


def test_a_tick_raising_after_its_read_sends_the_tokens_home(tmp_path, monkeypatch):
    pc, broker, vault, ledger = _broker(tmp_path, peak_rss={"a.bst": 1})
    broker.note_running("a.bst", max_jobs=CEILING)

    def unreadable(*_args):
        raise RuntimeError("meminfo")

    jobserver_harness.patch_actors(monkeypatch, "read_build_memory", unreadable)
    assert isinstance(_step(broker.tick), RuntimeError)
    assert _n(vault) == 0, "read off the vault, then the tick raised"
    monkeypatch.undo()
    pc.stop()
    broker.stop()
    final = _final(ledger)
    assert (final["vault"], final["debt"], final["balanced"]) == (CEILING - 1, 0, True), "sent home at stop"


def _admission(tmp_path):
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    proxies = _io.create_jobserver_proxies(str(tmp_path / "ax"), {"a.bst": "make"})
    requests = tmp_path / "requests.jsonl"
    requests.write_text('{"element": "a.bst", "pid": 7, "t": 0}\n', encoding="utf-8")
    return admission.AdmissionBroker(vault, proxies, {"a.bst": 0}, str(requests)), vault, proxies["a.bst"]


def test_an_admission_read_failing_part_way_loses_nothing(tmp_path, monkeypatch):
    broker, vault, a = _admission(tmp_path)
    _eio_from_second_read(monkeypatch, vault)
    assert _step(broker.tick) is None
    assert (_n(vault), _n(a)) == (CEILING - 2, 1), "the one read admitted a.bst"


def test_an_admission_tick_raising_after_its_read_loses_nothing(tmp_path, monkeypatch):
    broker, vault, a = _admission(tmp_path)

    def unrankable(_element):
        raise RuntimeError("slack")

    monkeypatch.setattr(broker, "slack_for", unrankable)
    assert isinstance(_step(broker.tick), RuntimeError)
    monkeypatch.undo()
    broker.tick()
    assert _n(vault) + _n(a) == CEILING - 1, "admitted, or sent home"


def test_an_admission_stop_sends_its_unsent_tokens_home(tmp_path, monkeypatch):
    broker, vault, a = _admission(tmp_path)
    real = os.write
    jobserver_harness.patch_actors(monkeypatch, "_PUT_WAIT_S", 0.01)
    monkeypatch.setattr(_io.os, "write", lambda fd, data: 0 if fd == vault else real(fd, data))
    broker.tick()
    assert (_n(vault), _n(a), broker.unsent) == (0, 1, CEILING - 2), "the vault refused the two left over"
    monkeypatch.undo()
    broker.stop()
    assert (_n(vault), _n(a), broker.unsent) == (CEILING - 1, 0, 0), "stop sends them home, and the unread grant"
