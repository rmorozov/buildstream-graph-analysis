"""UX-1850: a width past the relay's 999999 is relayed at 999999, not left to a make that resets and hangs on it.

Real make 4.4.1 and the host's under a fifo pool of 4, 8 jobs: `-j1000000` and `--jobs=4294967295` peak at most 4, exit
0, run every job, inside 60 s, and no sub-make is handed the width. A command-line `MAKEFLAGS=-j1000000` is make's to
read (`UX-2042`): the gate holds it to the pool, and with no gate, or in a sub-make it reaches, it hangs, as in plain
make. The wrapper's read (`bga_mw`) and `pool_escapes.width` agree over the spellings that wrap mod 2^32. `widen` and a
missing helper drop the width and finish; `off` leaves make untouched, as for any width (not run: make's own hang).
"""

import os
import re
import subprocess
import time

import pytest

from tests import jobserver_peak
from tests.unit import test_a_makes_own_width_is_a_ceiling_inside_the_pool as ceiling
from tests.unit.test_a_make_that_mints_its_own_pool_is_fed_from_ours import gate  # noqa: F401
from tests.unit.test_a_makes_own_width_is_a_ceiling_inside_the_pool import helper  # noqa: F401
from tools.native_trace import pool_escapes

pytestmark = pytest.mark.timeout(300)
JOBS = 8
POOL = len(ceiling.SEED) + 1  # the bytes and the implicit slot


@pytest.fixture(scope="module", params=["4.4.1", "4.3"])
def a_make(request, tmp_path_factory):
    """The make the guards run: 4.4.1 reads `fifo:`, the pinned 4.3 gets the pair."""
    if request.param == "4.4.1":
        return ceiling._real_make("4.4.1", tmp_path_factory)
    out = tmp_path_factory.mktemp("make-4.3")
    shim = jobserver_peak.pinned_make(jobserver_peak.MAKE_43)
    (out / "make").write_text(open(shim).read().replace('--argv0 "$0"', "--argv0 make"))
    (out / "make").chmod(0o755)
    return out


WIDE = {
    "-j1000000": ["-j1000000"],
    "--jobs=4294967295": ["--jobs=4294967295"],
}


def _run(tmp_path, helper, make_dir, args, mode, inner=False, no_helper=False, **extra):  # noqa: F811
    work = tmp_path / "work"
    work.mkdir()
    ceiling._makefile(work, jobs=JOBS, recipe="+ld.lld")
    if inner:  # each job's sub-make writes the MAKEFLAGS it was handed
        (work / "Inner.mk").write_text("all:\n\t+@echo \"$$MAKEFLAGS\" >> ../subflags\n.PHONY: all\n")
        (work / "Makefile").write_text("all:\n\t+$(MAKE) -f Inner.mk\n.PHONY: all\n")
    fd, auth, _ = ceiling._pool(tmp_path, "fifo")
    env = ceiling._env(tmp_path, helper, make_dir, auth, mode)
    env.update(BGA_WRAPPER_ACQUIRE_MS="50", **extra)
    if no_helper:
        env["BGA_TOKEN"] = str(tmp_path / "absent")
    start = time.monotonic()
    try:
        proc = subprocess.run(["make", *args], cwd=work, env=env, capture_output=True, text=True, timeout=60)
        vault = os.read(fd, 64) if ceiling._readable(fd) else b""
    finally:
        os.close(fd)
    return proc, vault, time.monotonic() - start


@pytest.mark.parametrize("mode", [None, "ceiling"])
@pytest.mark.parametrize("name", sorted(WIDE))
def test_a_width_past_the_cap_is_relayed_inside_the_pool(tmp_path, helper, a_make, name, mode):  # noqa: F811
    proc, vault, took = _run(tmp_path, helper, a_make, WIDE[name], mode)
    assert proc.returncode == 0 and took < 60, (proc.returncode, took, proc.stderr)
    peak, widths, running = jobserver_peak.peak(tmp_path / "widths.log")
    assert running == 0 and len(widths) == JOBS and peak <= POOL, (peak, proc.stderr)
    assert sorted(vault) == sorted(ceiling.SEED), vault
    rows = ceiling._rows(tmp_path / "ledger.jsonl")
    assert {r["width"] for r in ceiling._relayed(rows)} == {999999} and ceiling._open(rows) == 0, rows
    assert "relayed at 999999" in proc.stderr, proc.stderr


def test_a_makeflags_words_width_is_the_gates_to_hold(tmp_path, helper, gate, a_make):  # noqa: F811
    proc, vault, _ = _run(tmp_path, helper, a_make, ["MAKEFLAGS=-j1000000"], None, LD_PRELOAD=gate)
    assert (proc.returncode, sorted(vault)) == (0, sorted(ceiling.SEED)), proc.stderr
    peak, widths, running = jobserver_peak.peak(tmp_path / "widths.log")
    assert running == 0 and len(widths) == JOBS and peak <= POOL, (peak, proc.stderr)


@pytest.mark.parametrize("name", sorted(WIDE))
def test_no_sub_make_is_handed_the_width(tmp_path, helper, a_make, name):  # noqa: F811
    proc, _, _ = _run(tmp_path, helper, a_make, WIDE[name], "adaptive", inner=True)
    assert proc.returncode == 0, proc.stderr
    sub = (tmp_path / "subflags").read_text()
    assert not re.search(r"1000000|4294967295", sub) and "forced in submake" not in proc.stderr, (sub, proc.stderr)


@pytest.mark.parametrize("case", ["widen", "no helper"])
def test_widen_and_no_helper_finish_inside_the_pool(tmp_path, helper, a_make, case):  # noqa: F811
    proc, vault, took = _run(
        tmp_path, helper, a_make, ["-j1000000"], "widen" if case == "widen" else None, no_helper=case == "no helper"
    )
    assert proc.returncode == 0 and took < 60, (proc.returncode, took, proc.stderr)
    peak, widths, running = jobserver_peak.peak(tmp_path / "widths.log")
    assert running == 0 and len(widths) == JOBS and peak <= POOL, (peak, proc.stderr)


#: spelling -> make 4.4.1's width read mod 2^32 (None: no relay, a width of 1 or less)
SPELLINGS = {
    "-j1000000": 999999,
    "-j999999": 999999,
    "-j4294967295": 999999,
    "-j4294967298": 2,
    "-j000000002": 2,
    "-j-4294967294": 2,
    "-j-5": 999999,
    "-j4294967297": None,
    "-j999998": 999998,
}


@pytest.mark.parametrize("spelled", SPELLINGS)
def test_the_wrapper_and_the_classifier_read_one_width(spelled):
    mw = ceiling._scanned([spelled])
    wrapper = min(int(mw), 999999) if mw.isdigit() and int(mw) > 1 else None
    assert wrapper == pool_escapes.width(f"make {spelled}") == SPELLINGS[spelled], (spelled, mw)
