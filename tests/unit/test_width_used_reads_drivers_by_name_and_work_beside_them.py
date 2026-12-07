"""UX-1556: an escape's observed width counts a driver by its program's name and a recipe shell's own work beside one.

Real make 4.4.1 under the hook, one injected FIFO pool, a Makefile's `MAKEFLAGS += -j4` the escape: `njb` runs
`$(CURDIR)/ninja-build` (ninja 1.13 by CMake's name) over 8 fake-tool edges, `samu` samurai 1.3, `bgw` two recipes
`+$(MAKE) -f One.mk & tool; wait`. `width_used` is the most fake tools the meter saw at once. Synthetic folds hold
the same shapes, and a 600-deep `make`/`sh` recursion classifies in under 0.1 s.
"""

import os
import shutil
import subprocess
import time

import pytest

from tests import jobserver_peak
from tools import bst_native_build_tracer as tracer
from tools.native_trace import pool_escapes

pytestmark = [
    pytest.mark.timeout(240),
    pytest.mark.skipif(shutil.which("cc") is None and shutil.which("gcc") is None, reason="no C compiler on PATH"),
]

EDGES = "".join(f"build o{i}: t\n" for i in range(8))
NINJA = f"rule t\n  command = tool $out\n{EDGES}"
#: case -> (the Makefile's recipe lines, extra files)
CASES = {
    "njb": ("all:\n\t+$(CURDIR)/ninja-build -C nj\n", {"nj/build.ninja": NINJA}),
    "samu": ("all:\n\t+samu -C nj\n", {"nj/build.ninja": NINJA}),
    "bgw": ("all: a b\na b:\n\t+$(MAKE) -f One.mk & tool $@; wait\n", {"One.mk": "all:\n\ttool sub\n"}),
}


@pytest.fixture(scope="module")
def hook(tmp_path_factory):
    cc = shutil.which("cc") or shutil.which("gcc")
    out = tmp_path_factory.mktemp("hook") / "hook.so"
    subprocess.run([cc, "-shared", "-fPIC", "-O2", "-o", str(out), tracer._HOOK_C, "-ldl"], check=True)
    return str(out)


def _run(tmp_path, hook, case):
    """`(the make escape's row, the most fake tools at once)` for one case."""
    recipe, files = CASES[case]
    bin_dir, work, log = tmp_path / "bin", tmp_path / "work", tmp_path / "tools.log"
    jobserver_peak.fake_tool(bin_dir, "tool", log, sleep=0.6)
    os.symlink(jobserver_peak.client("ninja"), bin_dir / "ninja-build")
    os.symlink(jobserver_peak.client("samu"), bin_dir / "samu")
    work.mkdir()
    os.symlink(bin_dir / "ninja-build", work / "ninja-build")
    (work / "Makefile").write_text("MAKEFLAGS += -j4\n" + recipe)
    for name, text in files.items():
        (work / name).parent.mkdir(exist_ok=True)
        (work / name).write_text(text)
    fifo = str(tmp_path / "pool")
    os.mkfifo(fifo)
    fd = os.open(fifo, os.O_RDWR)
    os.write(fd, b"+")
    env = jobserver_peak.clean_env([bin_dir, os.path.dirname(jobserver_peak.client("make"))])
    env.update(LD_PRELOAD=hook, BST_TRACE_LOG=str(tmp_path / "plane2.log"), BST_TRACE_ELEMENT="e.bst")
    env["MAKEFLAGS"] = f" --jobserver-auth=fifo:{fifo}"
    subprocess.run(["sh", "-c", "make"], cwd=work, env=env, check=True, capture_output=True, timeout=120)
    os.close(fd)
    rows = tracer.read_jobserver_escapes(str(tmp_path / "plane2.log"))["e.bst"]
    [row] = [r for r in rows if os.path.basename(r["cmd"].split()[0]) == "make"]
    return row, jobserver_peak.peak(log)[0]


