"""UX-2011: below a `/proc`-less middle make, each inner make's own `-j8` is named by the capture, never capped.

The compiled hook over real makes, a FIFO pool of 4 (three bytes): the wrapped outer make 4.4.1 `-j8` runs two
recipes (plain or `+`) `unshare -Urm` with a tmpfs over /proc, then `make -f o.mk -j8`; each middle runs two plain
`make -f in.mk -j8` (4.4.1 or 4.2.1), eight jobs of 0.4 s each. The inner makes run at their own width as under bst
alone (J3', report-only): rc 0, the 32 jobs run, the vault keeps its seed, and the capture names the element with
escape rows whose descendants hold every job (argv unread: the hook reads no cmdline without /proc).
"""

import os
import subprocess

import pytest
import token_fault

from tests import jobserver_peak
from tests.unit import test_a_make_with_its_own_width_is_named_a_pool_escape as escape_tests
from tests.unit import test_a_makes_own_width_is_a_ceiling_inside_the_pool as ceiling
from tools import bst_native_build_tracer as tracer

pytestmark = [pytest.mark.timeout(240)]
JOBS = 8
MASK = "unshare -Urm --fork sh -c 'mount -t tmpfs none /proc && exec \"$$@\"' sh"


def _unshares():
    return subprocess.run(["unshare", "-Urm", "true"], capture_output=True).returncode == 0


@pytest.fixture(scope="module")
def helper():
    path = token_fault.build_helper()
    assert path, "this tree's token.c did not build"
    return path


@pytest.mark.skipif(not _unshares(), reason="this host refuses an unprivileged user namespace (unshare -Urm)")
@pytest.mark.parametrize("line", ["", "+"], ids=["plain middle", "+ middle"])
@pytest.mark.parametrize("inner", ["4.4.1", "4.2.1"])
def test_the_inner_makes_run_their_width_and_the_capture_names_them(tmp_path, tmp_path_factory, helper, inner, line):
    outer_make = ceiling._real_make("4.4.1", tmp_path_factory)
    inner_make = ceiling._real_make(inner, tmp_path_factory)
    hook = escape_tests._hook(tmp_path)
    os.mkfifo(tmp_path / "vault")
    vault = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(vault, ceiling.SEED)
    log = tmp_path / "jobs.log"
    job = f"@echo $$(date +%s.%N) 1 >> {log}; sleep 0.4; echo $$(date +%s.%N) -1 >> {log}"
    names = " ".join(f"t{i}" for i in range(JOBS))
    (tmp_path / "in.mk").write_text(f"J := {names}\nall: $(J)\n$(J): ; {job}\n.PHONY: all $(J)\n")
    inner_cmd = f"PATH={inner_make}:$$PATH make --no-print-directory -f in.mk -j8"
    (tmp_path / "o.mk").write_text(f"all: s0 s1\ns0 s1: ; @sh -c '{inner_cmd}'\n.PHONY: all s0 s1\n")
    top = f"all: m0 m1\nm0 m1: ; {line}@{MASK} make --no-print-directory -f o.mk -j8\n.PHONY: all m0 m1\n"
    (tmp_path / "top.mk").write_text(top)
    env = jobserver_peak.clean_env([jobserver_peak.WRAPPERS, outer_make])
    env.update(
        LD_PRELOAD=hook, BST_TRACE_LOG=str(tmp_path / "plane2.log"), BST_TRACE_ELEMENT="cell.bst",
        BST_TRACE_INVOCATION="inv-1", MAKEFLAGS=f" --jobserver-auth=fifo:{tmp_path / 'vault'}", BGA_TOKEN=helper,
        BST_TRACE_JOBSERVER_LEDGER=str(tmp_path / "ledger.jsonl"), BST_TRACE_JOBSERVER_AUDITED="1",
    )  # fmt: skip
    try:
        proc = subprocess.run(
            ["make", "--no-print-directory", "-f", "top.mk", "-j8"], cwd=tmp_path, env=env, capture_output=True,
            text=True, timeout=180,
        )  # fmt: skip
        os.set_blocking(vault, False)
        back = os.read(vault, 64)
    finally:
        os.close(vault)
    ran = sum(1 for row in log.read_text().splitlines() if row.split()[1] == "1")
    assert (proc.returncode, ran, sorted(back)) == (0, 4 * JOBS, sorted(ceiling.SEED)), (
        proc.returncode,
        ran,
        back,
        proc.stderr,
    )
    rows = tracer.read_jobserver_escapes(str(tmp_path / "plane2.log")).get("cell.bst", [])
    assert rows and all(row["reason"] == "own pool" for row in rows), rows
    assert sum(row["descendants"] for row in rows) >= 4 * JOBS, rows
