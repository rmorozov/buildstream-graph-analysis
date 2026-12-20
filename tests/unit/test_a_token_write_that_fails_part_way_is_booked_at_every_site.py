"""UX-1462 review 3: every `_put_tokens` call site through one fixture - the first write on the fd
lands one token, the next raises EIO once. What landed is booked once, the rest is kept and paid
later, and no write error escapes the step. Real FIFOs. The table is every call site in the actor modules,
read off its AST, so a new site needs a row.
"""

import ast
import errno
import inspect
import json
import os
import pathlib
import subprocess
import types

import pytest

from tests import jobserver_harness
from tools.jobserver import _io, admission, controller
from tools.jobserver import broker as broker_mod

CEILING = 4  # the vault holds CEILING - 1
REPO = pathlib.Path(__file__).resolve().parents[2]
ACTOR_FILES = {pathlib.Path(name).name for name in jobserver_harness.ACTOR_FILES}


def _one_then_eio(monkeypatch, target=None):
    """`os.write` on `target` (any fd when None): the first call lands one byte, the second raises EIO."""
    real, calls = os.write, []

    def write(fd, data):
        if target is None or fd == target:
            calls.append(fd)
            if len(calls) == 1:
                return real(fd, bytes(data[:1]))
            if len(calls) == 2:
                raise OSError(errno.EIO, "refused")
        return real(fd, data)

    monkeypatch.setattr(_io.os, "write", write)


def _step(step, *args):
    """The real loop's boundary (`_run_guarded`): an error ends the step, the loop runs on."""
    try:
        step(*args)
    except OSError as exc:
        return exc
    return None


_n = _io._readable_tokens


def _psi(tmp_path, **extra):
    return {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")} | extra


def _gone_pid():
    proc = subprocess.Popen(["true"])
    proc.wait()
    return proc.pid


def _holder(ledger, fd, element=""):
    """A wrapper took every token on `fd` and died without a `release`."""
    assert len(os.read(fd, CEILING - 1)) == CEILING - 1
    row = {"event": "acquire", "tool": "ld.lld", "pid": _gone_pid(), "tokens": CEILING - 1, "t": 1.0}
    with open(ledger, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(row | {"inv": "", "pidns": "", "element": element}) + "\n")


def _final(ledger):
    with open(ledger, encoding="utf-8") as handle:
        return [row for row in map(json.loads, filter(str.strip, handle)) if row.get("event") == "final"][-1]


def _broker(tmp_path, running=True):
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    pc = controller.PoolController(vault, CEILING, CEILING, str(ledger), _psi(tmp_path, broker_owns_audit=True))
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make"})
    broker = broker_mod.Broker(vault, proxies, {"a.bst": 0}, ledger_path=str(ledger))
    if running:
        broker.note_running("a.bst", max_jobs=CEILING)
    return pc, broker, vault, ledger


def _balanced(pc, broker, ledger):
    pc.stop()
    broker.stop()
    final = _final(ledger)
    assert (final["vault"], final["lent"], final["debt"], final["balanced"]) == (CEILING - 1, 0, 0, True)


def seed(tmp_path, monkeypatch):
    _one_then_eio(monkeypatch)
    with pytest.raises(RuntimeError):
        _io.open_jobserver(CEILING, str(tmp_path))
    assert not (tmp_path / "jobserver").exists(), "a vault seeded short is refused, not opened"


def grow(tmp_path, monkeypatch):
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path), seed=1)
    pc = controller.PoolController(vault, CEILING, CEILING, None, _psi(tmp_path, seed=1))
    _one_then_eio(monkeypatch, vault)
    errors = [_step(pc.tick, 0.0) for _ in range(3)]  # streak 2 adds one; the next add is refused
    assert (pc.pool, _n(vault)) == (2, 2), "the pool counts only the token that landed"
    pc.tick(0.0)
    assert (pc.pool, _n(vault)) == (3, 3)
    assert errors == [None] * 3


def own_demand(tmp_path, monkeypatch):
    """UX-2140: own below target, the vault empty two ticks: one in; the next add refused holds, then lands."""
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path), seed=0)
    pc = controller.PoolController(vault, CEILING, CEILING, None, _psi(tmp_path, seed=0, patched=True))
    pc.memory_gate = types.SimpleNamespace(withhold=lambda pool: None, over=lambda pool: False)
    _one_then_eio(monkeypatch, vault)
    errors = [_step(pc.tick, 3.5) for _ in range(2)]
    assert (pc.pool, _n(vault)) == (1, 1)
    os.read(vault, 1)  # a client took it: the vault reads empty
    errors.append(_step(pc.tick, 3.5))
    assert pc.pool == 1, "the pool counts only the token that landed"
    pc.tick(3.5)
    assert (pc.pool, _n(vault)) == (2, 1)
    assert errors == [None] * 3


