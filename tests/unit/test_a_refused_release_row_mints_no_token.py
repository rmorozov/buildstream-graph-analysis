"""UX-1460 review: a wrapper whose `release` append is refused (ENOSPC) must
not return the bytes, or the audit refunds the open `acquire` a second time
(FIFO 3 -> 6). Real wrapper, real FIFO; the tool repoints the wrapper's
ledger link at `/dev/full`, so only the rows after it are refused.
"""

import os
import pathlib
import shutil
import subprocess

import pytest

from tools.jobserver import pool
from tools.jobserver.ledger import read_jobserver_ledger

NO_SHELL = "this shell is not installed on the host"
SHELLS = [pytest.param(sh, marks=pytest.mark.skipif(not shutil.which(sh), reason=NO_SHELL)) for sh in ("dash", "bash")]

REPO = pathlib.Path(__file__).resolve().parents[2]
CEILING = 4  # the vault holds CEILING - 1


def _wrapper(tmp_path, shell, fifo, link, *, refuse_after_acquire):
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
    run = [shutil.which(shell), str(REPO / "tools/native_trace/wrappers/ld.lld")]
    return subprocess.run(run, env=env, timeout=30, capture_output=True, text=True)


def _controller(tmp_path, fd, ledger):
    psi = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-memory-psi")}
    return pool.PoolController(fd, CEILING, capacity=10**6, ledger_path=str(ledger), psi_paths=psi)


def _broker(tmp_path, fd, ledger):
    return pool.Broker(fd, {}, {}, ledger_path=str(ledger))


def _final(ledger):
    return [row for row in read_jobserver_ledger(str(ledger)) if row.get("event") == "final"][-1]


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("auditor", [_controller, _broker], ids=["controller", "broker"])
def test_a_refused_release_row_leaves_the_refund_to_the_audit(tmp_path, shell, auditor):
    fifo, vault, _ = pool.open_jobserver(CEILING, str(tmp_path))
    ledger, link = tmp_path / "ledger.jsonl", tmp_path / "ledger-link"
    owner = auditor(tmp_path, vault, ledger)
    link.symlink_to(ledger)
    proc = _wrapper(tmp_path, shell, fifo, link, refuse_after_acquire=True)
    assert [row["event"] for row in read_jobserver_ledger(str(ledger))] == ["acquire"], "only the release was refused"
    owner.stop()
    assert pool._readable_tokens(vault) == CEILING - 1, "returned once: by the audit, never by both"
    assert proc.returncode != 0, "a wrapper that kept its tokens does not report success"
    assert "release" in proc.stderr
    if auditor is _controller:
        final = _final(ledger)
        assert (final["vault"], final["pool"], final["balanced"]) == (CEILING - 1, CEILING - 1, True)
    os.close(vault)


@pytest.mark.parametrize("shell", SHELLS)
def test_a_refused_acquire_row_returns_the_tokens_itself(tmp_path, shell):
    """No `acquire` on the books, nothing for the audit to refund: the wrapper pays them back."""
    fifo, vault, _ = pool.open_jobserver(CEILING, str(tmp_path))
    ledger, link = tmp_path / "ledger.jsonl", tmp_path / "ledger-link"
    owner = _controller(tmp_path, vault, ledger)
    link.symlink_to("/dev/full")
    proc = _wrapper(tmp_path, shell, fifo, link, refuse_after_acquire=False)
    assert proc.returncode == 0, proc.stderr
    owner.stop()
    assert pool._readable_tokens(vault) == CEILING - 1
    assert _final(ledger)["balanced"] is True
    os.close(vault)
