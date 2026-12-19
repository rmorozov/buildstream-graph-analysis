"""UX-2063, UX-2290, UX-2291: a make with stdin, stdout or stderr closed keeps its pool's width, and a recipe still fails.

Real make behind the wrappers under a FIFO pool of 4 (three bytes): a top `-j8` runs two sub-makes `-j8` of six 0.4 s
jobs each, on `+` lines (4.2.1, 4.3) and on `+` and plain lines (4.4.1), under -O none, target and recurse, with fds 0,
1, 2, 0+1, 0+2, 1+2 or 0+1+2 closed: relayed (no preload), each peaks at most 4, rc 0, and the vault gets its three
bytes back. A make that prints its own lines with two of fds 0-2 closed keeps the same width; a relayed `make
-Orecurse` with no -jN (the `as --hold` route) on 4.2.1 and 4.3 with fds 1+2 closed ends rc 0. A recipe's shell `echo
x` with stdout closed ends make rc 2, gated past a dead auth word or relayed, on 4.2.1, 4.3 and 4.4.1. Every cell runs
under RLIMIT_AS 2 GiB: a 4.2.1 recursing under -O grows until it is killed.
"""

import os
import resource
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
CLOSES = [(0,), (1,), (2,), (0, 1), (0, 2), (1, 2), (0, 1, 2)]
MODES = [(), ("-Otarget",), ("-Orecurse",)]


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
    def pre():
        resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30))
        for fd in close:
            os.close(fd)

    return pre


def _sync_cell(tmp_path, make_dir, helper, gate, flags, close, line="+", opts=("-Orecurse",), top=("-j8",), talk=""):  # noqa: F811
    """(rc, peak, jobs run, vault bytes back, stderr) of two sub-makes on `line` recipe lines under a `top opts` make;
    a gated cell first asserts the probe says yes, then that every wrapped make took the gate."""
    if gate:
        minted.gate_says_yes(make_dir / "make", helper, gate, tmp_path)
    token, verdicts = minted._counted(tmp_path, helper)
    minted._jobs(tmp_path / "in.mk", 6, f"LOG := {tmp_path / 'jobs.log'}\n{talk}", tail="x:\n\t@:\n")
    sub = "make -f in.mk -j8 && make -f in.mk x x" if talk else "make --no-print-directory -f in.mk -j8"
    (tmp_path / "o.mk").write_text(f"all: s0 s1\ns0 s1: ; {line}@{sub}\n")
    vault = _pool(tmp_path)
    try:
        proc = subprocess.run(
            ["make", "-f", "o.mk", *top, *opts], cwd=tmp_path, capture_output=True, text=True, timeout=120,
            env=_env(tmp_path, make_dir, token, gate, flags), preexec_fn=_closing(close),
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
    said = set(verdicts.read_text().split("\n")[:-1]) if verdicts.exists() else set()
    assert not gate or said == {"gate 0"}, (said, proc.stderr)
    return proc.returncode, peak, ran, sorted(back), proc.stderr


def _walk(routes):
    """(route, version, line, opts, close): `+` lines on 4.2.1 and 4.3 (a plain line there gets no pool before 4.4)."""
    return [
        (r, v, ln, o, c) for r in routes for v in VERSIONS for ln in (("+", "") if v == "4.4.1" else ("+",))
        for o in MODES for c in CLOSES
    ]  # fmt: skip


def _ids(cells):
    return [
        f"{r}-{v}-{'plus' if ln else 'plain'}-{o[0] if o else 'noO'}-fds {'+'.join(map(str, c))}"
        for r, v, ln, o, c in cells
    ]


def _whole(route, version, line, opts, close):
    """(rc, jobs run): gated, 4.4.1's plain line under -Otarget with fds 1+2 closed runs nothing, rc 2, as plain make;
    relayed, stdio_hold's read-only fd 2 runs it whole (UX-2390's class)."""
    stops = version == "4.4.1" and not line and opts == ("-Otarget",) and {1, 2} <= set(close)
    return (2, 0) if stops and route != "relay" else (0, 12)


RELAYED = _walk(["relay"])


def _width(tmp_path, makes, helper, gate, cell, **kw):  # noqa: F811
    route, version, line, opts, close = cell
    preload = gate if route.startswith("gated") else None
    flags = DEAD if route == "gated, dead word" else CLEAN
    rc, peak, ran, back, err = _sync_cell(tmp_path, makes(version), helper, preload, flags, close, line, opts, **kw)
    whole = _whole(*cell) if "talk" not in kw else (0, 12)
    assert (rc, ran, back) == (*whole, sorted(b"+++")) and peak <= 4, (cell, rc, peak, ran, back, err)


@pytest.mark.parametrize("cell", RELAYED, ids=_ids(RELAYED))
def test_a_relayed_make_with_stdio_closed_keeps_its_pools_width(tmp_path, makes, helper, cell):  # noqa: F811
    _width(tmp_path, makes, helper, None, cell)


TALK = "$(info hello from make)$(warning hello on stderr)\n"
TALKS = [(r, v, "+", (), c) for r in ["relay"] for v in VERSIONS for c in [(0, 1), (0, 2), (1, 2), (0, 1, 2)]]


@pytest.mark.parametrize("cell", TALKS, ids=_ids(TALKS))
def test_a_make_printing_its_own_lines_with_stdio_closed_keeps_its_pools_width(tmp_path, makes, helper, gate, cell):  # noqa: F811
    _width(tmp_path, makes, helper, gate, cell, talk=TALK)


@pytest.mark.parametrize("version", ["4.2.1", "4.3"])
def test_a_relayed_make_with_no_width_and_stdio_closed_ends_whole(tmp_path, makes, helper, version):  # noqa: F811
    rc, peak, ran, back, err = _sync_cell(tmp_path, makes(version), helper, None, CLEAN, (1, 2), top=())
    assert (rc, ran, back) == (0, 12, sorted(b"+++")) and peak <= 4, (version, rc, peak, ran, back, err)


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
