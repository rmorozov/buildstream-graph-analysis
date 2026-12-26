"""UX-1460 review: a wrapper whose `release` append is refused (ENOSPC) must
not return the bytes, or the audit refunds the open `acquire` a second time
(FIFO 3 -> 6). Real wrapper, real FIFO; the tool repoints the wrapper's
ledger link at `/dev/full`, so only the rows after it are refused. The
residual loss - a `release` row whose bytes never went back - is reported.
UX-1460 review 2: only for an auditor the tracer names (`BST_TRACE_JOBSERVER_AUDITED`);
with none (`--jobserver-pool fixed`, no broker) the wrapper returns the bytes itself.
"""

import json
import os
import pathlib
import shutil
import subprocess
import types

import pytest

from tools import bst_native_build_tracer as tracer
from tools.jobserver import _io
from tools.jobserver import audit as audit_mod
from tools.jobserver import broker as broker_mod
from tools.jobserver import controller as controller_mod
from tools.jobserver.ledger import read_jobserver_ledger
from tools.native_trace import bwrap_shim

NO_SHELL = "this shell is not installed on the host"
SHELLS = [pytest.param(sh, marks=pytest.mark.skipif(not shutil.which(sh), reason=NO_SHELL)) for sh in ("dash", "bash")]

REPO = pathlib.Path(__file__).resolve().parents[2]
CEILING = 4  # the vault holds CEILING - 1
AUDITED_ENV = "BST_TRACE_JOBSERVER_AUDITED"


def _wrapper(tmp_path, shell, fifo, link, *, refuse_after_acquire, audited=True):
    tool = tmp_path / "bin" / "ld.lld"
    tool.parent.mkdir()
    swap = f'ln -sfn /dev/full "{link}"\n' if refuse_after_acquire else ""
    tool.write_text(f'#!/bin/sh\ncase "$1" in --help) exit 0 ;; esac\n{swap}')
    tool.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{tool.parent}{os.pathsep}{os.environ['PATH']}",
        "MAKEFLAGS": f"--jobserver-auth=fifo:{fifo}",
        "BST_TRACE_WRAPPER_CAP": str(CEILING - 1),
        "BST_TRACE_JOBSERVER_LEDGER": str(link),
        "BGA_WRAPPER_ACQUIRE_MS": "2000",
    }
    env.pop(AUDITED_ENV, None)
    if audited:
        env[AUDITED_ENV] = "1"
    run = [shutil.which(shell), str(REPO / "tools/jobserver/client/wrappers/ld.lld")]
    return subprocess.run(run, env=env, timeout=30, capture_output=True, text=True)


def _controller(tmp_path, fd, ledger):
    psi = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-memory-psi")}
    return controller_mod.PoolController(fd, CEILING, capacity=10**6, ledger_path=str(ledger), psi_paths=psi)


def _broker(tmp_path, fd, ledger):
    return broker_mod.Broker(fd, {}, {}, ledger_path=str(ledger))


def _final(ledger):
    return [row for row in read_jobserver_ledger(str(ledger)) if row.get("event") == "final"][-1]


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("auditor", [_controller, _broker], ids=["controller", "broker"])
def test_a_refused_release_row_leaves_the_refund_to_the_audit(tmp_path, shell, auditor):
    fifo, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    ledger, link = tmp_path / "ledger.jsonl", tmp_path / "ledger-link"
    owner = auditor(tmp_path, vault, ledger)
    link.symlink_to(ledger)
    proc = _wrapper(tmp_path, shell, fifo, link, refuse_after_acquire=True)
    assert [row["event"] for row in read_jobserver_ledger(str(ledger))] == ["acquire"], "only the release was refused"
    owner.stop()
    assert _io._readable_tokens(vault) == CEILING - 1, "returned once: by the audit, never by both"
    assert proc.returncode == 0, "UX-3666: a tool that succeeded does not fail for a token the audit refunds"
    assert "release" in proc.stderr
    if auditor is _controller:
        final = _final(ledger)
        assert (final["vault"], final["pool"], final["balanced"]) == (CEILING - 1, CEILING - 1, True)
    os.close(vault)


@pytest.mark.parametrize("shell", SHELLS)
def test_a_refused_acquire_row_returns_the_tokens_itself(tmp_path, shell):
    """No `acquire` on the books, nothing for the audit to refund: the wrapper pays them back."""
    fifo, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    ledger, link = tmp_path / "ledger.jsonl", tmp_path / "ledger-link"
    owner = _controller(tmp_path, vault, ledger)
    link.symlink_to("/dev/full")
    proc = _wrapper(tmp_path, shell, fifo, link, refuse_after_acquire=False)
    assert proc.returncode == 0, proc.stderr
    owner.stop()
    assert _io._readable_tokens(vault) == CEILING - 1
    assert _final(ledger)["balanced"] is True
    os.close(vault)


def _gone_pid():
    proc = subprocess.Popen(["true"])
    proc.wait()
    return proc.pid


