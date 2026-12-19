"""UX-2063 (open): a relayed make with stdin, stdout or stderr closed keeps its pool's width, and a recipe still fails.

Real make 4.4.1 behind the wrappers under a FIFO pool of 4 (three bytes), no preload: a top `-j8` runs two sub-makes
`-j8` of six 0.4 s jobs each on `+` or plain lines, with and without -Orecurse, fds 0, 1, 2 or 1+2 closed: each peaks
at most 4 and the vault gets its three bytes back (UX-2291's -Orecurse fds 1+2 cell left out). A recipe's shell `echo x`
with stdout closed ends make rc 2, gated past a dead auth word or relayed, on 4.2.1, 4.3 and 4.4.1.
"""

import os
import subprocess
import time

import pytest

from tests import jobserver_peak
from tests.unit import test_a_make_that_mints_its_own_pool_is_fed_from_ours as minted
from tests.unit.test_a_make_that_mints_its_own_pool_is_fed_from_ours import gate, helper, makes  # noqa: F401

pytestmark = pytest.mark.timeout(240)
CLEAN = " --jobserver-auth=fifo:{vault}"
DEAD = " --jobserver-auth=fifo:/nonexistent/GMfifo1 --jobserver-auth=fifo:{vault}"
VERSIONS = ["4.2.1", "4.3", "4.4.1"]
CLOSED = [(1,), (2,), (1, 2)]


def _pool(tmp_path):
    os.mkfifo(tmp_path / "vault")
    vault = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(vault, b"+++")
    return vault


def _env(tmp_path, make_dir, helper, gate, flags):  # noqa: F811
    env = minted._env(make_dir, helper, gate, flags.format(vault=tmp_path / "vault"))
    env["PATH"] = f"{jobserver_peak.WRAPPERS}:{env['PATH']}"
    return env


def _closing(close):
    return lambda: [os.close(fd) for fd in close]


def _sync_cell(tmp_path, make_dir, helper, gate, flags, close, line="+", opts=("-Orecurse",)):  # noqa: F811
    """(rc, peak, jobs run, vault bytes back, stderr) of two sub-makes on `line` recipe lines under a `-j8 opts` top."""
    minted._jobs(tmp_path / "in.mk", 6, f"LOG := {tmp_path / 'jobs.log'}\n")
    (tmp_path / "o.mk").write_text(f"all: s0 s1\ns0 s1: ; {line}@make --no-print-directory -f in.mk -j8\n")
    vault = _pool(tmp_path)
    try:
        proc = subprocess.run(
            ["make", "-f", "o.mk", "-j8", *opts], cwd=tmp_path, capture_output=True, text=True, timeout=120,
            env=_env(tmp_path, make_dir, helper, gate, flags), preexec_fn=_closing(close),
        )  # fmt: skip
        minted._quiet(tmp_path / "vault")
        time.sleep(0.2)
        try:
            back = os.read(vault, 64)
        except BlockingIOError:
            back = b""
    finally:
        os.close(vault)
    peak, ran, running = minted._peak(tmp_path / "jobs.log")
    assert running == 0, proc.stderr
    return proc.returncode, peak, ran, sorted(back), proc.stderr


#: UX-2291: a relayed 4.4.1 under -Orecurse with fds 1 and 2 both closed peaks 12 on either line; open, not fixed here.
#: The relay hands make a `fifo:` word, never a pair: a pair puts plain lines on `-2,-2` and their -j8 mints.
RELAYED = [(line, opts, c) for line in ("+", "") for opts in ((), ("-Orecurse",)) for c in [(0,), *CLOSED]]
RELAYED = [cell for cell in RELAYED if cell[1:] != (("-Orecurse",), (1, 2))]


@pytest.mark.parametrize(
    "line,opts,close", RELAYED,
    ids=[f"{'plus' if ln else 'plain'}-{'O' if o else 'noO'}-fds {'+'.join(map(str, c))}" for ln, o, c in RELAYED],
)  # fmt: skip
def test_a_relayed_make_with_stdio_closed_keeps_its_pools_width(tmp_path, makes, helper, line, opts, close):  # noqa: F811
    rc, peak, ran, back, err = _sync_cell(tmp_path, makes("4.4.1"), helper, None, CLEAN, close, line, opts)
    assert (rc, ran, back) == (0, 12, sorted(b"+++")) and peak <= 4, (rc, peak, ran, back, err)


@pytest.mark.parametrize("close", [(1,), (1, 2)], ids=["fd 1", "fds 1+2"])
@pytest.mark.parametrize("version", VERSIONS)
@pytest.mark.parametrize("route", ["gated, dead word", "relay"])
def test_a_recipe_writing_to_a_closed_stdout_still_fails(tmp_path, makes, helper, gate, version, close, route):  # noqa: F811
    (tmp_path / "M").write_text("all: ; @echo x;\n")  # `;` runs the shell's echo: uutils' /bin/echo exits 0 on EBADF
    preload, flags = (gate, DEAD) if route.startswith("gated") else (None, CLEAN)
    vault = _pool(tmp_path)
    try:
        proc = subprocess.run(
            ["make", "-f", "M", "-j4"], cwd=tmp_path, env=_env(tmp_path, makes(version), helper, preload, flags),
            capture_output=True, text=True, timeout=60, preexec_fn=_closing(close),
        )  # fmt: skip
    finally:
        os.close(vault)
    assert proc.returncode == 2, (proc.returncode, proc.stderr)
