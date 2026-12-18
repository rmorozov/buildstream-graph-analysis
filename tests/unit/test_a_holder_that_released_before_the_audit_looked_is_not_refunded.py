"""UX-1451 review: the audit snapshots the outstanding acquires, then
tests liveness; a wrapper that released and exited between the two
was refunded a second time (vault 3 -> 6). Real dash wrapper, real
FIFO; the liveness test is held until the wrapper has exited.
"""

import os
import pathlib
import shutil
import subprocess
import time

import pytest

from tests import jobserver_harness
from tools.jobserver import _io, broker
from tools.jobserver import audit as audit_mod
from tools.jobserver import controller as controller_mod

pytestmark = pytest.mark.skipif(not shutil.which("dash"), reason="this shell is not installed on the host")

REPO = pathlib.Path(__file__).resolve().parents[2]
CEILING = 4  # the vault holds CEILING - 1


def _start_wrapper(tmp_path, fifo, ledger):
    go, started = tmp_path / "go", tmp_path / "started"
    tool = tmp_path / "bin" / "ld.lld"
    tool.parent.mkdir()
    tool.write_text(
        f'#!/bin/sh\ncase "$1" in --help) exit 0 ;; esac\n: > "{started}"\nwhile [ ! -e "{go}" ]; do sleep 0.02; done\n'
    )
    tool.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{tool.parent}{os.pathsep}{os.environ['PATH']}",
        "MAKEFLAGS": f"--jobserver-auth=fifo:{fifo}",
        "BST_TRACE_WRAPPER_CAP": str(CEILING - 1),
        "BST_TRACE_JOBSERVER_LEDGER": str(ledger),
    }
    proc = subprocess.Popen(["dash", str(REPO / "tools/jobserver/client/wrappers/ld.lld")], env=env)
    deadline = time.monotonic() + 10
    while not started.exists():
        assert time.monotonic() < deadline and proc.poll() is None, "the fake tool never started"
        time.sleep(0.02)
    return proc, go


def _release_before_judging(monkeypatch, proc, go, then=lambda: None):
    real = audit_mod._holder_is_gone

    def judged_after_the_exit(*args, **kwargs):
        if proc.poll() is None:
            go.touch()
            proc.wait(timeout=10)
            then()
        return real(*args, **kwargs)

    jobserver_harness.patch_actors(monkeypatch, "_holder_is_gone", judged_after_the_exit)


def _rows(ledger, event):
    return [line for line in ledger.read_text().splitlines() if f'"event":"{event}"' in line]


def _controller(tmp_path, fd, ledger):
    psi = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-memory-psi")}
    controller = controller_mod.PoolController(fd, CEILING, capacity=10**6, ledger_path=str(ledger), psi_paths=psi)
    return controller.audit_leaks


def _broker(tmp_path, fd, ledger):
    return broker.Broker(fd, {}, {}, ledger_path=str(ledger)).tick


@pytest.mark.parametrize("auditor", [_controller, _broker], ids=["controller", "broker"])
def test_a_clean_exit_between_snapshot_and_scan_mints_nothing(tmp_path, monkeypatch, auditor):
    fifo, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    audit = auditor(tmp_path, vault, ledger)
    proc, go = _start_wrapper(tmp_path, fifo, ledger)
    assert _io._readable_tokens(vault) == 0, "the wrapper holds the whole vault"
    _release_before_judging(monkeypatch, proc, go)
    audit()
    assert proc.returncode == 0
    assert len(_rows(ledger, "release")) == 1
    assert _rows(ledger, "leaked") == [], "a holder that paid its debt is refunded again"
    assert _io._readable_tokens(vault) == CEILING - 1


@pytest.mark.parametrize("auditor", [_controller, _broker], ids=["controller", "broker"])
def test_a_key_acquired_again_inside_the_window_waits_for_the_next_audit(tmp_path, monkeypatch, auditor):
    """A reused pid's new acquire was never judged: this audit leaves it, the next pays it once."""
    fifo, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    audit = auditor(tmp_path, vault, ledger)
    proc, go = _start_wrapper(tmp_path, fifo, ledger)
    acquire = _rows(ledger, "acquire")[0]

    def reacquire_one():
        os.read(vault, 1)
        with open(ledger, "a", encoding="utf-8") as handle:
            handle.write(acquire.replace('"tokens":3', '"tokens":1') + "\n")

    _release_before_judging(monkeypatch, proc, go, reacquire_one)
    audit()
    assert _rows(ledger, "leaked") == []
    assert _io._readable_tokens(vault) == CEILING - 2
    audit()
    assert len(_rows(ledger, "leaked")) == 1
    assert _io._readable_tokens(vault) == CEILING - 1
