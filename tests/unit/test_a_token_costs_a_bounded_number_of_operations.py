"""UX-1485: a token costs a bounded number of operations. Counted, not timed:
`read(2)` calls on the pool's descriptors in `_drain_vault` and `note_done`
(drain of 0, 1, 4 and 64 tokens), and helper processes a wrapped tool starts
(counting shims first on PATH) with 0, 1, 4 and 16 tokens held.
"""

import os
import pathlib
import shutil
import subprocess

import pytest

from tools.jobserver import _io, admission
from tools.jobserver import broker as broker_mod

REPO = pathlib.Path(__file__).resolve().parents[2]
WRAPPERS = REPO / "tools/jobserver/client/wrappers"
DRAINS = (0, 1, 4, 64)
MAX_READS = 2  # measured after the fix: one bulk read, one to see EAGAIN
MAX_HELPERS = 9  # measured (UX-1512): 4 readlink in each of the two wrapper passes, grep
HELPERS = ("readlink", "grep", "timeout", "dd", "date", "nproc", "cat", "head", "sed", "basename", "dirname")


@pytest.fixture
def reads(monkeypatch):
    real, calls = os.read, []

    def spy(fd, n):
        calls.append(fd)
        return real(fd, n)

    monkeypatch.setattr(os, "read", spy)
    return calls


def _pool(tmp_path):
    _, vault, _ = _io.open_jobserver(2, str(tmp_path))
    os.read(vault, 10)
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make"})
    return vault, proxies


def _counted(calls, fd, act):
    calls.clear()
    act()
    return calls.count(fd)


@pytest.mark.parametrize("tokens", DRAINS)
@pytest.mark.parametrize("cls", ["Broker", "AdmissionBroker"])
def test_a_global_drain_reads_a_bounded_number_of_times(tmp_path, reads, cls, tokens):
    vault, proxies = _pool(tmp_path)
    args = (vault, proxies, {"a.bst": 1}) + ((str(tmp_path / "req"),) if cls == "AdmissionBroker" else ())
    broker = (broker_mod.Broker if cls == "Broker" else admission.AdmissionBroker)(*args)
    os.write(vault, b"+" * tokens)
    got = []
    count = _counted(reads, vault, lambda: got.append(_io._drain_vault(broker)))
    assert got == [tokens], "the drain still takes every token"
    assert count <= MAX_READS, f"{cls} vault drain read {count} times for {tokens} tokens"


@pytest.mark.parametrize("tokens", DRAINS)
def test_note_done_reads_a_bounded_number_of_times(tmp_path, reads, tokens):
    vault, proxies = _pool(tmp_path)
    broker = broker_mod.Broker(vault, proxies, {"a.bst": 1})
    os.write(proxies["a.bst"], b"+" * tokens)
    broker.running.add("a.bst")
    broker.granted["a.bst"] = tokens
    before = _io._readable_tokens(vault)
    count = _counted(reads, proxies["a.bst"], lambda: broker.note_done("a.bst"))
    assert _io._readable_tokens(vault) - before == tokens, "every drained token went home"
    assert count <= MAX_READS, f"note_done read {count} times for {tokens} tokens"


def test_the_reads_do_not_grow_with_the_tokens(tmp_path, reads):
    vault, proxies = _pool(tmp_path)
    broker = broker_mod.Broker(vault, proxies, {"a.bst": 1})
    counts = []
    for tokens in (4, 64):
        os.write(vault, b"+" * tokens)
        counts.append(_counted(reads, vault, lambda: _io._drain_vault(broker)))
    assert counts[0] == counts[1], f"drain of 4 cost {counts[0]} reads, drain of 64 cost {counts[1]}"


def _shims(tmp_path):
    shims, log = tmp_path / "shims", tmp_path / "helpers.log"
    shims.mkdir()
    for name in HELPERS:
        real = shutil.which(name)
        if real:
            shim = shims / name
            shim.write_text(f'#!/bin/sh\necho {name} >> "{log}"\nexec {real} "$@"\n')
            shim.chmod(0o755)
    return shims, log


def _helpers(tmp_path, shell, held):
    shims, log = _shims(tmp_path)
    fifo = tmp_path / "jobserver"
    os.mkfifo(fifo)
    fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"+" * held)
    tool = tmp_path / "bin" / "ld.lld"
    tool.parent.mkdir()
    tool.write_text('#!/bin/sh\ncase "$1" in --help) exit 0 ;; esac\n:\n')
    tool.chmod(0o755)
    env = {
        **os.environ,
        "PATH": os.pathsep.join([str(shims), str(tool.parent), os.environ["PATH"]]),
        "MAKEFLAGS": f"--jobserver-auth=fifo:{fifo}",
        "BST_TRACE_WRAPPER_CAP": "16",
        "BGA_WRAPPER_ACQUIRE_MS": "2000",
    }
    subprocess.run([shell, str(WRAPPERS / "ld.lld")], env=env, check=True, capture_output=True)
    assert _io._readable_tokens(fd) == held, "the wrapper gave every token back"
    os.close(fd)
    return log.read_text().split() if log.exists() else []


@pytest.mark.parametrize("shell", ["sh", "bash"])
def test_a_wrapped_tool_starts_a_constant_number_of_helpers(tmp_path, shell):
    if not shutil.which(shell):
        pytest.skip("this shell is not installed on the host")
    runs = {}
    for held in (0, 1, 4, 16):
        run = tmp_path / f"held{held}"
        run.mkdir()
        runs[held] = _helpers(run, shell, held)
    for held, helpers in runs.items():
        assert len(helpers) <= MAX_HELPERS, f"{held} held: {helpers}"
        assert not {"dd", "timeout", "date"} & set(helpers), f"{held} held: bga-token takes and records, got {helpers}"
    assert len(runs[16]) <= len(runs[1]), "more tokens held must not start more helpers"
