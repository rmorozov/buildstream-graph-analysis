"""UX-1481: ninja 1.13.1 joins make's pool only over `fifo:` (jobserver.cc
rejects a pipe `R,W` and runs at nproc+2), so the ninja wrapper is a
client under `fifo:` and a token holder under a pipe. A real make drives
a build.ninja of fake tools; the peak of their summed widths stays at or
under `-jN` on both styles, and the wrapper's ledger tells which it was.
"""

import json
import os
import shutil
import subprocess

import pytest

from tests import jobserver_peak

WRAPPERS = jobserver_peak.WRAPPERS
EDGES = 12
HOST_MAKE = shutil.which("make")  # resolved before any PATH is built: the pinned 4.4 shares a directory with ninja

pytestmark = [
    pytest.mark.skipif(not shutil.which("make"), reason="GNU make is not installed on the host"),
    pytest.mark.timeout(180),
]


def _build(tmp_path, make, jobs, recipe="ninja", wrapped=True, style=()):
    bin_dir, log, ledger = tmp_path / "bin", tmp_path / "widths.log", tmp_path / "ledger"
    jobserver_peak.fake_tool(bin_dir, "fakecc", log)
    rules = "rule cc\n  command = fakecc\n" + "".join(f"build o{i}: cc\n" for i in range(EDGES))
    (tmp_path / "build.ninja").write_text(rules)
    (tmp_path / "Makefile").write_text(f"all:\n\t+{recipe}\n")
    real_ninja = tmp_path / "real"  # the pinned ninja alone: its own directory also holds make 4.4
    real_ninja.mkdir()
    os.symlink(jobserver_peak.client("ninja"), real_ninja / "ninja")
    env = jobserver_peak.clean_env([WRAPPERS, bin_dir, real_ninja] if wrapped else [bin_dir, real_ninja])
    env["BST_TRACE_JOBSERVER_LEDGER"] = str(ledger)
    cmd = [make, f"-j{jobs}", *style, "-C", str(tmp_path)]
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=170)
    assert proc.returncode == 0, proc.stderr
    assert "jobserver tokens" not in proc.stderr, "make counted its tokens home and found a gap"
    peak, widths, running = jobserver_peak.peak(log)
    assert running == 0 and len(widths) == EDGES
    events = [json.loads(line) for line in ledger.read_text().splitlines()] if ledger.exists() else []
    return peak, [e for e in events if e["event"] == "acquire"], proc.stderr


def _make44():
    return jobserver_peak.client("make")


@pytest.mark.parametrize("jobs", [2, 3])
def test_make_4_4_fifo_ninja_is_the_client_and_the_wrapper_holds_nothing(tmp_path, jobs):
    peak, acquired, _ = _build(tmp_path, _make44(), jobs)
    assert peak <= jobs
    assert acquired == [], "the wrapper took tokens ninja takes itself"


@pytest.mark.parametrize("make, style", [("make", ()), ("44", ("--jobserver-style=pipe",))])
def test_a_pipe_auth_has_the_wrapper_hold_tokens_for_ninja(tmp_path, make, style):
    peak, acquired, _ = _build(tmp_path, _make44() if make == "44" else HOST_MAKE, 3, style=style)
    assert peak <= 3
    assert len(acquired) == 1 and acquired[0]["tool"] == "ninja"
    assert acquired[0]["tokens"] >= 1, "no tokens held: ninja ran at its own width"


def test_an_explicit_dash_j_in_the_recipe_is_stripped_under_fifo(tmp_path):
    peak, acquired, _ = _build(tmp_path, _make44(), 2, recipe="ninja -j64")
    assert peak <= 2
    assert acquired == []


def test_an_explicit_dash_j_in_the_recipe_is_stripped_under_a_pipe(tmp_path):
    peak, _, _ = _build(tmp_path, HOST_MAKE, 2, recipe="ninja -j64")
    assert peak <= 2


def test_bare_ninja_1_13_under_a_pipe_exceeds_the_ceiling(tmp_path):
    peak, _, stderr = _build(tmp_path, HOST_MAKE, 2, wrapped=False)
    assert peak > 2, "the negative did not oversubscribe: the wrapper is not shown load-bearing"
    assert "Pipe-based protocol is not supported" in stderr