def controller_audit(tmp_path, monkeypatch):
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    pc = controller.PoolController(vault, CEILING, CEILING, str(ledger), _psi(tmp_path))
    _holder(ledger, vault)
    _one_then_eio(monkeypatch, vault)
    errors = [_step(pc.audit_leaks), _step(pc.audit_leaks)]
    assert _n(vault) == CEILING - 1, "one refunded, the two left owed and refunded next"
    pc.stop()
    assert _final(ledger)["balanced"] is True
    assert errors == [None, None]


def broker_repay(tmp_path, monkeypatch):
    pc, broker, vault, ledger = _broker(tmp_path)
    broker.tick()
    _one_then_eio(monkeypatch, vault)
    errors = [_step(broker.note_done, "a.bst")]
    assert _n(vault) == 1
    errors.append(_step(broker.tick))
    assert _n(vault) == CEILING - 1
    _balanced(pc, broker, ledger)
    assert errors == [None, None]


def broker_audit_running(tmp_path, monkeypatch):
    """H2: the refund into a running element's proxy."""
    pc, broker, vault, ledger = _broker(tmp_path)
    broker.tick()
    proxy = broker.proxy_fds["a.bst"]
    _holder(ledger, proxy, "a.bst")
    _one_then_eio(monkeypatch, proxy)
    errors = [_step(broker.tick)]
    assert _n(proxy) == 1
    errors.append(_step(broker.tick))
    assert (_n(proxy), broker.granted["a.bst"]) == (CEILING - 1, CEILING - 1), "3 in the proxy for 3 lent, never 4"
    _balanced(pc, broker, ledger)
    assert errors == [None, None]


def broker_audit_global(tmp_path, monkeypatch):
    pc, broker, vault, ledger = _broker(tmp_path, running=False)
    _holder(ledger, vault)
    _one_then_eio(monkeypatch, vault)
    errors = [_step(broker.tick), _step(broker.tick)]
    assert _n(vault) == CEILING - 1
    _balanced(pc, broker, ledger)
    assert errors == [None, None]


def broker_grant(tmp_path, monkeypatch):
    """H1: the grant into a proxy, read out of the vault first."""
    pc, broker, vault, ledger = _broker(tmp_path)
    proxy = broker.proxy_fds["a.bst"]
    _one_then_eio(monkeypatch, proxy)
    errors = [_step(broker.tick)]
    assert (_n(vault), _n(proxy), broker.granted["a.bst"]) == (CEILING - 2, 1, 1), "the landed one lent, two home"
    errors.append(_step(broker.tick))
    assert (_n(vault), _n(proxy), broker.granted["a.bst"]) == (0, CEILING - 1, CEILING - 1)
    _balanced(pc, broker, ledger)
    assert errors == [None, None]


def broker_home(tmp_path, monkeypatch):
    """Tokens no running element could take, written back to the vault."""
    pc, broker, vault, ledger = _broker(tmp_path, running=False)
    _one_then_eio(monkeypatch, vault)
    errors = [_step(broker.tick)]
    assert _n(vault) == 1
    errors.append(_step(broker.tick))
    assert _n(vault) == CEILING - 1, "the two the vault refused are kept and sent home next tick"
    _balanced(pc, broker, ledger)
    assert errors == [None, None]


def _admission(tmp_path, *elements):
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    proxies = _io.create_jobserver_proxies(str(tmp_path / "ax"), {"a.bst": "make", "b.bst": "make"})
    requests = tmp_path / "requests.jsonl"
    rows = [{"element": element, "pid": 7 + i, "t": i} for i, element in enumerate(elements)]
    requests.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    broker = admission.AdmissionBroker(vault, proxies, {"a.bst": 0, "b.bst": 1}, str(requests))
    return broker, vault, proxies["a.bst"], proxies["b.bst"]


