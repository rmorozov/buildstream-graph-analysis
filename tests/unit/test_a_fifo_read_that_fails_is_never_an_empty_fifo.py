"""UX-1462 review 5: a pool FIFO read that fails is not an empty FIFO. A failing read is tried again; one
that keeps failing at stop leaves the books unknown - the FIFO cannot be inspected - never counted as
holding nothing. Admission's proxies at stop, the vault a tick drains, the vault the final rows count.
Real FIFOs, the production objects `run_traced_build` builds.
"""

import contextlib
import errno
import json
import os

import pytest

from tools.jobserver import _io
from tools.jobserver import admission as admission_mod
from tools.jobserver import broker as broker_mod
from tools.jobserver import controller as controller_mod
from tools.jobserver import shutdown as shutdown_mod

CEILING = 4  # the vault holds CEILING - 1


@pytest.fixture
def opened():
    fds: list = []
    yield fds
    for fd in fds:
        with contextlib.suppress(OSError):
            os.close(fd)


def _finals(ledger):
    with open(ledger, encoding="utf-8") as handle:
        return [row for row in map(json.loads, filter(str.strip, handle)) if row.get("event") == "final"]


def _production(tmp_path, opened, elements=("a.bst",), controller=True):
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    proxies = _io.create_jobserver_proxies(str(tmp_path / "ax"), dict.fromkeys(elements, "make"))
    opened += [vault, *proxies.values()]
    ledger = tmp_path / "ledger.jsonl"
    psi = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem"), "broker_owns_audit": True}
    pc = controller_mod.PoolController(vault, CEILING, CEILING, str(ledger), psi) if controller else None
    broker = broker_mod.Broker(vault, {}, {}, ledger_path=str(ledger))
    requests = tmp_path / "requests.jsonl"
    rows = [json.dumps({"element": element, "pid": 7 + i, "t": i}) for i, element in enumerate(elements)]
    requests.write_text("\n".join(rows) + "\n", encoding="utf-8")
    admission = admission_mod.AdmissionBroker(vault, proxies, {}, str(requests), str(ledger))
    return shutdown_mod.PoolShutdown(pc, broker, admission), admission, vault, proxies, ledger


def _failing(monkeypatch, name, fd, times):
    """`os.<name>` on `fd` raises EIO `times` times (every time when `None`), then works."""
    real, calls = getattr(os, name), []

    def call(target, *args):
        if target == fd and (times is None or len(calls) < times):
            calls.append(target)
            raise OSError(errno.EIO, "refused")
        return real(target, *args)

    monkeypatch.setattr(_io.os, name, call)


@pytest.mark.parametrize("io", ["read refused", "read once", "write refused"])
def test_an_unread_admission_grant_is_read_home_owed_or_unknown(tmp_path, monkeypatch, opened, io):
    shutdown, admission, vault, proxies, ledger = _production(tmp_path, opened)
    admission.tick()
    assert _io._readable_tokens(proxies["a.bst"]) == 1, "granted, no shim read it"
    if io == "write refused":
        _failing(monkeypatch, "write", vault, None)
    else:
        _failing(monkeypatch, "read", proxies["a.bst"], None if io == "read refused" else 1)
    shutdown.stop()
    final = _finals(ledger)[-1]
    books = (final["vault"], final["debt"], final["balanced"], final["unknown"])
    assert (
        books
        == {
            "read refused": (None, None, None, _io._UNCOUNTED),  # the proxy cannot be inspected
            "read once": (CEILING - 1, 0, True, None),  # tried again: home
            "write refused": (CEILING - 2, 1, False, None),  # read, refused home: owed
        }[io]
    )
    if io == "read refused":
        assert [row["unknown"] for row in _finals(ledger)] == [_io._UNCOUNTED] * 2, "every later row"


def test_a_tick_tries_a_failing_vault_read_again(tmp_path, monkeypatch, opened):
    """Two requests, three tokens: one EIO mid-drain is not the vault running dry."""
    _shutdown, admission, vault, proxies, _ledger = _production(tmp_path, opened, ("a.bst", "b.bst"))
    real, calls = os.read, []

    def second_read_fails_once(fd, n):
        if fd == vault:
            calls.append(fd)
            if len(calls) == 2:
                raise OSError(errno.EIO, "refused")
        return real(fd, n)

    monkeypatch.setattr(_io.os, "read", second_read_fails_once)
    admission.tick()
    monkeypatch.undo()
    held = [_io._readable_tokens(fd) for fd in (vault, proxies["a.bst"], proxies["b.bst"])]
    assert held == [CEILING - 3, 1, 1], "both admitted"