@pytest.mark.parametrize("auditor", ["controller", "broker"])
def test_a_release_row_whose_bytes_never_went_back_reads_unbalanced(tmp_path, auditor):
    """The residual: a SIGKILL between the row and the bytes, or a refused byte write. The `release`
    closes the holder, so nothing refunds the three tokens: lost, never minted, and the books say so."""
    _fifo, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    psi = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-memory-psi")}
    psi["broker_owns_audit"] = auditor == "broker"
    pc = controller_mod.PoolController(vault, CEILING, capacity=10**6, ledger_path=str(ledger), psi_paths=psi)
    broker = _broker(tmp_path, vault, ledger) if auditor == "broker" else None
    assert len(os.read(vault, CEILING - 1)) == CEILING - 1, "the wrapper's read"
    pid = _gone_pid()
    with open(ledger, "a", encoding="utf-8") as handle:
        for event in ("acquire", "release"):
            row = {"event": event, "tool": "ld.lld", "pid": pid, "tokens": CEILING - 1, "t": 1.0}
            handle.write(json.dumps(row | {"inv": "", "pidns": "", "element": ""}) + "\n")
    pc.stop()
    if broker is not None:
        broker.stop()
    assert _io._readable_tokens(vault) == 0, "a closed holder is never refunded"
    final = _final(ledger)
    assert (final["vault"], final["pool"], final["outstanding"]) == (0, CEILING - 1, 0)
    assert final["balanced"] is False, "three tokens lost: the final row reports it"
    os.close(vault)


@pytest.mark.parametrize("shell", SHELLS)
def test_with_no_auditor_a_refused_release_row_returns_the_tokens(tmp_path, shell):
    """`--jobserver-pool fixed`, no broker: no controller, no audit - withheld bytes would never come back."""
    fifo, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    ledger, link = tmp_path / "ledger.jsonl", tmp_path / "ledger-link"
    link.symlink_to(ledger)
    proc = _wrapper(tmp_path, shell, fifo, link, refuse_after_acquire=True, audited=False)
    assert _io._readable_tokens(vault) == CEILING - 1, "no auditor: the wrapper pays the tokens back itself"
    assert proc.returncode == 0, proc.stderr
    os.close(vault)


def _owner(mode, broker):
    """`run_traced_build`'s own pair: a controller only under `dynamic`, a broker only with a plan."""
    controller = None
    if mode != "fixed":
        controller = types.SimpleNamespace(broker_owns_audit=mode == "dynamic, broker owns")
    return audit_mod.wrapper_audit_owned(controller, object() if broker else None)


@pytest.mark.parametrize(
    ("mode", "broker", "owned"),
    [
        ("fixed", False, False),
        ("fixed", True, True),
        ("dynamic", False, True),
        ("dynamic, broker owns", False, False),
        ("dynamic, broker owns", True, True),
    ],
)
def test_the_tracer_names_an_auditor_only_when_one_runs(mode, broker, owned):
    assert audit_mod.AUDITED_ENV == AUDITED_ENV
    assert _owner(mode, broker) is owned


@pytest.mark.parametrize("audited", [True, False])
def test_the_sandbox_carries_the_auditor_only_when_named(monkeypatch, audited):
    monkeypatch.delenv(AUDITED_ENV, raising=False)
    if audited:
        monkeypatch.setenv(AUDITED_ENV, "1")
    argv = bwrap_shim._wrapper_mount([], "/wrappers", "/bind")
    carried = any(argv[i : i + 3] == ["--setenv", AUDITED_ENV, "1"] for i in range(len(argv)))
    assert carried is audited


KINDS = {"element_kinds": {"a.bst": "make"}, "element_deps": {"a.bst": []}}


@pytest.mark.parametrize(
    ("config", "expected"),
    [
        ({"jobserver": CEILING, "jobserver_pool": "fixed"}, None),
        ({"jobserver": CEILING}, "1"),
        ({"jobserver": CEILING, **KINDS, "plan_path": "{}"}, "1"),
        ({"jobserver": CEILING, "jobserver_pool": "fixed", **KINDS, "plan_path": "{}"}, "1"),
        ({}, None),
    ],
    ids=["fixed, no broker", "controller audits", "broker", "fixed, broker", "jobserver off"],
)
def test_the_tracers_env_names_an_auditor_only_when_one_runs(tmp_path, monkeypatch, config, expected):
    """UX-1460 review 2, UX-1511: the env `run_traced_build` hands the build, from the pool it starts;
    an inherited `1` is popped wherever no audit runs."""
    monkeypatch.setenv(AUDITED_ENV, "1")
    for name in ("compile_hook", "compile_token", "compile_jsgate", "probe_bwrap_shim"):
        monkeypatch.setattr(tracer, name, lambda _path: None)
    monkeypatch.setattr(tracer, "install_bwrap_shim", lambda _dir: "/usr/bin/bwrap")
    seen = {}

    def popen(cmd, cwd=None, env=None, **_kw):
        seen["env"] = env
        return types.SimpleNamespace(wait=lambda: 0)

    monkeypatch.setattr(tracer.subprocess, "Popen", popen)
    (tmp_path / "proj").mkdir()
    if "plan_path" in config:
        (tmp_path / "plan.json").write_text(config["plan_path"], encoding="utf-8")
        config = config | {"plan_path": str(tmp_path / "plan.json")}
    tracer.run_traced_build(str(tmp_path / "proj"), ["bst", "build", "a.bst"], str(tmp_path / "trace.log"), **config)
    assert seen["env"].get(AUDITED_ENV) == expected
