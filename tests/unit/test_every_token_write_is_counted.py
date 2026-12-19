"""UX-1457: every token the pool writes lands once or is counted as not
landed - a short write, EAGAIN and EINTR each resume where the last
write stopped. Real FIFOs; `_Stingy` scripts the kernel's three answers.
"""

import ast
import errno
import json
import os
import pathlib
import subprocess

import pytest

from tests import jobserver_harness
from tools.jobserver import _io, admission
from tools.jobserver import broker as broker_mod
from tools.jobserver import controller as controller_mod

_POOL_SOURCE = pathlib.Path(_io.__file__)


class _Stingy:
    """`os.write` for the watched fds: EAGAIN, then EINTR, then half the bytes asked, in turn."""

    def __init__(self, monkeypatch, *fds):
        self.fds = set(fds)
        self.calls = 0
        self.real = os.write
        monkeypatch.setattr(os, "write", self)

    def __call__(self, fd, data):
        if fd not in self.fds:
            return self.real(fd, data)
        self.calls += 1
        if self.calls % 3 == 1:
            raise BlockingIOError(errno.EAGAIN, "scripted EAGAIN")
        if self.calls % 3 == 2:
            raise InterruptedError(errno.EINTR, "scripted EINTR")
        return self.real(fd, bytes(data[: (len(data) + 1) // 2]))


def _readable(fd):
    return _io._readable_tokens(fd)


def _dead_pid():
    child = subprocess.Popen(["true"])
    child.wait()
    return child.pid


def _acquire(ledger, pid, tokens):
    with open(ledger, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"event": "acquire", "tool": "ld.lld", "pid": pid, "tokens": tokens, "t": 0}) + "\n")


def test_no_bare_os_write_outside_the_helper():
    owners = []
    for func in (
        node
        for module in jobserver_harness.ACTORS
        for node in ast.walk(ast.parse(pathlib.Path(module.__file__).read_text(encoding="utf-8")))
    ):
        if isinstance(func, ast.FunctionDef):
            for node in ast.walk(func):
                target = node.func if isinstance(node, ast.Call) else None
                receiver = target.value if isinstance(target, ast.Attribute) and target.attr == "write" else None
                if isinstance(receiver, ast.Name) and receiver.id == "os":
                    owners.append(func.name)
    # UX-2221: `_post` writes a withdraw ticket, never a token
    assert owners == ["_put_tokens", "_post"], f"os.write outside _put_tokens: {owners}"


#: UX-1462 review 3: each module that writes a `+` token, and the one function allowed to.
TOKEN_HELPERS = {
    "tools/jobserver/_io.py": "_put_tokens",
    "tools/native_trace/bwrap_shim.py": "_return_token",
    "tools/jobserver/bst_scheduler.py": "_put",  # UX-2213: runs in bst's interpreter, imports no sibling
}


def _token_writes(path):
    """`(function, line)` for each `os.write` whose arguments hold a `+` byte literal."""
    found = []
    for func in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not isinstance(func, ast.FunctionDef):
            continue
        for node in ast.walk(func):
            if not (isinstance(node, ast.Call) and ast.unparse(node.func) == "os.write"):
                continue
            literals = [arg for arg in ast.walk(node) if isinstance(arg, ast.Constant) and isinstance(arg.value, bytes)]
            if any(b"+" in literal.value for literal in literals):
                found.append((func.name, node.lineno))
    return found


def test_no_token_is_written_outside_its_modules_helper():
    """The shim is copied standalone and cannot import `_put_tokens`: its own helper keeps the contract."""
    root = _POOL_SOURCE.parents[2]
    strays = [
        (str(path.relative_to(root)), func, line)
        for path in sorted((root / "tools").rglob("*.py"))
        for func, line in _token_writes(path)
        if TOKEN_HELPERS.get(str(path.relative_to(root))) != func
    ]
    assert strays == [], f"a `+` written outside its module's token helper: {strays}"
    for module, helper in TOKEN_HELPERS.items():
        assert f"def {helper}(" in (root / module).read_text(encoding="utf-8"), f"{module} lost {helper}"


@pytest.mark.parametrize("n", [1, 2, 7])
def test_the_helper_lands_every_token_once(tmp_path, monkeypatch, n):
    path, vault, _ = _io.open_jobserver(1, str(tmp_path))
    os.set_blocking(vault, False)
    _Stingy(monkeypatch, vault)
    assert _io._put_tokens(vault, n).landed == n
    assert _readable(vault) == n, "a resumed write lost or repeated a token"


def test_a_full_fifo_returns_the_count_that_landed(tmp_path, monkeypatch):
    """The real kernel: one free page takes 4,096 of 5,000 tokens, then EAGAIN."""
    jobserver_harness.patch_actors(monkeypatch, "_PUT_WAIT_S", 0.05)
    read_end, write_end = os.pipe()
    os.set_blocking(write_end, False)
    room = jobserver_harness.pipe_room(write_end)
    os.write(write_end, b"x" * (room - 4096))
    assert _io._put_tokens(write_end, 5000).landed == 4096
    assert _readable(read_end) == room
    os.close(read_end)
    os.close(write_end)


def test_the_seed_lands_whole(tmp_path, monkeypatch):
    real = os.write
    monkeypatch.setattr(os, "write", lambda fd, data: real(fd, bytes(data[:1])))
    path, vault, seeded = _io.open_jobserver(5, str(tmp_path))
    assert (seeded, _readable(vault)) == (4, 4)


def test_the_controller_counts_the_token_it_adds(tmp_path, monkeypatch):
    path, vault, _ = _io.open_jobserver(4, str(tmp_path), seed=1)
    controller = controller_mod.PoolController(vault, 4, capacity=8, psi_paths={"seed": 1})
    _Stingy(monkeypatch, vault)
    controller.tick(busy_cores=0.0, psi_some10=0.0, psi_mem10=0.0)
    row = controller.tick(busy_cores=0.0, psi_some10=0.0, psi_mem10=0.0)
    assert row["action"] == "add"
    assert (controller.pool, _readable(vault)) == (2, 2)


def test_the_controller_audit_refills_every_token(tmp_path, monkeypatch):
    path, vault, _ = _io.open_jobserver(4, str(tmp_path))
    ledger = str(tmp_path / "ledger.jsonl")
    controller = controller_mod.PoolController(vault, 4, ledger_path=ledger)
    os.read(vault, 3)
    _acquire(ledger, _dead_pid(), 3)
    _Stingy(monkeypatch, vault)
    rows = controller.audit_leaks()
    assert [row["tokens"] for row in rows] == [3]
    assert _readable(vault) == 3


def _broker(tmp_path, width=4):
    path, vault, _ = _io.open_jobserver(width, str(tmp_path))
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make", "b.bst": "make"})
    broker = broker_mod.Broker(vault, proxies, {"a.bst": 1, "b.bst": 2}, ledger_path=str(tmp_path / "ledger.jsonl"))
    return broker, vault, proxies


def test_a_grant_counts_what_landed_in_the_proxy(tmp_path, monkeypatch):
    broker, vault, proxies = _broker(tmp_path)
    broker.note_running("a.bst")
    _Stingy(monkeypatch, vault, proxies["a.bst"])
    broker.tick()
    assert (broker.granted["a.bst"], _readable(proxies["a.bst"]), _readable(vault)) == (3, 3, 0)


def test_a_grant_the_proxy_cannot_hold_goes_back_to_the_vault(tmp_path, monkeypatch):
    """The real kernel: a proxy with one free page takes 4,096 of an 8,000-token grant."""
    jobserver_harness.patch_actors(monkeypatch, "_PUT_WAIT_S", 0.05)
    broker, vault, proxies = _broker(tmp_path, width=8001)
    room = jobserver_harness.pipe_room(proxies["a.bst"])
    os.write(proxies["a.bst"], b"x" * (room - 4096))
    broker.note_running("a.bst")
    broker.tick()
    assert broker.granted["a.bst"] == 4096, "granted counts only what the proxy took"
    assert _readable(vault) + broker.granted["a.bst"] == 8000, "the pool conserves its tokens"


def test_a_done_sandbox_returns_every_token(tmp_path, monkeypatch):
    broker, vault, proxies = _broker(tmp_path)
    broker.note_running("a.bst")
    broker.tick()
    os.read(proxies["a.bst"], 1)
    _Stingy(monkeypatch, vault)
    broker.note_done("a.bst")
    assert (_readable(vault), broker.granted["a.bst"], broker.tokens_refilled) == (3, 0, 1)


@pytest.mark.parametrize("running", [True, False])
def test_the_broker_audit_refills_every_token(tmp_path, monkeypatch, running):
    broker, vault, proxies = _broker(tmp_path)
    dead = _dead_pid()
    if running:
        broker.note_running("a.bst")
    os.read(vault, 3)
    _acquire(broker.ledger_path, dead, 3)
    target = proxies["a.bst"] if running else vault
    _Stingy(monkeypatch, target)
    broker._audit_wrapper_leaks({dead: "a.bst"})
    assert (_readable(target), broker.tokens_refilled) == (3, 3)


def test_an_admission_grant_counts_what_landed(tmp_path, monkeypatch):
    path, vault, _ = _io.open_jobserver(4, str(tmp_path))
    proxies = _io.create_jobserver_proxies(str(tmp_path / "ax"), {"a.bst": "make"})
    requests = tmp_path / "requests.jsonl"
    requests.write_text('{"element":"a.bst","pid":7,"t":1}\n', encoding="utf-8")
    broker = admission.AdmissionBroker(vault, proxies, {"a.bst": 1}, str(requests))
    _Stingy(monkeypatch, vault, proxies["a.bst"])
    broker.tick()
    assert (broker.grants, _readable(proxies["a.bst"]), _readable(vault)) == (1, 1, 2)


def _rows(path):
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _one_free_page():
    """A pipe whose write end has one free page."""
    read_end, write_end = os.pipe()
    os.write(write_end, b"x" * (jobserver_harness.pipe_room(write_end) - 4096))
    os.set_blocking(write_end, False)
    return read_end, write_end


def _refill_path(tmp_path, path_name, full):
    ledger = str(tmp_path / "ledger.jsonl")
    if path_name == "controller":
        owner = controller_mod.PoolController(full, 2, ledger_path=ledger)
        return owner, owner.audit_leaks
    path, vault, _ = _io.open_jobserver(2, str(tmp_path))
    proxies = {"a.bst": full} if path_name == "broker to the proxy" else {}
    owner = broker_mod.Broker(full if path_name == "broker to the vault" else vault, proxies, {}, ledger_path=ledger)
    open(ledger, "w", encoding="utf-8").close()
    owner.note_running("a.bst")
    return owner, lambda: owner._audit_wrapper_leaks(owner.pid_to_element)


@pytest.mark.parametrize("path_name", ["controller", "broker to the vault", "broker to the proxy"])
def test_a_partial_refill_owes_the_rest(tmp_path, monkeypatch, path_name):
    """10,000 owed into one free page: 4,096 land, the 5,904 left stay owed and land next audit."""
    jobserver_harness.patch_actors(monkeypatch, "_PUT_WAIT_S", 0.05)
    read_end, full = _one_free_page()
    owner, audit = _refill_path(tmp_path, path_name, full)
    dead = _dead_pid()
    if isinstance(owner, broker_mod.Broker):
        owner.pid_to_element = {dead: "a.bst"}
    _acquire(owner.ledger_path, dead, 10_000)
    audit()
    os.read(read_end, 65536)
    audit()
    audit()
    leaked = [row for row in _rows(owner.ledger_path) if row.get("event") == "leaked"]
    assert [(row["tokens"], row.get("shortfall")) for row in leaked] == [(4096, 5904), (5904, None)]
    assert _readable(read_end) == 5904, "10,000 landed in all, once each"


def _refusing(monkeypatch, fd):
    real = os.write

    def refuse(target, data):
        if target == fd:
            raise BlockingIOError(errno.EAGAIN, "scripted full vault")
        return real(target, data)

    monkeypatch.setattr(os, "write", refuse)
    jobserver_harness.patch_actors(monkeypatch, "_PUT_WAIT_S", 0.01)


def test_a_remainder_the_vault_refuses_is_a_row(tmp_path, monkeypatch):
    broker, vault, proxies = _broker(tmp_path)
    _refusing(monkeypatch, vault)
    broker.tick()
    assert [row["tokens"] for row in _rows(broker.ledger_path) if row.get("event") == "shortfall"] == [3]


def test_an_admission_remainder_the_vault_refuses_is_a_row(tmp_path, monkeypatch):
    path, vault, _ = _io.open_jobserver(4, str(tmp_path))
    requests = tmp_path / "requests.jsonl"
    requests.write_text('{"element":"unproxied.bst","pid":7,"t":1}\n', encoding="utf-8")
    ledger = tmp_path / "ledger.jsonl"
    broker = admission.AdmissionBroker(vault, {}, {}, str(requests), str(ledger))
    _refusing(monkeypatch, vault)
    broker.tick()
    assert [row["tokens"] for row in _rows(ledger) if row.get("event") == "shortfall"] == [3]


def test_a_full_fifo_is_waited_on_not_spun(monkeypatch):
    """Counted, not timed: a FIFO full for the whole wait takes two write attempts, not thousands."""
    jobserver_harness.patch_actors(monkeypatch, "_PUT_WAIT_S", 0.2)
    read_end, full = _one_free_page()
    os.write(full, b"x" * 4096)
    real = os.write
    attempts = []

    def counted(fd, data):
        if fd == full:  # another test's leftover thread writes its own fds meanwhile
            attempts.append(fd)
        return real(fd, data)

    monkeypatch.setattr(os, "write", counted)
    assert _io._put_tokens(full, 10).landed == 0
    assert len(attempts) <= 3, f"{len(attempts)} write attempts on a full FIFO"


def test_the_controller_counts_no_add_a_full_vault_refused(monkeypatch):
    jobserver_harness.patch_actors(monkeypatch, "_PUT_WAIT_S", 0.01)
    read_end, full = _one_free_page()
    os.write(full, b"x" * 4096)
    controller = controller_mod.PoolController(full, 4, capacity=8, psi_paths={"seed": 1})
    controller.tick(busy_cores=0.0, psi_some10=0.0, psi_mem10=0.0)
    row = controller.tick(busy_cores=0.0, psi_some10=0.0, psi_mem10=0.0)
    assert (row["action"], controller.pool, _readable(read_end)) == ("hold", 1, jobserver_harness.pipe_room(full))