@pytest.mark.parametrize("controller", [True, False], ids=["dynamic", "fixed"])
def test_a_vault_the_final_rows_cannot_count_is_unknown(tmp_path, monkeypatch, opened, controller):
    shutdown, _admission, vault, _proxies, ledger = _production(tmp_path, opened, controller=controller)
    real = _io.fcntl.ioctl

    def ioctl(fd, request, *args):
        if fd == vault and request == _io.termios.FIONREAD:
            raise OSError(errno.EIO, "refused")
        return real(fd, request, *args)

    monkeypatch.setattr(_io.fcntl, "ioctl", ioctl)
    shutdown.stop()
    finals = _finals(ledger)
    sources = ["controller", "broker"][not controller :]
    assert [(row["source"], row["vault"], row["balanced"]) for row in finals] == [(s, None, None) for s in sources]
    assert [row["unknown"] for row in finals] == [_io._UNCOUNTED] * len(sources)


def _uncountable(monkeypatch):
    """FIONREAD raises EIO on each fd the returned set holds."""
    real, failing = _io.fcntl.ioctl, set()

    def ioctl(fd, request, *args):
        if fd in failing and request == _io.termios.FIONREAD:
            raise OSError(errno.EIO, "refused")
        return real(fd, request, *args)

    monkeypatch.setattr(_io.fcntl, "ioctl", ioctl)
    return failing


@pytest.mark.parametrize("held", [CEILING - 1, 0], ids=["full", "empty"])
def test_a_tick_whose_vault_cannot_be_counted_adds_no_time_and_names_no_surplus(tmp_path, monkeypatch, opened, held):
    """UX-1494: the tick samplers read `_count_tokens`: an interval whose start or end was uncounted adds no
    `vault_empty_s`, idle or `sampled_s`, and an uncounted vault names no surplus."""
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    opened.append(vault)
    ledger = tmp_path / "ledger.jsonl"
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")}
    pc = controller_mod.PoolController(vault, CEILING, CEILING, str(ledger), paths)
    clock = iter(range(10))
    pc.clock = lambda: next(clock)
    os.read(vault, CEILING - 1 - held)  # lent out: the vault holds `held`
    failing, band = _uncountable(monkeypatch), CEILING - 0.5  # in band: the controller never moves
    pc.tick(busy_cores=band)
    failing.add(vault)
    pc.tick(busy_cores=band)  # uncounted
    failing.clear()
    pc.tick(busy_cores=band)
    assert (pc.sampled_s, pc.vault_empty_s, pc.idle_token_s, pc.surplus_max) == (0, 0, 0, 0)
    pc.tick(busy_cores=band)  # both ends counted: the sampler still runs
    assert (pc.sampled_s, pc.vault_empty_s, pc.idle_token_s) == (1, 1 if held == 0 else 0, held)
    with open(ledger, encoding="utf-8") as handle:
        assert [row for row in map(json.loads, filter(str.strip, handle)) if row.get("event") == "surplus"] == []


def test_a_broker_tick_whose_proxy_cannot_be_counted_adds_no_empty_time(tmp_path, monkeypatch, opened):
    """UX-1494: `_sample_proxies` reads `_count_tokens`: an interval whose start or end was uncounted adds no
    `proxy_empty_s`, though the proxy is empty at all four ticks."""
    _, vault, seeded = _io.open_jobserver(2, str(tmp_path))
    os.read(vault, seeded)  # nothing to grant: the proxy stays empty
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make"})
    opened += [vault, *proxies.values()]
    broker = broker_mod.Broker(vault, proxies, {"a.bst": 0}, ledger_path=str(tmp_path / "ledger.jsonl"))
    clock = iter(range(10))
    broker.clock = lambda: next(clock)
    broker.note_running("a.bst", 4)
    failing = _uncountable(monkeypatch)
    broker.tick()
    failing.add(proxies["a.bst"])
    broker.tick()  # uncounted
    failing.clear()
    broker.tick()
    assert broker.proxy_empty_s == {"a.bst": 0}
    broker.tick()  # both ends counted: the sampler still runs
    assert broker.proxy_empty_s == {"a.bst": 1}


def test_a_fifo_that_cannot_be_counted_raises_and_is_never_read_empty(tmp_path, monkeypatch, opened):
    """UX-1494: `_readable_tokens`, the tests' probe, raises where FIONREAD fails - never 0 for unknown."""
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    opened.append(vault)
    _uncountable(monkeypatch).add(vault)
    with pytest.raises(OSError, match="refused"):
        _io._readable_tokens(vault)
    assert _io._count_tokens(vault) is None
