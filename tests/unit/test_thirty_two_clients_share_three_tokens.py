"""UX-1484: 32 wrapped clients on a pool of three tokens - the peak of tokens
held never passes the ceiling, every client exits 0, none is left waiting,
and the pool reads three tokens afterwards. Arm (a): the pinned GNU make 4.4 on a pipe
and on fifo at `-j3` with 32 `+` recipes; arm (b): the pool's own vault
FIFO from `pool.open_jobserver`, 32 shells each running the real wrapper.
"""

import subprocess
import time

import pytest

from tests import jobserver_peak
from tools.jobserver import _io
from tools.jobserver import controller as controller_mod

CEILING = 3
CLIENTS = 32
HANG_GUARD_S = 60
pytestmark = pytest.mark.timeout(100)


def _make_run(tmp_path, make, style):
    bin_dir = tmp_path / "bin"
    log = tmp_path / "widths.log"
    jobserver_peak.fake_tool(bin_dir, "ld.lld", log, sleep=0.1, auth_log=f"{log}.auth")
    names = " ".join(f"t{i}" for i in range(CLIENTS))
    (tmp_path / "Makefile").write_text(f"all: {names}\n{names}:\n\t+ld.lld\n.PHONY: all {names}\n")
    env = jobserver_peak.clean_env([jobserver_peak.WRAPPERS, bin_dir])
    began = time.monotonic()
    proc = subprocess.run(
        [str(make), f"-j{CEILING}", f"--jobserver-style={style}", "-C", str(tmp_path)],
        env=env,
        capture_output=True,
        text=True,
        timeout=HANG_GUARD_S,
    )
    wall = time.monotonic() - began
    assert proc.returncode == 0, proc.stderr
    assert "jobserver tokens" not in proc.stderr, "make counted its tokens home and found a gap"
    assert (tmp_path / "widths.log.auth").read_text().strip() == ("fifo" if style == "fifo" else "fds"), style
    return (*jobserver_peak.peak(log), wall)


@pytest.mark.parametrize("style", ["pipe", "fifo"])
def test_make_with_thirty_two_plus_recipes_never_passes_three(tmp_path, style):
    peak, widths, balance, wall = _make_run(tmp_path, jobserver_peak.client("make"), style)
    assert len(widths) == CLIENTS
    assert balance == 0
    assert peak <= CEILING, f"{peak} threads at once under -j{CEILING}"
    assert wall < HANG_GUARD_S


def _held_peak(log):
    """Peak of tokens held (width - 1: the implicit token is no pool token), the ending balance, the starts."""
    events = []
    for line in log.read_text().splitlines():
        stamp, delta = line.split()
        events.append((float(stamp), int(delta)))
    events.sort(key=lambda event: (event[0], event[1] < 0))
    running = top = 0
    for _, delta in events:
        running += delta - 1 if delta > 0 else delta + 1
        top = max(top, running)
    return top, running, len(events) // 2


def test_the_pool_vault_holds_three_tokens_against_thirty_two_wrappers(tmp_path):
    path, vault, _ = _io.open_jobserver(CEILING + 1, str(tmp_path))  # seeds the ceiling's three
    ledger = tmp_path / "pool.jsonl"
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")}
    controller = controller_mod.PoolController(
        vault, CEILING + 1, capacity=CEILING + 1, ledger_path=str(ledger), psi_paths=paths
    )
    assert _io._readable_tokens(vault) == CEILING
    bin_dir = tmp_path / "bin"
    log = tmp_path / "widths.log"
    jobserver_peak.fake_tool(bin_dir, "ld.lld", log, sleep=0.3)
    env = jobserver_peak.clean_env([jobserver_peak.WRAPPERS, bin_dir])
    env.update(MAKEFLAGS=f"-j{CEILING} --jobserver-auth=fifo:{path}", BST_TRACE_WRAPPER_CAP=str(CEILING))
    try:
        procs = [
            subprocess.Popen(["sh", "-c", "ld.lld"], env=env, stderr=subprocess.PIPE, text=True) for _ in range(CLIENTS)
        ]
        results = [(p.wait(timeout=HANG_GUARD_S), p.stderr.read()) for p in procs]
        assert [code for code, _ in results] == [0] * CLIENTS, results
        held, balance, started = _held_peak(log)
        assert started == CLIENTS and balance == 0
        assert 0 < held <= CEILING, f"{held} tokens held at once from a pool of {CEILING}"
        assert _io._readable_tokens(vault) == CEILING, "a token left the pool or was minted"
        controller.tick(busy_cores=CEILING + 0.5)
        assert "surplus" not in (ledger.read_text() if ledger.exists() else "")
    finally:
        _io.close_jobserver(path, vault)
