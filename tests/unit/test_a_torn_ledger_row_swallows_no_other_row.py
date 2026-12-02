"""UX-1512 review: a ledger row cut short (EFBIG, ENOSPC) leaves no unterminated line for the next row to glue
onto. End to end: the real static `bga-token` holds 2 tokens while a second one, under RLIMIT_FSIZE, tears
its `acquire` row; the holder's `release` still parses, so the audit refunds nothing and the books balance.
Beside it: Python's `_append_row` ends a torn line before its own row, and a `final` row that reads the
vault above the pool states that surplus.
"""

import json
import os
import platform
import resource
import subprocess
import time

import pytest
import token_fault

from tools.jobserver import pool
from tools.jobserver.ledger import read_jobserver_ledger

WIDTH = 5  # the vault holds WIDTH - 1


@pytest.fixture(scope="module")
def helper():
    built = token_fault.build_helper()
    if built is None:
        pytest.fail("this tree's token.c did not build")
    return built


def _controller(tmp_path):
    fifo, vault, _ = pool.open_jobserver(WIDTH, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem"), "broker_owns_audit": False}
    return fifo, vault, ledger, pool.PoolController(vault, WIDTH, None, str(ledger), paths)


def _final(ledger) -> dict:
    return [row for row in read_jobserver_ledger(str(ledger)) if row.get("event") == "final"][-1]


def test_a_holders_release_after_a_torn_acquire_still_closes_it(tmp_path, helper):
    fifo, vault, ledger, controller = _controller(tmp_path)
    env = {**os.environ, "MAKEFLAGS": f"-j{WIDTH} --jobserver-auth=fifo:{fifo}", "BST_TRACE_ELEMENT": "e.bst"}
    env.update(BST_TRACE_JOBSERVER_LEDGER=str(ledger), BST_TRACE_JOBSERVER_AUDITED="1")
    holder = subprocess.Popen([helper, "run", "--tool", "B", "--cap", "2", "--", "sleep", "0.3"], env=env)
    deadline = time.monotonic() + 10
    while b'"acquire"' not in (ledger.read_bytes() if ledger.exists() else b""):
        assert time.monotonic() < deadline and holder.poll() is None, "the holder never wrote its acquire"
        time.sleep(0.01)
    limit = ledger.stat().st_size + 40  # the next row lands 40 bytes and stops

    def torn():
        resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))

    torn_run = subprocess.run([helper, "run", "--tool", "A", "--cap", "1", "--", "true"], env=env, preexec_fn=torn)
    assert torn_run.returncode == 0 and ledger.stat().st_size == limit, "the second helper's row was not torn"
    assert holder.wait(10) == 0
    controller.stop()  # never started: no Python row lands between the torn one and the release
    rows = read_jobserver_ledger(str(ledger))
    releases = [row for row in rows if row.get("event") == "release" and row.get("tool") == "B"]
    leaked = [row for row in rows if row.get("event") == "leaked"]
    assert releases and not leaked, ledger.read_text()
    final = _final(ledger)
    assert (final["vault"], final["pool"], final["balanced"]) == (WIDTH - 1, WIDTH - 1, True), final


def _traced(tmp_path, helper, fault=None):
    vault, ledger = tmp_path / "vault", tmp_path / "ledger.jsonl"
    os.mkfifo(vault)
    fd = os.open(vault, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"ab")
    env = {"PATH": os.environ["PATH"], "MAKEFLAGS": f"-j4 --jobserver-auth=fifo:{vault}"}
    env["BST_TRACE_JOBSERVER_LEDGER"] = str(ledger)
    names = {os.path.realpath(vault): "vault", os.path.realpath(ledger): "ledger"}
    argv = [helper, "run", "--tool", "ld", "--cap", "2", "--budget-ms", "200", "--", "true"]
    try:
        return token_fault.trace(argv, env, names, fault, 0.25, cwd=tmp_path), ledger
    finally:
        os.close(fd)


@pytest.mark.skipif(platform.machine() != "x86_64", reason="the ptrace fault walk reads x86_64 registers")
def test_the_helpers_own_short_write_is_ended_by_a_newline(tmp_path, helper):
    (tmp_path / "clean").mkdir()
    (tmp_path / "short").mkdir()
    clean, _ = _traced(tmp_path / "clean", helper)
    site = clean.sites.index("write ledger acquire")
    run, ledger = _traced(tmp_path / "short", helper, (site, "short"))
    assert run.applied and run.returncode == 0, run.sites
    torn = ledger.read_bytes()
    assert torn.endswith(b"\n") and read_jobserver_ledger(str(ledger)) == [], torn


def test_a_python_row_after_a_torn_line_parses(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    ledger.write_bytes(b'{"event":"acquire","tool":"A","pid":10')
    row = {"event": "release", "tool": "B", "pid": 7, "tokens": 2, "t": 1.0}
    assert pool._append_row(str(ledger), row)
    assert read_jobserver_ledger(str(ledger)) == [row], ledger.read_bytes()
    assert json.loads(ledger.read_bytes().splitlines()[-1]) == row


def test_a_final_row_that_reads_the_vault_above_the_pool_states_the_surplus(tmp_path):
    _fifo, vault, ledger, controller = _controller(tmp_path)
    os.write(vault, b"++")  # minted, and no tick ran to see it
    controller.stop()
    final = _final(ledger)
    assert (final["vault"], final["pool"], final["surplus"], final["balanced"]) == (WIDTH + 1, WIDTH - 1, 2, False)
