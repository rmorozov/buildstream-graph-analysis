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