@pytest.mark.parametrize("case", sorted(CASES))
def test_the_escape_reads_the_most_tools_at_once(tmp_path, hook, case):
    row, tools = _run(tmp_path, hook, case)
    assert tools > 2 and row["width_used_source"] == "observed peak", (case, tools, row)
    assert row["width_used"] == tools, (case, row["width_used"], tools)


def _fold(rows):
    """`(pid, ppid, start, end, cmd, jsauth)` per process in log order, every START then every END."""
    fold = pool_escapes.Fold()
    for pid, ppid, start, _end, cmd, auth in rows:
        fold.start("inv", ("e.bst", pid, ppid, start, cmd, auth))
    for pid, _ppid, _start, end, _cmd, _auth in rows:
        if end is not None:
            fold.end("inv", pid, end, 1000)
    return fold.escapes()


ROOT, POOL, OWN = (2, 1, 0.0, 20.0, "sh -c make", "5,5@9:100"), "5,5@9:100", "fifo:/g@9:7"


def _make_row(rows):
    [row] = [r for r in _fold(rows)["e.bst"] if r["pid"] == 3]
    return row["width_used"]


@pytest.mark.parametrize("driver", ["/w/ninja-build -C nj", "/nix/samu -C nj", "samurai", "gmake -C nj"])
def test_a_driver_named_by_its_program_holds_its_edges(driver):
    """A recipe shell runs the driver; its 8 edges run 3 at a time: 3, not the shell's 1."""
    rows = [(*ROOT[:4], ROOT[4], POOL), (3, 2, 0.1, 19.0, "make", POOL)]
    rows += [(4, 3, 0.2, 18.0, f"/bin/sh -c {driver}", OWN), (5, 4, 0.3, 17.9, driver, OWN)]
    rows += [(10 + i, 5, 1.0 + i // 3, 1.9 + i // 3, "/bin/sh -c tool", OWN) for i in range(8)]
    assert _make_row(rows) == 3


def test_a_recipe_shells_own_tool_beside_its_sub_make_is_a_job():
    """`+$(MAKE) -f One.mk & tool; wait` twice: each sub-make's tool and each shell's own tool run at once, 4."""
    rows = [(*ROOT[:4], ROOT[4], POOL), (3, 2, 0.1, 19.0, "make", POOL)]
    for i in range(2):
        rows += [(10 + i, 3, 0.2, 9.0, "/bin/sh -c make -f One.mk & tool; wait", OWN)]
        rows += [(20 + i, 10 + i, 0.3, 8.0, "make -f One.mk", OWN), (30 + i, 20 + i, 1.0, 7.0, "tool sub", OWN)]
        rows += [(40 + i, 10 + i, 0.4, 6.0, "tool a", OWN)]
    assert _make_row(rows) == 4
    alone = [row for row in rows if row[0] not in (40, 41)]
    assert _make_row(alone) == 2, "a shell with nothing beside its sub-make is that sub-make's implicit slot"


def _recursion(depth):
    rows = [(*ROOT[:4], ROOT[4], POOL), (3, 2, 0.1, 1e4, "make", POOL)]
    for level in range(depth):
        cmd = "make" if level % 2 else "/bin/sh -c make"
        rows += [(10 + level, 9 + level if level else 3, 1.0 + level, 5e3 - level, cmd, OWN)]
    return [*rows, (10 + depth, 9 + depth, 1.0 + depth, 1.5 + depth, "tool", OWN)]


def _cpu(rows):
    best = None
    for _ in range(3):
        began = time.process_time()
        used = _make_row(rows)
        took = time.process_time() - began
        best = took if best is None else min(best, took)
    return used, best


def test_a_600_deep_recursion_classifies_in_linear_time():
    """Breaker, round 184: 9.84 s at depth 600 when each job listed its subtree for every driver in it."""
    _cpu(_recursion(150))  # first-call costs out of the reading (UX-1667)
    used, short = _cpu(_recursion(600))
    used_long, long = _cpu(_recursion(2400))
    # a ratio, not a bound: CI's bst-tests read 0.32-0.41 s CPU where this host reads 0.009 s (UX-1667)
    assert used == used_long == 1 and long < 8 * max(short, 1e-3), (used, used_long, short, long)