def admission_grant(tmp_path, monkeypatch):
    broker, vault, a, b = _admission(tmp_path, "a.bst", "b.bst")
    _one_then_eio(monkeypatch)  # a's token lands, b's write is refused
    errors = [_step(broker.tick)]
    assert (_n(vault), _n(a), _n(b)) == (CEILING - 2, 1, 0), "b's token went home, b still waits"
    errors.append(_step(broker.tick))
    assert (_n(vault), _n(a), _n(b)) == (CEILING - 3, 1, 1)
    assert errors == [None, None]


def admission_home(tmp_path, monkeypatch):
    broker, vault, a, _b = _admission(tmp_path, "a.bst")
    _one_then_eio(monkeypatch, vault)
    errors = [_step(broker.tick)]
    assert (_n(vault), _n(a)) == (1, 1)
    errors.append(_step(broker.tick))
    assert (_n(vault), _n(a)) == (CEILING - 2, 1), "the one the vault refused goes home next tick"
    assert errors == [None, None]


#: One row per `_put_tokens` call in the actor modules: (the function holding it, its fd argument) -> its scenarios.
SITES = [
    (("open_jobserver", "fd"), [seed]),
    (("PoolController._handle_underload", "self.fd"), [grow]),
    (("PoolController._own_demand", "self.fd"), [own_demand]),
    (("PoolController.audit_leaks", "self.fd"), [controller_audit]),
    (("Broker._repay", "self.global_fd"), [broker_repay]),
    (("Broker._audit_wrapper_leaks", "self.proxy_fds[element]"), [broker_audit_running]),
    (("Broker._audit_wrapper_leaks", "self.global_fd"), [broker_audit_global]),
    (("Broker.tick", "self.proxy_fds[element]"), [broker_grant]),
    (("_send_home", "owner.global_fd"), [broker_home, admission_home]),
    (("AdmissionBroker.tick", "fd"), [admission_grant]),
]


@pytest.mark.parametrize(
    "scenario",
    [scenario for _site, scenarios in SITES for scenario in scenarios],
    ids=lambda scenario: scenario.__name__,
)
def test_a_write_landing_one_then_eio_is_booked(tmp_path, monkeypatch, scenario):
    scenario(tmp_path, monkeypatch)


def _references(tree):
    """Each `_put_tokens` call as `(scope, fd)`, and each other reference to it as `(scope, line)`."""
    calls, strays = [], []

    def visit(node, scope):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.ClassDef, ast.FunctionDef)):
                visit(child, f"{scope}.{child.name}" if scope else child.name)
                continue
            if isinstance(child, ast.Call) and ast.unparse(child.func) == "_put_tokens":
                calls.append((scope, ast.unparse(child.args[0])))
                for part in [*child.args, *child.keywords]:
                    visit(part, scope)
                continue
            named = getattr(child, "id", None) or (isinstance(child, ast.Attribute) and child.attr)
            if named == "_put_tokens":
                strays.append((scope, child.lineno))
            visit(child, scope)

    visit(tree, "")
    return calls, strays


def test_the_table_is_every_call_site():
    """Counted, not deduplicated: a second call in one function needs a row of its own."""
    calls = [
        site for module in jobserver_harness.ACTORS for site in _references(ast.parse(inspect.getsource(module)))[0]
    ]
    assert sorted(calls) == sorted(site for site, _scenarios in SITES)


def test_the_helper_is_only_ever_called_directly():
    """An alias, or a reference from another module, would be a call site the table never sees."""
    strays = []
    for path in sorted(REPO.joinpath("tools").rglob("*.py")):
        calls, other = _references(ast.parse(path.read_text(encoding="utf-8")))
        strays += [(path.name, *where) for where in other]
        strays += [(path.name, *site) for site in calls if path.name not in ACTOR_FILES]
    assert strays == []


def test_tokens_the_vault_never_takes_back_read_unbalanced(tmp_path, monkeypatch):
    pc, broker, vault, ledger = _broker(tmp_path, running=False)
    real = os.write
    monkeypatch.setattr(_io.os, "write", lambda fd, data: _refuse() if fd == vault else real(fd, data))
    broker.tick()
    pc.stop()
    broker.stop()
    final = _final(ledger)
    assert (final["vault"], final["debt"], final["balanced"]) == (0, CEILING - 1, False), "held by the broker, owed"


def _refuse():
    raise OSError(errno.EIO, "refused")


def test_a_put_is_not_a_count(tmp_path, monkeypatch):
    """`if not _put_tokens(...)` read a count; the result refuses to be read as one."""
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    _one_then_eio(monkeypatch, vault)
    put = _io._put_tokens(vault, 1)
    with pytest.raises(TypeError):
        bool(put)
